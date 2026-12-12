# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import os
import runpy
import subprocess
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from scripts.e2e import run as fixture_runner


class FixtureAdmission(unittest.TestCase):
    def test_denial_stops_both_examples_before_backend_init_or_apply(self):
        for example, size in (("single-node-publiccloud", 1), ("ha-3cp-publiccloud", 3)):
            with self.subTest(example=example), tempfile.TemporaryDirectory() as tmp:
                backend = Path(tmp) / "backend.hcl"
                backend.touch()
                env = {"E2E_BACKEND_CONFIG": str(backend), "OS_REGION_NAME": "fixture-region"}
                args = SimpleNamespace(example=example, from_version=None, upgrade_to=None)
                with patch.dict(os.environ, env, clear=True), redirect_stdout(StringIO()), \
                        patch.object(fixture_runner, "run_with_timeout", return_value=SimpleNamespace(returncode=1)) as command:
                    with self.assertRaisesRegex(RuntimeError, "fixture budget and device capacity"):
                        fixture_runner.run_example(args)
                    command.assert_called_once()
                    self.assertIsNone(command.call_args.kwargs["stderr"])
                    self.assertEqual(command.call_args.kwargs["stdout"], subprocess.DEVNULL)
                    self.assertEqual(command.call_args.args[0],
                                     [sys.executable, str(fixture_runner.ROOT / "scripts/e2e/sweep.py"),
                                      "--new-devices", str(size)])

    def test_sweeper_cli_omits_raw_provider_errors_from_its_public_stderr(self):
        script = str(fixture_runner.ROOT / "scripts/e2e/sweep.py")
        cloud = Mock()
        cloud.connect.side_effect = RuntimeError("private-provider-diagnostic")
        env = {"OS_REGION_NAME": "test", "OS_PROJECT_ID": "fixture"}
        with patch.dict(os.environ, env, clear=True), patch.object(sys, "argv", [script, "--new-devices", "3"]), \
                patch.dict(sys.modules, {"openstack": cloud}), redirect_stderr(StringIO()) as errors:
            with self.assertRaises(SystemExit) as halted:
                runpy.run_path(script, run_name="__main__")
        self.assertEqual(halted.exception.code, 1)
        self.assertEqual(errors.getvalue().strip(), "E2E sweep or budget check failed (RuntimeError)")
