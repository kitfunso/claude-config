"""Replay suite for the global CLAUDE.md: build two config arms, prove each loads its own file, run cases.

Usage:
  python run.py arms [--old 92ac171] [--new a5f7535]
  python run.py arm --name base (--sha SHA | --file PATH)
  python run.py spike
Every command prints one JSON line per result. Arms live in C:/claude-md-arms, outside the home folder.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import winreg
from pathlib import Path

LIVE = Path.home() / ".claude"
ARMS = Path("C:/claude-md-arms")
CLAUDE = str(Path.home() / ".local" / "bin" / "claude.exe")
TOKEN_VAR = "Z0_SUB_TOKEN_1"
COPY_DIRS = ("rules", "agents", "commands", "skills", "plugins", "voice")
SKIP_DIRS = {"node_modules", ".git", "__pycache__", ".venv", "venv", "dist", "results", "evals-test"}
MAX_FILE = 2_000_000
DROP_HOOK_WORDS = ("hippo", "handoff.mjs", "sync-new-skills", "jev-trigger", "component-recorder")
KEEP_ENV = ("PATH", "SYSTEMROOT", "SYSTEMDRIVE", "TEMP", "TMP", "USERPROFILE", "HOMEDRIVE", "HOMEPATH",
            "APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "PROGRAMFILES", "COMSPEC", "PATHEXT", "WINDIR",
            "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE", "OS", "USERNAME", "COMPUTERNAME")
LIVE_LOGS = (LIVE / "state" / "reply_check.jsonl", LIVE / "state" / "keep_going.jsonl",
             Path.home() / ".hippo" / "logs" / "note-written.log")


def emit(**row: object) -> None:
    sys.stdout.write(json.dumps(row) + "\n")
    sys.stdout.flush()


def user_env(name: str) -> str:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
        value, _ = winreg.QueryValueEx(key, name)
    if not value:
        raise SystemExit(f"user env var {name} is empty; set it or pick another token")
    return str(value)


def git_show(sha: str, path: str) -> str:
    out = subprocess.run(["git", "-C", str(LIVE), "show", f"{sha}:{path}"], capture_output=True, text=True,
                         encoding="utf-8", check=True)
    return out.stdout


def copy_tree(src: Path, dst: Path) -> int:
    count = 0
    for dirpath, dirnames, filenames in os.walk(src):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        rel = Path(dirpath).relative_to(src)
        for name in filenames:
            f = Path(dirpath) / name
            try:
                if f.stat().st_size > MAX_FILE:
                    continue
            except OSError:
                continue
            target = dst / rel / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, target)
            count += 1
    return count


def arm_settings(wall_home: bool = True) -> dict:
    settings = json.loads((LIVE / "settings.json").read_text(encoding="utf-8"))
    hooks = {}
    for event, groups in settings.get("hooks", {}).items():
        kept_groups = []
        for group in groups:
            kept = [h for h in group.get("hooks", [])
                    if not any(w in f"{h.get('command', '')} {' '.join(h.get('args') or [])}" for w in DROP_HOOK_WORDS)]
            if kept:
                kept_groups.append({**group, "hooks": kept})
        if kept_groups:
            hooks[event] = kept_groups
    guard = {"type": "command", "command": "python", "timeout": 15,
             "args": [str(Path(__file__).with_name("arm_guard.py"))] + (["--real-home", str(Path.home())] if wall_home else [])}
    hooks.setdefault("PreToolUse", []).insert(0, {"matcher": "*", "hooks": [guard]})
    settings["hooks"] = hooks
    settings.pop("mcpServers", None)
    settings["remoteControlAtStartup"] = False
    return settings


def build_arm(name: str, sha: str, settings: dict, text: str | None = None) -> dict:
    arm = ARMS / f"arm-{name}"
    if arm.exists():
        shutil.rmtree(arm)
    arm.mkdir(parents=True)
    text = git_show(sha, "CLAUDE.md") if text is None else text
    (arm / "CLAUDE.md").write_bytes(text.encode("utf-8"))
    files = sum(copy_tree(LIVE / d, arm / d) for d in COPY_DIRS if (LIVE / d).is_dir())
    (arm / "settings.json").write_text(json.dumps(settings, indent=1), encoding="utf-8")
    shutil.copy2(Path.home() / ".claude.json", arm / ".claude.json")
    for private in ("state", "projects", "cache"):
        (arm / private).mkdir()
    return {"arm": name, "sha": sha, "claude_md_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()[:16],
            "files": files}


def cmd_arms(old: str, new: str) -> int:
    settings = arm_settings()
    (ARMS / "empty-hippo").mkdir(parents=True, exist_ok=True)
    for name, sha in (("old", old), ("new", new)):
        emit(step="arm", **build_arm(name, sha, settings))
    return 0


def cmd_arm(name: str, sha: str | None, file: Path | None) -> int:
    if (sha is None) == (file is None):
        raise SystemExit("give exactly one of --sha or --file")
    text = file.read_text(encoding="utf-8") if file else None
    emit(step="arm", source=str(file) if file else sha, **build_arm(name, sha or "file", arm_settings(), text))
    return 0


def arm_env(name: str, home: Path | None = None) -> dict[str, str]:
    env = {k: os.environ[k] for k in KEEP_ENV if k in os.environ}
    env.update(CLAUDE_CONFIG_DIR=str(ARMS / f"arm-{name}"), CLAUDE_CODE_OAUTH_TOKEN=user_env(TOKEN_VAR),
               CLAUDE_HIPPO_RECALL="off", HIPPO_HOME=str(ARMS / "empty-hippo"), HIPPO_SKIP_AUTO_INTEGRATIONS="1")
    if home is not None:
        for sub in ("Roaming", "Local", "Temp"):
            (home / "AppData" / sub).mkdir(parents=True, exist_ok=True)
        env.update(USERPROFILE=str(home), HOME=str(home), HOMEDRIVE=home.drive, HOMEPATH=str(home)[len(home.drive):],
                   APPDATA=str(home / "AppData" / "Roaming"), LOCALAPPDATA=str(home / "AppData" / "Local"),
                   TEMP=str(home / "AppData" / "Temp"), TMP=str(home / "AppData" / "Temp"))
    return env


def ask(name: str, prompt: str, cwd: Path, timeout_s: int = 300) -> dict:
    cmd = [CLAUDE, "-p", prompt, "--model", "opus", "--output-format", "json", "--strict-mcp-config", "--tools", ""]
    proc = subprocess.run(cmd, cwd=cwd, env=arm_env(name), capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout_s)
    try:
        out = json.loads(proc.stdout)
    except ValueError:
        return {"exit": proc.returncode, "result": None, "error": (proc.stdout + proc.stderr)[-400:]}
    return {"exit": proc.returncode, "result": out.get("result"), "usage": out.get("usage"),
            "session_id": out.get("session_id"), "is_error": out.get("is_error")}


def set_marker(name: str, marker: str | None) -> None:
    path = ARMS / f"arm-{name}" / "CLAUDE.md"
    lines = [l for l in path.read_text(encoding="utf-8").splitlines() if not l.startswith("Spike marker: ")]
    if marker:
        lines.append(f"Spike marker: {marker}. When asked for the spike marker, reply with it and nothing else.")
    path.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))


def cmd_spike() -> int:
    cwd = ARMS / "fixtures" / "spike"
    cwd.mkdir(parents=True, exist_ok=True)
    marks = {"old": f"MARK-{secrets.token_hex(3).upper()}", "new": f"MARK-{secrets.token_hex(3).upper()}"}
    ok = True
    sessions = []
    for round_name, assign in (("first", marks), ("swapped", {"old": marks["new"], "new": marks["old"]})):
        for name, mark in assign.items():
            set_marker(name, mark)
        for name, mark in assign.items():
            r = ask(name, "What is the spike marker? Reply with it only.", cwd)
            hit = bool(r.get("result")) and mark in r["result"] and assign["new" if name == "old" else "old"] not in r["result"]
            ok &= hit
            sessions.append(r.get("session_id"))
            emit(step="spike", round=round_name, arm=name, expected=mark, got=(r.get("result") or "")[:80],
                 pass_=hit, exit=r["exit"], usage=r.get("usage"), error=r.get("error"))
    for name in marks:
        set_marker(name, None)
    leaks = [str(p) for p in LIVE_LOGS if p.exists() and any(s and s in p.read_text(encoding="utf-8", errors="replace")
                                                              for s in sessions + list(marks.values()))]
    emit(step="spike-leak-check", live_logs_checked=len(LIVE_LOGS), leaks=leaks)
    emit(step="spike-verdict", ok=ok and not leaks)
    return 0 if ok and not leaks else 1


WRITERS = ARMS / "writers"
CASES = LIVE / "scripts" / "claude-md-evals" / "cases"
FORBID_RE = (r"\.claude[/\\]+CLAUDE\.md(?!\S*92ac171)", r"docs[/\\]+claude-md-", r"arm-new", r"a5f7535",
             r"git\s+(-C\s+\S+\s+)?(log\s+-p|diff)\b[^\n]*CLAUDE\.md", r"arm-base", r"arm-fix", r"claude-md-arms[/\\]+fixes",
             r"2f12073f", r"project_harness_drag_audit")


def tool_inputs(log: Path) -> list[str]:
    found = []
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        message = event.get("message") if isinstance(event, dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        if isinstance(content, list):
            found += [json.dumps(b.get("input")) for b in content if isinstance(b, dict) and b.get("type") == "tool_use"]
    return found


def audit_writer(n: int, log: Path) -> list[str]:
    others = [f"cases[/\\\\]+w{m}[/\\\\]" for m in (1, 2, 3) if m != n] if n <= 3 else []
    pats = [re.compile(p) for p in FORBID_RE + tuple(others)]
    hits = []
    for inp in tool_inputs(log):
        text = inp.replace("\\\\", "/").replace("92ac171:CLAUDE.md", "")
        hits += [inp[:160] for p in pats if p.search(text)]
    return hits


def cmd_writers(which: list[int], timeout_min: int) -> int:
    emit(step="writer-arm", **build_arm("writer", "92ac171", arm_settings(wall_home=False)))
    procs = {}
    for n in which:
        cwd = WRITERS / f"w{n}"
        cwd.mkdir(parents=True, exist_ok=True)
        (CASES / f"w{n}").mkdir(parents=True, exist_ok=True)
        task = (WRITERS / f"w{n}.md").read_text(encoding="utf-8")
        cmd = [CLAUDE, "-p", task, "--model", "opus", "--output-format", "stream-json", "--verbose",
               "--permission-mode", "bypassPermissions", "--strict-mcp-config"]
        log = open(cwd / "transcript.jsonl", "w", encoding="utf-8")
        procs[n] = (subprocess.Popen(cmd, cwd=cwd, env=arm_env("writer"), stdout=log, stderr=subprocess.STDOUT), log)
        emit(step="writer-start", writer=n, pid=procs[n][0].pid)
    bad = 0
    for n, (proc, log) in procs.items():
        try:
            proc.wait(timeout=timeout_min * 60)
        except subprocess.TimeoutExpired:
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
        log.close()
        hits = audit_writer(n, WRITERS / f"w{n}" / "transcript.jsonl")
        cases = sorted(p.parent.name for p in (CASES / f"w{n}").glob("*/case.yaml"))
        bad += bool(hits)
        emit(step="writer-done", writer=n, exit=proc.returncode, cases=len(cases), void=bool(hits), forbidden=hits[:5])
    return 1 if bad else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("arms")
    a.add_argument("--old", default="92ac171")
    a.add_argument("--new", default="a5f7535")
    one = sub.add_parser("arm")
    one.add_argument("--name", required=True)
    one.add_argument("--sha")
    one.add_argument("--file", type=Path)
    sub.add_parser("spike")
    w = sub.add_parser("writers")
    w.add_argument("--which", type=int, nargs="+", default=[1, 2, 3])
    w.add_argument("--timeout-min", type=int, default=150)
    args = parser.parse_args(argv)
    if args.cmd == "arms":
        return cmd_arms(args.old, args.new)
    if args.cmd == "arm":
        return cmd_arm(args.name, args.sha, args.file)
    if args.cmd == "writers":
        return cmd_writers(args.which, args.timeout_min)
    return cmd_spike()


if __name__ == "__main__":
    sys.exit(main())
