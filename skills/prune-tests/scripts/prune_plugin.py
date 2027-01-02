"""pytest plugin for prune-tests: per-test coverage contexts and a JSON-lines test log.
Load with `-p prune_plugin` and this folder on PYTHONPATH; PRUNE_LOG names the log."""
import json
import os

import coverage
import pytest

# under xdist the main process gets every worker's reports, so workers write nothing (no torn lines)
_LOG = None if os.environ.get("PYTEST_XDIST_WORKER") else os.environ.get("PRUNE_LOG")


def _write(row: dict) -> None:
    with open(_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_protocol(item, nextitem):
    cov = coverage.Coverage.current()
    if cov:
        cov.switch_context(item.nodeid)
    yield
    if cov:
        cov.switch_context("")


def pytest_runtest_logreport(report):
    if _LOG:
        _write({"id": report.nodeid, "when": report.when,
                "outcome": report.outcome, "s": report.duration})


def pytest_collection_finish(session):
    # PRUNE_CASES: each parametrized case's place in its tables, so cut.py can drop single cases
    path = os.environ.get("PRUNE_CASES")
    if path:
        with open(path, "w", encoding="utf-8") as f:
            json.dump({i.nodeid: dict(i.callspec.indices) for i in session.items if hasattr(i, "callspec")}, f)


def pytest_collectreport(report):
    # A mutant that breaks a test module's import shows up here, not in runtest.
    if _LOG and report.failed:
        _write({"id": report.nodeid, "when": "collect", "outcome": "failed", "s": 0.0})
