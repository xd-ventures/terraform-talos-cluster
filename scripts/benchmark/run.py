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
import time

from etcd_metrics import evaluate
from kubespan_paths import observe_etcd_paths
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


class WorkloadError(ValueError):
    """A fixed diagnostic safe to include in a public job log."""


class Fixture:
    def __init__(self, context, host_selector=SELECTOR):
        self.kubectl = ["kubectl", "--context", context, "-n", NAMESPACE]
        result = json.loads(self.call("get", "namespace", NAMESPACE, "-o", "json"))
        if result["metadata"].get("labels", {}).get("ephemeral-fixture") != "true":
            raise ValueError("The benchmark namespace must belong to an ephemeral fixture")
        items = json.loads(self.call("get", "pod", "-l", host_selector, "-o", "json"))["items"]
        if len(items) != 3 or len({p["spec"]["nodeName"] for p in items}) != 3:
            raise ValueError("Expected three benchmark pods on distinct fixture nodes")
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
            raise ValueError("fio did not complete the WAL baseline")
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
            raise ValueError("etcdctl check perf returned an incomplete or inconsistent result")
        return True


def benchmark(fixture, profile, interface, fabric, verify_kubespan=False):
    initial = fixture.each(fixture.status)
    clusters, members, leaders = map(set, zip(*initial))
    if len(clusters) != 1 or len(members) != 3 or len(leaders) != 1 or not leaders <= members:
        raise ValueError("Expected three etcd members in one cluster with one elected leader")
    disks = fixture.each(fixture.disk)
    shaped = []
    try:
        # Each helper arms its own watchdog before reporting success.
        if PROFILES[profile]:
            for pod in fixture.pods:
                fixture.execute(pod, "/tools/netem.sh", "start", interface, *PROFILES[profile])
                shaped.append(pod)
        # A fixed 5-minute load floor. Fixed key-space bounds DB growth on the disposable fixture.
        path_monitor = nullcontext(None)
        if fabric.startswith("tailscale-") or verify_kubespan:
            members = fixture.execute(fixture.pods[0], "etcdctl", *TLS, "--endpoints", ENDPOINT,
                                      "member", "list", "-w", "json")
            observe = observe_etcd_paths if verify_kubespan else observe_paths
            path_monitor = observe(fixture, json.loads(members)["members"], initial)
        with path_monitor as paths:
            first = fixture.each(fixture.scrape)
            started = time.monotonic()
            write_rate = fixture.write_load()
            last = fixture.each(fixture.scrape)
            elapsed = time.monotonic() - started
        if elapsed < 295:
            raise ValueError("Load terminated before the configured window")
        reports = [evaluate(a, b) for a, b in zip(first, last)]
        performance = fixture.check_perf()
        stable = fixture.each(fixture.status) == initial
        return {"profile": profile, "fabric": fabric, "tailscale_paths": paths if fabric.startswith("tailscale-") else None,
                **({"kubespan_paths": paths} if verify_kubespan else {}), "window_seconds": round(elapsed, 2),
                "write_clients": WRITE_CLIENTS, "write_requests_per_second": write_rate,
                "fio_fdatasync_p99_ms": disks, "members": reports, "etcdctl_check_perf": performance,
                "leader_stable": stable, "passed": performance and stable and all(r["passed"] for r in reports)}
    finally:
        for pod in shaped:
            fixture.execute(pod, "/tools/netem.sh", "stop", interface)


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
    except WorkloadError as exc:
        report = {"passed": False, "profile": args.profile, "fabric": args.fabric, "workload_error": str(exc)}
    except subprocess.SubprocessError as exc:
        # Keep cluster identifiers in kubectl arguments and stderr out of CI artifacts.
        report = {"passed": False, "profile": args.profile, "fabric": args.fabric, "error": type(exc).__name__}
    except (ValueError, KeyError, OSError) as exc:
        report = {"passed": False, "profile": args.profile, "fabric": args.fabric, "error": str(exc)}
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
