#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

"""Run the same load on each isolated three-member fabric fixture."""

import argparse
from contextlib import nullcontext
from concurrent.futures import ThreadPoolExecutor
import json
import re
import subprocess
import sys
from threading import Event
import time

from etcd_metrics import evaluate
from kubespan_paths import observe_etcd_paths
from observations import BenchmarkError, ObservationError, capture, required
from tailscale_paths import observe_paths

WRITE_CLIENTS = 32
NAMESPACE = "fabric-benchmark"
SELECTOR = "app=etcd-benchmark"
FABRICS = ("tailscale-tun", "tailscale-netstack", "kubespan", "private-network")
ENDPOINT = "https://127.0.0.1:2379"
TLS = ["--cacert", "/client/ca.crt", "--cert", "/client/admin.crt", "--key", "/client/admin.key"]
# Per-sender impairment. Each RTT traverses two shaped interfaces.
PROFILES = {"baseline": (), "metro": ("5ms", "1ms", "0%"),
            "degraded": ("20ms", "5ms", "0.1%")}


class WorkloadError(BenchmarkError):
    """A fixed diagnostic safe to include in a public job log."""


class Fixture:
    def __init__(self, context, host_selector=SELECTOR):
        self.kubectl = ["kubectl", "--context", context, "-n", NAMESPACE]
        result = json.loads(self.call("get", "namespace", NAMESPACE, "-o", "json"))
        if result["metadata"].get("labels", {}).get("ephemeral-fixture") != "true":
            raise BenchmarkError("The benchmark namespace must belong to an ephemeral fixture")
        items = json.loads(self.call("get", "pod", "-l", host_selector, "-o", "json"))["items"]
        if len(items) != 3 or len({p["spec"]["nodeName"] for p in items}) != 3:
            raise BenchmarkError("Expected three benchmark pods on distinct fixture nodes")
        self.hosts = {p["spec"]["nodeName"]: p["metadata"]["name"] for p in items}
        self.pods = sorted(self.hosts.values())

    def call(self, *args, timeout=60):
        return subprocess.run([*self.kubectl, *args], check=True, capture_output=True,
                              text=True, timeout=timeout).stdout

    def execute(self, pod, *argv, timeout=60):
        return self.call("exec", pod, "--", *argv, timeout=timeout)

    def each(self, fn):
        with ThreadPoolExecutor(max_workers=3) as pool:
            return list(pool.map(fn, self.pods))

    def status(self, pod):
        data = self.execute(pod, "etcdctl", *TLS, "--endpoints", ENDPOINT,
                            "endpoint", "status", "-w", "json")
        status = json.loads(data)[0]["Status"]
        return status["header"]["cluster_id"], status["header"]["member_id"], status["leader"]

    def scrape(self, pod):
        return self.execute(pod, "curl", "--max-time", "10", "--fail", "--silent",
                            *TLS, ENDPOINT + "/metrics")

    def disk(self, pod):
        raw = self.execute(pod, "fio", "--name=wal", "--filename=/scratch/bench.wal",
                           "--ioengine=sync", "--rw=write", "--bs=2300", "--fdatasync=1",
                           "--size=32m", "--time_based", "--runtime=20", "--unlink=1",
                           "--output-format=json")
        job = json.loads(raw)["jobs"][0]
        if job["error"] or job["sync"]["lat_ns"]["N"] <= 0:
            raise BenchmarkError("fio did not complete the WAL baseline")
        return job["sync"]["lat_ns"]["percentile"]["99.000000"] / 1e6

    def write_load(self):
        # At 100 puts/s, 32 clients allow up to 320 ms per request before the
        # client pool limits the offered rate. Every fabric uses the same load.
        try:
            output = self.execute(self.pods[0], "timeout", "420", "benchmark", *TLS,
                                  "--endpoints", ENDPOINT, f"--clients={WRITE_CLIENTS}", "put", "--rate=100",
                                  "--total=30000", "--key-space-size=512", "--val-size=1024", timeout=430)
        except subprocess.CalledProcessError as exc:
            if exc.returncode == 124:
                raise WorkloadError("etcd put workload exceeded 420 seconds") from exc
            raise WorkloadError(f"etcd put command exited with status {exc.returncode}") from exc
        except subprocess.TimeoutExpired as exc:
            raise WorkloadError("etcd put client exceeded 430 seconds") from exc
        rate = re.search(r"(?m)^[ \t]*Requests/sec:[ \t]*(\d+(?:\.\d+)?)[ \t]*$", output)
        if "Error distribution" in output or not rate or float(rate.group(1)) <= 0:
            raise WorkloadError("etcd put workload reported request errors or an incomplete summary")
        return float(rate.group(1))

    def check_perf(self):
        try:
            output = self.execute(self.pods[0], "timeout", "100", "etcdctl", *TLS, "--endpoints",
                                  ENDPOINT, "check", "perf", "--load=s", timeout=110)
        except subprocess.CalledProcessError as exc:
            # etcdctl emits a final standalone FAIL and exits 1 after measuring a slow cluster.
            if exc.returncode == 1 and (exc.stdout or "").splitlines()[-1:] == ["FAIL"]:
                return False
            raise
        if output.splitlines()[-1:] != ["PASS"] or "FAIL" in output:
            raise BenchmarkError("etcdctl check perf returned an incomplete or inconsistent result")
        return True


def scrape_members(fixture, window, stage):
    results = fixture.each(lambda pod: capture(fixture.scrape, pod))
    window[stage] = {"attempted": len(results), "successful": sum(error is None for _, error in results)}
    for member, (_, failure) in enumerate(results, 1):
        if failure is not None:
            window["failures"].append({"operation": "etcd_metrics_scrape", "stage": stage,
                                       "member": member, **failure})
    return [value for value, _ in results]


def evaluate_members(before, after, window):
    reports = []
    for member, (first, last) in enumerate(zip(before, after, strict=True), 1):
        result = None
        if first is not None and last is not None:
            result, failure = capture(evaluate, first, last)
            if failure is not None:
                window["failures"].append({"operation": "etcd_metrics_evaluate", "stage": "load_window",
                                           "member": member, **failure})
        reports.append(result if result is not None else {"metrics_complete": False, "passed": False})
    window["complete"] = (len(reports) == 3 and not window["failures"]
                          and all(r.get("metrics_complete", True) for r in reports))
    return reports


def benchmark(fixture, profile, interface, fabric, verify_kubespan=False):
    window = {"complete": False, "before_load": {"attempted": 0, "successful": 0},
              "after_load": {"attempted": 0, "successful": 0}, "failures": []}
    report = {"profile": profile, "fabric": fabric, "tailscale_paths": None, "write_clients": WRITE_CLIENTS,
              "metrics_window": window, "passed": False}
    ordinals = {pod: number for number, pod in enumerate(fixture.pods, 1)}

    def on_members(function, operation, stage):
        return fixture.each(lambda pod: required(function, pod, operation=operation, stage=stage, member=ordinals[pod]))

    shaped = []
    try:
        initial = on_members(fixture.status, "etcd_status", "setup")
        clusters, member_ids, leaders = map(set, zip(*initial))
        if len(clusters) != 1 or len(member_ids) != 3 or len(leaders) != 1 or not leaders <= member_ids:
            raise BenchmarkError("Expected three etcd members in one cluster with one elected leader")
        report["fio_fdatasync_p99_ms"] = on_members(fixture.disk, "fio", "setup")
        # Each helper arms its own watchdog before reporting success.
        if PROFILES[profile]:
            for pod in fixture.pods:
                required(fixture.execute, pod, "/tools/netem.sh", "start", interface, *PROFILES[profile],
                         operation="netem_start", stage="setup", member=ordinals[pod])
                shaped.append(pod)
        # A fixed 5-minute load floor. Fixed key-space bounds DB growth on the disposable fixture.
        path_monitor = nullcontext(None)
        load_active = Event()
        if fabric.startswith("tailscale-") or verify_kubespan:
            members = required(fixture.execute, fixture.pods[0], "etcdctl", *TLS, "--endpoints", ENDPOINT,
                               "member", "list", "-w", "json", operation="etcd_member_list", stage="setup", member=1)
            observe = observe_etcd_paths if verify_kubespan else observe_paths
            path_monitor = observe(fixture, json.loads(members)["members"], initial, load_active)
        with path_monitor as paths:
            if paths is not None:
                report["kubespan_paths" if verify_kubespan else "tailscale_paths"] = paths
            first = scrape_members(fixture, window, "before_load")
            started = time.monotonic()
            load_active.set()
            try:
                report["write_requests_per_second"] = fixture.write_load()
            finally:
                load_active.clear()
            last = scrape_members(fixture, window, "after_load")
            elapsed = time.monotonic() - started
            report["window_seconds"] = round(elapsed, 2)
        if elapsed < 295:
            raise BenchmarkError("Load terminated before the configured window")
        report["members"] = evaluate_members(first, last, window)
        report["etcdctl_check_perf"] = required(fixture.check_perf, operation="etcd_check_perf",
                                                stage="after_load", member=1)
        report["leader_stable"] = on_members(fixture.status, "etcd_status", "after_load") == initial
        report["passed"] = (window["complete"] and (paths is None or paths["passed"])
                            and report["etcdctl_check_perf"] and report["leader_stable"]
                            and all(r["passed"] for r in report["members"]))
    except WorkloadError as exc:
        report["workload_error"] = str(exc)
    except ObservationError as exc:
        report["errors"] = [exc.diagnostic]
    except BenchmarkError as exc:
        report["error"] = str(exc)
    except (subprocess.SubprocessError, ValueError, KeyError, IndexError, TypeError, OSError) as exc:
        report["error"] = type(exc).__name__
    finally:
        for pod in shaped:
            _, failure = capture(fixture.execute, pod, "/tools/netem.sh", "stop", interface)
            if failure:
                report.setdefault("errors", []).append({"operation": "netem_stop", "stage": "cleanup",
                                                        "member": ordinals[pod], **failure})
                report["passed"] = False
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--context", required=True, help="dedicated e2e kubectl context")
    parser.add_argument("--profile", choices=PROFILES, default="baseline")
    parser.add_argument("--fabric", choices=FABRICS,
                        default="tailscale-tun", help="fabric under measurement")
    parser.add_argument("--interface", help="fixture peer-path egress interface for shaped profiles")
    parser.add_argument("--verify-kubespan", action="store_true", help="observe all six IPv4 etcd peer streams on WireGuard")
    args = parser.parse_args()
    if args.verify_kubespan and args.fabric != "kubespan":
        parser.error("--verify-kubespan requires --fabric kubespan")
    if PROFILES[args.profile] and not args.interface:
        parser.error("--interface is required for a shaped profile")
    try:
        report = benchmark(Fixture(args.context), args.profile, args.interface, args.fabric, args.verify_kubespan)
    except BenchmarkError as exc:
        report = {"passed": False, "profile": args.profile, "fabric": args.fabric, "error": str(exc)}
    except (subprocess.SubprocessError, ValueError, KeyError, IndexError, TypeError, OSError) as exc:
        # Fixture discovery may fail before the report exists.
        report = {"passed": False, "profile": args.profile, "fabric": args.fabric, "error": type(exc).__name__}
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
