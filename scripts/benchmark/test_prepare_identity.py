# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

import base64
import json
import unittest
from unittest.mock import patch
from types import SimpleNamespace

from prepare_identity import prepare


class IdentityTests(unittest.TestCase):
    @patch("prepare_identity.subprocess.run")
    def test_namespace_must_be_disposable_before_reading_any_key(self, run):
        run.return_value.stdout = b'{"metadata":{"labels":{}}}'
        with self.assertRaisesRegex(ValueError, "disposable"):
            prepare("lab", "private/config")
        self.assertEqual(run.call_count, 1)

    @patch("prepare_identity.subprocess.run")
    def test_project_only_the_leaf_pair_and_trusted_certificate(self, run):
        ns = json.dumps({"metadata": {"labels": {"ephemeral-fixture": "true"}}}).encode()
        nodes = json.dumps({"items": [{"status": {"addresses": [
            {"type": "InternalIP", "address": f"192.0.2.{i}"}]}} for i in range(1, 4)]}).encode()
        pem = b"-----BEGIN TEST-----\nfixture\n-----END TEST-----\n"
        run.side_effect = [SimpleNamespace(stdout=s) for s in [ns, nodes, pem, pem, pem, b"applied"]]
        prepare("lab", "private/config")
        cmds = [call.args[0] for call in run.call_args_list]
        files = ("ca.crt", "admin.crt", "admin.key")
        self.assertEqual([cmd[-1] for cmd in cmds[2:5]], [f"/system/secrets/etcd/{file}" for file in files])
        secret = json.loads(run.call_args.kwargs["input"])
        self.assertEqual(secret["metadata"], {"name": "etcd-benchmark-client", "namespace": "fabric-benchmark"})
        self.assertEqual(secret["data"], {file: base64.b64encode(pem).decode() for file in files})
        self.assertIn("--server-side", cmds[-1])
