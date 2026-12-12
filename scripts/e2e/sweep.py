#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

"""Find expired fixtures in the isolated e2e project, tailnet and bucket."""
import argparse
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import importlib.util
import os
from pathlib import Path
import re
import sys
import time

# Only the paid runner creates IDs of this form. Require its second ownership
# tag as well when selecting cloud resources.
FIXTURE = re.compile(r"e2e-([0-9]{10})-[0-9a-f]{8}")
DEVICE = re.compile(r"(e2e-[0-9]{10}-[0-9a-f]{8})-(?:cp|w)[0-9]+(?:-[0-9]+)?")
CLEANUP = Path(__file__).resolve().parents[2] / "modules/talos-core/scripts/tailscale-device-cleanup.py"


class SweepFailure(RuntimeError):
    """Fixed-text diagnostic safe for public CI logs."""


def money(raw, *, budget=False):
    diagnostic = "invalid e2e budget limit" if budget else "invalid billed amount"
    text = str(raw).strip()
    # Decimal alone accepts misplaced underscores, including "1__00".
    if "_" in text:
        raise SweepFailure(diagnostic)
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise SweepFailure(diagnostic) from None
    if not value.is_finite() or value < 0 or (budget and value.is_zero()):
        raise SweepFailure(diagnostic)
    return value


def expired(fixture, cutoff):
    match = FIXTURE.fullmatch(fixture)
    return bool(match and int(match.group(1)) < cutoff)


def owned(resource, project_id, cutoff):
    tags = resource.tags or []
    fixtures = [tag for tag in tags if FIXTURE.fullmatch(tag)]
    owner = getattr(resource, "project_id", None) or getattr(resource, "owner", None)
    return owner == project_id and "talos-e2e" in tags and len(fixtures) == 1 and expired(fixtures[0], cutoff)


def sweep_cloud(conn, project_id, cutoff, apply):
    if conn.current_project_id != project_id:
        raise SweepFailure("the OpenStack token belongs to a different project")
    # Delete server dependencies in reverse provisioning order. A failure must
    # leave remote state intact so a later run can resume the cleanup.
    api = conn.network
    kinds = [
        ("instances", conn.compute.servers, conn.compute.delete_server),
        ("ports", api.ports, api.delete_port),
        ("security groups", api.security_groups, api.delete_security_group),
        ("subnets", api.subnets, api.delete_subnet),
        ("networks", api.networks, api.delete_network),
        ("images", conn.image.images, conn.image.delete_image),
    ]
    for kind, inventory, remove in kinds:
        selected = [item for item in inventory() if owned(item, project_id, cutoff)]
        print(f"Expired {kind}: {len(selected)}", flush=True)
        if not apply:
            continue
        if kind == "security groups":
            # Rules in one fixture group may name a sibling group.
            for group in selected:
                for rule in group.security_group_rules:
                    api.delete_security_group_rule(rule["id"])
        for resource in selected:
            remove(resource)
            if kind == "instances":
                conn.compute.wait_for_delete(resource, wait=300)
        if any(owned(item, project_id, cutoff) for item in inventory()):
            raise SweepFailure(f"deletion of expired {kind} has not converged")


def tailnet_api():
    spec = importlib.util.spec_from_file_location("device_cleanup", CLEANUP)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fixture_devices(api, token):
    return [device for device in api.list_devices(token)
            if set(device.get("tags") or []) & {"tag:e2e-cp", "tag:e2e-worker"}]


def sweep_devices(api, cutoff, apply):
    token = api.get_oauth_token(os.environ["TAILSCALE_OAUTH_CLIENT_ID"], os.environ["TAILSCALE_OAUTH_CLIENT_SECRET"])
    tagged = fixture_devices(api, token)
    print(f"Total fixture-tagged devices: {len(tagged)}", flush=True)
    stale = []
    now = datetime.now(timezone.utc)
    for device in tagged:
        match = DEVICE.fullmatch(device.get("hostname", ""))
        if not match or not expired(match.group(1), cutoff):
            continue
        last_seen = api._parse_last_seen(device.get("lastSeen"))
        # A device may stay online while its owner's VM deletion propagates.
        # Let the normal ephemeral expiry, or the next sweep, handle that.
        if device.get("connectedToControl") or last_seen is None or (now - last_seen).total_seconds() < 600:
            continue
        stale.append(device["id"])
    print(f"Expired offline devices: {len(stale)}", flush=True)
    if apply and stale:
        for device_id in stale:
            api.delete_device(token, device_id)
        tagged = fixture_devices(api, token)
        print(f"Remaining fixture-tagged devices: {len(tagged)}", flush=True)
    return len(tagged)


def sweep_state(s3, bucket, region, cutoff, apply):
    # A fixture directory may contain both state and a lock left by a killed
    # runner. Keep its entire prefix if any object was updated recently.
    prefixes = {}
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=f"fixtures/{region}/"):
        for item in page.get("Contents", []):
            parts = item["Key"].split("/")
            if len(parts) == 4 and expired(parts[2], cutoff):
                prefixes.setdefault(parts[2], []).append(item)
    selected = []
    for objects in prefixes.values():
        if all(o["LastModified"].timestamp() < cutoff and
               o["Key"].rsplit("/", 1)[1] in {"terraform.tfstate", "terraform.tfstate.tflock"} for o in objects):
            selected.extend(o["Key"] for o in objects)
    print(f"Expired state and lock objects: {len(selected)}", flush=True)
    if apply:
        for key in selected:
            s3.delete_object(Bucket=bucket, Key=key)


def main(args):
    import boto3
    import openstack
    import ovh

    if args.ttl_hours < 3:
        raise ValueError("TTL must exceed the two-hour runner limit")
    if args.new_devices < 0:
        raise SweepFailure("invalid planned fixture device count")
    cutoff = time.time() - args.ttl_hours * 3600
    project = os.environ.get("E2E_PROJECT_ID") or os.environ["OS_PROJECT_ID"]
    region = os.environ["OS_REGION_NAME"]
    if not re.fullmatch(r"[a-zA-Z0-9-]+", region):
        raise ValueError("invalid fixture region")
    conn = openstack.connect(region_name=region)
    sweep_cloud(conn, project, cutoff, args.apply)

    api = tailnet_api()
    count = sweep_devices(api, cutoff, args.apply)
    s3 = boto3.client("s3", endpoint_url=os.environ["AWS_ENDPOINT_URL_S3"], region_name=os.environ["AWS_REGION"])
    sweep_state(s3, os.environ["E2E_STATE_BUCKET"], region, cutoff, args.apply)

    # OVH's get() decodes JSON numbers as binary floats before we can compare them.
    response = ovh.Client().raw_call("GET", f"/cloud/project/{project}/usage/current")
    if response.status_code != 200:
        raise SweepFailure("e2e billing query failed")
    try:
        price = response.json(parse_float=Decimal)["totalPrice"]
    except (ValueError, KeyError, TypeError, InvalidOperation):
        raise SweepFailure("invalid e2e billing response") from None
    if not isinstance(price, dict):
        raise SweepFailure("invalid e2e billing response")
    currency = os.environ.get("E2E_BUDGET_CURRENCY", "")
    if not currency.strip() or price.get("currencyCode") != currency:
        raise SweepFailure("billing currency does not match the configured budget")
    billed = money(price.get("value"))
    limit = money(os.environ.get("E2E_BUDGET_LIMIT"), budget=True)
    if billed >= limit:
        raise SweepFailure("e2e billing threshold reached")
    if count + args.new_devices > args.max_devices:
        raise SweepFailure("fixture device-count limit exceeded")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="delete expired fixture resources")
    parser.add_argument("--ttl-hours", type=int, default=6)
    parser.add_argument("--max-devices", type=int, default=6)
    parser.add_argument("--new-devices", type=int, default=0,
                        help="include the nodes of an upcoming fixture in the device-count gate")
    args = parser.parse_args()
    try:
        # The reused Tailscale client emits detailed errors on stderr. Provider
        # and SDK diagnostics must remain private on public runners.
        import contextlib
        with open(os.devnull, "w") as private_errors, contextlib.redirect_stderr(private_errors):
            main(args)
    except SweepFailure as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
    except (Exception, SystemExit) as exc:
        print(f"E2E sweep or budget check failed ({type(exc).__name__})", file=sys.stderr)
        sys.exit(1)
