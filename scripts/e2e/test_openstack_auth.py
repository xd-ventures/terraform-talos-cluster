# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

import json
import os
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from requests import Response, Session
import yaml

import sweep


class CleanupAuthentication(unittest.TestCase):
    def test_workflow_uses_application_credential_and_checks_returned_scope(self):
        workflow = Path(__file__).resolve().parents[2] / ".github/workflows/e2e.yml"
        jobs = yaml.safe_load(workflow.read_text())["jobs"]
        step = next(s for s in jobs["cleanup"]["steps"] if s.get("run") == "python3 scripts/e2e/sweep.py --apply")
        secrets = {
            "OS_AUTH_URL": "https://keystone.invalid/v3",
            "OS_APPLICATION_CREDENTIAL_ID": "fixture-id",
            "OS_APPLICATION_CREDENTIAL_SECRET": "fixture-secret",
            "OS_REGION_NAME": "fixture-region",
            "OS_PROJECT_ID": "expected-project",
        }
        values = {"${{ secrets." + name + " }}": value for name, value in secrets.items()}
        env = {name: values.get(expr, expr) for name, expr in step["env"].items()
               if name.startswith("OS_") or name == "E2E_PROJECT_ID"}
        self.assertEqual(env["E2E_PROJECT_ID"], "expected-project")
        self.assertNotIn("OS_USERNAME", env)
        self.assertNotIn("OS_PASSWORD", env)
        self.assertNotIn("OS_PROJECT_ID", env)
        # Intercept the request after the real SDK/Keystone auth plugin has
        # prepared it. Return a valid token from a different fixture project.
        response = Response()
        response.status_code = 201
        response.headers = {"Content-Type": "application/json", "X-Subject-Token": "fixture-token"}
        response._content = json.dumps({"token": {
            "methods": ["application_credential"], "expires_at": "2099-01-01T00:00:00Z",
            "project": {"id": "different-project"}, "user": {"id": "fixture-user"},
        }}).encode()
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, {**env, "HOME": home}, clear=True), \
                patch.object(Session, "send", return_value=response) as send:
            with self.assertRaisesRegex(sweep.SweepFailure, "different project"):
                sweep.main(SimpleNamespace(ttl_hours=6, apply=True, new_devices=0))
        send.assert_called_once()
        request = send.call_args.args[0]
        self.assertEqual((request.method, request.url), ("POST", "https://keystone.invalid/v3/auth/tokens"))
        self.assertEqual(json.loads(request.body)["auth"], {"identity": {
            "methods": ["application_credential"],
            "application_credential": {"id": "fixture-id", "secret": "fixture-secret"},
        }})
        exercise = jobs["exercise"]["env"]
        for name in ("OS_PROJECT_ID", "OS_USERNAME", "OS_PASSWORD"):
            self.assertEqual(exercise[name], "${{ secrets." + name + " }}")
        self.assertNotIn("OS_AUTH_TYPE", exercise)
