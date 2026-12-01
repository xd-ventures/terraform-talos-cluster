# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

import json
import unittest
from unittest.mock import Mock

from hosted_interface import peer_interface


class PeerRoutes(unittest.TestCase):
    def test_six_directed_routes_must_share_an_interface(self):
        fixture = Mock()
        fixture.pods = ["one", "two", "three"]
        fixture.call.return_value = json.dumps({"items": [
            {"metadata": {"name": name}, "status": {"hostIP": f"192.0.2.{i}"}}
            for i, name in enumerate(fixture.pods, 1)
        ]})
        fixture.execute.return_value = '[{"dev":"eth0"}]'
        self.assertEqual(peer_interface(fixture), "eth0")
        calls = [(call.args[0], call.args[-1]) for call in fixture.execute.call_args_list]
        self.assertEqual(len(set(calls)), 6)
        fixture.execute.side_effect = ['[{"dev":"eth0"}]'] * 5 + ['[{"dev":"eth1"}]']
        with self.assertRaisesRegex(ValueError, "different interfaces"):
            peer_interface(fixture)
