#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

"""Measure Cilium pod traffic on the three control-plane nodes of a disposable fixture."""
import argparse
from ipaddress import ip_address, ip_network
from itertools import permutations
import json
import math
import subprocess
import sys

from kubespan_paths import KubeSpanPathError, KubeSpanPaths
from run import FABRICS, SELECTOR as HOST_SELECTOR, Fixture

SELECTOR = "app=pod-network-benchmark"
COUNTERS = ("FragCreates", "FragFails", "FragOKs", "ReasmReqds", "ReasmOKs", "ReasmFails")


class MeasurementError(ValueError):
    """An operator-readable diagnostic with no infrastructure identifiers."""


def route_info(fixture, pod, destination, *selectors):
    route = json.loads(fixture.execute(pod, "ip", "-j", "route", "get", destination, *selectors))[0]
    link = json.loads(fixture.execute(pod, "ip", "-j", "link", "show", "dev", route["dev"]))[0]
    mtu = int(link["mtu"])
    # The kernel can also cache a smaller per-destination path MTU.
    metrics = route.get("metrics", [])
    if isinstance(metrics, dict):
        metrics = [metrics]
    return route["dev"], min([mtu, *(int(item["mtu"]) for item in metrics if "mtu" in item)])



def tunnel_route(fixture, host, endpoint, arm):
    device, mtu = route_info(fixture, host, endpoint)
    if arm != "kubespan":
        return device, mtu, {}
    # Talos v1.13 marks KubeSpan destinations in nftables before its policy route lookup.
    plain_device = device
    device, mtu = route_info(fixture, host, endpoint, "mark", "0x40")
    if device != "kubespan":
        raise MeasurementError("The Talos KubeSpan-marked route does not select WireGuard")
    return device, mtu, {"unmarked_route_selects_kubespan": plain_device == "kubespan"}


def tunnel_endpoint(cache, pod_ip):
    remote = ip_address(pod_ip)
    matches = []
    for key, entries in cache.items():
        # This fixture is one cluster. Ignore identities in remote clusters' address spaces.
        prefix, _, cluster_id = key.partition("@")
        if cluster_id and cluster_id != "0":
            continue
        network = ip_network(prefix)
        if remote in network:
            matches.append((network.prefixlen, entries))
    if not matches:
        raise MeasurementError("Missing Cilium tunnel identity for a remote pod")
    _, entries = max(matches, key=lambda match: match[0])
    if len(entries) != 1:
        raise MeasurementError("Ambiguous Cilium tunnel identity")
    fields = dict(field.split("=", 1) for field in entries[0].split() if "=" in field)
    flags = fields.get("flags", "").split(",")
    if "hastunnel" not in flags or "skiptunnel" in flags:
        raise MeasurementError("Cilium does not select a tunnel for this remote pod")
    endpoint = ip_address(fields["tunnelendpoint"])
    if endpoint.is_unspecified:
        raise MeasurementError("Cilium returned an empty tunnel endpoint")
    return str(endpoint)


def cilium_caches(fixture, nodes):
    items = json.loads(fixture.call("get", "pods", "-n", "kube-system", "-l", "k8s-app=cilium", "-o", "json"))["items"]
    agents = {p["spec"]["nodeName"]: p["metadata"]["name"] for p in items}
    if not set(nodes) <= set(agents):
        raise MeasurementError("Missing Cilium agent on a fixture member")
    return [json.loads(fixture.call("exec", "-n", "kube-system", agents[node], "-c", "cilium-agent", "--",
                                    "cilium-dbg", "bpf", "ipcache", "list", "-o", "json")) for node in nodes]


def ping(fixture, pod, destination, packet_bytes):
    version = ip_address(destination).version
    header = 28 if version == 4 else 48
    try:
        fixture.execute(pod, "ping", f"-{version}", "-n", "-q", "-M", "do", "-c", "3",
                        "-i", "0.2", "-W", "1", "-s", str(packet_bytes - header), destination, timeout=10)
        return True
    except subprocess.CalledProcessError as exc:
        # Distinguish dropped/oversized packets from a missing tool or broken exec connection.
        if exc.returncode == 1 and ("packets transmitted" in exc.stdout or "message too long" in exc.stderr.lower()):
            return False
        raise


def observed_mtu(limit, version, probe):
    # IP minimum datagram sizes (IPv4's smallest probe still carries an ICMP header).
    low = 68 if version == 4 else 1280
    high = min(limit, 65535)
    if low > high or not probe(low):
        raise MeasurementError("The minimum DF echo probe did not cross the pod path")
    if probe(high):
        return high
    while low + 1 < high:
        middle = (low + high) // 2
        if probe(middle):
            low = middle
        else:
            high = middle
    return low


def counters(fixture, host, families):
    values = {}
    wanted = {("Ip" if family == 4 else "Ip6") + suffix for family in families for suffix in COUNTERS}
    for line in fixture.execute(host, "nstat", "-asz").splitlines():
        fields = line.split()
        if fields and fields[0] in wanted:
            values[fields[0]] = int(fields[1])
    if set(values) != wanted:
        raise MeasurementError("Missing host fragmentation or reassembly counters")
    return values


def delta(before, after):
    changes = {key: after[key] - previous for key, previous in before.items()}
    if min(changes.values()) < 0:
        raise MeasurementError("Host networking counters reset during the throughput window")
    return changes


def network_measurements(fixture, arm, verify_kubespan=False):
    if verify_kubespan and arm != "kubespan":
        raise MeasurementError("KubeSpan packet verification requires the kubespan arm")
    config = json.loads(fixture.call("get", "cm", "cilium-config", "-n", "kube-system", "-o", "json"))["data"]
    if config.get("routing-mode") != "tunnel" or config.get("tunnel-protocol") != "vxlan":
        raise MeasurementError("The selected fixture must be running Cilium VXLAN tunneling")
    items = json.loads(fixture.call("get", "pods", "-l", SELECTOR, "-o", "json"))["items"]
    members = {p["spec"]["nodeName"]: p for p in items}
    if len(items) != 3 or set(members) != set(fixture.hosts):
        raise MeasurementError("Expected one pod-network helper on every control-plane member")
    nodes = sorted(members)
    # Node names and addresses stay private; only stable ordinal pair labels reach reports.
    pods, pod_ips, host_ips = [], [], []
    for node in nodes:
        obj = members[node]
        status = obj["status"]
        if obj["spec"].get("hostNetwork") or status.get("podIP") == status.get("hostIP"):
            raise MeasurementError("Pod throughput requires a distinct Cilium pod network")
        if not any(c["type"] == "Ready" and c["status"] == "True" for c in status.get("conditions", [])):
            raise MeasurementError("A pod-network benchmark helper is unready")
        pods.append(obj["metadata"]["name"])
        pod_ips.append(str(ip_address(status["podIP"])))
        host_ips.append(str(ip_address(status["hostIP"])))
    if len(set(pod_ips)) != 3 or len(set(host_ips)) != 3:
        raise MeasurementError("Pod and control-plane addresses must be unique")
    if len({ip_address(a).version for a in pod_ips}) != 1 or len({ip_address(a).version for a in host_ips}) != 1:
        raise MeasurementError("The compared paths require matching primary address families")

    pairs = list(permutations(range(3), 2))
    measurements = []
    outer_families = set()
    caches = cilium_caches(fixture, nodes)
    paths = KubeSpanPaths(fixture, [fixture.hosts[n] for n in nodes], route_info) if verify_kubespan else None
    for source, target in pairs:
        _, pod_mtu = route_info(fixture, pods[source], pod_ips[target])
        endpoint = tunnel_endpoint(caches[source], pod_ips[target])
        device, fabric_mtu, evidence = tunnel_route(fixture, fixture.hosts[nodes[source]], endpoint, arm)
        if paths:
            evidence["kubespan"] = paths.verify(source, target, pods[source], pod_ips[source], pod_ips[target], endpoint)
        outer_version = ip_address(endpoint).version
        outer_families.add(outer_version)
        # Outer IP + UDP + VXLAN + inner Ethernet framing.
        overhead = (20 if outer_version == 4 else 40) + 8 + 8 + 14
        observed = observed_mtu(pod_mtu, ip_address(pod_ips[target]).version,
                                lambda size: ping(fixture, pods[source], pod_ips[target], size))
        measurements.append({"source": source + 1, "target": target + 1, "pod_route_mtu_bytes": pod_mtu,
                             "cilium_tunnel_endpoint_matches_node_ip": endpoint == host_ips[target],
                             "tunnel_endpoint_route_interface": device if device in ("tailscale0", "kubespan") else "other",
                             "tunnel_endpoint_route_mtu_bytes": fabric_mtu,
                             "estimated_vxlan_payload_budget_bytes": fabric_mtu - overhead,
                             "largest_observed_df_packet_bytes": observed, **evidence})

    families = outer_families | {ip_address(a).version for a in pod_ips}

    def read_counters():
        return [counters(fixture, fixture.hosts[node], families) for node in nodes]

    before = read_counters()
    for (source, target), measurement in zip(pairs, measurements, strict=True):
        if paths:
            pair_before = [counters(fixture, fixture.hosts[nodes[i]], families) for i in (source, target)]
        result = json.loads(fixture.execute(pods[source], "iperf3", "-c", pod_ips[target], "-P", "1",
                                           "-O", "2", "-t", "10", "--connect-timeout", "5000", "-J", timeout=30))
        if result.get("error"):
            raise MeasurementError("iperf3 reported a throughput error")
        received = result["end"]["sum_received"]
        bps = float(received["bits_per_second"])
        if not math.isfinite(bps) or bps <= 0 or received["seconds"] < 9:
            raise MeasurementError("Incomplete iperf3 observation")
        measurement["receiver_mbps"] = round(bps / 1e6, 3)
        if paths:
            for role, index, first in zip(("source", "destination"), (source, target), pair_before, strict=True):
                last = counters(fixture, fixture.hosts[nodes[index]], families)
                measurement["kubespan"][f"{role}_fragment_counter_deltas"] = delta(first, last)

    return {"selected_fabric": arm, "cilium_tunnel": "vxlan", "directions": measurements,
            "fragment_counter_deltas": [delta(a, b) for a, b in zip(before, read_counters(), strict=True)]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--context", required=True, help="dedicated e2e kubectl context")
    parser.add_argument("--fabric", required=True, choices=FABRICS)
    parser.add_argument("--verify-kubespan", action="store_true", help="verify real IPv4 VXLAN traffic on each KubeSpan peer")
    args = parser.parse_args()
    try:
        selector = "app=kubespan-observer" if args.verify_kubespan else HOST_SELECTOR
        report = network_measurements(Fixture(args.context, selector), args.fabric, args.verify_kubespan)
    except (MeasurementError, KubeSpanPathError) as exc:
        print(json.dumps({"selected_fabric": args.fabric, "complete": False, "error": str(exc)}))
        return 1
    except (OSError, ValueError, KeyError, IndexError, subprocess.SubprocessError) as exc:
        # Kubectl argv, JSON parse errors and IP validators can contain fixture identifiers.
        print(json.dumps({"selected_fabric": args.fabric, "complete": False, "error": type(exc).__name__}))
        return 1
    print(json.dumps({"complete": True, **report}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
