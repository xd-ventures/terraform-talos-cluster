#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

"""Exercise the staged upgrade path of an already-created hourly fixture."""
import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import uuid
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent / "e2e"))
from cluster_health import check_cluster
from time_budget import run_with_timeout, work_timeout


class CheckFailed(Exception):
    """An assertion with a public, identifier-free message."""


@dataclass
class FixtureState:
    instances: dict
    namespace_uid: str
    node_uids: set
    boots: dict
    schematic: str


def command(args, cwd, *, label=None, timeout=3600):
    # Both plans and command diagnostics can carry inventory and credentials.
    if deadline := os.environ.get("E2E_WORK_DEADLINE"):
        timeout = work_timeout(int(deadline), timeout)
    result = run_with_timeout(args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    if result.returncode:
        operation = label or " ".join(args[:2])
        raise CheckFailed(f"{operation} exited {result.returncode}")
    return result.stdout.strip()


def check_plan(plan):
    """Deny provider-side rebuilds and require the core's upgrade trigger."""
    upgrade = False
    for resource in plan["resource_changes"]:
        if resource["mode"] != "managed":
            continue
        actions = resource["change"]["actions"]
        if actions == ["no-op"]:
            continue
        kind = resource["type"]
        if kind == "terraform_data" and resource["name"] == "upgrade":
            upgrade = "create" in actions
        elif kind == "talos_machine_configuration_apply" and actions == ["update"]:
            continue
        elif kind != "talos_image_factory_schematic":
            raise CheckFailed(f"Upgrade plan changes an unexpected {kind} resource")
    if not upgrade:
        raise CheckFailed("Upgrade plan is missing the staged upgrade action")


def inspect_fixture(cwd, version, expected=None):
    def output(key):
        return json.loads(command(["tofu", "output", "-json", key], cwd))

    def execute(label, argv, *, capture=False):
        print(f"Checking {label}", flush=True)
        return command(argv, cwd, label=label, timeout=600)

    instances = output("instance_ids")
    match = re.fullmatch(r"https://factory\.talos\.dev/image/([a-f0-9]{64})/(v[0-9.]+)/[^/]+", output("image_url"))
    if not match or match[2] != version:
        raise CheckFailed("Image Factory output has the wrong version or schematic format")
    schematic = match[1]
    if not instances or (expected is not None and len(instances) != expected):
        raise CheckFailed("Nova inventory size differs from the expected fixture topology")
    nodes = check_cluster(execute, len(instances))
    boots = {}
    uids = set()
    for node in nodes:
        uid = node["metadata"]["uid"]
        status = node["status"]
        address = next(a["address"] for a in status["addresses"] if a["type"] == "InternalIP")
        talos = ["talosctl", "-n", address, "-e", address]
        info = command(talos + ["version"], cwd).partition("Server:")[2]
        tag = re.search(r"^\s*Tag:\s*(\S+)", info, re.MULTILINE)
        extensions = command(talos + ["get", "extensions"], cwd)
        if not tag or tag[1] != version or schematic not in extensions.split():
            raise CheckFailed("A node is running the wrong Talos version or schematic")
        boot = command(talos + ["read", "/proc/sys/kernel/random/boot_id"], cwd)
        if str(uuid.UUID(boot)) != boot:
            raise CheckFailed("Talos returned an invalid boot ID")
        boots[uid] = boot
        uids.add(uid)
    namespace = json.loads(command(["kubectl", "get", "namespace", "kube-system", "-o", "json"], cwd))
    return FixtureState(instances, namespace["metadata"]["uid"], uids, boots, schematic)


def check_transition(before, after, phase):
    if (before.instances, before.namespace_uid, before.node_uids) != (
        after.instances, after.namespace_uid, after.node_uids
    ):
        raise CheckFailed("Nova or Kubernetes identity changed during upgrade")
    changed = [before.boots[uid] != after.boots[uid] for uid in before.node_uids]
    if phase == "enable" and any(changed):
        raise CheckFailed("Enabling upgrade mode rebooted a matching node")
    if phase != "enable" and not all(changed):
        raise CheckFailed("A changed installer failed to reboot every targeted node")
    if (before.schematic != after.schematic) != (phase == "schematic"):
        raise CheckFailed("Unexpected schematic transition")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", required=True, type=Path)
    parser.add_argument("--expected-control-planes", type=int)
    parser.add_argument("--from-version", default="v1.13.4")
    parser.add_argument("--to-version", default="v1.13.5")
    args = parser.parse_args()
    cwd = args.fixture.resolve()
    if not all(os.environ.get(key) for key in ("KUBECONFIG", "TALOSCONFIG")):
        raise CheckFailed("Dedicated fixture kubeconfig and talosconfig are required")
    before = inspect_fixture(cwd, args.from_version, args.expected_control_planes)
    genesis = json.loads(command(["tofu", "output", "-json", "image_url"], cwd))
    extensions = json.loads(os.getenv("TF_VAR_extensions", '["siderolabs/tailscale"]'))
    added = "siderolabs/util-linux-tools"
    if added in extensions:
        raise CheckFailed("The starting fixture already includes the schematic test extension")
    # Use CLI vars so a checkout's tfvars cannot silently override the matrix.
    # Preserve the initial Glance image throughout all three phases.
    fixed = ["-var=upgrade_mode=upgrade", f"-var=genesis_image_url={genesis}"]
    with tempfile.TemporaryDirectory() as private:
        path = str(Path(private) / "upgrade.tfplan")
        for phase, version in (("enable", args.from_version), ("version", args.to_version),
                               ("schematic", args.to_version)):
            print(f"Checking {phase} transition", flush=True)
            selected = extensions + ([added] if phase == "schematic" else [])
            command(["tofu", "plan", "-input=false", "-out", path, *fixed,
                     f"-var=talos_version={version}", f"-var=extensions={json.dumps(selected)}"], cwd)
            check_plan(json.loads(command(["tofu", "show", "-json", path], cwd)))
            command(["tofu", "apply", "-input=false", path], cwd)
            after = inspect_fixture(cwd, version, args.expected_control_planes)
            check_transition(before, after, phase)
            before = after
            print(f"ok - {phase} transition preserved cluster identity", flush=True)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
    except CheckFailed as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
    except Exception as error:
        # The paid job forwards these diagnostics. SDK and subprocess exceptions
        # may contain an identifier or a command line.
        print(f"Upgrade failed ({type(error).__name__})", file=sys.stderr)
        sys.exit(1)
