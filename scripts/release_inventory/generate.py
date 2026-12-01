# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

"""Inventory provider constraints and CI dependency references from the release checkout."""

import json
from pathlib import Path
import subprocess
import sys

import hcl2
import yaml


def blocks(value):
    """HCL represents blocks as lists. JSON also permits a single object."""
    return [value] if isinstance(value, dict) else value


def providers(path):
    with path.open() as stream:
        if path.suffix == ".json":
            config = json.load(stream)
        else:
            options = hcl2.SerializationOptions(
                with_comments=False, explicit_blocks=False, strip_string_quotes=True
            )
            config = hcl2.load(stream, serialization_options=options)
    for terraform in blocks(config.get("terraform", [])):
        for group in blocks(terraform.get("required_providers", [])):
            for name, spec in group.items():
                # Legacy string declarations specify only a version constraint.
                if isinstance(spec, str):
                    spec = {"version": spec}
                yield {
                    "module": str(path.parent),
                    "file": str(path),
                    "local_name": name,
                    "source": spec.get("source", f"hashicorp/{name}"),
                    "version_constraint": spec.get("version"),
                }


def steps(entries, path, location):
    for index, step in enumerate(entries):
        if "uses" in step:
            yield {"file": str(path), "location": f"{location}[{index}]", "uses": step["uses"]}


def actions(path):
    config = yaml.safe_load(path.read_text())
    if path.parent == Path(".github/workflows"):
        for job_id, job in config["jobs"].items():
            location = f"jobs.{job_id}"
            if "uses" in job:  # a reusable workflow
                yield {"file": str(path), "location": location, "uses": job["uses"]}
            yield from steps(job.get("steps", []), path, f"{location}.steps")
    else:
        yield from steps(config["runs"].get("steps", []), path, "runs.steps")


def hooks(path):
    for group in yaml.safe_load(path.read_text())["repos"]:
        repo = group["repo"]
        revision = None if repo in ("local", "meta") else group["rev"]
        for hook in group["hooks"]:
            yield {
                "repository": repo,
                "revision": revision,
                "id": hook["id"],
                "additional_dependencies": hook.get("additional_dependencies", []),
            }


def inventory(paths, commit):
    declared, used, configured = [], [], []
    for path in sorted(paths):
        if path.name.endswith((".tf", ".tf.json")):
            declared.extend(providers(path))
        elif path == Path(".pre-commit-config.yaml"):
            configured.extend(hooks(path))
        elif path.suffix in (".yml", ".yaml") and (
            path.parent == Path(".github/workflows") or path.name in ("action.yml", "action.yaml")
        ):
            used.extend(actions(path))
    report = {
        "source_commit": commit,
        "provider_requirements": declared,
        "github_action_references": used,
        "pre_commit_hooks": configured,
    }
    for category in ("provider_requirements", "github_action_references", "pre_commit_hooks"):
        if not report[category]:
            raise ValueError(f"No {category} declarations found")
    return report


if __name__ == "__main__":
    tracked = subprocess.check_output(["git", "ls-files", "-z"]).decode().split("\0")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    report = inventory([Path(name) for name in tracked if name], commit)
    Path(sys.argv[1]).write_text(json.dumps(report, indent=2) + "\n")
