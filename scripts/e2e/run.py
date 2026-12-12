#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

"""Apply one isolated fixture, check health and always attempt teardown."""
import argparse
import json
import os
from pathlib import Path
import re
import secrets
import signal
import subprocess
import sys
import tempfile
import time

from cilium_capabilities import check_fixture as check_cilium_capabilities

EXAMPLES = {"single-node-publiccloud": 1, "ha-3cp-publiccloud": 3}
ROOT = Path(__file__).resolve().parents[2]


def run_example(args):
    example = ROOT / "examples" / args.example
    fixture = f"e2e-{int(time.time())}-{secrets.token_hex(4)}"
    region = os.environ["OS_REGION_NAME"]
    if not re.fullmatch(r"[a-zA-Z0-9-]+", region):
        raise ValueError("invalid fixture region")
    backend = Path(os.environ["E2E_BACKEND_CONFIG"]).resolve(strict=True)
    env = dict(os.environ, TF_VAR_fixture_name=fixture, TF_IN_AUTOMATION="true", TF_INPUT="0")
    if args.upgrade_to and not args.from_version:
        raise ValueError("an upgrade needs an initial version")
    if args.from_version:
        env["TF_VAR_talos_version"] = args.from_version

    def execute(label, argv, *, capture=False, redacted_errors=False, timeout=600):
        print(f"Starting {label}", flush=True)
        started = time.monotonic()
        result = subprocess.run(argv, cwd=example, env=env, timeout=timeout,
                                stdin=subprocess.DEVNULL, stderr=None if redacted_errors else subprocess.DEVNULL,
                                stdout=subprocess.PIPE if capture else subprocess.DEVNULL, text=True)
        if result.returncode:
            raise RuntimeError(f"{label} exited with status {result.returncode}")
        print(f"Passed {label} ({time.monotonic() - started:.0f}s)", flush=True)
        return result.stdout

    # The sweeper CLI sanitizes SDK errors before writing its public diagnostic.
    execute("fixture budget and device capacity", [sys.executable, str(ROOT / "scripts/e2e/sweep.py"),
            "--new-devices", str(EXAMPLES[args.example])], redacted_errors=True)
    with tempfile.TemporaryDirectory() as tmp:
        env.update(TF_DATA_DIR=f"{tmp}/tofu", TALOSCONFIG=f"{tmp}/talosconfig", KUBECONFIG=f"{tmp}/kubeconfig")
        execute("isolated backend init", ["tofu", "init", "-reconfigure", f"-backend-config={backend}",
                f"-backend-config=key=fixtures/{region}/{fixture}/terraform.tfstate", "-backend-config=use_lockfile=true"])
        try:
            execute("fixture apply", ["tofu", "apply", "-auto-approve", "-lock-timeout=2m"], timeout=1800)
            for name in ("kubeconfig", "talosconfig"):
                value = execute(f"read {name}", ["tofu", "output", "-raw", name], capture=True)
                path = Path(tmp) / name
                with open(
                    path, "x", opener=lambda p, flags: os.open(p, flags, 0o600)
                ) as stream:
                    stream.write(value)

            execute("node readiness", ["kubectl", "wait", "node", "--all", "--for=condition=Ready", "--timeout=8m"])
            raw = execute("node inventory", ["kubectl", "get", "nodes", "-o", "json"], capture=True)
            nodes = json.loads(raw)["items"]
            expected = EXAMPLES[args.example]
            if len(nodes) != expected or any("node-role.kubernetes.io/control-plane" not in n["metadata"]["labels"] for n in nodes):
                raise ValueError("unexpected control-plane inventory")
            addresses = [next(a["address"] for a in n["status"]["addresses"] if a["type"] == "InternalIP") for n in nodes]
            execute("cluster health", ["talosctl", "-n", addresses[0], "-e", addresses[0], "health", "--server=false",
                    "--control-plane-nodes", ",".join(addresses), "--wait-timeout=8m"])
            execute("Cilium readiness", ["cilium", "status", "--wait", "--wait-duration=5m"])
            check_cilium_capabilities(execute, {node["metadata"]["name"] for node in nodes})
            execute("Talos and Neutron firewall parity", [sys.executable, str(ROOT / "scripts/e2e/firewall.py")])
            if expected == 3:
                execute("three-member etcd health", [sys.executable, str(ROOT / "scripts/e2e/etcd_health.py")])
            if args.upgrade_to:
                execute("staged upgrade matrix", [sys.executable, str(ROOT / "scripts/e2e_upgrade.py"),
                        "--fixture", str(example), "--from-version", args.from_version,
                        "--to-version", args.upgrade_to], timeout=3600)
        finally:
            execute("fixture destroy", ["tofu", "destroy", "-auto-approve", "-lock-timeout=3m"], timeout=1500)


def interrupt(signum, frame):
    raise KeyboardInterrupt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("example", choices=EXAMPLES)
    parser.add_argument("--from-version")
    parser.add_argument("--upgrade-to")
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, interrupt)
    try:
        run_example(args)
    except Exception as exc:
        # State and provider output contain credentials and identifiers.
        print(f"Fixture failed ({type(exc).__name__}): see the last step above", file=sys.stderr)
        sys.exit(1)
