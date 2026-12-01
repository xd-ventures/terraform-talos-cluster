# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

import unittest

from etcd_health import consensus

HEADER = "NODE   MEMBER   DB SIZE   IN USE   LEADER   RAFT INDEX   RAFT TERM   RAFT APPLIED INDEX   LEARNER   PROTOCOL   STORAGE   ERRORS\n"


def fixture(leaders):
    rows = [f"node   {member}   8 MB   7 MB (90%)   {leader}   23   1   23   false   3.6   3.6"
            for member, leader in zip(["a", "b", "c"], leaders)]
    return HEADER + "\n".join(rows)


class TestLeaderGate(unittest.TestCase):
    def test_members_agree(self):
        self.assertEqual(consensus(fixture(["a", "a", "a"])), (set("abc"), {"a"}, {"1"}))

    def test_splits_and_learner_fail(self):
        for text in [fixture(["a", "b", "c"]), fixture(["a", "a", "a"]).replace("false", "true", 1)]:
            with self.assertRaises(ValueError):
                consensus(text)
