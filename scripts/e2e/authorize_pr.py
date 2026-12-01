#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

"""Bind a paid PR deployment to immutable GitHub metadata and its current reviewed label."""
import argparse
import json
import os
import re
import subprocess
import sys
from urllib.parse import quote


def api(path, paginate=False):
    def fetch(route):
        result = subprocess.run(["gh", "api", route], check=True, capture_output=True, text=True, timeout=60)
        return json.loads(result.stdout)

    if not paginate:
        return fetch(path)
    items = []
    page = 1
    while True:
        batch = fetch(f"{path}?per_page=100&page={page}")
        items.extend(batch)
        if len(batch) < 100:
            return items
        page += 1


def authorization(repo, run, pr, events, role, expected=None):
    if (run["path"] != ".github/workflows/e2e-request.yml" or run["event"] != "pull_request"
            or run["conclusion"] != "success" or run["run_attempt"] != 1
            or run["head_repository"]["full_name"] != repo or len(run["pull_requests"]) != 1):
        raise ValueError("The workflow run is not an original same-repository label request")
    source = run["pull_requests"][0]
    number = pr["number"]
    sha = run["head_sha"]
    actor = run["actor"]["login"]
    if (not re.fullmatch(r"[a-f0-9]{40}", sha) or source["number"] != number
            or run["display_title"] != f"run-e2e on PR {number} at {sha}"
            or source["head"]["sha"] != sha or pr["head"]["sha"] != sha or pr["state"] != "open"
            or pr["head"]["repo"]["full_name"] != repo or pr["base"]["repo"]["full_name"] != repo
            or pr["base"]["ref"] != "main"):
        raise ValueError("PR revision, source repository or target changed")
    if role not in {"admin", "maintain"} or not any(label["name"] == "run-e2e" for label in pr["labels"]):
        raise ValueError("A current maintainer label is required")
    labels = sorted((e for e in events if e["event"] in {"labeled", "unlabeled"}), key=lambda e: e["id"])
    requests = [e for e in labels if e["label"]["name"] == "run-e2e"]
    if not requests:
        raise ValueError("The label event is absent")
    active = requests[-1]
    # The unprivileged run's display title is only a hint. Match its original actor and
    # creation time against GitHub's independent issue timeline and current PR state.
    originating = [e for e in labels if e["actor"]["login"] == actor and e["created_at"] <= run["created_at"]]
    if (active["event"] != "labeled" or active["actor"]["login"] != actor
            or not originating or originating[-1]["id"] != active["id"]):
        raise ValueError("The request does not match the current label application")
    identity = {"pr": str(number), "sha": sha, "label_id": str(active["id"])}
    if expected is not None and identity != expected:
        raise ValueError("Deployment approval belongs to a different revision or label application")
    return identity


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", type=int, required=True)
    parser.add_argument("--pr")
    parser.add_argument("--sha")
    parser.add_argument("--label-id")
    args = parser.parse_args()
    expected = {"pr": args.pr, "sha": args.sha, "label_id": args.label_id}
    if any(expected.values()) and not all(expected.values()):
        parser.error("Use --pr, --sha and --label-id together")
    repo = os.environ["GITHUB_REPOSITORY"]
    base = f"repos/{repo}"
    try:
        run = api(f"{base}/actions/runs/{args.run_id}")
        if len(run["pull_requests"]) != 1:
            raise ValueError("Expected one PR attached to the request run")
        number = int(run["pull_requests"][0]["number"])
        pr = api(f"{base}/pulls/{number}")
        events = api(f"{base}/issues/{number}/events", paginate=True)
        actor = quote(run["actor"]["login"], safe="")
        role = api(f"{base}/collaborators/{actor}/permission")["role_name"]
        result = authorization(repo, run, pr, events, role, expected if args.sha else None)
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as exc:
        print(f"::error::PR deployment authorization failed ({type(exc).__name__})", file=sys.stderr)
        return 1
    with open(os.environ["GITHUB_OUTPUT"], "a") as out:
        for key, value in result.items():
            print(f"{key}={value}", file=out)
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as summary:
        print(f"Approve PR #{number} at commit {result['sha']} (label event {result['label_id']}).", file=summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())
