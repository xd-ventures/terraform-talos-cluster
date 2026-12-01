#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

"""Compare live Neutron and Talos ingress policies for the Tailscale fixtures."""
from ipaddress import ip_network
import json
import os
import subprocess

import yaml

LOOPBACK = "127.0.0.0/8"
TAILNET = {"100.64.0.0/10", "fd7a:115c:a1e0::/48"}
PUBLIC = {"0.0.0.0/0", "::/0"}
DIRECT = ("udp", 41641)


def talos_policy(config, controlplane):
    docs = [doc for doc in yaml.safe_load_all(config) if doc]
    network = next(doc["cluster"]["network"] for doc in docs if "cluster" in doc)
    pod = set(network["podSubnets"])
    service = set(network["serviceSubnets"])
    local = {LOOPBACK}
    # These fixtures allocate their control-plane mesh from the IPv4 tailnet.
    peers = {"100.64.0.0/10"}
    expected = {
        DIRECT: PUBLIC,
        ("tcp", 50000): local | pod | TAILNET,
        ("tcp", 50001): local | TAILNET,
        ("tcp", 10250): local | peers,
        ("udp", 8472): local | peers,
        ("tcp", 4240): local | pod | peers,
        ("tcp", 4244): local | pod | peers,
        ("tcp", 4245): local | pod | TAILNET,
    }
    if controlplane:
        expected.update({("tcp", 6443): local | pod | service | TAILNET,
                         ("tcp", 2379): local | peers, ("tcp", 2380): local | peers})
    if [d.get("ingress") for d in docs if d.get("kind") == "NetworkDefaultActionConfig"] != ["block"]:
        raise ValueError("Talos must default to blocking ingress")
    actual = {}
    for rule in (d for d in docs if d.get("kind") == "NetworkRuleConfig"):
        selector = rule["portSelector"]
        sources = {str(ip_network(entry["subnet"])) for entry in rule["ingress"]}
        if any(set(entry) != {"subnet"} for entry in rule["ingress"]):
            raise ValueError("unexpected Talos source selector")
        for port in selector["ports"]:
            first, _, last = str(port).partition("-")
            for number in range(int(first), int(last or first) + 1):
                actual.setdefault((selector["protocol"].lower(), number), set()).update(sources)
    if actual != expected:
        raise ValueError("Talos ingress differs from the fixture role and mesh policy")
    return {key: sources for key, sources in actual.items() if sources & PUBLIC}


def neutron_policy(rules):
    public = {}
    for rule in rules:
        if rule["direction"] != "ingress":
            continue
        if (rule.get("protocol"), rule.get("port_range_min"), rule.get("port_range_max")) != ("udp", 41641, 41641):
            raise ValueError("unexpected Neutron public ingress port or protocol")
        if rule.get("remote_group_id") or rule.get("remote_address_group_id"):
            raise ValueError("unexpected Neutron source group")
        family = {"IPv4": "0.0.0.0/0", "IPv6": "::/0"}[rule["ethertype"]]
        subnet = str(ip_network(rule.get("remote_ip_prefix") or family))
        if subnet != family:
            raise ValueError("Neutron direct-path sources differ from the fixture policy")
        public.setdefault(DIRECT, set()).add(subnet)
    return public


def command(*args):
    output = subprocess.check_output(args, stderr=subprocess.DEVNULL, text=True, timeout=30)
    return json.loads(output)


def main():
    import openstack

    servers = command("tofu", "output", "-json", "instance_ids")
    nodes = command("kubectl", "get", "nodes", "-o", "json")["items"]
    if not servers or len(servers) != len(nodes):
        raise ValueError("unmatched fixture inventory")
    cloud = openstack.connect(region_name=os.environ["OS_REGION_NAME"])
    hosts = {cloud.compute.get_server(server_id).name: server_id for server_id in servers.values()}
    for node in nodes:
        server_id = hosts.pop(node["metadata"]["name"])
        ip = next(a["address"] for a in node["status"]["addresses"] if a["type"] == "InternalIP")
        config = command("talosctl", "-n", ip, "-e", ip, "get", "mc", "v1alpha1", "-o", "json")["spec"]
        host_policy = talos_policy(config, "node-role.kubernetes.io/control-plane" in node["metadata"]["labels"])
        ports = list(cloud.network.ports(device_id=server_id))
        if len(ports) != 1 or not ports[0].is_port_security_enabled or not ports[0].security_group_ids:
            raise ValueError("expected a protected public fixture interface")
        rules = [rule for group in ports[0].security_group_ids
                 for rule in cloud.network.get_security_group(group).security_group_rules]
        if neutron_policy(rules) != host_policy:
            raise ValueError("Neutron and Talos public ingress policies differ")
    if hosts:
        raise ValueError("unmatched cloud instance")


if __name__ == "__main__":
    main()
