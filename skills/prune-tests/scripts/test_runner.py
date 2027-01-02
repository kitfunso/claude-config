"""Self-check for runner._wait: run `python -m pytest test_runner.py` in scripts/."""
import subprocess
import sys

from runner import _wait


def test_a_run_that_grows_past_the_memory_cap_stops_as_timed_out():
    grow = "import time\nx = []\nwhile True:\n    x.append(bytearray(20_000_000)); time.sleep(0.01)"
    proc = subprocess.Popen([sys.executable, "-c", grow])
    assert _wait(proc, timeout=60, cap=300 * 2**20) == (-1, True)
    assert proc.poll() is not None


def test_a_run_inside_its_limits_returns_its_exit_code():
    proc = subprocess.Popen([sys.executable, "-c", "raise SystemExit(3)"])
    assert _wait(proc, timeout=60) == (3, False)


def test_a_run_past_its_timeout_stops_as_timed_out():
    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    assert _wait(proc, timeout=1.5) == (-1, True)
