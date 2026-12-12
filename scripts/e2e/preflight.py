# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

"""Check the selected protected environment before making read-only API calls."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

from sweep import SweepFailure, money


COMMON = {
    "OS_AUTH_URL", "OS_REGION_NAME", "OVH_ENDPOINT", "OVH_APPLICATION_KEY",
    "OVH_APPLICATION_SECRET", "OVH_CONSUMER_KEY", "AWS_ACCESS_KEY_ID",
    "AWS_SECRET_ACCESS_KEY", "AWS_REGION", "AWS_ENDPOINT_URL_S3", "E2E_STATE_BUCKET",
    "E2E_BUDGET_LIMIT", "E2E_BUDGET_CURRENCY", "TAILSCALE_OAUTH_CLIENT_ID",
    "TAILSCALE_OAUTH_CLIENT_SECRET",
}
REQUIRED = {
    "e2e": COMMON | {
        "OS_PROJECT_ID", "OS_USERNAME", "OS_PASSWORD", "OS_USER_DOMAIN_NAME",
        "TF_VAR_tailnet_dns_label", "TAILSCALE_CI_CLIENT_ID", "TAILSCALE_CI_CLIENT_SECRET",
    },
    "e2e-cleanup": COMMON | {
        "OS_AUTH_TYPE", "E2E_PROJECT_ID", "OS_APPLICATION_CREDENTIAL_ID", "OS_APPLICATION_CREDENTIAL_SECRET",
    },
}


def preflight(environment):
    secret_names = {"E2E_PROJECT_ID": "OS_PROJECT_ID", "TF_VAR_tailnet_dns_label": "TAILNET_DNS_LABEL"}
    errors = [f"Missing {secret_names.get(key, key)}" for key in sorted(REQUIRED[environment])
              if not os.environ.get(key, "").strip()]
    if os.environ.get("E2E_BUDGET_LIMIT", "").strip():
        try:
            money(os.environ["E2E_BUDGET_LIMIT"], budget=True)
        except SweepFailure as exc:
            errors.append(str(exc))
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1
    # The sweeper CLI redacts SDK diagnostics and defaults to inventory only.
    return subprocess.call([sys.executable, str(Path(__file__).with_name("sweep.py"))])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("environment", choices=REQUIRED)
    sys.exit(preflight(parser.parse_args().environment))
