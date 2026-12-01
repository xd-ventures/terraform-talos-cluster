# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

"""Run the real rolling-upgrade entry point against a stateful Talos CLI stand-in."""
from contextlib import redirect_stdout
import importlib.util
import io
import json
from pathlib import Path
import subprocess
from threading import Barrier, Lock
import unittest
from unittest.mock import patch


path = Path(__file__).resolve().parents[1] / "modules/talos-core/scripts/rolling_upgrade.py"
spec = importlib.util.spec_from_file_location("rolling_upgrade", path)
rolling = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rolling)


class RollingUpgrade(unittest.TestCase):
    def run_rollout(self, *, abort=False):
        nodes = {k: {"role": "controlplane" if k.startswith("cp") else "worker",
                     "address": k, "version": "v1.13.5", "schematic": k + "-target"}
                 for k in ("cp1", "cp2", "cp3", "w1", "w2", "w3")}
        before = {key: "previous-schematic" for key in nodes}
        before["cp3"] = nodes["cp3"]["schematic"]  # An already matched class stays up.
        events = []
        rendezvous = Barrier(2, timeout=3)
        lock = Lock()

        def run(cmd, **kwargs):
            node = cmd[cmd.index("--nodes") + 1]
            args = cmd[cmd.index("--endpoints") + 2:]
            self.assertTrue(kwargs["capture_output"])
            self.assertTrue(kwargs["check"])
            self.assertEqual(kwargs["timeout"], 135)
            result = ""
            if args[0] == "version":
                result = "Client:\nTalos v1.13.5\nServer:\n NODE: fixture\n Tag: v1.13.5\n"
            elif args[:2] == ["get", "extensions"]:
                result = "schematic " + before[node]
            elif args[0] == "upgrade":
                self.assertIn("--stage", args)
                self.assertIn("--preserve", args)
                self.assertEqual(args[args.index("--image") + 1],
                                 f"factory.talos.dev/installer/{node}-target:v1.13.5")
                with lock:
                    events.append(node)
                if node in ("w1", "w2"):
                    rendezvous.wait()
                before[node] = nodes[node]["schematic"]
            elif args[0] == "health":
                self.assertEqual(args[args.index("--control-plane-nodes") + 1], "cp1,cp2,cp3")
                events.append("health")
                if abort and "cp1" in events:
                    raise subprocess.CalledProcessError(1, cmd)
            else:
                self.fail(f"Unexpected subcommand {args[0]}")
            return subprocess.CompletedProcess(cmd, 0, stdout=result)

        transcript = io.StringIO()
        env = {"UPGRADE_NODES": json.dumps(nodes), "NODE_TIMEOUT_MINUTES": "2"}
        with patch.dict("os.environ", env), patch.object(rolling.subprocess, "run", run), redirect_stdout(transcript):
            if abort:
                with self.assertRaises(subprocess.CalledProcessError):
                    rolling.main()
            else:
                rolling.main()
                rolling.main()  # A retry checks the state and skips every member.
        return events, transcript.getvalue()

    def test_schematic_only_rollout_and_retry(self):
        events, tap = self.run_rollout()
        self.assertEqual(set(events[1:3]), {"w1", "w2"})
        self.assertLess(events.index("w3"), events.index("cp1"))
        self.assertIn("health", events[events.index("cp1") + 1:events.index("cp2")])
        self.assertNotIn("cp3", events)
        self.assertIn("ok 5 - control plane rejoined with healthy etcd", tap)
        self.assertIn("1..0 # SKIP all nodes already match", tap)

    def test_stops_before_next_control_plane_on_health_failure(self):
        events, tap = self.run_rollout(abort=True)
        self.assertIn("cp1", events)
        self.assertNotIn("cp2", events)
        self.assertIn("not ok", tap)


if __name__ == "__main__":
    unittest.main()
