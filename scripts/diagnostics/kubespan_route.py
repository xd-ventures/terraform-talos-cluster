#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

"""Bounded IPv4 PMTU controls on the disposable three-guest KubeSpan runner."""
import concurrent.futures
from contextlib import ExitStack
from ipaddress import IPv4Address
import itertools
import json
import os
import re
from pathlib import Path
import struct
import subprocess
import tempfile
import time

NAMESPACE = "fabric-benchmark"
BASE = ["kubectl", "-n", NAMESPACE]
ROUTES = """
set -eu
wg show kubespan latest-handshakes | awk '$2 > 0 { n++ } END { print n+0 }'
for ip in "$@"; do
  for mark in 0 0x20 0x40; do
    ip -j route get "$ip" mark "$mark" | tr -d '\\n'; echo
    ip -j route get fibmatch "$ip" mark "$mark" | tr -d '\\n'; echo
  done
done
"""


def run(argv):
    return subprocess.run(argv, capture_output=True, check=True, text=True, timeout=20).stdout


def execute(pod, *args):
    return run([*BASE, "exec", pod, "--", *args])


def mtu(route):
    metrics = route.get("metrics", [])
    if isinstance(metrics, dict):
        metrics = [metrics]
    return next((int(item["mtu"]) for item in metrics if "mtu" in item), None)


def route_summary(resolved, base):
    def device(route):
        return "wireguard" if route.get("dev") == "kubespan" else "other"
    return {"device": device(resolved), "table": str(base.get("table", "main")),
            "base_mtu": mtu(base), "resolved_mtu": mtu(resolved),
            "expires_seconds": resolved.get("expires"), "base_device": device(base)}


def decode_events(data, observer, addresses, guest_start):
    """Decode only cooked interface metadata, outer ICMP and its quoted IP/transport header."""
    if len(data) < 24:
        raise ValueError("Missing PMTU capture header")
    orders = {b"\xd4\xc3\xb2\xa1": "<", b"\xa1\xb2\xc3\xd4": ">"}
    order = orders[data[:4]]
    if struct.unpack_from(order + "I", data, 20)[0] != 276:
        raise ValueError("Expected Linux cooked v2 capture")
    events, offset = [], 24
    while offset + 16 <= len(data):
        sec, micros, size, _ = struct.unpack_from(order + "IIII", data, offset)
        record = data[offset + 16:offset + 16 + size]
        offset += 16 + size
        if len(record) < 68 or record[:2] != b"\x08\x00":
            continue
        icmp = 20 + (record[20] & 15) * 4
        inner = icmp + 8
        if len(record) < inner + 20 or record[icmp:icmp + 2] != b"\x03\x04":
            continue
        src = addresses.get(str(IPv4Address(record[inner + 12:inner + 16])))
        dst = addresses.get(str(IPv4Address(record[inner + 16:inner + 20])))
        if not src or not dst or src == dst:
            continue
        protocol = {1: "ICMP", 6: "TCP", 17: "UDP"}.get(record[inner + 9], "other")
        transport = inner + (record[inner] & 15) * 4
        ports = struct.unpack_from("!HH", record, transport) if protocol in ("TCP", "UDP") and len(record) >= transport + 4 else ()
        service = next((name for number, name in [(2380, "etcd-peer"), (6443, "kubernetes"),
                       (50000, "talos"), (8472, "vxlan"), (51820, "wireguard")] if number in ports), None)
        events.append({"guest_seconds": round(sec + micros / 1e6 - guest_start, 3), "observer": observer,
                       "icmp_sender": addresses.get(str(IPv4Address(record[32:36]))),
                       "icmp_recipient": addresses.get(str(IPv4Address(record[36:40]))),
                       "loopback": struct.unpack_from("!I", record, 4)[0] == 1, "source": src, "target": dst,
                       "advertised_mtu": int.from_bytes(record[icmp + 6:icmp + 8], "big"),
                       "quoted_protocol": protocol, "quoted_service": service})
    return events


def ping_report(output):
    """Retain the reported MTU without storing addresses from the diagnostic."""
    output = output.lower()
    match = re.search(r"\bmtu\s*[=:]\s*(\d+)\b", output)
    return {
        "message_too_long": "message too long" in output,
        "frag_needed": "frag needed" in output or "fragmentation needed" in output,
        "reported_mtu": int(match.group(1)) if match else None,
    }


def diagnose():
    if os.environ.get("GITHUB_ACTIONS") != "true":
        raise ValueError("This diagnosis requires the disposable hosted Talos harness")
    state = Path(os.environ["RUNNER_TEMP"], "talos-host", "state", "talos-ci")
    if subprocess.run(["sudo", "test", "-d", str(state)]).returncode:
        raise ValueError("Expected a disposable harness state directory")
    ns = json.loads(run([*BASE, "get", "namespace", NAMESPACE, "-o", "json"]))
    if ns["metadata"]["labels"].get("ephemeral-fixture") != "true":
        raise ValueError("Expected a disposable fixture")
    items = json.loads(run([*BASE, "get", "pods", "-l", "app=kubespan-observer", "-o", "json"]))["items"]
    items.sort(key=lambda i: i["spec"]["nodeName"])
    pods = [i["metadata"]["name"] for i in items]
    ips = [str(IPv4Address(i["status"]["hostIP"])) for i in items]
    if len(pods) != 3 or set(ips) != {"10.5.0.2", "10.5.0.3", "10.5.0.4"}:
        raise ValueError("Expected exactly the three guests on the local QEMU bridge")

    address_ids = {ip: i + 1 for i, ip in enumerate(ips)}
    pair_ids = list(itertools.permutations(range(3), 2))
    changes, probes, captures, guest_starts, anchors = [], [], [], [], []
    previous = {}
    started = time.monotonic()

    def sample(source):
        targets = [i for i in range(3) if i != source]
        lines = iter(execute(pods[source], "sh", "-c", ROUTES, "routes", *(ips[t] for t in targets)).splitlines())
        count = int(next(lines))
        routes = {}
        for target in targets:
            routes[source, target] = {
                name: route_summary(json.loads(next(lines))[0], json.loads(next(lines))[0])
                for name in ("ordinary", "wireguard_socket", "encrypted_destination")
            }
        return count, routes

    def snapshot(phase):
        rows = list(pool.map(sample, range(3)))
        all_routes = {key: value for _, data in rows for key, value in data.items()}
        for (src, dst), routes in all_routes.items():
            signature = tuple((r["device"], r["base_mtu"], r["resolved_mtu"]) for r in routes.values())
            if previous.get((src, dst)) != signature:
                changes.append({"runner_seconds": round(time.monotonic() - started, 3), "phase": phase,
                                "source": src + 1, "target": dst + 1, "routes": routes})
            previous[src, dst] = signature
        return [c for c, _ in rows], all_routes

    with concurrent.futures.ThreadPoolExecutor(3) as pool, ExitStack() as cleanup:
        for i, pod in enumerate(pods):
            file = cleanup.enter_context(tempfile.TemporaryFile(dir="/dev/shm"))
            before_date = time.monotonic() - started
            guest_starts.append(int(execute(pod, "date", "+%s")))
            anchors.append({"source": i + 1, "runner_before_seconds": round(before_date, 3),
                            "runner_after_seconds": round(time.monotonic() - started, 3)})
            proc = subprocess.Popen([*BASE, "exec", pod, "--", "tcpdump", "-n", "-p", "-i", "any",
                                    "-y", "LINUX_SLL2", "-s", "76", "-U", "-w", "-",
                                    "icmp[0] = 3 and icmp[1] = 4"], stdout=file, stderr=subprocess.PIPE)
            captures.append((proc, file))
        try:
            peers, routes = snapshot("before-discovery")
            for proc, _ in captures:
                if proc.poll() is not None:
                    raise ValueError("A header capture exited during setup")
            if peers != [0, 0, 0]:
                raise ValueError("The baseline already has WireGuard handshakes")
            run(["docker", "start", "ks-discovery"])
            deadline = time.monotonic() + 120
            while time.monotonic() < deadline:
                peers, routes = snapshot("peer-discovery")
                if peers == [2, 2, 2]:
                    break
                time.sleep(1)
            else:
                raise ValueError("The three-member mesh did not establish")
            for _ in range(8):
                peers, routes = snapshot("idle-mesh")
                time.sleep(1)
            candidates = [(s, t) for s, t in pair_ids if routes[s, t]["wireguard_socket"]["resolved_mtu"] is None
                          and routes[s, t]["encrypted_destination"]["device"] == "wireguard"]
            selected = []
            if candidates:
                first = candidates[0]
                selected = [first]
                reverse = first[::-1]
                if reverse in candidates:
                    selected.append(reverse)
                elif len(candidates) > 1:
                    selected.append(candidates[1])
            for s, t in selected:
                for name, packet_size, mark in [("ordinary-small", 1400, None),
                                                       ("encrypted-mark-large", 1450, "64"),
                                                       ("ordinary-large", 1450, None)]:
                    _, before = snapshot("immediately-before-" + name)
                    args = ["ping", "-4", "-n", "-M", "do", "-c", "1", "-W", "1",
                            "-s", str(packet_size - 28), *(["-m", mark] if mark else []), ips[t]]
                    probe_start = time.monotonic()
                    result = subprocess.run([*BASE, "exec", pods[s], "--", *args], capture_output=True, text=True, timeout=8)
                    _, after = snapshot("immediately-after-" + name)
                    probes.append({
                        "source": s + 1, "target": t + 1, "control": name,
                        "runner_seconds": round(probe_start - started, 3), "ipv4_bytes": packet_size,
                        "exit": result.returncode, "before": before[s, t], "after": after[s, t],
                        **ping_report(result.stdout + result.stderr),
                    })
            for _ in range(4):
                peers, routes = snapshot("post-controls")
                time.sleep(1)
        finally:
            for i, pod in enumerate(pods):
                subprocess.run([*BASE, "exec", pod, "--", "killall", "-INT", "tcpdump"], capture_output=True, timeout=10)
        events = []
        for i, (proc, file) in enumerate(captures):
            proc.communicate(timeout=10)
            if proc.returncode:
                raise ValueError("A fixture header capture failed")
            file.seek(0)
            events.extend(decode_events(file.read(), i + 1, address_ids, guest_starts[i]))
    physical_mtu = []
    for i, pod in enumerate(pods):
        destination = ips[(i + 1) % 3]
        physical = json.loads(execute(pod, "ip", "-j", "route", "get", destination, "mark", "0x20"))[0]["dev"]
        physical_mtu.append(json.loads(execute(pod, "ip", "-j", "link", "show", "dev", physical))[0]["mtu"])
    return {"kernel": execute(pods[0], "uname", "-r").strip(), "physical_mtu_bytes": physical_mtu,
            "peers": peers, "guest_clock_anchors": anchors,
            "final_routes": [{"source": s + 1, "target": t + 1, "routes": routes[s, t]} for s, t in pair_ids],
            "changes": changes, "controls": probes, "pmtu_events": events}


if __name__ == "__main__":
    print(json.dumps(diagnose(), indent=2))
