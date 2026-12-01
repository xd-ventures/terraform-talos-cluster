#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

"""Stage image changes one control plane at a time using an operator talosconfig."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
import re
import subprocess
import sys


class TalosCommandFailed(ValueError):
    """A redacted failure safe for automation logs."""


def main():
    nodes = json.loads(os.environ["UPGRADE_NODES"])
    minutes = int(os.environ["NODE_TIMEOUT_MINUTES"])
    controlplanes = [n for n in nodes.values() if n["role"] == "controlplane"]
    workers = [n for n in nodes.values() if n["role"] == "worker"]

    def talos(node, *args):
        endpoint = node["address"]
        if args[0] == "upgrade":
            # The v1.13 upgrade client gets its drain kubeconfig from the endpoint.
            # A worker cannot serve it. Prefer CPs that stay up during the target reboot.
            peers = [cp["address"] for cp in controlplanes if cp["address"] != node["address"]]
            endpoint = ",".join(peers) or endpoint
        try:
            return subprocess.run(
                ["talosctl", "--talosconfig", os.environ.get("TALOSCONFIG", "./talosconfig"),
                 "--nodes", node["address"], "--endpoints", endpoint, *args],
                capture_output=True, text=True, check=True, timeout=minutes * 60 + 15,
            ).stdout
        except subprocess.CalledProcessError as exc:
            # Only known stage names are safe. Raw diagnostics can include private addresses.
            diagnostic = (exc.stderr or "").lower()
            stage = next((name for phrase, name in (
                ("error pulling upgrade image", "image pull"), ("error during upgrade", "installer or reboot"),
                ("kubernetes client for drain", "Kubernetes drain setup"),
                ("kubernetes client for uncordon", "Kubernetes uncordon setup"),
                ("error resolving kubernetes node name", "node drain"),
                ("to become ready", "node readiness"),
            ) if phrase in diagnostic), None)
            detail = f" during {stage}" if stage else ""
            raise TalosCommandFailed(f"{node['role']} talosctl {args[0]} exited {exc.returncode}{detail}") from None
        except subprocess.TimeoutExpired:
            raise TalosCommandFailed(f"{node['role']} talosctl {args[0]} timed out") from None

    def matches(node):
        summary = talos(node, "version", "--short").partition("Server:")[2]
        tag = re.search(r"^\s*Tag:\s*(\S+)", summary, re.MULTILINE)
        if not tag:
            raise ValueError("Talos returned no server version")
        extensions = talos(node, "get", "extensions")
        return tag.group(1) == node["version"] and node["schematic"] in extensions.split()

    def upgrade(node):
        if matches(node):
            return
        image = f"factory.talos.dev/installer/{node['schematic']}:{node['version']}"
        talos(node, "upgrade", "--stage", "--preserve", "--wait", "--timeout", f"{minutes}m",
              "--image", image)
        if not matches(node):
            raise ValueError("Node returned from upgrade without the requested version and schematic")

    def healthy():
        args = ["health", "--server=false", "--wait-timeout", f"{minutes}m",
                "--control-plane-nodes", ",".join(n["address"] for n in controlplanes)]
        if workers:
            args.extend(["--worker-nodes", ",".join(n["address"] for n in workers)])
        talos(controlplanes[0], *args)

    # A failed identity/version read aborts before changing the first node.
    print("TAP version 13", flush=True)
    try:
        pending = [node for node in nodes.values() if not matches(node)]
    except (subprocess.SubprocessError, OSError, ValueError):
        print("Bail out! Unable to read the installed version and schematic", flush=True)
        raise
    print(f"1..{len(pending)}" if pending else "1..0 # SKIP all nodes already match", flush=True)
    if not pending:
        return
    count = 0
    try:
        healthy()
        # Keep a remaining worker available when the worker pool has >1 node.
        pending_workers = [n for n in pending if n["role"] == "worker"]
        width = min(3, max(1, len(workers) - 1))
        for start in range(0, len(pending_workers), width):
            batch = pending_workers[start:start + width]
            with ThreadPoolExecutor(max_workers=width) as pool:
                list(pool.map(upgrade, batch))
            healthy()
            for _ in batch:
                count += 1
                print(f"ok {count} - worker rejoined", flush=True)
        for node in pending:
            if node["role"] == "controlplane":
                healthy()
                upgrade(node)
                healthy()
                count += 1
                print(f"ok {count} - control plane rejoined with healthy etcd", flush=True)
    except (subprocess.SubprocessError, OSError, ValueError):
        print(f"not ok {count + 1} - upgrade or cluster health check failed", flush=True)
        raise


if __name__ == "__main__":
    try:
        main()
    except (subprocess.SubprocessError, OSError, ValueError) as error:
        # Addresses are private deployment identifiers. Keep commands and
        # their argument lists out of automation logs on failure.
        detail = str(error) if isinstance(error, TalosCommandFailed) else type(error).__name__
        print(f"Rolling upgrade aborted ({detail})", file=sys.stderr)
        sys.exit(1)
