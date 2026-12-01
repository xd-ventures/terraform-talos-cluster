#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

"""Check leader stability and per-peer etcd latency on the three-member fixture."""
from contextlib import contextmanager, ExitStack
import http.client
from pathlib import Path
import re
import selectors
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmark"))
from etcd_metrics import evaluate


def consensus(output):
    """Match the named columns emitted by the pinned talosctl etcd status."""
    lines = output.strip().splitlines()
    if len(lines) != 4:
        raise ValueError("expected three etcd member statuses")
    header = re.split(r"\s{2,}", lines[0].strip())
    members, leaders, terms = set(), set(), set()
    for line in lines[1:]:
        row = dict(zip(header, re.split(r"\s{2,}", line.strip())))
        if row["LEARNER"] != "false" or row.get("ERRORS"):
            raise ValueError("etcd learner or member errors")
        members.add(row["MEMBER"])
        leaders.add(row["LEADER"])
        terms.add(row["RAFT TERM"])
    if len(members) != 3 or len(leaders) != 1 or len(terms) != 1 or not leaders.issubset(members):
        raise ValueError("three voting members must agree on leader and raft term")
    return members, leaders, terms


def command(*args):
    return subprocess.check_output(args, stderr=subprocess.DEVNULL, text=True, timeout=30)


@contextmanager
def metrics_port(pod):
    cmd = ["kubectl", "-n", "kube-system", "port-forward", "--address", "127.0.0.1", pod, ":2381"]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True) as process:
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout, selectors.EVENT_READ)
                if not selector.select(timeout=20):
                    raise ValueError("metrics tunnel startup timed out")
                match = re.fullmatch(r"Forwarding from 127\.0\.0\.1:(\d+) -> 2381", process.stdout.readline().strip())
                if not match:
                    raise ValueError("metrics tunnel startup failed")
            yield int(match.group(1))
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()


def scrape(port):
    http_client = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        http_client.request("GET", "/metrics")
        response = http_client.getresponse()
        if response.status != 200:
            raise ValueError("metrics endpoint returned an error")
        return response.read().decode()
    finally:
        http_client.close()


def run():
    pods = command("kubectl", "-n", "kube-system", "get", "pods", "-l", "component=kube-apiserver",
                   "--field-selector=status.phase=Running", "-o", "name").splitlines()
    if len(pods) != 3:
        raise ValueError("three healthy control-plane pods required")
    with ExitStack() as stack:
        ports = [stack.enter_context(metrics_port(pod)) for pod in pods]
        initial = consensus(command("talosctl", "etcd", "status"))
        first = [scrape(port) for port in ports]
        time.sleep(60)
        last = [scrape(port) for port in ports]
        if consensus(command("talosctl", "etcd", "status")) != initial:
            raise ValueError("etcd membership, leader or term changed")
    for start, end in zip(first, last):
        if not evaluate(start, end)["passed"]:
            raise ValueError("member exceeded etcd budget")
    print("All three etcd members passed the 60-second health window")


if __name__ == "__main__":
    try:
        run()
    except Exception as exc:
        print(f"etcd fixture check failed ({type(exc).__name__})", file=sys.stderr)
        sys.exit(1)
