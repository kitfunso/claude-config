"""Tests for the ci_wait Stop hook. Run: python -m pytest scripts/hooks/test/test_ci_wait.py -q -p no:cacheprovider"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

HOOKS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HOOKS))

import ci_wait as hook  # noqa: E402

WATCHER = {"id": "b1", "type": "shell", "status": "running", "description": "Watch PR 133", "command": "gh pr checks 133"}
DEV_SERVER = {"id": "b2", "type": "shell", "status": "running", "description": "Dev server", "command": "npm run dev"}
CRON = {"id": "c1", "schedule": "*/10 * * * *", "recurring": True, "prompt": "Check CI on #133"}


def stop(tmp_path: Path, reply: str, command: str, minutes_ago: int, **lists: list) -> str:
    at = (datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)).isoformat().replace("+00:00", "Z")
    row = {"type": "assistant", "timestamp": at,
           "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": command}}]}}
    path = tmp_path / "session.jsonl"
    untimed = {"type": "api-request-blob", "message": row["message"]}  # real logs repeat messages with no time
    path.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in (row, untimed)), encoding="utf-8")
    payload = {"session_id": "s1", "transcript_path": str(path), "stop_hook_active": True,
               "last_assistant_message": reply, "background_tasks": [], "session_crons": [], **lists}
    done = subprocess.run([sys.executable, str(HOOKS / "ci_wait.py")], input=json.dumps(payload).encode(),
                          capture_output=True, timeout=30, env={**os.environ, "CLAUDE_CI_WAIT": "", "CLAUDE_CONFIG_DIR": str(tmp_path)})
    assert done.returncode == 0 and not done.stderr, done.stderr
    return json.loads(done.stdout)["reason"] if done.stdout else ""


@pytest.mark.parametrize(("command", "minutes_ago", "lists", "fault"), [
    ("gh pr checks 133", 0, {}, "no live watcher"),
    ("gh pr checks 133", 0, {"background_tasks": [DEV_SERVER]}, "no live watcher"),
    ("gh pr checks 133", 41, {"background_tasks": [WATCHER]}, "no CI command ran"),
    ("git status", 0, {"session_crons": [CRON]}, "no CI command ran"),
    ("gh pr checks 133", 0, {"background_tasks": [WATCHER]}, ""),
    ("gh pr checks 133", 0, {"session_crons": [CRON]}, ""),
])
def test_a_pending_reply_needs_a_fresh_check_and_a_live_watcher(tmp_path, command, minutes_ago, lists, fault) -> None:
    reason = stop(tmp_path, "Both PRs are still in CI. I have not restarted the watcher.", command, minutes_ago, **lists)
    assert (fault in reason) if fault else reason == ""


@pytest.mark.parametrize("reply", [
    "Both PRs are testing on this PC.", "#133 is green, CI still running on the other.", "Once CI passes I merge it.",
    "State: working on CI for #134, next check at 23:50", "The lander is still running.", "Its checks are running.",
    "Waiting on CI.", "As soon as #133 merges I deploy.",
])
def test_pending_wordings_are_caught(reply: str) -> None:
    assert hook.pending(reply)


@pytest.mark.parametrize("reply", [
    "#133 merged at 21:14 with both checks green.", "CI was not running for 3 hours.", "Nothing is running in CI.",
    "The lander runs the tests on this PC.", "Both benchmarks are still running.", "PR #105 is waiting on Piotr.",
    "The hook greps for `CI is running`.",
])
def test_settled_or_unrelated_wordings_pass(reply: str) -> None:
    assert hook.pending(reply) == ""
