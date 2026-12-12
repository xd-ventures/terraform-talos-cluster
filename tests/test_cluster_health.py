# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

from contextlib import redirect_stdout
from io import StringIO
import json
import os
import sys
import unittest
from unittest.mock import patch
import uuid

from scripts import e2e_upgrade as upgrade


class FixtureMatrix:
    """Respond to fixture commands with the state of the most recently applied phase."""

    def __init__(self, size, fail=None):
        self.size = size
        self.fail = fail
        self.phase = 0
        self.checks = []

    def node(self, i):
        return {"metadata": {"name": f"cp{i}", "uid": f"node-{i}", "labels": {"node-role.kubernetes.io/control-plane": ""}},
                "status": {"addresses": [{"type": "InternalIP", "address": f"100.64.0.{i}"}],
                           "conditions": [{"type": "Ready", "status": "True"}]}}

    def command(self, argv, cwd, *, label=None, timeout=None):
        version = "v1.13.4" if self.phase < 2 else "v1.13.5"
        schematic = ("b" if self.phase == 3 else "a") * 64
        if argv[:2] == ["tofu", "output"]:
            if argv[-1] == "instance_ids":
                return json.dumps({f"cp{i}": f"instance-{i}" for i in range(1, self.size + 1)})
            if argv[-1] == "image_url":
                return json.dumps(f"https://factory.talos.dev/image/{schematic}/{version}/openstack-amd64.qcow2")
        if argv[:2] == ["tofu", "show"]:
            return json.dumps({"resource_changes": [{"mode": "managed", "type": "terraform_data",
                              "name": "upgrade", "change": {"actions": ["delete", "create"]}}]})
        if argv[:2] == ["tofu", "plan"]:
            return ""
        if argv[:2] == ["tofu", "apply"]:
            self.phase += 1
            return ""
        if label:
            self.checks.append((self.phase, label))
            if self.fail == (self.phase, label):
                raise upgrade.CheckFailed("fixture check failed")
            if argv[:3] == ["kubectl", "get", "nodes"]:
                return json.dumps({"items": [self.node(i) for i in range(1, self.size + 1)]})
            return ""
        if argv[:3] == ["kubectl", "get", "namespace"]:
            return '{"metadata":{"uid":"fixture-namespace"}}'
        if argv[0] == "talosctl":
            if argv[-1] == "version":
                return f"Server:\n  Tag: {version}"
            if argv[-1] == "extensions":
                return schematic
            if argv[-1] == "/proc/sys/kernel/random/boot_id":
                return str(uuid.UUID(int=max(self.phase, 1)))
        raise AssertionError(argv)

    def run(self, expected):
        args = ["e2e_upgrade.py", "--fixture", ".", "--expected-control-planes", str(expected)]
        env = {"KUBECONFIG": "fixture-kubeconfig", "TALOSCONFIG": "fixture-talosconfig"}
        with patch.object(sys, "argv", args), patch.dict(os.environ, env, clear=True), \
                patch.object(upgrade, "command", side_effect=self.command), \
                patch("cluster_health.check_cilium_capabilities") as capabilities, redirect_stdout(StringIO()):
            upgrade.main()
            return capabilities.call_args_list


class ClusterHealth(unittest.TestCase):
    def test_runs_cluster_checks_on_install_enable_version_and_schematic(self):
        for size in (1, 3):
            with self.subTest(size=size):
                matrix = FixtureMatrix(size)
                capabilities = matrix.run(size)
                self.assertEqual(len(capabilities), 4)
                for call in capabilities:
                    self.assertEqual(call.args[1], {f"cp{i}" for i in range(1, size + 1)})
                for phase in range(4):
                    labels = {label for index, label in matrix.checks if index == phase}
                    self.assertTrue({"cluster health", "Cilium readiness", "workload DNS",
                                     "Talos and Neutron firewall parity"}.issubset(labels))
                    self.assertEqual("three-member etcd health" in labels, size == 3)

    def test_failed_version_health_stops_before_schematic_apply(self):
        matrix = FixtureMatrix(3, fail=(2, "workload DNS"))
        with self.assertRaises(upgrade.CheckFailed):
            matrix.run(3)
        self.assertEqual(matrix.phase, 2)

    def test_undersized_ha_fixture_fails_before_first_upgrade(self):
        matrix = FixtureMatrix(1)
        with self.assertRaisesRegex(upgrade.CheckFailed, "expected fixture topology"):
            matrix.run(3)
        self.assertEqual(matrix.phase, 0)
