# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

"""Protect fixture identity and prohibit paid-resource replacements in saved plans."""
from copy import deepcopy
import unittest

from scripts.e2e_upgrade import CheckFailed, FixtureState, check_plan, check_transition


def change(kind, name, *actions):
    return {"mode": "managed", "type": kind, "name": name, "change": {"actions": list(actions)}}


class UpgradeChecks(unittest.TestCase):
    def test_requires_core_upgrade_without_reinstall(self):
        trigger = change("terraform_data", "upgrade", "delete", "create")
        check_plan({"resource_changes": [
            trigger, change("talos_machine_configuration_apply", "node", "update"),
            change("talos_image_factory_schematic", "class", "create", "delete"),
        ]})
        for item in (change("terraform_data", "generation", "delete", "create"),
                     change("openstack_compute_instance_v2", "node", "delete", "create"),
                     change("talos_machine_bootstrap", "seed", "create"),
                     change("talos_machine_configuration_apply", "node", "delete", "create")):
            with self.subTest(resource=item["type"]), self.assertRaises(CheckFailed):
                check_plan({"resource_changes": [trigger, item]})
        with self.assertRaises(CheckFailed):
            check_plan({"resource_changes": [change("terraform_data", "upgrade", "no-op")]})

    def test_requires_reboots_only_for_installer_changes(self):
        original = FixtureState({"cp1": "nova-1"}, "namespace", {"node"}, {"node": "boot-a"}, "sha-a")
        updated = deepcopy(original)
        check_transition(original, updated, "enable")
        with self.assertRaises(CheckFailed):
            check_transition(original, updated, "version")
        updated.boots["node"] = "boot-b"
        check_transition(original, updated, "version")
        with self.assertRaises(CheckFailed):
            check_transition(original, updated, "enable")
        with self.assertRaises(CheckFailed):
            check_transition(original, updated, "schematic")
        updated.schematic = "sha-b"
        check_transition(original, updated, "schematic")
        updated.instances["cp1"] = "replacement"
        with self.assertRaises(CheckFailed):
            check_transition(original, updated, "schematic")


if __name__ == "__main__":
    unittest.main()
