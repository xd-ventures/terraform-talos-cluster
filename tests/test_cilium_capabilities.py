# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "e2e"))
from cilium_capabilities import AGENT_BITS, CLEAN_CAPABILITIES, check_fixture


def container(name, allowed):
    return {"name": name, "securityContext": {"capabilities": {"drop": ["ALL"], "add": sorted(allowed)}}}


def pod(node):
    return {
        "metadata": {"name": "agent-" + node},
        "spec": {"nodeName": node, "containers": [container("cilium-agent", AGENT_BITS)],
                 "initContainers": [container("clean-cilium-state", CLEAN_CAPABILITIES)]},
        "status": {"containerStatuses": [{"name": "cilium-agent", "ready": True}],
                   "initContainerStatuses": [{"name": "clean-cilium-state", "state": {"terminated": {"exitCode": 0}}}]},
    }


class CiliumCapabilities(unittest.TestCase):
    def execute(self, pods, status="CapEff:\t00001000\nCapBnd:\t00201000\n"):
        return Mock(side_effect=[json.dumps({"items": pods}), *([status] * len(pods))])

    def test_reads_each_agent_after_its_own_init_finished(self):
        pods = [pod("one"), pod("two"), pod("three")]
        run = self.execute(pods)
        check_fixture(run, {"one", "two", "three"})
        for call, entry in zip(run.call_args_list[1:], pods, strict=True):
            self.assertIn(entry["metadata"]["name"], call.args[1])
            self.assertEqual(call.args[1][-4:], ["cilium-agent", "--", "cat", "/proc/1/status"])
            self.assertTrue(call.kwargs["capture"])

    def test_rejects_privilege_in_either_container(self):
        for name in ("containers", "initContainers"):
            with self.subTest(name=name):
                current = pod("one")
                current["spec"][name][0]["securityContext"]["privileged"] = True
                with self.assertRaises(ValueError):
                    check_fixture(self.execute([current]), {"one"})

    def test_rejects_module_capability_and_missing_runtime_measurement(self):
        current = pod("one")
        current["spec"]["containers"][0]["securityContext"]["capabilities"]["add"].append("SYS_MODULE")
        with self.assertRaises(ValueError):
            check_fixture(self.execute([current]), {"one"})
        for proc in ("CapEff: 00000000\n", "CapEff: 00000000\nCapBnd: 00010000\n"):
            with self.subTest(proc=proc), self.assertRaises(ValueError):
                check_fixture(self.execute([pod("one")], proc), {"one"})

    def test_rejects_failed_init_or_missing_node(self):
        current = pod("one")
        current["status"]["initContainerStatuses"][0]["state"] = {"terminated": {"exitCode": 1}}
        with self.assertRaises(ValueError):
            check_fixture(self.execute([current]), {"one"})
        with self.assertRaises(ValueError):
            check_fixture(self.execute([pod("one"), pod("one")]), {"one", "two"})
