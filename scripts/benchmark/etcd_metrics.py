# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

"""Evaluate a load window from two etcd Prometheus text-format scrapes."""

import math
import re

from observations import BenchmarkError

HISTOGRAMS = {
    "etcd_disk_wal_fsync_duration_seconds": 0.010,
    "etcd_disk_backend_commit_duration_seconds": 0.025,
    "etcd_network_peer_round_trip_time_seconds": 0.050,
}
COUNTERS = ("etcd_server_leader_changes_seen_total", "etcd_server_proposals_failed_total")


def parse(raw):
    floats = {}
    buckets = {name: {} for name in HISTOGRAMS}
    for line in raw.splitlines():
        if not line or line.startswith("#"):
            continue
        key, value, *_ = line.split()
        name, _, labels = key.partition("{")
        if name in COUNTERS or name == "process_start_time_seconds":
            floats[name] = float(value)
        elif name.endswith("_bucket") and name[:-7] in buckets:
            labels = dict(re.findall(r'(\w+)="([^"]*)"', labels))
            bound = float(labels.pop("le"))
            series = tuple(sorted(labels.items()))
            buckets[name[:-7]].setdefault(series, {})[bound] = float(value)
    return floats, buckets


def p99(before, after):
    """Interpolate cumulative bucket deltas as for Prometheus classic histograms."""
    if before.keys() != after.keys() or math.inf not in after:
        raise BenchmarkError("Histogram bucket schema changed or lacks +Inf")
    total = after[math.inf] - before[math.inf]
    if total < 1:
        raise BenchmarkError("No observations during the load window")
    lower = previous = 0.0
    result = None
    for upper in sorted(after):
        count = after[upper] - before[upper]
        if not math.isfinite(count) or count < previous:
            raise BenchmarkError("Histogram reset or inconsistent cumulative buckets")
        if result is None and count >= total * 0.99:
            if math.isinf(upper):
                raise BenchmarkError("p99 exceeds the largest finite bucket")
            result = lower + (upper - lower) * (total * 0.99 - previous) / (count - previous)
        lower, previous = upper, count
    return result


def evaluate(before, after):
    start, first = parse(before)
    end, last = parse(after)
    if start["process_start_time_seconds"] != end["process_start_time_seconds"]:
        raise BenchmarkError("etcd restarted during the benchmark")
    changes = end[COUNTERS[0]] - start[COUNTERS[0]]
    failed = end[COUNTERS[1]]
    report = {"leader_changes": changes, "failed_proposals_total": failed}
    passed = changes == 0 and failed == 0
    for name, threshold in HISTOGRAMS.items():
        expected = 2 if name.startswith("etcd_network") else 1
        if first[name].keys() != last[name].keys() or len(last[name]) != expected:
            raise BenchmarkError(f"{name} requires {expected} stable series on each member")
        worst = max(p99(first[name][s], h) for s, h in last[name].items())
        report[name + "_worst_p99_ms"] = worst * 1000
        passed = passed and worst < threshold
    return {**report, "passed": passed}
