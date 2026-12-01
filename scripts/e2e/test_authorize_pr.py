# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

import unittest

from authorize_pr import authorization


class AuthorizationTests(unittest.TestCase):
    def setUp(self):
        self.repo = "org/module"
        self.sha = "a" * 40
        self.run = {"path": ".github/workflows/e2e-request.yml", "event": "pull_request",
                    "conclusion": "success", "run_attempt": 1, "head_repository": {"full_name": self.repo},
                    "pull_requests": [{"number": 7, "head": {"sha": self.sha}}], "head_sha": self.sha,
                    "display_title": f"run-e2e on PR 7 at {self.sha}", "actor": {"login": "maintainer"},
                    "created_at": "2026-01-01T10:01:00Z"}
        self.pr = {"number": 7, "state": "open", "head": {"repo": {"full_name": self.repo}, "sha": self.sha},
                   "base": {"repo": {"full_name": self.repo}, "ref": "main"}, "labels": [{"name": "run-e2e"}]}
        self.events = [{"actor": {"login": "maintainer"}, "id": 123, "label": {"name": "run-e2e"},
                        "event": "labeled", "created_at": "2026-01-01T10:00:59Z"}]

    def check(self, expected=None, role="maintain"):
        return authorization(self.repo, self.run, self.pr, self.events, role, expected)

    def test_exact_sha_and_original_label_survive_approval(self):
        expected = {"pr": "7", "sha": self.sha, "label_id": "123"}
        self.assertEqual(self.check(), expected)
        self.assertEqual(self.check(expected), expected)

    def test_force_push_while_waiting_for_approval(self):
        expected = self.check()
        self.pr["head"]["sha"] = "b" * 40
        with self.assertRaises(ValueError):
            self.check(expected)

    def test_relabel_after_selection_even_in_same_second(self):
        expected = self.check()
        original = self.events[0]
        self.events.extend([{**original, "event": "unlabeled", "id": 124}, {**original, "id": 125}])
        with self.assertRaises(ValueError):
            self.check(expected)

    def test_new_label_cannot_activate_a_stale_request(self):
        self.events[0]["created_at"] = "2026-01-01T10:10:00Z"
        with self.assertRaises(ValueError):
            self.check()

    def test_other_label_from_same_actor_does_not_authorize_spoofed_run_title(self):
        self.events.append({**self.events[0], "id": 124, "label": {"name": "some-other-label"}})
        with self.assertRaises(ValueError):
            self.check()

    def test_fork_and_lost_maintainer_access(self):
        expected = self.check()
        with self.assertRaises(ValueError):
            self.check(expected, role="write")
        self.pr["head"]["repo"]["full_name"] = "fork/module"
        with self.assertRaises(ValueError):
            self.check(expected)

    def test_retried_request_and_removed_label(self):
        expected = self.check()
        self.run["run_attempt"] = 2
        with self.assertRaises(ValueError):
            self.check(expected)
        self.run["run_attempt"] = 1
        self.pr["labels"] = []
        with self.assertRaises(ValueError):
            self.check(expected)


if __name__ == "__main__":
    unittest.main()
