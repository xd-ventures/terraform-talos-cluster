# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

from contextlib import redirect_stdout
from io import StringIO
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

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
                        patch.object(fixture_runner.subprocess, "run", return_value=SimpleNamespace(returncode=1)) as command:
                    with self.assertRaisesRegex(RuntimeError, "fixture budget and device capacity"):
                        fixture_runner.run_example(args)
                    command.assert_called_once()
                    self.assertEqual(command.call_args.args[0],
                                     [sys.executable, str(fixture_runner.ROOT / "scripts/e2e/sweep.py"),
                                      "--new-devices", str(size)])
