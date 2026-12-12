# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import runpy
import shutil
import signal
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

import yaml

from scripts.e2e import run as fixture_runner
from scripts import e2e_upgrade
import time_budget


class FixtureTime(unittest.TestCase):
    def test_both_examples_share_the_job_clock_and_destroy_survives_expiry(self):
        workflow = fixture_runner.ROOT / ".github/workflows/e2e.yml"
        exercise = yaml.safe_load(workflow.read_text())["jobs"]["exercise"]
        self.assertEqual(exercise["timeout-minutes"] * 60, time_budget.JOB_SECONDS)
        self.assertIn("E2E_JOB_STARTED_AT", exercise["steps"][0]["run"])
        start = 1_000_000
        for elapsed in (5 * 60, 75 * 60):
            now = start + elapsed
            timeout_by_step = {}

            def run_command(argv, **kwargs):
                nonlocal now
                if Path(argv[1]).name == "e2e_upgrade.py":
                    self.assertIsNone(kwargs["stderr"])
                    timeout_by_step["matrix"] = kwargs["timeout"]
                    timeout_by_step["matrix_grace"] = kwargs["grace"]
                    now = int(kwargs["env"]["E2E_WORK_DEADLINE"])
                    raise subprocess.TimeoutExpired(argv, kwargs["timeout"])
                if argv[1] == "destroy":
                    self.assertEqual(kwargs["stderr"], subprocess.DEVNULL)
                    timeout_by_step["destroy"] = kwargs["timeout"]
                    timeout_by_step["destroy_grace"] = kwargs["grace"]
                return SimpleNamespace(returncode=0, stdout="fixture")

            with self.subTest(elapsed=elapsed), tempfile.TemporaryDirectory() as tmp:
                backend = Path(tmp) / "backend.hcl"
                backend.touch()
                env = {"E2E_JOB_STARTED_AT": str(start), "OS_REGION_NAME": "test", "E2E_BACKEND_CONFIG": str(backend)}
                args = SimpleNamespace(example="ha-3cp-publiccloud", from_version="v1.13.4", upgrade_to="v1.13.5")
                with patch.dict(os.environ, env, clear=True), patch("time.time", side_effect=lambda: now), \
                        patch.object(fixture_runner, "run_with_timeout", side_effect=run_command), redirect_stdout(StringIO()):
                    with self.assertRaises(subprocess.TimeoutExpired):
                        fixture_runner.run_example(args)
            self.assertLessEqual(elapsed + sum(timeout_by_step.values()) + time_budget.RUNNER_MARGIN,
                                 time_budget.JOB_SECONDS)
            self.assertEqual(timeout_by_step["destroy"], time_budget.DESTROY_SECONDS)
            self.assertEqual(timeout_by_step["matrix"], time_budget.work_deadline(start) - start - elapsed + time_budget.DRIVER_GRACE)

    def test_inner_command_observes_deadline_before_starting_any_new_work(self):
        with patch.dict(os.environ, {"E2E_WORK_DEADLINE": "1000"}), \
                patch.object(e2e_upgrade, "run_with_timeout", return_value=SimpleNamespace(returncode=0, stdout="")) as run:
            with patch("time.time", return_value=990):
                e2e_upgrade.command(["tofu", "plan"], ".")
            self.assertEqual(run.call_args.kwargs["timeout"], 10)
            run.reset_mock()
            with patch("time.time", return_value=1000), self.assertRaises(TimeoutError):
                e2e_upgrade.command(["tofu", "apply"], ".")
            run.assert_not_called()

    def test_second_interrupt_kills_the_process_group_and_reaps_the_child(self):
        for first in (KeyboardInterrupt(), subprocess.TimeoutExpired("tofu", 10)):
            with self.subTest(first=type(first).__name__):
                process = MagicMock(pid=321)
                process.__enter__.return_value = process
                process.communicate.side_effect = [first, KeyboardInterrupt()]
                with patch("time_budget.subprocess.Popen", return_value=process), patch("time_budget.os.killpg") as kill:
                    with self.assertRaises(type(first)):
                        time_budget.run_with_timeout(["tofu", "plan"], cwd=".", timeout=10,
                                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                process.send_signal.assert_called_once_with(signal.SIGINT)
                kill.assert_called_once_with(321, signal.SIGKILL)
                process.wait.assert_called_once_with()

    def test_upgrade_cli_outputs_redacted_failure_reason(self):
        script = str(fixture_runner.ROOT / "scripts/e2e_upgrade.py")
        env = {"TALOSCONFIG": "fixture", "KUBECONFIG": "fixture"}
        for result, failure, expected in (
            (SimpleNamespace(returncode=1, stderr="private-provider-value"), None, "tofu output exited 1"),
            (None, RuntimeError("private-provider-value"), "Upgrade failed (RuntimeError)"),
        ):
            with self.subTest(expected=expected), patch.dict(os.environ, env, clear=True), \
                    patch.object(sys, "argv", [script, "--fixture", "."]), patch("signal.signal"), \
                    patch("time_budget.run_with_timeout", return_value=result, side_effect=failure), \
                    redirect_stderr(StringIO()) as errors, self.assertRaises(SystemExit) as halted:
                runpy.run_path(script, run_name="__main__")
            self.assertEqual(halted.exception.code, 1)
            self.assertEqual(errors.getvalue().strip(), expected)

    @unittest.skipUnless(shutil.which("tofu"), "requires the OpenTofu CLI")
    def test_interrupted_apply_checkpoints_and_unlocks_before_destroy(self):
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            env = {"PATH": os.environ["PATH"], "HOME": tmp, "TF_IN_AUTOMATION": "true", "CHECKPOINT_DISABLE": "1"}
            (cwd / "main.tf").write_text("""
resource "terraform_data" "fixture" {
  provisioner "local-exec" {
    command = "touch provisioning && exec sleep 60"
  }
}
""")

            def tofu(*args, timeout=20):
                return time_budget.run_with_timeout(["tofu", *args], cwd=cwd, env=env, timeout=timeout,
                                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)

            tofu("init", "-backend=false", "-input=false").check_returncode()
            with self.assertRaises(subprocess.TimeoutExpired):
                tofu("apply", "-auto-approve", "-input=false", timeout=4)
            self.assertTrue((cwd / "provisioning").exists())
            self.assertFalse((cwd / ".terraform.tfstate.lock.info").exists())
            state = cwd / "terraform.tfstate"
            self.assertTrue(json.loads(state.read_text())["resources"])
            tofu("destroy", "-auto-approve", "-input=false", "-lock-timeout=0s").check_returncode()
            self.assertFalse(json.loads(state.read_text())["resources"])
