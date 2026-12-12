# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

from contextlib import redirect_stderr
from io import StringIO
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import yaml

import preflight


class ProtectedPreflight(unittest.TestCase):
    def test_uses_the_same_bindings_and_authentication_as_each_runtime(self):
        workflows = Path(__file__).resolve().parents[2] / ".github/workflows"
        checks = yaml.safe_load((workflows / "e2e-preflight.yml").read_text())["jobs"]
        paid = yaml.safe_load((workflows / "e2e.yml").read_text())["jobs"]
        exercise = paid["exercise"]
        join = next(step["with"] for step in exercise["steps"]
                    if step.get("uses", "").startswith("tailscale/github-action@"))
        expected_exercise = dict(exercise["env"])
        del expected_exercise["TASK"]
        expected_exercise.update(TAILSCALE_CI_CLIENT_ID=join["oauth-client-id"],
                                 TAILSCALE_CI_CLIENT_SECRET=join["oauth-secret"])
        expected_cleanup = next(step["env"] for step in paid["cleanup"]["steps"]
                                if step.get("run") == "python3 scripts/e2e/sweep.py --apply")
        for job, expected in (("exercise", expected_exercise), ("cleanup", expected_cleanup)):
            with self.subTest(job=job):
                check = checks[job]
                env = check["environment"]
                self.assertEqual(env, "e2e" if job == "exercise" else "e2e-cleanup")
                self.assertIn("github.event_name == 'workflow_dispatch'", check["if"])
                if job == "cleanup":
                    self.assertIn("github.ref == 'refs/heads/main'", check["if"])
                step = next(step for step in check["steps"] if "preflight.py" in step.get("run", ""))
                self.assertTrue(step["run"].endswith("scripts/e2e/preflight.py " + env))
                self.assertEqual(step["env"], expected)
                self.assertEqual(preflight.REQUIRED[env], expected.keys())

    def test_missing_and_invalid_configuration_stops_before_api_access(self):
        for scope in preflight.REQUIRED:
            env = dict.fromkeys(preflight.REQUIRED[scope], "private-fixture-value")
            del env["AWS_ACCESS_KEY_ID"]
            env["E2E_BUDGET_CURRENCY"] = "  "
            with self.subTest(scope=scope), patch.dict(os.environ, env, clear=True), \
                    patch("preflight.subprocess.call") as call, redirect_stderr(StringIO()) as errors:
                self.assertEqual(preflight.preflight(scope), 1)
                call.assert_not_called()
                self.assertEqual(set(errors.getvalue().splitlines()),
                                 {"Missing AWS_ACCESS_KEY_ID", "Missing E2E_BUDGET_CURRENCY",
                                  "invalid e2e budget limit"})

    def test_propagates_read_only_gate_result(self):
        for scope in preflight.REQUIRED:
            env = dict.fromkeys(preflight.REQUIRED[scope], "fixture")
            env["E2E_BUDGET_LIMIT"] = "12.5"
            with self.subTest(scope=scope), patch.dict(os.environ, env, clear=True), \
                    patch("preflight.subprocess.call", return_value=7) as call:
                self.assertEqual(preflight.preflight(scope), 7)
                call.assert_called_once_with([sys.executable, str(Path(preflight.__file__).with_name("sweep.py"))])
