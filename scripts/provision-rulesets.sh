#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

# Install missing repository rulesets as a repository administrator:
#
#   ./scripts/provision-rulesets.sh
#
# Rulesets managed here:
#   1. "v* tags immutable"          — update/delete blocked, NO bypass
#                                     (releases are immutable for everyone)
#   2. "v* tag creation restricted" — only repo admins create release tags
#                                     (tags stay signed + manual)
#   3. "main protection"            — PRs only, code-owner review, no
#                                     force-push/delete
#
#   4. "Module merge checks"        — signed commits and successful module CI
#
# Read back the effective branch rules with gh api repos/OWNER/REPO/rules/branches/main.

set -euo pipefail

REPO="${1:-xd-ventures/terraform-talos-cluster}"
script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
existing="$(gh api --paginate "repos/${REPO}/rulesets?includes_parents=false&per_page=100" --jq '.[].name')"

create_missing() {
  local name="$1"
  if grep -Fxq -- "$name" <<< "$existing"; then
    echo "Already configured: $name"
    return
  fi
  gh api "repos/${REPO}/rulesets" -X POST --input - --silent
  echo "Created: $name"
}

create_missing "v* tags immutable" <<'JSON'
{
  "name": "v* tags immutable",
  "target": "tag",
  "enforcement": "active",
  "conditions": {"ref_name": {"include": ["refs/tags/v*"], "exclude": []}},
  "rules": [{"type": "update"}, {"type": "deletion"}],
  "bypass_actors": []
}
JSON

create_missing "v* tag creation restricted" <<'JSON'
{
  "name": "v* tag creation restricted",
  "target": "tag",
  "enforcement": "active",
  "conditions": {"ref_name": {"include": ["refs/tags/v*"], "exclude": []}},
  "rules": [{"type": "creation"}],
  "bypass_actors": [{"actor_id": 5, "actor_type": "RepositoryRole", "bypass_mode": "always"}]
}
JSON

create_missing "main protection" <<'JSON'
{
  "name": "main protection",
  "target": "branch",
  "enforcement": "active",
  "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
  "rules": [
    {"type": "deletion"},
    {"type": "non_fast_forward"},
    {"type": "pull_request", "parameters": {
      "required_approving_review_count": 0,
      "require_code_owner_review": true,
      "dismiss_stale_reviews_on_push": true,
      "require_last_push_approval": false,
      "required_review_thread_resolution": true,
      "allowed_merge_methods": ["squash", "merge"]
    }}
  ],
  "bypass_actors": []
}
JSON

create_missing "Module merge checks" < "$script_dir/../.github/rulesets/merge-checks.json"
