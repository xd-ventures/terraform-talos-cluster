# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

from ipaddress import IPv4Address
import shutil
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import Mock

from kubespan_paths import peer_values, pod_echo_filter


class KubeSpanPathTests(unittest.TestCase):
    def test_selects_an_exact_peer(self):
        fixture = Mock()
        fixture.execute.return_value = "peerA 1 4\npeerB 5 9"
        self.assertEqual(peer_values(fixture, "host", "transfer", "peerB"), ["5", "9"])
        with self.assertRaisesRegex(ValueError, "two other"):
            peer_values(fixture, "host", "transfer", "absent")

    @unittest.skipUnless(shutil.which("tcpdump"), "tcpdump needed to check the compiled packet filter")
    def test_filter_matches_only_selected_inner_and_outer_addresses(self):
        def ipv4(src, dst, proto, payload):
            return struct.pack("!BBHHHBBH4s4s", 0x45, 0, 20 + len(payload), 1, 0, 64, proto, 0,
                               IPv4Address(src).packed, IPv4Address(dst).packed) + payload

        def packet(src, dst, endpoint, proto=1, port=8472):
            inner = ipv4(src, dst, proto, bytes(8))
            vxlan = bytes.fromhex("0800000000000100") + bytes(12) + bytes.fromhex("0800") + inner
            return ipv4("192.0.2.1", endpoint, 17, struct.pack("!HHHH", 59000, port, len(vxlan) + 8, 0) + vxlan)

        src, dst, outer = "10.1.0.5", "10.2.0.8", "192.0.2.2"
        cases = [packet(src, dst, outer), packet(dst, src, outer), packet(src, dst, "192.0.2.3"),
                 packet(src, dst, outer, proto=6), packet(src, dst, outer, port=50000)]
        with tempfile.NamedTemporaryFile() as f:
            f.write(struct.pack("<IHHIIII", 0xa1b2c3d4, 2, 4, 0, 0, 65535, 101))
            for data in cases:
                f.write(struct.pack("<IIII", 1, 1, len(data), len(data)) + data)
            f.flush()
            result = subprocess.run(["tcpdump", "--count", "-nn", "-r", f.name, pod_echo_filter(src, dst, outer)],
                                    capture_output=True, check=True, text=True)
        self.assertEqual(result.stdout.strip().split()[0], "1")
