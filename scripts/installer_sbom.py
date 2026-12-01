# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

"""Generate release inventories for both native Cilium installer images."""

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit


def default_image(directory):
    # Evaluate the real variable declarations without downloading cluster providers.
    with tempfile.TemporaryDirectory() as work:
        shutil.copyfile(directory / "variables.tf", Path(work) / "variables.tf")
        result = subprocess.run(
            ["tofu", f"-chdir={work}", "console"],
            input="var.cilium_cli_image\n", stdout=subprocess.PIPE, text=True, check=True,
        )
    return json.loads(result.stdout)


def verify_sbom(path, image, architecture):
    sbom = json.loads(path.read_text())
    root = sbom["metadata"]["component"]
    purl = urlsplit(root["purl"])
    digest = image.rsplit("@", 1)[-1]
    if root["name"] != image or unquote(purl.path.rpartition("@")[2]) != digest:
        raise ValueError(f"{path} does not identify the configured installer digest")
    if parse_qs(purl.query).get("arch") != [architecture]:
        raise ValueError(f"{path} does not identify {image} on {architecture}")
    components = sbom.get("components", [])
    binaries = {Path(c["name"]).name for c in components if c["type"] == "application"}
    go_packages = {c["name"] for c in components if c.get("purl", "").startswith("pkg:golang/")}
    if not {"cilium", "kubectl"} <= binaries:
        raise ValueError(f"{path} is missing an installer binary")
    if not {"github.com/cilium/cilium-cli", "k8s.io/kubectl"} <= go_packages:
        raise ValueError(f"{path} is missing a Go module inventory")
    print(f"{architecture}: {len(components)} components from {image}", flush=True)


def main():
    directory = Path(__file__).resolve().parents[1]
    output = Path(sys.argv[1])
    output.mkdir(exist_ok=True, parents=True)
    image = default_image(directory)
    if image != default_image(directory / "modules/talos-core"):
        raise ValueError("root and talos-core installer defaults differ")
    if not re.fullmatch(r"[\w./-]+:[\w.-]+@sha256:[a-f0-9]{64}", image):
        raise ValueError("installer default must pin a tagged OCI index by digest")
    for arch in ("amd64", "arm64"):
        path = output / f"cilium-installer-linux-{arch}.cdx.json"
        subprocess.run(
            ["trivy", "image", "--image-src", "remote", "--platform", f"linux/{arch}",
             "--format", "cyclonedx", "--output", str(path), image], check=True,
        )
        verify_sbom(path, image, arch)


if __name__ == "__main__":
    main()
