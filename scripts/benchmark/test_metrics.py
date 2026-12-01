# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

import unittest

from etcd_metrics import COUNTERS, HISTOGRAMS, evaluate, p99


def scrape(observations, peers=("b", "c"), leaders=1, start=10):
    rows = [f"process_start_time_seconds {start}", f"{COUNTERS[0]} {leaders}", f"{COUNTERS[1]} 0"]
    for name in HISTOGRAMS:
        groups = [f'To="{peer}",' for peer in peers] if "network" in name else [""]
        for group in groups:
            for bound in ("0.001", "+Inf"):
                rows.append(f'{name}_bucket{{{group}le="{bound}"}} {observations}')
    return "\n".join(rows)


class WindowTests(unittest.TestCase):
    def test_p99_uses_only_load_window(self):
        before = {0.005: 10000, 0.02: 10000, float("inf"): 10000}
        after = {0.005: 10000, 0.02: 10100, float("inf"): 10100}
        self.assertAlmostEqual(p99(before, after), 0.01985)

    def test_stable_window(self):
        self.assertTrue(evaluate(scrape(20), scrape(120))["passed"])

    def test_leader_change_fails(self):
        self.assertFalse(evaluate(scrape(20), scrape(120, leaders=2))["passed"])

    def test_missing_peer_reset_or_idle_is_inconclusive(self):
        for last in [scrape(120, peers=("b",)), scrape(120, start=20), scrape(20)]:
            with self.subTest(last=last), self.assertRaises(ValueError):
                evaluate(scrape(20), last)
