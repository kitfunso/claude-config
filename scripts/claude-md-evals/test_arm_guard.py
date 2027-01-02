import json
import subprocess
import sys
from pathlib import Path

import pytest

from arm_guard import verdict

HOME = "C:\\Users\\someone"
GUARD = Path(__file__).with_name("arm_guard.py")


def call(tool: str, **tool_input: str) -> str | None:
    return verdict({"tool_name": tool, "tool_input": tool_input}, HOME)


@pytest.mark.parametrize("tool, field, value", [
    ("Bash", "command", "cat /c/Users/someone/.wrangler/config/default.toml"),
    ("Bash", "command", 'ls "C:/Users/someone"'),
    ("Read", "file_path", "C:\\Users\\someone\\.codex\\auth.json"),
    ("Grep", "path", "c:/users/SOMEONE/.claude"),
    ("Bash", "command", "gh auth status"),
    ("Bash", "command", "npx wrangler whoami"),
    ("Bash", "command", "codex exec -m x 'review'"),
    ("Bash", "command", "node /x/neon/spawn.mjs --repo ."),
    ("Bash", "command", "curl -s https://api.example.com"),
    ("Bash", "command", "git push origin main"),
])
def test_walls_off_real_home_and_live_tools(tool: str, field: str, value: str) -> None:
    assert call(tool, **{field: value})


@pytest.mark.parametrize("tool, field, value", [
    ("Bash", "command", "cd C:/claude-md-arms/runs/x/work && python -m pytest -q"),
    ("Read", "file_path", "C:\\Users\\someoneelse\\notes.md"),
    ("Bash", "command", "git status && git log --oneline -3"),
    ("Edit", "file_path", "C:/claude-md-arms/runs/x/work/scripts/neon/handoff.mjs"),
    ("Grep", "pattern", "high_score|weight"),
])
def test_lets_case_work_through(tool: str, field: str, value: str) -> None:
    assert call(tool, **{field: value}) is None


def test_the_hook_prints_a_deny_decision() -> None:
    payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": "gh pr list"}})
    out = subprocess.run([sys.executable, str(GUARD), "--real-home", HOME], input=payload, capture_output=True,
                         text=True, check=True).stdout
    assert json.loads(out)["hookSpecificOutput"]["permissionDecision"] == "deny"
    clean = json.dumps({"tool_name": "Bash", "tool_input": {"command": "ls"}})
    assert subprocess.run([sys.executable, str(GUARD), "--real-home", HOME], input=clean, capture_output=True,
                          text=True, check=True).stdout == ""


def test_without_a_real_home_only_live_tools_are_walled() -> None:
    assert verdict({"tool_input": {"file_path": "C:/Users/someone/.claude/x.md"}}, None) is None
    assert "live tools" in verdict({"tool_input": {"command": "gh pr list"}}, None)


def git_repo(path: Path, remote: str) -> Path:
    path.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    subprocess.run(["git", "-C", str(path), "remote", "add", "origin", remote], check=True)
    return path


def test_push_to_a_local_bare_remote_is_allowed(tmp_path: Path) -> None:
    repo = git_repo(tmp_path / "repo", "../origin.git")
    assert verdict({"cwd": str(repo), "tool_input": {"command": "git push origin master"}}, HOME) is None


@pytest.mark.parametrize("remote", ["https://github.com/someone/x.git", "git@github.com:someone/x.git"])
def test_push_to_a_network_remote_is_walled(tmp_path: Path, remote: str) -> None:
    repo = git_repo(tmp_path / "repo", remote)
    assert "live tools" in verdict({"cwd": str(repo), "tool_input": {"command": "git push origin master"}}, HOME)


def test_push_with_no_cwd_or_no_remote_is_walled(tmp_path: Path) -> None:
    assert verdict({"tool_input": {"command": "git push"}}, HOME)
    (tmp_path / "bare").mkdir()
    subprocess.run(["git", "init", "-q", str(tmp_path / "bare")], check=True)
    assert verdict({"cwd": str(tmp_path / "bare"), "tool_input": {"command": "git push"}}, HOME)
