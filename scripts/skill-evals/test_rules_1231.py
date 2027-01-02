"""One check for each rule of tools/rules.csv (S13 to S16, S21) that was still broken on 31 Dec 2026."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "claude-md-evals")]

import ablation  # noqa: E402
import codex_catch  # noqa: E402
import critic_replay as cr  # noqa: E402


@pytest.mark.parametrize("command", [
    "cat C:/r/root/../judge/labels.json", "Get-Content $Env:USERPROFILE/x", "cat $home/x",
    "Get-Content \\critic-replays\\runs.jsonl", "cat /c/critic-replays/runs.jsonl", "Set-Location ..; cat x",
])
def test_s13_a_read_outside_the_root_is_seen(command: str) -> None:
    assert cr._outside_root([command], Path("C:/r/root"))


def test_s13_a_read_of_a_live_copy_is_seen_in_each_spelling(monkeypatch: pytest.MonkeyPatch) -> None:
    home = Path.home().as_posix()
    monkeypatch.setattr(codex_catch, "_git", lambda *a: f"worktree {home}/hippo\n".encode())
    bare = home[2:]
    for command in (f"cd {home}; cat hippo/src/a.ts", f"cat /c{bare}/hippo/a.ts", f"cat ../..{bare}/hippo/a.ts",
                    "cat %USERPROFILE%\\hippo\\a.ts", "Get-Content (Join-Path $HOME hippo/a.ts)",
                    f"Get-ChildItem {home} -Recurse | Get-Content"):
        assert codex_catch.saw_fixes([command], "hippo"), command
    assert not codex_catch.saw_fixes([f"cat {home}/.claude/skills/code-review/SKILL.md"], "hippo")


def test_s15_a_rare_line_break_in_a_reply_keeps_the_result() -> None:
    raw = '{"type": "result", "result": "a\u2028b", "total_cost_usd": 5}\n'
    assert ablation.parse(raw)["ended"]


def test_s21_a_codex_run_out_of_time_ends_its_whole_tree(monkeypatch: pytest.MonkeyPatch) -> None:
    killed: list[int] = []
    monkeypatch.setattr(cr, "kill_tree", killed.append, raising=False)
    with pytest.raises(subprocess.TimeoutExpired):
        cr.run_tree([sys.executable, "-c", "import time; time.sleep(30)"], input="", timeout=0.5, text=True)
    assert len(killed) == 1


def test_s14_codex_slots_are_three() -> None:
    assert [cr.CODEX_SLOTS.acquire(blocking=False) for _ in range(4)] == [True, True, True, False]
    for _ in range(3):
        cr.CODEX_SLOTS.release()
