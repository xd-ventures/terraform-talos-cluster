# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

import json
import unittest
from unittest.mock import Mock, patch

from pod_network import delta, observed_mtu, route_info, tunnel_endpoint, tunnel_route


class PodNetworkTests(unittest.TestCase):
    def test_iproute2_cached_mtu_from_real_image(self):
        fixture = Mock()
        # iproute2 7.0 in the benchmark container, after adding this route with an explicit MTU of 1280.
        fixture.execute.side_effect = [
            '[{"dst":"198.51.100.1","dev":"lo","flags":[],"uid":0,"cache":["local"],"metrics":[{"mtu":1280}]}]',
            json.dumps([{"ifname": "lo", "mtu": 65536}]),
        ]
        self.assertEqual(route_info(fixture, "p1", "198.51.100.1"), ("lo", 1280))

    def test_kubespan_uses_the_marked_route_even_without_packet_capture(self):
        fixture = Mock()
        with patch("pod_network.route_info", side_effect=[("eth0", 1500), ("kubespan", 1420)]) as lookup:
            device, mtu, observed = tunnel_route(fixture, "host", "192.0.2.3", "kubespan")
        self.assertEqual((device, mtu), ("kubespan", 1420))
        self.assertFalse(observed["unmarked_route_selects_kubespan"])
        lookup.assert_called_with(fixture, "host", "192.0.2.3", "mark", "0x40")
        with patch("pod_network.route_info", return_value=("eth0", 1500)):
            with self.assertRaisesRegex(ValueError, "does not select WireGuard"):
                tunnel_route(fixture, "host", "192.0.2.3", "kubespan")

    def test_tunnel_endpoint_uses_most_specific_local_cluster_ipcache_record(self):
        cache = {
            "10.0.0.0/8": ["identity=2 encryptkey=0 tunnelendpoint=198.51.100.1 flags=hastunnel"],
            "10.0.0.9/32": ["identity=23992 encryptkey=0 tunnelendpoint=100.64.0.7 flags=hastunnel"],
            "10.0.0.9/32@7": ["identity=123 encryptkey=0 tunnelendpoint=192.0.2.9 flags=hastunnel,remotecluster"],
        }
        self.assertEqual(tunnel_endpoint(cache, "10.0.0.9"), "100.64.0.7")
        cache["10.0.0.9/32"] = ["identity=1 encryptkey=0 tunnelendpoint=100.64.0.7 flags=skiptunnel,hastunnel"]
        with self.assertRaisesRegex(ValueError, "does not select a tunnel"):
            tunnel_endpoint(cache, "10.0.0.9")

    def test_df_search_finds_limit_and_fails_unreachable_path(self):
        self.assertEqual(observed_mtu(1500, 4, lambda n: n <= 1395), 1395)
        self.assertEqual(observed_mtu(1450, 4, lambda n: n <= 1500), 1450)
        with self.assertRaisesRegex(ValueError, "minimum DF"):
            observed_mtu(1500, 6, lambda n: False)

    def test_counter_reset_fails_the_sample(self):
        self.assertEqual(delta({"IpFragCreates": 3}, {"IpFragCreates": 7}), {"IpFragCreates": 4})
        with self.assertRaisesRegex(ValueError, "reset"):
            delta({"IpReasmFails": 7}, {"IpReasmFails": 0})


if __name__ == "__main__":
    unittest.main()
