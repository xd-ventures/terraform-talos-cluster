# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

"""Exercise the CLI report and exit code with address-bearing fixture replies."""

from collections import Counter
from contextlib import redirect_stdout
import io
import json
import subprocess
from threading import Event
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import run
from test_metrics import scrape


class ReportFixture(run.Fixture):
    def __init__(self):
        self.pods = ["private-helper-a", "private-helper-b", "private-helper-c"]
        self.addresses = ["100.64.0.1", "100.64.0.2", "100.64.0.3"]
        self.scrapes = Counter()
        self.probes = Counter()
        self.scrape_errors = {}
        self.probe_errors = {}
        self.status_error = None
        self.periodic_probe = Event()
        self.stopped = []

    def status(self, pod):
        return 17, self.pods.index(pod) + 1, 1

    def disk(self, pod):
        return 1.0

    def write_load(self):
        if self.probes and not self.periodic_probe.wait(5):
            raise AssertionError("periodic path sampler did not run")
        return 100.0

    def check_perf(self):
        return True

    def execute(self, pod, *argv, timeout=60):
        member = self.pods.index(pod) + 1
        if argv[0] == "/tools/netem.sh":
            if argv[1] == "stop":
                self.stopped.append(member)
            return ""
        if argv[0] == "etcdctl":
            return json.dumps({"members": [{"ID": i, "peerURLs": [f"https://{ip}:2380"]}
                                           for i, ip in enumerate(self.addresses, 1)]})
        url = urlsplit(argv[-1])
        if url.path == "/metrics":
            self.scrapes[member] += 1
            index = self.scrapes[member]
            if (index, member) in self.scrape_errors:
                raise self.scrape_errors[index, member]
            return scrape(100 * index)
        if url.path.endswith("/status"):
            if member == 2 and self.status_error:
                raise self.status_error
            return json.dumps({"BackendState": "Running", "Self": {"TailscaleIPs": [self.addresses[member - 1]]}})
        assert url.path.endswith("/ping")
        address = parse_qs(url.query)["ip"][0]
        target = self.addresses.index(address) + 1
        self.probes[member, target] += 1
        iteration = self.probes[member, target]
        if iteration == 2:
            self.periodic_probe.set()
        result = self.probe_errors.get((iteration, member, target))
        if isinstance(result, Exception):
            raise result
        reply = result if result is not None else {"Endpoint": "192.0.2.1:41641"}
        return json.dumps({"IP": address, **reply})


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.fixture = ReportFixture()

    def cli(self, fabric):
        output = io.StringIO()
        args = ["run.py", "--context", "private-context", "--fabric", fabric,
                "--profile", "metro", "--interface", "private-interface"]
        with patch("run.Fixture", return_value=self.fixture), patch("sys.argv", args), \
                patch("run.time") as clock, patch("tailscale_paths.SAMPLE_INTERVAL", 0.01), redirect_stdout(output):
            clock.monotonic.side_effect = [1000, 1300]
            code = run.main()
        raw = output.getvalue()
        for private in [*self.fixture.pods, *self.fixture.addresses, "192.0.2.1", "/client/", "private-command",
                        "private-context", "private-stderr", "private-output", "private-relay", "private-interface"]:
            self.assertNotIn(private, raw)
        self.assertEqual(sorted(self.fixture.stopped), [1, 2, 3])
        return code, json.loads(raw)

    def test_metrics_timeout_retains_other_members_at_both_boundaries(self):
        for index, stage, error in [
            (1, "before_load", subprocess.CalledProcessError(28, "private-command", stderr="private-stderr")),
            (2, "after_load", subprocess.TimeoutExpired("private-command", 60, output="private-output")),
        ]:
            with self.subTest(stage=stage):
                self.fixture = ReportFixture()
                self.fixture.scrape_errors[index, 2] = error
                code, report = self.cli("private-network")
                self.assertEqual(code, 1)
                self.assertFalse(report["passed"])
                window = report["metrics_window"]
                self.assertFalse(window["complete"])
                self.assertEqual(window[stage], {"attempted": 3, "successful": 2})
                other = "after_load" if index == 1 else "before_load"
                self.assertEqual(window[other], {"attempted": 3, "successful": 3})
                self.assertEqual(window["failures"], [{"operation": "etcd_metrics_scrape", "stage": stage,
                                                       "member": 2, "reason": "timeout",
                                                       **({"exit_code": 28} if index == 1 else {})}])
                self.assertEqual(report["members"][1], {"metrics_complete": False, "passed": False})
                self.assertTrue(report["members"][0]["passed"] and report["members"][2]["passed"])
                self.assertEqual(report["write_requests_per_second"], 100)
                self.assertTrue(report["leader_stable"] and report["etcdctl_check_perf"])

    def test_late_timeout_and_peer_relay_retain_all_other_directions_and_metrics(self):
        self.fixture.probe_errors = {
            (2, 1, 3): subprocess.CalledProcessError(28, "private-command", stderr="private-stderr"),
            (2, 2, 1): {"PeerRelay": "private-relay"},
        }
        code, report = self.cli("tailscale-tun")
        self.assertEqual(code, 1)
        self.assertFalse(report["passed"])
        self.assertTrue(report["metrics_window"]["complete"])
        self.assertTrue(all(m["passed"] for m in report["members"]))
        paths = report["tailscale_paths"]
        self.assertFalse(paths["passed"])
        self.assertGreaterEqual(paths["sample_rounds"], 3)
        self.assertEqual(paths["attempted"], 6 * paths["sample_rounds"])
        self.assertEqual(paths["successful"], paths["attempted"] - 2)
        self.assertEqual(paths["failures"], [
            {"operation": "tailscale_peer_probe", "stage": "during_load", "round": 2, "source": 1,
             "target": 3, "reason": "timeout", "exit_code": 28},
            {"operation": "tailscale_peer_probe", "stage": "during_load", "round": 2, "source": 2,
             "target": 1, "reason": "peer_relay"},
        ])
        self.assertEqual(set(self.fixture.probes.values()), {paths["sample_rounds"]})

    def test_opening_probe_and_closing_scrape_failures_survive_together(self):
        self.fixture.probe_errors[1, 3, 1] = subprocess.TimeoutExpired("private-command", 15)
        self.fixture.scrape_errors[2, 1] = subprocess.CalledProcessError(28, "private-command")
        code, report = self.cli("tailscale-netstack")
        self.assertEqual(code, 1)
        self.assertFalse(report["passed"])
        self.assertEqual(report["tailscale_paths"]["failures"], [
            {"operation": "tailscale_peer_probe", "stage": "before_load", "round": 1, "source": 3,
             "target": 1, "reason": "timeout"}])
        self.assertEqual(report["metrics_window"]["failures"][0]["stage"], "after_load")
        self.assertFalse(report["metrics_window"]["complete"])

    def test_tailscale_status_timeout_aborts_before_measuring(self):
        self.fixture.status_error = subprocess.CalledProcessError(28, "private-command")
        code, report = self.cli("tailscale-tun")
        self.assertEqual(code, 1)
        self.assertFalse(report["passed"])
        self.assertEqual(report["errors"], [{"operation": "tailscale_status", "stage": "setup",
                                             "member": 2, "reason": "timeout", "exit_code": 28}])
        self.assertEqual(self.fixture.scrapes, {})
        self.assertFalse(report["metrics_window"]["complete"])

    def test_invalid_metrics_preserve_the_other_members_and_redact_input(self):
        scrape_member = self.fixture.scrape
        with patch.object(self.fixture, "scrape", side_effect=lambda pod: (
                "process_start_time_seconds private-command" if pod == self.fixture.pods[1] else scrape_member(pod))):
            code, report = self.cli("private-network")
        self.assertEqual(code, 1)
        self.assertFalse(report["metrics_window"]["complete"])
        self.assertEqual(report["metrics_window"]["failures"], [
            {"operation": "etcd_metrics_evaluate", "stage": "load_window", "member": 2, "reason": "invalid_response"}])
        self.assertTrue(report["members"][0]["passed"] and report["members"][2]["passed"])

    def test_interrupted_workload_retains_scrapes_and_path_observations(self):
        with patch.object(self.fixture, "write_load", side_effect=run.WorkloadError("etcd put workload exceeded 420 seconds")):
            code, report = self.cli("tailscale-tun")
        self.assertEqual(code, 1)
        self.assertEqual(report["workload_error"], "etcd put workload exceeded 420 seconds")
        self.assertFalse(report["metrics_window"]["complete"])
        self.assertEqual(report["metrics_window"]["before_load"]["successful"], 3)
        self.assertEqual(report["metrics_window"]["after_load"]["attempted"], 0)
        self.assertGreaterEqual(report["tailscale_paths"]["successful"], 12)

    def test_completed_tailscale_run_can_pass(self):
        code, report = self.cli("tailscale-tun")
        self.assertEqual(code, 0)
        self.assertTrue(report["passed"])
        self.assertTrue(report["metrics_window"]["complete"])
        paths = report["tailscale_paths"]
        self.assertTrue(paths["passed"])
        self.assertEqual(paths["successful"], paths["attempted"])
        self.assertEqual(paths["failures"], [])


if __name__ == "__main__":
    unittest.main()
