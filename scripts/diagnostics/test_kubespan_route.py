# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

"""Offline fixtures for filtering summaries from iproute2 and Linux cooked v2."""
from ipaddress import IPv4Address
import struct
import unittest

from kubespan_route import decode_events, ping_report, route_summary


class RouteEvidenceTests(unittest.TestCase):
    def test_iputils_distinguishes_received_and_local_mtu_errors(self):
        received = ping_report("Frag needed and DF set (mtu = 1420)")
        local = ping_report("local error: message too long, mtu=1420")
        self.assertEqual(received, {"frag_needed": True, "message_too_long": False, "reported_mtu": 1420})
        self.assertEqual(local, {"frag_needed": False, "message_too_long": True, "reported_mtu": 1420})
        self.assertIsNone(ping_report("1 received")["reported_mtu"])

    def test_exception_is_distinct_from_route_metric(self):
        base = {"dev": "eth0", "dst": "10.5.0.0/24"}
        resolved = {"dev": "eth0", "expires": 581, "metrics": [{"mtu": 1420}]}
        evidence = route_summary(resolved, base)
        self.assertIsNone(evidence["base_mtu"])
        self.assertEqual(evidence["resolved_mtu"], 1420)
        self.assertEqual(evidence["expires_seconds"], 581)
        self.assertEqual(route_summary({}, {"dev": "kubespan", "table": 180})["table"], "180")

    def test_header_capture_reports_only_fixture_peer_and_service(self):
        addresses = {"10.5.0.2": 1, "10.5.0.3": 2}
        source, target = (IPv4Address(ip).packed for ip in addresses)
        # A saved pcap record layout, used only by the offline decoder.
        record = bytearray(76)
        record[0:2] = b"\x08\x00"
        struct.pack_into("!I", record, 4, 1)
        record[20], record[40], record[41] = 0x45, 3, 4
        record[32:40] = source + source
        struct.pack_into("!H", record, 46, 1420)
        record[48], record[57] = 0x45, 6
        record[60:68] = source + target
        struct.pack_into("!HH", record, 68, 2380, 42001)
        header = struct.pack("<IHHIIII", 0xa1b2c3d4, 2, 4, 0, 0, 76, 276)
        data = header + struct.pack("<IIII", 102, 250000, 76, 120) + record
        event, = decode_events(data, 1, addresses, 100)
        self.assertEqual((event["guest_seconds"], event["loopback"], event["advertised_mtu"]), (2.25, True, 1420))
        self.assertEqual((event["source"], event["target"], event["icmp_sender"]), (1, 2, 1))
        self.assertEqual(event["quoted_service"], "etcd-peer")
        self.assertEqual(decode_events(data, 1, {"10.5.0.2": 1}, 100), [])
