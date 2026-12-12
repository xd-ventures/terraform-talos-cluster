# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

"""Correlate a selected Cilium IPv4 pod echo with its actual KubeSpan WireGuard peer."""
from concurrent.futures import ThreadPoolExecutor
from ipaddress import IPv4Address, ip_address, ip_network
from itertools import permutations
import json
import subprocess
import time
from urllib.parse import urlsplit

from observations import BenchmarkError, capture, sample_throughout_load


class KubeSpanPathError(BenchmarkError):
    """An address-free diagnostic for a missing peer or data-plane observation."""


def pod_echo_filter(source, destination, tunnel_endpoint):
    # For RAW WireGuard packets, libpcap locates the outer UDP header. After
    # UDP + VXLAN + Ethernet, inner IPv4 protocol/src/dst start at 39/42/46.
    src, dst, outer = map(IPv4Address, (source, destination, tunnel_endpoint))
    return (f"ip dst {outer} and udp dst port 8472 and udp[28:2] = 0x0800 "
            f"and udp[39] = 1 and udp[42:4] = {int(src)} and udp[46:4] = {int(dst)}")


def peer_values(fixture, host, field, key):
    # Request a single public field; wg's combined 'dump' would include private keys.
    lines = fixture.execute(host, "wg", "show", "kubespan", field).splitlines()
    peers = {line.split()[0]: line.split()[1:] for line in lines}
    if len(peers) != 2 or key not in peers:
        raise KubeSpanPathError("Expected the two other fixture members as KubeSpan peers")
    return peers[key]


def current_handshake(fixture, host, key):
    timestamp = int(peer_values(fixture, host, "latest-handshakes", key)[0])
    # WireGuard timestamps use this guest's real-time clock; the runner and a
    # nested VM can disagree when the guests are under disk/CPU pressure.
    age = int(fixture.execute(host, "date", "+%s")) - timestamp
    if timestamp == 0:
        raise KubeSpanPathError("The chosen WireGuard peer has never handshaken")
    if age < 0:
        raise KubeSpanPathError("The WireGuard handshake timestamp is ahead of the guest clock")
    if age > 240:
        raise KubeSpanPathError(f"The chosen WireGuard peer's handshake is stale ({age} seconds)")


class KubeSpanPaths:
    def __init__(self, fixture, hosts, route_lookup):
        self.fixture = fixture
        self.hosts = hosts
        self.route_lookup = route_lookup
        self.keys = [fixture.execute(host, "wg", "show", "kubespan", "public-key").strip() for host in hosts]
        if len(set(self.keys)) != 3 or not all(self.keys):
            raise KubeSpanPathError("Expected a distinct KubeSpan identity on each member")

    def verify(self, source, target, source_pod, source_ip, target_ip, tunnel_endpoint):
        fixture = self.fixture
        local, remote = self.hosts[source], self.hosts[target]
        target_key, source_key = self.keys[target], self.keys[source]
        prefixes = peer_values(fixture, local, "allowed-ips", target_key)
        if not any(ip_address(tunnel_endpoint) in ip_network(net.rstrip(",")) for net in prefixes):
            raise KubeSpanPathError("The destination member's WireGuard allowed IPs exclude the Cilium tunnel endpoint")
        for host, key in [(local, target_key), (remote, source_key)]:
            current_handshake(fixture, host, key)
        endpoint = peer_values(fixture, local, "endpoints", target_key)[0]
        address = ip_address(endpoint.rsplit(":", 1)[0].strip("[]"))
        mark = fixture.execute(local, "wg", "show", "kubespan", "fwmark").strip()
        underlay, underlay_mtu = self.route_lookup(fixture, local, str(address), "mark", mark)
        if underlay == "kubespan":
            raise KubeSpanPathError("The WireGuard endpoint route loops into KubeSpan")
        links = json.loads(fixture.execute(local, "ip", "-j", "link", "show", "dev", underlay))
        link_mtu = int(links[0]["mtu"])
        tx = int(peer_values(fixture, local, "transfer", target_key)[1])
        rx = int(peer_values(fixture, remote, "transfer", source_key)[0])
        bpf = pod_echo_filter(source_ip, target_ip, tunnel_endpoint)
        with ThreadPoolExecutor(max_workers=1) as pool:
            capture = pool.submit(fixture.execute, local, "timeout", "10", "tcpdump", "-n", "-p", "-Q", "out",
                                  "-i", "kubespan", "-c", "1", "-s", "96", bpf, timeout=15)
            # Retry a small, deliberately generated echo until tcpdump has opened the interface.
            for _ in range(8):
                fixture.execute(source_pod, "ping", "-4", "-n", "-q", "-c", "1", "-W", "1", target_ip)
                if capture.done():
                    break
                time.sleep(0.25)
            try:
                capture.result()
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
                raise KubeSpanPathError("Could not observe the selected VXLAN pod echo on the KubeSpan interface") from exc
        tx_delta = int(peer_values(fixture, local, "transfer", target_key)[1]) - tx
        rx_delta = int(peer_values(fixture, remote, "transfer", source_key)[0]) - rx
        if min(tx_delta, rx_delta) <= 0:
            raise KubeSpanPathError("Expected KubeSpan sender and receiver peer counters to advance")
        return {"wireguard_endpoint_ip_version": address.version, "underlay_route_mtu_bytes": underlay_mtu,
                "underlay_link_mtu_bytes": link_mtu,
                "wireguard_endpoint_matches_cilium_tunnel_endpoint": address == ip_address(tunnel_endpoint),
                "wireguard_minimum_overhead_bytes": 60 if address.version == 4 else 80,
                "source_peer_tx_delta_bytes": tx_delta, "destination_peer_rx_delta_bytes": rx_delta,
                "vxlan_inner_pod_echo_observed_on_kubespan": True, "wireguard_handshakes_current": True}


def etcd_member_addresses(fixture, members, initial):
    """Map each source guest to the TLS peer URL advertised by its own etcd member."""
    endpoints = {}
    for member in members:
        urls = member.get("peerURLs") or []
        if len(urls) != 1 or member["ID"] in endpoints:
            raise KubeSpanPathError("Expected one advertised endpoint per unique etcd member")
        url = urlsplit(urls[0])
        if url.scheme != "https" or url.port != 2380 or not url.hostname:
            raise KubeSpanPathError("Expected an advertised TLS etcd peer on port 2380")
        try:
            endpoints[member["ID"]] = str(IPv4Address(url.hostname))
        except ValueError:
            raise KubeSpanPathError("KubeSpan packet verification requires IPv4 etcd peer endpoints") from None
    ids = {pod: status[1] for pod, status in zip(fixture.pods, initial, strict=True)}
    if len(set(endpoints.values())) != 3 or set(ids.values()) != set(endpoints):
        raise KubeSpanPathError("The live identities must match the three advertised etcd endpoints")
    return {node: endpoints[ids[pod]] for node, pod in fixture.hosts.items()}


def observe_etcd_paths(fixture, members, initial, load_active=None):
    """Observe authenticated members' real peer TCP path during the existing load window."""
    addresses = etcd_member_addresses(fixture, members, initial)
    items = json.loads(fixture.call("get", "pod", "-l", "app=kubespan-observer", "-o", "json"))["items"]
    hosts = {p["spec"]["nodeName"]: p["metadata"]["name"] for p in items}
    if set(hosts) != set(addresses) or len(items) != 3:
        raise KubeSpanPathError("Expected one KubeSpan observer on each etcd member")
    keys = {n: fixture.execute(p, "wg", "show", "kubespan", "public-key").strip() for n, p in hosts.items()}
    if len(set(keys.values())) != 3 or not all(keys.values()):
        raise KubeSpanPathError("Expected three KubeSpan peer identities")
    directions = list(permutations(hosts, 2))
    ordinals = {node: fixture.pods.index(pod) + 1 for node, pod in fixture.hosts.items()}

    def observe_pair(pair):
        source, target = pair
        host, key = hosts[source], keys[target]
        address = IPv4Address(addresses[target])
        if not any(address in ip_network(net.rstrip(",")) for net in peer_values(fixture, host, "allowed-ips", key)):
            raise KubeSpanPathError("The advertised etcd endpoint must belong to the target WireGuard peer")
        tx = int(peer_values(fixture, host, "transfer", key)[1])
        rx = int(peer_values(fixture, hosts[target], "transfer", keys[source])[0])
        expression = f"tcp port 2380 and src host {addresses[source]} and dst host {address}"
        fixture.execute(host, "timeout", "15", "tcpdump", "-n", "-p", "-Q", "out", "-i", "kubespan",
                        "-c", "1", "-s", "64", expression, timeout=20)
        if (int(peer_values(fixture, host, "transfer", key)[1]) <= tx
                or int(peer_values(fixture, hosts[target], "transfer", keys[source])[0]) <= rx):
            raise KubeSpanPathError("The chosen source and target WireGuard peers did not transfer etcd traffic")
        current_handshake(fixture, host, key)

    def probe(pair):
        _, failure = capture(observe_pair, pair)
        source, target = pair
        return ordinals[source], ordinals[target], failure

    def sample():
        with ThreadPoolExecutor(max_workers=6) as pool:
            return list(pool.map(probe, directions))

    return sample_throughout_load(sample, 30, "kubespan_etcd_peer", load_active)
