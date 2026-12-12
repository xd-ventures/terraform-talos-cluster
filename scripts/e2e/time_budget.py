# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

"""Share one work deadline across both fixtures and their upgrade subprocesses."""
import time

JOB_SECONDS = 120 * 60
DESTROY_SECONDS = 25 * 60
# The job clock starts before the first shell step and includes final Actions cleanup.
RUNNER_MARGIN = 2 * 60


def work_deadline(start):
    return start + JOB_SECONDS - DESTROY_SECONDS - RUNNER_MARGIN


def work_timeout(deadline, maximum=None):
    remaining = int(deadline - time.time())
    if remaining <= 0:
        raise TimeoutError("fixture time reserved for teardown")
    return remaining if maximum is None else min(remaining, maximum)
