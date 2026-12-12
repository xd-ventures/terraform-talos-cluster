# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

import json
from threading import Event
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from tailscale_paths import direct, observe_paths


class Fixture:
    pods = ["pod1", "pod2", "pod3"]

    def __init__(self):
        self.addresses = {pod: f"100.64.0.{i}" for i, pod in enumerate(self.pods, 1)}
        self.initial = [(7, i, 1) for i in range(1, 4)]
        self.members = [{"ID": i, "peerURLs": [f"https://{self.addresses[pod]}:2380"]}
                        for i, pod in enumerate(self.pods, 1)]
        self.probes = []
        self.relay_at = None
        self.relayed = Event()

    def each(self, fn):
        return list(map(fn, self.pods))

    def execute(self, pod, *argv, timeout):
        path = urlsplit(argv[-1])
        if path.path.endswith("/status"):
            return json.dumps({"BackendState": "Running", "Self": {"TailscaleIPs": [self.addresses[pod]]}})
        assert argv[-2] == "POST"
        args = parse_qs(path.query)
        assert args["type"] == ["disco"]
        address = args["ip"][0]
        self.probes.append((self.addresses[pod], address))
        if self.relay_at == len(self.probes):
            self.relayed.set()
            return json.dumps({"IP": address, "DERPRegionID": 3})
        return json.dumps({"IP": address, "Endpoint": "192.0.2.1:41641"})


class PathTests(unittest.TestCase):
    def test_six_directions_on_both_boundaries(self):
        fixture = Fixture()
        with observe_paths(fixture, fixture.members, fixture.initial) as result:
            self.assertEqual(len(fixture.probes), 6)
        self.assertEqual(result["directions"], 6)
        self.assertEqual(result["sample_rounds"], 2)
        self.assertEqual(result["attempted"], 12)
        self.assertEqual(result["successful"], 12)
        self.assertEqual(result["failures"], [])
        self.assertFalse(result["passed"])  # No during-load sample in this short window.
        self.assertEqual(fixture.probes[:6], fixture.probes[6:])
        self.assertEqual(len(set(fixture.probes)), 6)
        self.assertTrue(all(source != target for source, target in fixture.probes))

    @patch("tailscale_paths.SAMPLE_INTERVAL", 0.01)
    def test_relay_during_load_fails_even_after_successful_initial_sample(self):
        fixture = Fixture()
        fixture.relay_at = 9
        with observe_paths(fixture, fixture.members, fixture.initial) as result:
            self.assertTrue(fixture.relayed.wait(2))
        self.assertFalse(result["passed"])
        self.assertEqual(result["successful"], result["attempted"] - 1)
        self.assertEqual(result["failures"], [{"operation": "tailscale_peer_probe", "stage": "during_load",
                                               "round": 2, "source": 2, "target": 1, "reason": "derp_relay"}])

    def test_member_advertising_its_public_interface_fails(self):
        fixture = Fixture()
        fixture.members[0]["peerURLs"] = ["https://192.0.2.1:2380"]
        with self.assertRaisesRegex(ValueError, "local Tailscale identity"):
            with observe_paths(fixture, fixture.members, fixture.initial):
                self.fail("unvalidated fixture")

    @patch("tailscale_paths.SAMPLE_INTERVAL", 0.01)
    def test_idle_boundary_scrapes_do_not_count_as_during_load_samples(self):
        fixture = Fixture()
        fixture.relay_at = 9
        with observe_paths(fixture, fixture.members, fixture.initial, Event()) as result:
            self.assertFalse(fixture.relayed.wait(0.05))
        self.assertEqual(result["sample_rounds"], 2)
        self.assertFalse(result["passed"])
        self.assertEqual(result["failures"][0]["stage"], "after_load")

    def test_empty_unknown_and_relay_results_fail(self):
        address = "100.64.0.1"
        for extra in ({}, {"Endpoint": "x", "PeerRelay": "relay"}, {"Endpoint": "x", "DERPRegionID": 9},
                      {"Endpoint": "x", "Err": "no reply"}, {"Endpoint": "x", "IP": "100.64.0.2"}):
            self.assertFalse(direct({"IP": address, **extra}, address))


if __name__ == "__main__":
    unittest.main()
