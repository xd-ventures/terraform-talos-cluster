# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

"""Run the workflow's actual Python step against an isolated gh executable."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import yaml


FAKE_GH = '''#!/usr/bin/env python3
import json
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit

store = Path(os.environ["FAKE_GH_STATE"])
state = json.loads(store.read_text())
assert sys.argv[1] == "api"
route = urlsplit(sys.argv[2]).path.removeprefix("repos/example/module/")
method = sys.argv[sys.argv.index("--method") + 1]
fields = json.load(sys.stdin) if "--input" in sys.argv else {}
if os.environ.get("FAIL_READ") and method == "GET":
    sys.exit(1)
if method == "GET":
    result = state["issues"] if route == "issues" else [c for c in state["comments"] if c["route"] == route]
else:
    state["writes"].append([method, route, fields])
    if route == "issues":
        result = dict(number=19 + len(state["issues"]), state="open", user={"login": "github-actions[bot]"}, **fields)
        state["issues"].append(result)
    elif method == "PATCH":
        result = next(issue for issue in state["issues"] if issue["number"] == int(route.split("/")[1]))
        result.update(fields)
    elif route.endswith("/comments"):
        result = dict(route=route, user={"login": "github-actions[bot]"}, **fields)
        state["comments"].append(result)
    else:
        sys.exit(2)
    store.write_text(json.dumps(state))
print(json.dumps(result))
'''


class AlertTests(unittest.TestCase):
    def setUp(self):
        workflow = Path(__file__).resolve().parents[2] / ".github/workflows/e2e.yml"
        self.job = yaml.safe_load(workflow.read_text())["jobs"]["report-scheduled-failure"]
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        gh = root / "gh"
        gh.write_text(FAKE_GH)
        gh.chmod(0o700)
        self.store = root / "state.json"
        self.store.write_text(json.dumps({"issues": [], "comments": [], "writes": []}))
        self.env = {"PATH": f"{root}:{os.environ['PATH']}", "GITHUB_REPOSITORY": "example/module",
                    "GITHUB_SERVER_URL": "https://github.invalid", "FAKE_GH_STATE": str(self.store),
                    "ALERT_NAME": "Nightly Talos upgrade", "ALERT_KEY": "nightly-upgrade"}

    def report(self, run_id, **env):
        return subprocess.run([sys.executable, "-c", self.job["steps"][0]["run"]],
                              env={**self.env, "GITHUB_RUN_ID": str(run_id), **env}, capture_output=True)

    def state(self):
        return json.loads(self.store.read_text())

    def test_create_comment_rerun_and_reopen(self):
        self.assertEqual(self.report(101).returncode, 0)
        self.assertEqual(self.report(101, GITHUB_RUN_ATTEMPT="2").returncode, 0)
        self.assertEqual(self.report(102).returncode, 0)
        self.assertEqual(self.report(102, GITHUB_RUN_ATTEMPT="2").returncode, 0)
        state = self.state()
        self.assertEqual(len(state["issues"]), 1)
        self.assertEqual(len(state["comments"]), 1)
        self.assertIn("/actions/runs/101)", state["issues"][0]["body"])
        self.assertIn("/actions/runs/102)", state["comments"][0]["body"])
        state["issues"][0]["state"] = "closed"
        self.store.write_text(json.dumps(state))
        self.assertEqual(self.report(103).returncode, 0)
        state = self.state()
        self.assertEqual(state["issues"][0]["state"], "open")
        self.assertIn("/actions/runs/103)", state["comments"][-1]["body"])
        self.assertEqual([(m, p) for m, p, _ in state["writes"]],
                         [("POST", "issues"), ("POST", "issues/19/comments"),
                          ("PATCH", "issues/19"), ("POST", "issues/19/comments")])

    def test_failed_inventory_read_does_not_create_duplicate(self):
        self.assertNotEqual(self.report(25, FAIL_READ="1").returncode, 0)
        self.assertEqual(self.state()["writes"], [])

    def test_hourly_and_legacy_nightly_alerts_stay_separate(self):
        state = self.state()
        state["issues"].append({"number": 19, "state": "open", "title": "Nightly Talos upgrade failed",
                                "user": {"login": "github-actions[bot]"},
                                "body": "<!-- module-nightly-upgrade-alert -->\n"
                                        "[View the failed nightly run](https://github.invalid/example/module/actions/runs/10)"})
        self.store.write_text(json.dumps(state))
        hourly = {"ALERT_NAME": "Hourly e2e sweep", "ALERT_KEY": "hourly-sweep"}
        self.assertEqual(self.report(10).returncode, 0)
        self.assertEqual(self.report(101, **hourly).returncode, 0)
        self.assertEqual(self.report(101, **hourly).returncode, 0)
        self.assertEqual(self.report(102, **hourly).returncode, 0)
        self.assertEqual(self.report(101).returncode, 0)
        state = self.state()
        self.assertEqual([i["title"] for i in state["issues"]], ["Nightly Talos upgrade failed", "Hourly e2e sweep failed"])
        self.assertEqual([(m, p) for m, p, _ in state["writes"]],
                         [("POST", "issues"), ("POST", "issues/20/comments"), ("POST", "issues/19/comments")])

    def test_reporting_job_uses_only_issue_write_access(self):
        self.assertNotIn("environment", self.job)
        self.assertEqual(self.job["permissions"], {"issues": "write"})
        env = self.job["steps"][0]["env"]
        self.assertEqual(env["GH_TOKEN"], "${{ github.token }}")
        self.assertEqual(set(env), {"GH_TOKEN", "ALERT_NAME", "ALERT_KEY"})
        self.assertIn("Hourly e2e sweep", env["ALERT_NAME"])
        self.assertIn("nightly-upgrade", env["ALERT_KEY"])
        self.assertEqual(self.job["needs"], ["select", "exercise", "cleanup"])
        self.assertEqual(self.job["concurrency"]["queue"], "max")
        guard = self.job["if"]
        for condition in ("github.event_name == 'schedule'", "github.event.repository.default_branch",
                          "github.event.schedule == '42 1 * * *' && (needs.select.result == 'failure' || needs.exercise.result == 'failure')",
                          "github.event.schedule == '12 * * * *' && (needs.select.result == 'failure' || needs.cleanup.result == 'failure')"):
            self.assertIn(condition, guard)


if __name__ == "__main__":
    unittest.main()
