# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

"""Share one work deadline across both fixtures and their upgrade subprocesses."""
import os
import signal
import subprocess
import time

JOB_SECONDS = 120 * 60
DESTROY_SECONDS = 25 * 60
INTERRUPT_SECONDS = 45
DRIVER_GRACE = INTERRUPT_SECONDS + 15
# The job clock starts before the first shell step and includes final Actions cleanup.
RUNNER_MARGIN = 2 * 60


def work_deadline(start):
    # A hung matrix can use one grace window for its inner command and one
    # for the driver. Destruction then has its own full timeout and grace.
    shutdown = 2 * DRIVER_GRACE + DESTROY_SECONDS + INTERRUPT_SECONDS
    return start + JOB_SECONDS - shutdown - RUNNER_MARGIN


def work_timeout(deadline, maximum=None):
    remaining = int(deadline - time.time())
    if remaining <= 0:
        raise TimeoutError("fixture time reserved for teardown")
    return remaining if maximum is None else min(remaining, maximum)


def run_with_timeout(argv, *, cwd, timeout, stdout, stderr, env=None, grace=INTERRUPT_SECONDS):
    """Let OpenTofu cancel providers, save partial state and unlock before teardown."""
    with subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                          stdout=stdout, stderr=stderr, text=True, start_new_session=True) as process:
        try:
            out, err = process.communicate(timeout=timeout)
        except (subprocess.TimeoutExpired, KeyboardInterrupt):
            # Signal the CLI first. Its providers must stay alive while it checkpoints.
            try:
                process.send_signal(signal.SIGINT)
                process.communicate(timeout=grace)
            except (subprocess.TimeoutExpired, KeyboardInterrupt):
                # The child has its own process group. Bound unresponsive descendants too.
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait()
            raise
        return subprocess.CompletedProcess(argv, process.returncode, out, err)
