#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

"""Copy the disposable cluster's etcd client credential into its benchmark namespace."""
import argparse
import base64
import json
import os
import subprocess
import sys

NAMESPACE = "fabric-benchmark"


def prepare(context, talosconfig):
    kubectl = ["kubectl", "--context", context, "-n", NAMESPACE]
    namespace = json.loads(subprocess.check_output([*kubectl, "get", "namespace", NAMESPACE, "-o", "json"]))
    if namespace["metadata"].get("labels", {}).get("ephemeral-fixture") != "true":
        raise ValueError("The benchmark namespace must belong to a disposable fixture")
    nodes = json.loads(subprocess.check_output(
        [*kubectl, "get", "nodes", "-l", "node-role.kubernetes.io/control-plane", "-o", "json"]
    ))["items"]
    if len(nodes) != 3:
        raise ValueError("Expected three control-plane nodes in the selected fixture")
    addresses = [a["address"] for a in nodes[0]["status"]["addresses"] if a["type"] == "InternalIP"]
    if not addresses:
        raise ValueError("The fixture member has no internal address")

    # The containerized kubelet cannot mount the machine service's private etcd directory.
    # Read only the trusted CA certificate and client leaf pair. Keep their contents in memory.
    talosctl = ["talosctl", "--talosconfig", talosconfig, "-e", addresses[0], "-n", addresses[0]]
    data = {}
    for filename in ("ca.crt", "admin.crt", "admin.key"):
        pem = subprocess.run([*talosctl, "read", f"/system/secrets/etcd/{filename}"],
                             check=True, capture_output=True, timeout=30).stdout
        if not pem.startswith(b"-----BEGIN "):
            raise ValueError("Talos returned an invalid fixture etcd credential")
        data[filename] = base64.b64encode(pem).decode("ascii")
    secret = {"apiVersion": "v1", "kind": "Secret", "type": "Opaque",
              "metadata": {"name": "etcd-benchmark-client", "namespace": NAMESPACE}, "data": data}
    subprocess.run([*kubectl, "apply", "--server-side", "--field-manager=talos-benchmark", "-f", "-"],
                   input=json.dumps(secret), text=True, capture_output=True, check=True, timeout=30)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--context", required=True, help="dedicated e2e kubectl context")
    args = parser.parse_args()
    if not (talosconfig := os.environ.get("TALOSCONFIG")):
        parser.error("Set TALOSCONFIG to the disposable fixture's private Talos client configuration")
    try:
        prepare(args.context, talosconfig)
    except ValueError as exc:
        sys.exit(str(exc))
    except (OSError, KeyError, subprocess.SubprocessError) as exc:
        sys.exit(f"Could not prepare the fixture etcd client identity ({type(exc).__name__})")
