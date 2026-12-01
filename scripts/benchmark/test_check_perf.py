# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

import subprocess
import unittest
from unittest.mock import Mock, patch

from run import Fixture, benchmark


class CheckPerfTests(unittest.TestCase):
    def setUp(self):
        self.fixture = Mock(spec=Fixture)
        self.fixture.pods = ["helper1", "helper2", "helper3"]

    def test_completed_results(self):
        self.fixture.execute.return_value = "PASS: Throughput is 150 writes/s\nPASS\n"
        self.assertTrue(Fixture.check_perf(self.fixture))
        self.fixture.execute.side_effect = subprocess.CalledProcessError(
            1, "kubectl", output="FAIL: Throughput too low: 10 writes/s\nFAIL\n")
        self.assertFalse(Fixture.check_perf(self.fixture))

    def test_timeout_interruption_and_transport_error_are_incomplete(self):
        for code, output in [(124, "FAIL\n"), (1, "FAIL: Throughput too low\n"), (1, "")]:
            with self.subTest(code=code, output=output), self.assertRaises(subprocess.CalledProcessError):
                self.fixture.execute.side_effect = subprocess.CalledProcessError(code, "kubectl", output=output)
                Fixture.check_perf(self.fixture)
        self.fixture.execute.side_effect = None
        self.fixture.execute.return_value = "FAIL: Cleanup failed during key deletion\nPASS\n"
        with self.assertRaisesRegex(ValueError, "incomplete or inconsistent"):
            Fixture.check_perf(self.fixture)

    @patch("run.time.monotonic", side_effect=[1000, 1300])
    @patch("run.evaluate", return_value={"passed": True})
    def test_negative_perf_preserves_other_measurements(self, _evaluate, _clock):
        status = [(5, 1, 1), (5, 2, 1), (5, 3, 1)]
        disks = [0.15, 0.18, 0.20]
        self.fixture.each.side_effect = [status, disks, ["before"] * 3, ["after"] * 3, status]
        self.fixture.execute.return_value = "Requests/sec: 100"
        self.fixture.check_perf.return_value = False
        result = benchmark(self.fixture, "baseline", None, "private-network")
        self.assertFalse(result["etcdctl_check_perf"])
        self.assertFalse(result["passed"])
        self.assertTrue(result["leader_stable"])
        self.assertEqual(result["window_seconds"], 300)
        self.assertEqual(result["fio_fdatasync_p99_ms"], disks)
        self.assertEqual(result["members"], [{"passed": True}] * 3)
