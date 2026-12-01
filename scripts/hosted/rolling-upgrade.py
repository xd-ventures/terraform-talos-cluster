#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

"""Exercise the actual rolling runner on six disposable KVM guests."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from threading import Event
import time
import uuid

SOURCE = "v1.13.4"
TARGET = "v1.13.5"
EMPTY = "376567988ad370138ad8b2698212367b8edcb69b5fd68c80be1f2ec7d603b4ba"
# Image Factory schematic containing only siderolabs/util-linux-tools.
UTIL = "70d243b7e2cbe699e4db5e73356a2add6b4bb8e34eadba9db22c823110e79099"
RUNNER = "modules/talos-core/scripts/rolling_upgrade.py"
NAMESPACE = "rolling-upgrade-fixture"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def command(args, stage):
    result = subprocess.run(args, capture_output=True, text=True, timeout=30)
    require(result.returncode == 0, f"{stage} failed (exit {result.returncode})")
    return result.stdout


def inventory():
    data = json.loads(command(["kubectl", "get", "nodes", "-o", "json"], "Node inventory"))
    nodes = {}
    for entry in sorted(data["items"], key=lambda n: n["metadata"]["name"]):
        meta = entry["metadata"]
        role = "controlplane" if "node-role.kubernetes.io/control-plane" in meta["labels"] else "worker"
        require(meta["name"].startswith(f"talos-ci-{role}-"), "Unexpected node outside the hosted fixture")
        require(any(c["type"] == "Ready" and c["status"] == "True" for c in entry["status"]["conditions"]),
                "Fixture node is not Ready")
        address = next(a["address"] for a in entry["status"]["addresses"] if a["type"] == "InternalIP")
        nodes[meta["name"]] = {"role": role, "address": address, "uid": meta["uid"]}
    require(len(nodes) == 6 and sum(n["role"] == "worker" for n in nodes.values()) == 3,
            "Expected three control planes and three workers")
    return nodes


def installed(node):
    cli = ["talosctl", "-e", node["address"], "-n", node["address"]]
    info = command([*cli, "version"], "Talos version").partition("Server:")[2]
    version = re.search(r"^\s*Tag:\s*(\S+)", info, re.MULTILINE)
    require(version and version[1] == node["version"], "Unexpected installed Talos version")
    extensions = command([*cli, "get", "extensions"], "Talos extensions").split()
    require(node["schematic"] in extensions, "Unexpected installed schematic")
    return str(uuid.UUID(command([*cli, "read", "/proc/sys/kernel/random/boot_id"], "Boot identity").strip()))


def boot_ids(nodes):
    with ThreadPoolExecutor(max_workers=6) as pool:
        return dict(zip(nodes, pool.map(installed, nodes.values())))


def quorum_writes(nodes, stop):
    """Sample committed writes directly through each API server across the upgrade."""
    addresses = [n["address"] for n in nodes.values() if n["role"] == "controlplane"]
    samples = 0
    longest = 0
    previous = time.monotonic()

    def write(item):
        i, address = item
        payload = json.dumps({"data": {f"cp{i}": str(sequence)}})
        try:
            proc = subprocess.run(["kubectl", "--request-timeout=3s", "--server", f"https://{address}:6443",
                                   "-n", NAMESPACE, "patch", "configmap", "quorum", "--type=merge", "-p", payload],
                                  capture_output=True, timeout=6)
        except subprocess.TimeoutExpired:
            # An individual endpoint is expected to go away while its control plane reboots.
            return False
        return proc.returncode == 0

    with ThreadPoolExecutor(max_workers=3) as pool:
        sequence = 0
        while True:
            final_round = stop.is_set()
            sequence += 1
            results = list(pool.map(write, enumerate(addresses)))
            now = time.monotonic()
            require(now - previous < 15, "Exceeded 15 seconds between witnessed committed quorum writes")
            if any(results):
                samples += 1
                longest = max(longest, now - previous)
                previous = now
                if final_round:
                    break
            time.sleep(1)
    return {"successful_write_rounds": samples, "longest_write_gap_seconds": round(longest, 3)}


def active_upgrades(pid, nodes):
    """Read the real talosctl children of the runner, including its worker threads."""
    by_address = {n["address"]: name for name, n in nodes.items()}
    active = set()
    for task in Path(f"/proc/{pid}/task").glob("*/children"):
        try:
            children = task.read_text().split()
        except FileNotFoundError:
            continue
        for child in children:
            try:
                args = Path(f"/proc/{child}/cmdline").read_bytes().decode().strip("\0").split("\0")
            except (FileNotFoundError, ProcessLookupError):
                continue
            if args[0] == "talosctl" and "upgrade" in args:
                require("--stage" in args and "--preserve" in args, "Missing staged/preserve upgrade flags")
                active.add(by_address[args[args.index("--nodes") + 1]])
    return active


def run_phase(nodes, target, phase):
    env = {**os.environ, "UPGRADE_NODES": json.dumps(nodes), "NODE_TIMEOUT_MINUTES": "10"}
    stop = Event()
    observed = set()
    order = []
    worker_overlap = 0
    with ThreadPoolExecutor(max_workers=1) as pool:
        writes = pool.submit(quorum_writes, nodes, stop)
        proc = subprocess.Popen([sys.executable, "-u", RUNNER], env=env)
        try:
            while proc.poll() is None:
                if writes.done():
                    writes.result()
                active = active_upgrades(proc.pid, nodes)
                control = sorted(n for n in active if nodes[n]["role"] == "controlplane")
                workers = active - set(control)
                require(len(control) <= 1, "Overlapping control-plane upgrades")
                require(not workers or not order, "A worker upgraded after a control-plane upgrade started")
                if control:
                    require(not workers, "Overlapping worker and control-plane upgrades")
                    if control[0] not in observed:
                        order.extend(control)
                observed.update(active)
                worker_overlap = max(worker_overlap, len(workers))
                time.sleep(0.2)
            require(proc.returncode == 0, f"Real rolling runner exited {proc.returncode} during {phase}")
        finally:
            stop.set()
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=10)
        evidence = writes.result()
    require(observed == target, f"Observed installer calls disagree with {phase} targets")
    if phase == "version":
        require(worker_overlap == 2 and len(order) == 3, "Expected two parallel workers and three sequential control planes")
    return {"phase": phase, "nodes_upgraded": len(observed), "maximum_parallel_workers": worker_overlap,
            "sequential_control_planes": len(order), **evidence}


def main():
    directory = Path(os.environ["RUNNER_TEMP"]) / "talos-host"
    os.environ.update(KUBECONFIG=str(directory / "kubeconfig"), TALOSCONFIG=str(directory / "talosconfig"),
                      PATH=f"{directory}:{os.environ['PATH']}")
    nodes = inventory()
    identity = {name: n["uid"] for name, n in nodes.items()}
    for n in nodes.values():
        n.update(version=SOURCE, schematic=EMPTY)
    kube_uid_cmd = ["kubectl", "get", "namespace", "kube-system", "-o", "jsonpath={.metadata.uid}"]
    cluster_uid = command(kube_uid_cmd, "Initial cluster identity")
    before = boot_ids(nodes)
    worker = next(n["address"] for n in nodes.values() if n["role"] == "worker")
    probe = subprocess.run(["talosctl", "-e", worker, "-n", worker, "kubeconfig", "--merge=false", "-"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, timeout=10)
    require(probe.returncode != 0 and "only available on control plane nodes" in probe.stderr,
            "Worker endpoint did not return the expected control-plane-only RPC response")
    print("Confirmed the worker endpoint cannot serve the kubeconfig required for node drain", flush=True)
    command(["kubectl", "create", "namespace", NAMESPACE], "Quorum namespace")
    command(["kubectl", "-n", NAMESPACE, "create", "configmap", "quorum"], "Quorum sentinel")
    reports = []
    for phase in ("matching", "version", "schematic"):
        targets = set()
        if phase == "version":
            for name, node in nodes.items():
                node["version"] = TARGET
                targets.add(name)
        elif phase == "schematic":
            worker = next(name for name, n in nodes.items() if n["role"] == "worker")
            nodes[worker]["schematic"] = UTIL
            targets.add(worker)
        print(f"Starting {phase} transition", flush=True)
        report = run_phase(nodes, targets, phase)
        after = boot_ids(nodes)
        require({n for n in nodes if after[n] != before[n]} == targets, "Unexpected set of rebooted nodes")
        require(identity == {name: n["uid"] for name, n in inventory().items()}, "Node identities changed")
        require(cluster_uid == command(kube_uid_cmd, "Cluster identity"), "Kubernetes cluster identity changed")
        before = after
        reports.append(report)
        print(json.dumps(report), flush=True)
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as summary:
        summary.write("### Talos rolling upgrade\n\n```json\n" + json.dumps(reports, indent=2) + "\n```\n")


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, ValueError, StopIteration, subprocess.SubprocessError) as exc:
        # Keep server addresses and subprocess arguments out of public diagnostics.
        sys.exit(str(exc) if isinstance(exc, ValueError) else f"Fixture verification failed ({type(exc).__name__})")
