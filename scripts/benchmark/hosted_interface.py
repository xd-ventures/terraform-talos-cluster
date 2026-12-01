#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki
"""Identify the single peer interface on the disposable bridge fixture."""

import ipaddress
import json
import re
import subprocess
import sys

from run import Fixture


def peer_interface(fixture):
    pods = json.loads(fixture.call("get", "pods", "-l", "app=etcd-benchmark", "-o", "json"))["items"]
    addresses = {pod["metadata"]["name"]: str(ipaddress.ip_address(pod["status"]["hostIP"])) for pod in pods}
    if set(addresses) != set(fixture.pods) or len(set(addresses.values())) != 3:
        raise ValueError("expected three distinct fixture host addresses")
    devices = set()
    for source in fixture.pods:
        for destination, address in addresses.items():
            if source != destination:
                route = json.loads(fixture.execute(source, "ip", "-j", "route", "get", address))
                devices.add(route[0]["dev"])
    if len(devices) != 1:
        raise ValueError("hosted peer paths use different interfaces")
    device = devices.pop()
    if not re.fullmatch(r"[a-zA-Z0-9_.-]{1,15}", device) or device == "lo":
        raise ValueError("expected a host network interface")
    return device


if __name__ == "__main__":
    try:
        print(peer_interface(Fixture(sys.argv[1])))
    except (ValueError, KeyError, IndexError, OSError, subprocess.SubprocessError) as error:
        sys.exit(f"Could not identify all six hosted peer routes ({type(error).__name__})")
