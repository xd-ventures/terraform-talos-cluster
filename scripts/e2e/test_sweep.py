# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

from contextlib import redirect_stdout
from io import StringIO
import json
import os
import sys
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock, patch

import sweep

OLD = "e2e-1700000000-1234abcd"
RECENT = "e2e-1700010000-1234abcd"
CUTOFF = 1700005000


class SweepTests(unittest.TestCase):
    def test_cloud_requires_both_tags_owner_and_age(self):
        def selected(tags, owner="project"):
            return sweep.owned(SimpleNamespace(tags=tags, project_id=owner), "project", CUTOFF)
        self.assertTrue(selected([OLD, "talos-e2e"]))
        for tags in ([OLD], ["talos-e2e"], [RECENT, "talos-e2e"], [OLD, RECENT, "talos-e2e"]):
            self.assertFalse(selected(tags))
        self.assertFalse(selected(["talos-e2e", OLD], "other"))

    def test_state_is_kept_on_new_lock(self):
        def row(name, when):
            return {"Key": f"fixtures/GRA11/{OLD}/{name}",
                    "LastModified": datetime.fromtimestamp(when, tz=timezone.utc)}
        s3 = Mock()
        state = row("terraform.tfstate", CUTOFF - 10)
        lock = row("terraform.tfstate.tflock", CUTOFF + 1)
        s3.get_paginator.return_value.paginate.return_value = [{"Contents": [state, lock]}]
        sweep.sweep_state(s3, "dedicated", "GRA11", CUTOFF, True)
        s3.delete_object.assert_not_called()
        s3.get_paginator.return_value.paginate.return_value = [{"Contents": [state]}]
        sweep.sweep_state(s3, "dedicated", "GRA11", CUTOFF, True)
        s3.delete_object.assert_called_once_with(Bucket="dedicated", Key=state["Key"])

    @patch.dict("os.environ", {"TAILSCALE_OAUTH_CLIENT_ID": "test", "TAILSCALE_OAUTH_CLIENT_SECRET": "test"})
    def test_device_sweep_skips_live_new_and_unrelated(self):
        api = Mock()
        base = dict(hostname=OLD + "-cp1", tags=["tag:e2e-cp"], lastSeen="2023-01-01T00:00:00Z")
        before = [
            dict(base, id="old"), dict(base, id="new", hostname=RECENT + "-cp2"),
            dict(base, id="live", connectedToControl=True), dict(base, id="other", tags=["tag:prod"]),
            dict(base, id="untagged", tags=None),
        ]
        api.list_devices.side_effect = [before, before[1:]]
        api._parse_last_seen.return_value = datetime.fromtimestamp(0, tz=timezone.utc)
        self.assertEqual(sweep.sweep_devices(api, CUTOFF, True), 2)
        self.assertEqual(api.list_devices.call_count, 2)
        api.delete_device.assert_called_once_with(api.get_oauth_token.return_value, "old")


class BudgetGateTests(unittest.TestCase):
    def setUp(self):
        project = "fixture-test"
        self.args = SimpleNamespace(ttl_hours=6, max_devices=6, new_devices=0, apply=False)
        env = {"OS_REGION_NAME": "GRA11", "OS_PROJECT_ID": project, "AWS_REGION": "test",
               "AWS_ENDPOINT_URL_S3": "https://s3.invalid", "E2E_STATE_BUCKET": "fixtures",
               "TAILSCALE_OAUTH_CLIENT_ID": "test", "TAILSCALE_OAUTH_CLIENT_SECRET": "test",
               "E2E_BUDGET_CURRENCY": "EUR", "E2E_BUDGET_LIMIT": "1.00"}
        self.enterContext(patch.dict(os.environ, env, clear=True))
        providers = {name: Mock() for name in ("boto3", "openstack", "ovh")}
        self.enterContext(patch.dict(sys.modules, providers))
        self.cloud = providers["openstack"].connect.return_value
        self.cloud.current_project_id = project
        for inventory in (self.cloud.compute.servers, self.cloud.network.ports, self.cloud.network.security_groups,
                          self.cloud.network.subnets, self.cloud.network.networks, self.cloud.image.images):
            inventory.return_value = []
        self.tailnet = self.enterContext(patch.object(sweep, "tailnet_api")).return_value
        self.tailnet.list_devices.return_value = []
        self.s3 = providers["boto3"].client.return_value
        self.objects = self.s3.get_paginator.return_value.paginate
        self.objects.return_value = []
        self.usage = providers["ovh"].Client.return_value.raw_call
        self.response = self.usage.return_value
        self.response.status_code = 200
        self.response.json.side_effect = lambda **kwargs: json.loads(self.body, **kwargs)
        self.body = '{"totalPrice":{"currencyCode":"EUR","value":0}}'
        self.enterContext(redirect_stdout(StringIO()))

    def blocked(self, message):
        with self.assertRaises(sweep.SweepFailure) as failure:
            sweep.main(self.args)
        self.assertEqual(str(failure.exception), message)

    def test_device_limit_includes_the_planned_fixture(self):
        self.tailnet.list_devices.return_value = [{"tags": ["tag:e2e-cp"]}] * 4
        self.args.new_devices = 1
        sweep.main(self.args)
        self.args.new_devices = 3
        self.blocked("fixture device-count limit exceeded")
        self.tailnet.list_devices.return_value = [{"tags": ["tag:e2e-worker"]}] * 3
        sweep.main(self.args)
        self.args.new_devices = -1
        self.blocked("invalid planned fixture device count")
        self.tailnet.delete_device.assert_not_called()

    def test_alarm_uses_observed_inventory_after_deletions(self):
        self.args.apply = True
        stale = {"hostname": OLD + "-cp1", "tags": ["tag:e2e-cp"], "lastSeen": "old", "id": "stale"}
        live = {"tags": ["tag:e2e-worker"], "connectedToControl": True}
        self.tailnet._parse_last_seen.return_value = datetime.fromtimestamp(0, tz=timezone.utc)
        self.tailnet.list_devices.side_effect = [[stale] + [live] * 6, [live] * 6,
                                                [stale] + [live] * 6, [live] * 7]
        sweep.main(self.args)
        self.blocked("fixture device-count limit exceeded")

    def test_invalid_budget_refuses_creation(self):
        for raw in (None, "", " ", "sensitive-invalid-input", "1__00", "0", "-0", "-1", "NaN", "sNaN", "Infinity", "-Infinity"):
            with self.subTest(raw=raw):
                if raw is None:
                    os.environ.pop("E2E_BUDGET_LIMIT", None)
                else:
                    os.environ["E2E_BUDGET_LIMIT"] = raw
                self.blocked("invalid e2e budget limit")

    def test_invalid_billed_values_refuse_creation(self):
        self.body = '{"totalPrice":{"currencyCode":"EUR"}}'
        self.blocked("invalid billed amount")
        for raw in (None, True, [], "", "sensitive-invalid-input", "1__00", -1, "NaN", "sNaN", "Infinity", "-Infinity"):
            with self.subTest(raw=raw):
                self.body = json.dumps({"totalPrice": {"currencyCode": "EUR", "value": raw}})
                self.blocked("invalid billed amount")
        for self.body in ("invalid private response", "{}", '{"totalPrice":null}'):
            self.blocked("invalid e2e billing response")
        self.response.status_code = 503
        self.blocked("e2e billing query failed")

    def test_exact_decimal_threshold_and_currency(self):
        # Numeric JSON must reach the comparison before binary rounding.
        for amount in ("0", "0.99999999999999999999"):
            self.body = '{"totalPrice":{"currencyCode":"EUR","value":' + amount + '}}'
            sweep.main(self.args)
        for amount in ("1.000", "1.00000000000000000001"):
            self.body = '{"totalPrice":{"currencyCode":"EUR","value":' + amount + '}}'
            self.blocked("e2e billing threshold reached")
        for currency in ("USD", "", None):
            if currency is None:
                del os.environ["E2E_BUDGET_CURRENCY"]
            else:
                os.environ["E2E_BUDGET_CURRENCY"] = currency
            self.blocked("billing currency does not match the configured budget")

    def test_hourly_cleanup_precedes_invalid_budget_rejection(self):
        self.args.apply = True
        os.environ["E2E_BUDGET_LIMIT"] = "NaN"
        instance = SimpleNamespace(project_id="fixture-test", tags=["talos-e2e", OLD])
        self.cloud.compute.servers.side_effect = [[instance], []]
        self.tailnet.list_devices.return_value = [
            {"hostname": OLD + "-cp1", "tags": ["tag:e2e-cp"], "lastSeen": "old", "id": "test"}]
        self.tailnet._parse_last_seen.return_value = datetime.fromtimestamp(0, tz=timezone.utc)
        self.objects.return_value = [{"Contents": [{"Key": f"fixtures/GRA11/{OLD}/terraform.tfstate",
                                                    "LastModified": datetime.fromtimestamp(0, tz=timezone.utc)}]}]
        calls = Mock()
        calls.attach_mock(self.cloud.compute.delete_server, "cloud")
        calls.attach_mock(self.tailnet.delete_device, "device")
        calls.attach_mock(self.s3.delete_object, "state")
        calls.attach_mock(self.usage, "usage")
        self.blocked("invalid e2e budget limit")
        self.assertEqual([name for name, _, _ in calls.mock_calls if "." not in name],
                         ["cloud", "device", "state", "usage"])
        self.usage.assert_called_once_with("GET", "/cloud/project/fixture-test/usage/current")
