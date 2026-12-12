# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

"""Check a freshly installed or upgraded Tier 1 Public Cloud fixture."""
import json
from pathlib import Path
import sys

from cilium_capabilities import check_fixture as check_cilium_capabilities


HERE = Path(__file__).resolve().parent


def check_cluster(execute, expected):
    execute("node readiness", ["kubectl", "wait", "node", "--all", "--for=condition=Ready", "--timeout=8m"])
    nodes = json.loads(execute("node inventory", ["kubectl", "get", "nodes", "-o", "json"], capture=True))["items"]
    if not nodes or len(nodes) != expected:
        raise ValueError("unexpected control-plane inventory size")
    addresses = []
    for node in nodes:
        if "node-role.kubernetes.io/control-plane" not in node["metadata"]["labels"]:
            raise ValueError("expected a control-plane node")
        status = node["status"]
        if not any(c["type"] == "Ready" and c["status"] == "True" for c in status["conditions"]):
            raise ValueError("Kubernetes reports a node that is not Ready")
        addresses.append(next(a["address"] for a in status["addresses"] if a["type"] == "InternalIP"))
    execute("cluster health", ["talosctl", "-n", addresses[0], "-e", addresses[0], "health", "--server=false",
                               "--control-plane-nodes", ",".join(addresses), "--wait-timeout=8m"])
    execute("Cilium readiness", ["cilium", "status", "--wait", "--wait-duration=5m"])
    check_cilium_capabilities(execute, {node["metadata"]["name"] for node in nodes})
    execute("workload DNS", [str(HERE / "workload-dns.sh")])
    execute("Talos and Neutron firewall parity", [sys.executable, str(HERE / "firewall.py")])
    if expected == 3:
        execute("three-member etcd health", [sys.executable, str(HERE / "etcd_health.py")])
    return nodes
