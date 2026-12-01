# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

"""Correlate a selected Cilium IPv4 pod echo with its actual KubeSpan WireGuard peer."""
from concurrent.futures import ThreadPoolExecutor
from ipaddress import IPv4Address, ip_address, ip_network
import time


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
        raise ValueError("Expected the two other fixture members as KubeSpan peers")
    return peers[key]


class KubeSpanPaths:
    def __init__(self, fixture, hosts):
        self.fixture = fixture
        self.hosts = hosts
        self.keys = [fixture.execute(host, "wg", "show", "kubespan", "public-key").strip() for host in hosts]
        if len(set(self.keys)) != 3 or not all(self.keys):
            raise ValueError("Expected a distinct KubeSpan identity on each member")

    def verify(self, source, target, source_pod, source_ip, target_ip, tunnel_endpoint):
        fixture = self.fixture
        local, remote = self.hosts[source], self.hosts[target]
        target_key, source_key = self.keys[target], self.keys[source]
        prefixes = peer_values(fixture, local, "allowed-ips", target_key)
        if not any(ip_address(tunnel_endpoint) in ip_network(net.rstrip(",")) for net in prefixes):
            raise ValueError("The destination member's WireGuard allowed IPs exclude the Cilium tunnel endpoint")
        for host, key in [(local, target_key), (remote, source_key)]:
            timestamp = int(peer_values(fixture, host, "latest-handshakes", key)[0])
            if not 0 <= time.time() - timestamp <= 240:
                raise ValueError("No current WireGuard handshake with the expected fixture member")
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
            capture.result()
        tx_delta = int(peer_values(fixture, local, "transfer", target_key)[1]) - tx
        rx_delta = int(peer_values(fixture, remote, "transfer", source_key)[0]) - rx
        if min(tx_delta, rx_delta) <= 0:
            raise ValueError("Expected KubeSpan sender and receiver peer counters to advance")
        return {"source_peer_tx_delta_bytes": tx_delta, "destination_peer_rx_delta_bytes": rx_delta,
                "vxlan_inner_pod_echo_observed_on_kubespan": True, "wireguard_handshakes_current": True}
