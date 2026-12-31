# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class NetemCleanup(unittest.TestCase):
    def setUp(self):
        with tempfile.NamedTemporaryFile(dir="/tmp", prefix="netem-", delete=False) as marker:
            marker.write(b"generation\n")
        self.state = Path(marker.name)
        self.iface = self.state.name.removeprefix("netem-")
        self.addCleanup(self.state.unlink, missing_ok=True)
        self.addCleanup(Path(marker.name + ".lock").unlink, missing_ok=True)

    def stop(self, listing, show_status=0, delete_status=0):
        # Stub the host commands so tests never touch real network interfaces.
        with tempfile.TemporaryDirectory() as tmp:
            commands = Path(tmp) / "commands.bash"
            commands.write_text("""
flock() { :; }
tc() {
    if [[ "$2" == show ]]; then
        echo "$LISTING"
        return "$SHOW_STATUS"
    fi
    echo "$*"
    return "$DELETE_STATUS"
}
""")
            env = dict(os.environ, BASH_ENV=str(commands), LISTING=listing,
                       SHOW_STATUS=str(show_status), DELETE_STATUS=str(delete_status))
            return subprocess.run(["bash", Path(__file__).with_name("netem.sh"), "stop", self.iface],
                                  env=env, text=True, capture_output=True, timeout=5)

    def test_partial_listing_preserves_state_for_retry(self):
        listing = "qdisc netem 7b1: root"
        failed = self.stop(listing, show_status=2)
        self.assertNotEqual(failed.returncode, 0)
        self.assertEqual(failed.stdout, "")
        self.assertEqual(self.state.read_text(), "generation\n")

        retried = self.stop(listing + "\nqdisc ingress ffff: parent ffff:fff1")
        self.assertEqual(retried.returncode, 0, retried.stderr)
        self.assertEqual(retried.stdout, f"qdisc del dev {self.iface} root handle 7b1:\n")
        self.assertFalse(self.state.exists())

    def test_foreign_root_is_untouched(self):
        result = self.stop("qdisc fq_codel 1: root\nqdisc netem 7b1: parent 1:1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertFalse(self.state.exists())

    def test_delete_failure_preserves_state(self):
        result = self.stop("qdisc netem 7b1: root", delete_status=2)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.state.read_text(), "generation\n")
