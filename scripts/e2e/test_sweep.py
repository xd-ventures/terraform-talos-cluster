# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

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
        api.list_devices.return_value = [
            dict(base, id="old"), dict(base, id="new", hostname=RECENT + "-cp2"),
            dict(base, id="live", connectedToControl=True), dict(base, id="other", tags=["tag:prod"]),
        ]
        api._parse_last_seen.return_value = datetime.fromtimestamp(0, tz=timezone.utc)
        self.assertEqual(sweep.sweep_devices(api, CUTOFF, True), 3)
        api.delete_device.assert_called_once_with(api.get_oauth_token.return_value, "old")
