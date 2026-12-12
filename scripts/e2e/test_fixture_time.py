# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

from contextlib import redirect_stdout
from io import StringIO
import os
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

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
                    timeout_by_step["matrix"] = kwargs["timeout"]
                    now = int(kwargs["env"]["E2E_WORK_DEADLINE"])
                    raise subprocess.TimeoutExpired(argv, kwargs["timeout"])
                if argv[1] == "destroy":
                    timeout_by_step["destroy"] = kwargs["timeout"]
                return SimpleNamespace(returncode=0, stdout="fixture")

            with self.subTest(elapsed=elapsed), tempfile.TemporaryDirectory() as tmp:
                backend = Path(tmp) / "backend.hcl"
                backend.touch()
                env = {"E2E_JOB_STARTED_AT": str(start), "OS_REGION_NAME": "test", "E2E_BACKEND_CONFIG": str(backend)}
                args = SimpleNamespace(example="ha-3cp-publiccloud", from_version="v1.13.4", upgrade_to="v1.13.5")
                with patch.dict(os.environ, env, clear=True), patch("time.time", side_effect=lambda: now), \
                        patch.object(fixture_runner.subprocess, "run", side_effect=run_command), redirect_stdout(StringIO()):
                    with self.assertRaises(subprocess.TimeoutExpired):
                        fixture_runner.run_example(args)
            self.assertEqual(timeout_by_step["destroy"], time_budget.DESTROY_SECONDS)
            self.assertEqual(timeout_by_step["matrix"], time_budget.work_deadline(start) - start - elapsed + 30)

    def test_inner_command_observes_deadline_before_starting_any_new_work(self):
        with patch.dict(os.environ, {"E2E_WORK_DEADLINE": "1000"}), \
                patch.object(e2e_upgrade.subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout="")) as run:
            with patch("time.time", return_value=990):
                e2e_upgrade.command(["tofu", "plan"], ".")
            self.assertEqual(run.call_args.kwargs["timeout"], 10)
            run.reset_mock()
            with patch("time.time", return_value=1000), self.assertRaises(TimeoutError):
                e2e_upgrade.command(["tofu", "apply"], ".")
            run.assert_not_called()
