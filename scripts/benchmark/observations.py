# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

"""Collect independent benchmark observations without publishing fixture identities."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import subprocess
from threading import Event


class BenchmarkError(ValueError):
    """A diagnostic constructed from public benchmark information."""


class ObservationError(Exception):
    def __init__(self, diagnostic):
        super().__init__(diagnostic["operation"])
        self.diagnostic = diagnostic


def capture(function, *args):
    """Return a value or a public failure. Subprocess messages can contain credentials."""
    try:
        return function(*args), None
    except subprocess.TimeoutExpired:
        return None, {"reason": "timeout"}
    except subprocess.CalledProcessError as exc:
        # curl uses 28 and the fixture's timeout command uses 124.
        reason = "timeout" if exc.returncode in (28, 124) else "command_failed"
        return None, {"reason": reason, "exit_code": exc.returncode}
    except BenchmarkError as exc:
        return None, {"reason": "invalid_observation", "detail": str(exc)}
    except (ValueError, KeyError, IndexError, TypeError):
        return None, {"reason": "invalid_response"}
    except OSError:
        return None, {"reason": "io_error"}


def required(function, *args, operation, stage, member):
    value, failure = capture(function, *args)
    if failure:
        raise ObservationError({"operation": operation, "stage": stage, "member": member, **failure})
    return value


@contextmanager
def sample_throughout_load(observe, interval, operation=None, load_active=None):
    """Schedule boundary and periodic samples. Directional observers also return per-pair results."""
    report = {"directions": 6, "sample_rounds": 0}
    if operation is not None:
        report.update(attempted=0, successful=0, failures=[], passed=False)
    stop = Event()

    def sample(stage):
        outcomes = observe()
        report["sample_rounds"] += 1
        if operation is None:  # Callbacks collecting their own evidence use just the round count.
            return
        for source, target, failure in outcomes:
            report["attempted"] += 1
            if failure is None:
                report["successful"] += 1
            else:
                report["failures"].append({"operation": operation, "stage": stage,
                                           "round": report["sample_rounds"], "source": source,
                                           "target": target, **failure})

    def during_load():
        while not stop.wait(interval):
            if load_active is None or load_active.is_set():
                sample("during_load")

    sample("before_load")
    with ThreadPoolExecutor(max_workers=1) as pool:
        ongoing = pool.submit(during_load)
        try:
            yield report
        finally:
            stop.set()
            ongoing.result()
            sample("after_load")
            if operation is not None:
                report["passed"] = (report["sample_rounds"] >= 3 and not report["failures"] and
                                    report["successful"] == report["sample_rounds"] * report["directions"])
