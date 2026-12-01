# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import yaml

from firewall import neutron_policy, talos_policy


class TestTailscaleFirewall(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Render the actual module rule profiles, with the inputs of the two
        # OpenStack examples. No credentials, provider downloads or state.
        module = Path(__file__).resolve().parents[2] / "modules" / "talos-core"
        with tempfile.TemporaryDirectory() as work:
            for name in ("firewall.tf", "variables.tf"):
                shutil.copyfile(module / name, Path(work) / name)
            (Path(work) / "terraform.tfvars.json").write_text(json.dumps({
                "cluster_name": "fixture", "cluster_endpoint": "https://fixture.invalid:6443",
                "bootstrap_node": "cp1", "talos_version": "v1.13.5",
                "nodes": {"cp1": {"hostname": "cp1", "role": "controlplane", "node_class": "vm"}},
                "public_ips": {}, "provisioned_handles": {}, "replace_trigger_ids": {},
                "fabric": "tailscale", "enable_firewall": True,
                "node_cidrs": {"controlplane": ["100.64.0.0/10"], "worker": []},
            }))
            out = subprocess.check_output(["tofu", f"-chdir={work}", "console"],
                                          input="jsonencode(local.firewall_patches)\n", text=True)
        profiles = json.loads(json.loads(out))
        network = {"cluster": {"network": {"podSubnets": ["10.244.0.0/16"], "serviceSubnets": ["10.96.0.0/12"]}}}
        cls.configs = {role: "---\n".join([yaml.safe_dump(network), *docs]) for role, docs in profiles.items()}
        cls.rules = [{"direction": "ingress", "protocol": "udp", "port_range_min": 41641,
                      "port_range_max": 41641, "ethertype": family} for family in ("IPv4", "IPv6")]

    def test_cloud_and_host_authorize_the_same_public_port(self):
        for role, config in self.configs.items():
            self.assertEqual(neutron_policy(self.rules), talos_policy(config, role == "controlplane"))

    def test_unrestricted_etcd_fails(self):
        docs = list(yaml.safe_load_all(self.configs["controlplane"]))
        rule = next(d for d in docs if d.get("name") == "etcd")
        rule["ingress"].append({"subnet": "0.0.0.0/0"})
        with self.assertRaises(ValueError):
            talos_policy(yaml.safe_dump_all(docs), True)
        with self.assertRaises(ValueError):
            talos_policy(self.configs["controlplane"], False)

    def test_missing_family_or_extra_neutron_access_fails(self):
        self.assertNotEqual(neutron_policy(self.rules[:1]), talos_policy(self.configs["controlplane"], True))
        with self.assertRaises(ValueError):
            neutron_policy([*self.rules, dict(self.rules[0], protocol="tcp")])
