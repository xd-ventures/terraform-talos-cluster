# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

from contextlib import chdir
import json
from pathlib import Path
import tempfile
import unittest

from generate import inventory


class DeclarationsTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.enterContext(chdir(temp.name))
        self.files = {
            "versions.tf": '''
                terraform {
                  required_providers {
                    custom = { source = "example/service", version = ">= 1.2, < 3" }
                  }
                }
            ''',
            "modules/child/main.tf.json": json.dumps({"terraform": {"required_providers": {
                "other": {"source": "custom.example/acme/client"},
                "legacy": "~> 1.0",
            }}}),
            ".github/workflows/build.yml": '''
                jobs:
                  build:
                    steps:
                      - uses: ./.github/actions/build
                      - run: |
                          echo "uses: not-an-action"
                  publish:
                    uses: acme/repo/.github/workflows/release.yml@v2
            ''',
            ".github/actions/build/action.yaml": '''
                runs:
                  using: composite
                  steps: [{uses: actions/checkout@0123456789abcdef0123456789abcdef01234567}]
            ''',
            ".pre-commit-config.yaml": '''
                repos:
                  - repo: https://example.com/hooks
                    rev: v3.2
                    hooks: [{id: format}]
                  - repo: local
                    hooks: [{id: lint, additional_dependencies: [example==1.0]}]
            ''',
        }
        for file, text in self.files.items():
            path = Path(file)
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_text(text)

    def test_scoped_declarations_and_actual_references(self):
        result = inventory(map(Path, self.files), "source-commit")
        self.assertEqual(result["source_commit"], "source-commit")
        self.assertEqual(
            {(row["module"], row["local_name"], row["source"], row["version_constraint"])
             for row in result["provider_requirements"]},
            {(".", "custom", "example/service", ">= 1.2, < 3"),
             ("modules/child", "other", "custom.example/acme/client", None),
             ("modules/child", "legacy", "hashicorp/legacy", "~> 1.0")},
        )
        self.assertEqual(
            {(row["file"], row["location"], row["uses"]) for row in result["github_action_references"]},
            {(".github/workflows/build.yml", "jobs.build.steps[0]", "./.github/actions/build"),
             (".github/workflows/build.yml", "jobs.publish", "acme/repo/.github/workflows/release.yml@v2"),
             (".github/actions/build/action.yaml", "runs.steps[0]", "actions/checkout@0123456789abcdef0123456789abcdef01234567")},
        )
        self.assertEqual(result["pre_commit_hooks"], [
            {"repository": "https://example.com/hooks", "revision": "v3.2", "id": "format", "additional_dependencies": []},
            {"repository": "local", "revision": None, "id": "lint", "additional_dependencies": ["example==1.0"]},
        ])

    def test_each_empty_category_fails(self):
        for category, remaining in (
            ("provider_requirements", [p for p in self.files if not p.endswith((".tf", ".tf.json"))]),
            ("github_action_references", [p for p in self.files if not p.startswith(".github/")]),
            ("pre_commit_hooks", [p for p in self.files if p != ".pre-commit-config.yaml"]),
        ):
            with self.subTest(category=category), self.assertRaisesRegex(ValueError, category):
                inventory(map(Path, remaining), "source-commit")
