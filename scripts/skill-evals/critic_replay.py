"""Replay past devrl critic runs on the exact files they read, so a critic prompt, model or effort can be climbed.

Usage:
  python critic_replay.py mine --critic critic-plan-eng
  python critic_replay.py run CASE_ID [CASE_ID ...] --arm NAME --prompt FILE --model opus [--effort high] [--parallel 6]
      [--runner claude|agy|codex]   (agy = Gemini through Antigravity, codex = Codex; --model defaults per runner)
Cases come from the critic's own sub-agent transcript, so each holds the brief and every file version it saw then.
Case data stays in C:/critic-replays (outside the home folder and every git repo): it holds private repo code.
"""
from __future__ import annotations

import argparse
import contextlib
import glob
import json
import os
import posixpath
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from pathlib import Path

import jsonl
from replay import kill_tree

ROOT = Path("C:/critic-replays")
DB = Path.home() / ".claude" / "dev-framework" / "episodes.db"
PROJECTS = Path.home() / ".claude" / "projects"
JSON_BLOCK = re.compile(r"```json\s*(\{.*?\})\s*```", re.DOTALL)
DRIVE = re.compile(r"\b([A-Za-z]):[\\/]")
TRAJ = re.compile(r"trajectories[\\/]+(01[0-9A-Z]{24})")
PARALLEL = 6  # one headless review with its helpers holds about 0.6 GB (16 Dec)
CODEX_SLOTS = threading.Semaphore(3)  # one login takes 3 Codex reviews at once
LOG_LOCK = threading.Lock()
# A replay gets the original's read-only shell output; test runs and its own writes would hand it the original's answers.
READ_CMD = re.compile(r"\bgit\b[^|;&\n]*?\s(diff|show|log|status|ls-files|grep|blame|merge-base|rev-parse|rev-list|branch"
                      r"|cat-file)\b|changed_unit_comments|review_ledger\.py\s+status|codex-review-pinned\.sh"
                      r"|(?:^|&&|;|\|)\s*(cat|sed -n|head|tail|grep|rg|ls|wc|nl|find)\b")
WRITE_CMD = re.compile(r"vitest|jest|pytest|npm\s+(run\s+)?(test|build|typecheck|lint|install|ci)\b|\btsc\b|node\s+--test"
                       r"|cargo\s+test|go\s+test|\bgit\b[^|;&\n]*?\s(checkout|apply|stash|commit|reset|worktree|cherry-pick"
                       r"|switch|restore|clean)\b|(?<![0-9&])>(?!&)|\btee\b|\bcp\b|\bmv\b|\brm\b|sed\s+-i|mkdir")
# --restricted keeps file tools inside the frozen root (cwd) and drops user settings, hooks and MCP servers; before it,
# 4 judges read live repos (16 Dec).
HEADLESS = ["--restricted", "--strict-mcp-config", "--permission-mode", "dontAsk", "--output-format", "json",
            "--disallowedTools", "WebSearch", "WebFetch", "Skill", "Agent", "Bash", "PowerShell", "Write", "Edit"]
# Helium runs at high: xhigh was no better on reviews at 1.8x the time (arm H3, 21 Dec; Keith chose high).
DEFAULT_MODEL = {"claude": "opus", "agy": "gemini-helium-high", "codex": "gpt-6.3-astra"}
AGY = os.environ.get("NEON_AGY") or str(Path.home() / "AppData" / "Local" / "agy" / "bin" / "agy.exe")
# The npm `codex` shim runs hippo's wrapper (recall and consolidation), so a replay calls the real binary.
CODEX = (Path.home() / "AppData" / "Roaming" / "npm" / "node_modules" / "@openai" / "codex" / "node_modules" / "@openai"
         / "codex-win32-x64" / "vendor" / "x86_64-pc-windows-msvc" / "bin" / "codex.exe")
CODEX_AUTH = Path.home() / ".codex" / "auth.json"
# Only keys a replay needs: an MCP server hangs codex on Windows, and `unelevated` is what lets read-only run a command.
CODEX_CONFIG = ('model = "{model}"\nmodel_reasoning_effort = "{effort}"\nservice_tier = "fast"\napproval_policy = "never"\n'
                '\n[windows]\nsandbox = "unelevated"\n')
MODEL_KEYS = {"GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENAI_API_KEY"}  # a login runs both, so a key must not start API billing
MAX_PROMPT = 30_000  # agy takes the prompt on its command line, which Windows caps near 32k
# agy and codex can read the whole disk, so their roots sit in a fresh folder away from labels, results and run logs.
SANDBOX = Path("C:/critic-sandbox")
AGY_LABEL = re.compile(r'Propagating selected model override to backend: label="([^"]+)"')
OUTSIDE = re.compile(r"[A-Za-z]:[\\/][^\s\"'<>|*?,;]*|(?<![\w.])\.\.(?:[\\/]|(?![\w.]))|(?i:\$env:|\$HOME)|%[A-Za-z]+%|~[\\/]"
                     r"|(?<![\w.:])/[a-z]/[\w.]|(?<=[\s\"'])\\[\w.-]+\\")  # also git-bash /c/.. and \rooted paths
AGY_NOTE = "\n\nYou have no shell in this run: use your file tools (read_file, view_file, list_dir, grep_search) only."
SHELL_NOTE = ("\n\nShell commands cannot run here. {root}/_shell/ holds the output of the read-only commands run on this "
              "tree at the time, one file each, with the command on line 1.")


def _text(content: object) -> str:
    if isinstance(content, str):
        return content
    return "\n".join(b.get("text", "") for b in content if isinstance(b, dict))  # type: ignore[union-attr]


def _verdict(text: str) -> dict | None:
    for raw in reversed(JSON_BLOCK.findall(text)):
        try:
            v = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if v.get("verdict") in ("pass", "fail"):
            return v
    return None


def parse_transcript(path: Path, critic: str) -> dict | None:
    """One critic run: brief, file snapshots, verdict and cost. None if it is another agent or has no verdict."""
    try:
        lines = [json.loads(x) for x in jsonl.lines(path.read_text(encoding="utf-8", errors="replace"))]
    except json.JSONDecodeError:  # a killed agent leaves a cut line; its snapshot may miss files, so skip the run
        return None
    first = next((x for x in lines if x.get("type") == "user"), None)
    if not first:
        return None
    brief = _text(first["message"]["content"])
    files: dict[str, dict[int, str]] = {}
    totals: dict[str, int] = {}
    calls: dict[str, str] = {}
    shell: list[str] = []
    wrote: set[str] = set()
    last_text, model, seen = "", "", set()
    for x in lines:
        res = x.get("toolUseResult")
        msg = x.get("message") or {}
        blocks =[c for c in msg.get("content") or [] if isinstance(c, dict)]
        if isinstance(res, dict) and res.get("type") == "text" and isinstance(res.get("file"), dict):
            f = res["file"]
            got = files.setdefault(f["filePath"].replace("\\", "/"), {})
            for i, line in enumerate(f.get("content", "").split("\n")):
                got[int(f.get("startLine", 1)) + i] = line
        if isinstance(res, dict) and "stdout" in res:
            cmd = next((calls.get(c.get("tool_use_id", "")) for c in blocks if c.get("type") == "tool_result"), None)
            if cmd and READ_CMD.search(cmd) and not WRITE_CMD.search(cmd):
                shell.append(f"$ {cmd}\n{res.get('stdout') or ''}{res.get('stderr') or ''}")
        for c in blocks:
            if c.get("type") == "tool_use" and c.get("name") == "Bash":
                calls[c.get("id", "")] = (c.get("input") or {}).get("command", "")
            elif c.get("type") == "tool_use" and c.get("name") in ("Write", "Edit"):
                wrote.add((c.get("input") or {}).get("file_path", "").replace("\\", "/").lower())
        if x.get("type") == "assistant":
            model = msg.get("model", model)
            if msg.get("id") not in seen:  # one API message can span several transcript lines
                seen.add(msg.get("id"))
                for k, v in (msg.get("usage") or {}).items():
                    if isinstance(v, int):
                        totals[k] = totals.get(k, 0) + v
            last_text = _text(msg.get("content", [])) or last_text
    if not any(p.endswith(f"prompts/{critic}.md") for p in files) and f"{critic}.md" not in brief:
        return None
    verdict = _verdict(last_text)
    if not verdict:
        return None
    files = {p: got for p, got in files.items() if p.lower() not in wrote}
    return {"brief": brief, "files": files, "shell": shell, "verdict": verdict, "model": model, "usage": totals,
            "t0": lines[0].get("timestamp"), "t1": lines[-1].get("timestamp"), "transcript": str(path)}


def _episode(run: dict, windows: list[tuple[str, str]]) -> str:
    """The plan a critic run reviewed: the trajectory id it read, else the session's episode open at its start."""
    ids = TRAJ.findall(run["brief"]) or [m for p in run["files"] for m in TRAJ.findall(p)]
    if ids:
        return ids[0]
    t0 = (run["t0"] or "")[:19]
    started = [w for w in windows if w[0][:19] <= t0]
    return max(started)[1] if started else min(windows)[1]


def mine(critic: str) -> None:
    con = sqlite3.connect(DB)
    windows: dict[str, list[tuple[str, str]]] = {}
    for episode, session, at in con.execute("select episode_id, session_id, acquired_at from episode_sessions"):
        windows.setdefault(session, []).append((at, episode))  # one session can run many episodes
    out = ROOT / "cases" / critic
    out.mkdir(parents=True, exist_ok=True)
    kept = moved = 0
    for session, wins in windows.items():
        for t in glob.glob(str(PROJECTS / "*" / session / "subagents" / "*.jsonl")):
            run = parse_transcript(Path(t), critic)
            if not run:
                continue
            episode = _episode(run, wins)
            case = out / f"{run['t0'][:19].replace(':', '')}-{Path(t).stem[-8:]}"
            meta_file = case / "case.json"
            if meta_file.exists():
                meta = json.loads(meta_file.read_text(encoding="utf-8"))
                if meta["episode"] != episode:  # cases mined before 16 Dec took the session's first episode
                    meta_file.write_text(json.dumps({**meta, "episode": episode}, indent=1), encoding="utf-8")
                    moved += 1
                continue
            shutil.rmtree(_long(case), ignore_errors=True)  # a half-written case from a crashed mine
            for p, got in run.pop("files").items():
                dest = _long(case / "files" / DRIVE.sub(r"\1/", p, count=1))
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text("\n".join(got.get(i, "") for i in range(1, max(got) + 1)), encoding="utf-8")
            for i, text in enumerate(run.pop("shell"), 1):
                dest = _long(case / "files" / "_shell" / f"{i:03}.txt")
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(text, encoding="utf-8")
            meta_file.write_text(json.dumps({"critic": critic, "episode": episode, "session": session, **run},
                                            indent=1), encoding="utf-8")
            kept += 1
    print(f"{kept} new cases, {moved} re-tagged, in {out}")


def _long(p: Path) -> Path:
    """Windows long-path form: case snapshots nest deep node_modules paths past 260 characters."""
    s = str(p.resolve())
    return p if os.name != "nt" or s.startswith("\\\\?\\") else Path("\\\\?\\" + s)


def _materialise(case: Path, root: Path) -> None:
    src_root, dest_root = _long(case / "files"), _long(root)
    for src in src_root.rglob("*"):
        if src.is_file():
            dest = dest_root / src.relative_to(src_root)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(_localise(src.read_text(encoding="utf-8"), root), encoding="utf-8")


def _localise(text: str, root: Path) -> str:
    return DRIVE.sub(lambda m: f"{root.as_posix()}/{m.group(1)}/", text)


def _shell_note(case: Path, root: Path) -> str:
    return SHELL_NOTE.format(root=root.as_posix()) if (case / "files" / "_shell").is_dir() else ""


def _env() -> dict[str, str]:
    """Headless runs see no hippo memory, so a replay scores the prompt and not what recall adds that day."""
    return {**os.environ, "CLAUDE_HIPPO_RECALL": "off", "HIPPO_HOME": str(ROOT / "empty-hippo"),
            "HIPPO_SKIP_AUTO_INTEGRATIONS": "1"}


def _call_json(stdout: str, stderr: str) -> dict:
    return json.loads(stdout) if stdout.strip().startswith("{") else {"result": stdout, "stderr": stderr}


def _model_id(out: dict) -> str:
    """The resolved id of the model that did most of the work; a small helper model can also show up."""
    usage = out.get("modelUsage") or {}
    return max(usage, key=lambda k: sum(x for x in usage[k].values() if isinstance(x, (int, float))), default="")


def _run_claude(brief: str, work: Path, root: Path, model: str, effort: str | None) -> tuple[int, dict]:
    cmd = ["claude", "-p", "--model", model, *(["--effort", effort] if effort else []), *HEADLESS]
    p = subprocess.run(cmd, input=brief, capture_output=True, text=True, encoding="utf-8", cwd=root, env=_env(),
                       timeout=1800, check=False)
    return p.returncode, _call_json(p.stdout, p.stderr)


def _events(text: str) -> list[dict]:
    out = []
    for line in jsonl.lines(text):
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(e, dict):
            out.append(e)
    return out


def _models(obj: object) -> set[str]:
    """Every value of a `model` key anywhere in a parsed record."""
    if isinstance(obj, dict):
        return {v for k, v in obj.items() if k == "model" and isinstance(v, str)}.union(*map(_models, obj.values()))
    if isinstance(obj, list):
        return set().union(*map(_models, obj))
    return set()


def _outside_root(texts: list[str], root: Path, *allow: str) -> list[str]:
    """Paths, `..` steps and env-var reads in tool calls that leave the frozen root; a replay must see only its copy."""
    def norm(p: str) -> str:
        return re.sub(r"[\\/]+", "/", p).rstrip("/").lower()
    ok = [norm(root.as_posix()), *map(norm, allow), "c:/windows"]  # c:/windows is the shell binary, not a read
    bad: set[str] = set()
    for text in texts:
        for m in OUTSIDE.findall(text):
            path = posixpath.normpath(norm(m))  # "root/../x" is outside the root
            if m[1:2] == ":" and any(path == a or path.startswith(a + "/") for a in ok):
                continue
            bad.add(m)
    return sorted(bad)


def _vet(out: dict, asked: str, want: set[str], got: set[str], reads: list[str], root: Path, *allow: str) -> dict:
    """No verdict for a run that read outside its root or ran on another model than asked (agy maps names silently)."""
    out["model_id"] = ", ".join(sorted(got))
    outside = _outside_root(reads, root, *allow)
    if outside:
        out |= {"result": "", "stderr": f"read outside root: {outside[:5]}", "outside_root": outside}
    elif not got or got != want:
        out |= {"result": "", "stderr": f"model mismatch: asked {asked} (expects {sorted(want)}), resolved {sorted(got)}"}
    return out


@cache
def _agy_models() -> dict[str, str]:
    """Model id to the label agy shows once it has resolved the id, from `agy models`."""
    p = subprocess.run([AGY, "models"], capture_output=True, text=True, encoding="utf-8", timeout=120, check=False)
    return dict(line.split("\t", 1) for line in p.stdout.splitlines() if "\t" in line)


def _run_agy(brief: str, work: Path, root: Path, model: str, effort: str | None) -> tuple[int, dict]:
    """Gemini through agy as review.mjs calls it: a fresh HOME keeps rules and hooks out and the Google login stays."""
    label = _agy_models().get(model)
    if not label:
        return 2, {"result": "", "stderr": f"agy lists no model {model}"}
    prompt = brief + AGY_NOTE
    if len(prompt) > MAX_PROMPT:
        (root / "_brief.md").write_text(prompt, encoding="utf-8")
        prompt = f"Your task is in {(root / '_brief.md').as_posix()}. Read it with your file tools and follow it."
    home, log = tempfile.mkdtemp(prefix="agy-home-"), work / "agy.log"
    cmd = [AGY, "-p", prompt, "--model", model, *(["--effort", effort] if effort else []), "--output-format",
           "stream-json", "--sandbox", "--mode", "plan", "--print-timeout", "1740s",  # 60 s under the spawn timeout
           "--log-file", str(log)]
    env = {**{k: v for k, v in os.environ.items() if k.upper() not in MODEL_KEYS}, "USERPROFILE": home, "HOME": home}
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", cwd=root, env=env, timeout=1800,
                           check=False)
    finally:
        shutil.rmtree(home, ignore_errors=True)
    events = _events(p.stdout)
    res = next((e["result"] for e in reversed(events) if e.get("event") == "result"), {})
    got = set(AGY_LABEL.findall(log.read_text(encoding="utf-8", errors="replace"))) if log.exists() else set()
    reads = [v for e in events for v in ((e.get("step_update") or {}).get("tool_info") or {}).get("parameters", {}).values()
             if isinstance(v, str)]
    out = {"result": res.get("response") or "", "usage": res.get("usage"), "stderr": res.get("error") or p.stderr[-400:]}
    return p.returncode, _vet(out, model, {label}, got, reads, root, home)


def run_tree(cmd: list[str], *, input: str, timeout: float, **kw: object) -> subprocess.CompletedProcess:
    """subprocess.run that ends the grandchildren too: one that lives on keeps the scratch home open."""
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, start_new_session=True, **kw) as proc:
        try:
            proc.communicate(input, timeout=timeout)
        except BaseException:
            kill_tree(proc.pid)
            proc.kill()
            raise
    return subprocess.CompletedProcess(cmd, proc.returncode)


def _run_codex(brief: str, work: Path, root: Path, model: str, effort: str | None) -> tuple[int, dict]:
    """Codex with a scratch CODEX_HOME holding only the login and CODEX_CONFIG; it is deleted after the call."""
    home = root.parent / "codex-home"  # codex refuses a home under %TEMP%; root's folder is outside the case store
    home.mkdir(parents=True)
    last = work / "codex-last.txt"
    cmd = [str(CODEX), "exec", "--json", "--skip-git-repo-check", "-s", "read-only", "--ignore-rules", "-o", str(last),
           "-"]
    env = {**{k: v for k, v in os.environ.items() if k.upper() not in MODEL_KEYS}, "CODEX_HOME": str(home)}
    try:
        shutil.copyfile(CODEX_AUTH, home / "auth.json")
        (home / "config.toml").write_text(CODEX_CONFIG.format(model=model, effort=effort or "high"), encoding="utf-8")
        # Output goes to files, never a pipe: a pipe that nobody drains stalls codex on Windows.
        with open(work / "codex.out", "w", encoding="utf-8") as o, open(work / "codex.err", "w", encoding="utf-8") as e:
            p = run_tree(cmd, input=brief, stdout=o, stderr=e, text=True, encoding="utf-8", cwd=root, env=env,
                         timeout=1800)
        got = {m for f in home.glob("sessions/**/rollout-*.jsonl")
               for rec in _events(f.read_text(encoding="utf-8", errors="replace")) if rec.get("type") == "token_usage_record"
               for m in _models(rec)}
    finally:
        (home / "auth.json").unlink(missing_ok=True)  # a child can hold the folder open: the login goes first
        shutil.rmtree(home, ignore_errors=True)
    events = _events((work / "codex.out").read_text(encoding="utf-8", errors="replace"))
    reads = [e["item"]["command"] for e in events if (e.get("item") or {}).get("type") == "command_execution"]
    out = {"result": last.read_text(encoding="utf-8") if last.exists() else "",
           "usage": next((e["usage"] for e in reversed(events) if e.get("type") == "turn.completed"), None),
           "stderr": (work / "codex.err").read_text(encoding="utf-8", errors="replace")[-400:]}
    return p.returncode, _vet(out, model, {model}, got, reads, root)


RUNNERS: dict[str, Callable[..., tuple[int, dict]]] = {"claude": _run_claude, "agy": _run_agy, "codex": _run_codex}


def replay_case(case: Path, arm: str, prompt: Path, model: str, effort: str | None, runner: str = "claude") -> dict:
    meta = json.loads((case / "case.json").read_text(encoding="utf-8"))
    work = ROOT / "runs" / f"{time.strftime('%Y%m%d-%H%M%S')}-{case.name}-{arm}"
    work.mkdir(parents=True, exist_ok=True)
    if runner == "claude":
        box = work
    else:
        box = SANDBOX / f"r-{uuid.uuid4().hex[:8]}"  # not mkdtemp: its owner-only ACL locks codex's sandbox user out
        box.mkdir(parents=True)
    root = box / "root"
    if runner == "codex":
        effort = effort or "high"
    try:
        _materialise(case, root)
        # The arm's prompt replaces the critic file the brief tells the critic to read.
        target = root / "C" / "Users" / "skf_s" / ".claude" / "dev-framework" / "prompts" / f"{meta['critic']}.md"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(prompt, target)
        brief = _localise(meta["brief"], root) + ("\n\nThese files are frozen copies under " + root.as_posix() +
                                                  ". Read them there; nothing else exists.") + _shell_note(case, root)
        started = time.monotonic()
        try:
            with CODEX_SLOTS if runner == "codex" else contextlib.nullcontext():
                code, out = RUNNERS[runner](brief, work, root, model, effort)
        except subprocess.TimeoutExpired:  # one hung case must not end the other runs in the pool
            code, out = "timeout", {}
    finally:
        if box != work:
            shutil.rmtree(_long(box), ignore_errors=True)
    row = {"case": case.name, "arm": arm, "runner": runner, "model": model,
           "model_id": _model_id(out) if runner == "claude" else out.get("model_id", ""), "effort": effort, "minutes":
           round((time.monotonic() - started) / 60, 1), "verdict": _verdict(out.get("result", "")),
           "usage": out.get("usage"), "cost_usd": out.get("total_cost_usd"), "exit": code}
    if out.get("outside_root"):
        row["outside_root"] = out["outside_root"]
    if not row["verdict"]:  # a usage limit ends a run in seconds; keep its words so the cause is on record
        row["error"] = (out.get("result") or out.get("stderr") or str(code))[-400:]
    (work / "result.json").write_text(json.dumps(row, indent=1), encoding="utf-8")
    with LOG_LOCK, open(ROOT / "runs.jsonl", "a", encoding="utf-8") as f:  # two big writes can cut each other
        f.write(json.dumps(row) + "\n")
    return row


JUDGE = """You label review findings on an engineering plan. You do not know who wrote each finding.

Read the plan and the files under {root} first. The task the plan answers:
<task>
{task}
</task>

A finding is a BLOCKER only if you can show it from the plan and files, and one of these is true: building the plan
as written gives a broken or unsafe system or forces a redesign; a user hits the hole in normal use (normal commands,
screens and data, not a rare sequence or hostile input); or the plan breaks a stated project rule. A true point that
is none of these is ADVICE. A finding that is false, or already handled in the plan, is WRONG.

Findings:
{findings}

Groups already in use, each with one finding from it:
{known}

Group findings that name the same underlying problem under one group number. If a finding names the same problem as a
group in use, give it that number; otherwise start new groups at {next_group}. Label every id. Return only one ```json
block:
{{"labels": [{{"id": "F1", "label": "blocker|advice|wrong", "group": 1, "why": "one sentence"}}]}}"""

JUDGE_CODE = """You label review findings on a code change. You do not know who wrote each finding.

Read the change (the diff) and the files under {root} first. The task the change answers:
<task>
{task}
</task>

A finding is a BLOCKER only if you can show it from the diff and files, and one of these is true: merging the change as
written ships a bug, a security hole or a data-loss path; a user hits the defect in normal use (normal commands,
screens and data, not a rare sequence or hostile input); the change drops or breaks what its task or plan requires; or
the change breaks a stated project rule. A true point that is none of these is ADVICE. A finding that is false, already
handled in the change, or about code the change does not touch is WRONG.

Findings:
{findings}

Groups already in use, each with one finding from it:
{known}

Group findings that name the same underlying problem under one group number. If a finding names the same problem as a
group in use, give it that number; otherwise start new groups at {next_group}. Label every id. Return only one ```json
block:
{{"labels": [{{"id": "F1", "label": "blocker|advice|wrong", "group": 1, "why": "one sentence"}}]}}"""
JUDGES = {"critic-code-review": JUDGE_CODE, "critic-codex-review": JUDGE_CODE, "critic-independent-review": JUDGE_CODE,
          "codex-rounds": JUDGE_CODE}


def _runs(case: str) -> list[dict]:
    rows = [json.loads(x) for x in jsonl.lines((ROOT / "runs.jsonl").read_text(encoding="utf-8"))]
    return [r for r in rows if r["case"] == case and r.get("verdict")]


def judge(case: Path, model: str) -> dict:
    """Blind labels for must-fix items no stored label covers. Stored labels never change; a failed call writes nothing."""
    import random
    meta = json.loads((case / "case.json").read_text(encoding="utf-8"))
    lab_file = case / "labels.json"
    out = json.loads(lab_file.read_text(encoding="utf-8")) if lab_file.exists() else {"case": case.name, "ids": {},
                                                                                         "labels": []}
    done = {x["id"] for x in out["labels"]}
    out["ids"] = {k: v for k, v in out["ids"].items() if k in done}
    seen = {(v["arm"], v["text"]) for v in out["ids"].values()}
    sources = [("original", meta["verdict"])] + [(r["arm"], r["verdict"]) for r in _runs(case.name)]
    items = list(dict.fromkeys((arm, t) for arm, v in sources for t in v.get("must_fix", []) if (arm, t) not in seen))
    if not items:
        lab_file.write_text(json.dumps(out, indent=1), encoding="utf-8")  # a case with no findings still scores
        return out
    random.Random(f"{case.name}-{len(seen)}").shuffle(items)
    start = max((int(k[1:]) for k in out["ids"]), default=0)
    new = {f"F{start + i + 1}": {"arm": arm, "text": t} for i, (arm, t) in enumerate(items)}
    first_of = {x["group"]: out["ids"][x["id"]]["text"] for x in reversed(out["labels"])}
    known = "\n".join(f"group {g}: {t}" for g, t in sorted(first_of.items())) or "none"
    work = ROOT / "judge" / f"{case.name}-{time.strftime('%Y%m%d-%H%M%S')}"
    root = work / "root"
    _materialise(case, root)
    prompt = JUDGES.get(case.parent.name, JUDGE).format(
        root=root.as_posix(), task=_localise(meta["brief"], root)[:6000], known=known,
        next_group=max(first_of, default=0) + 1,
        findings="\n".join(f"{k}: {v['text']}" for k, v in new.items())) + _shell_note(case, root)
    cmd = ["claude", "-p", "--model", model, *HEADLESS]
    env = _env()
    p = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8", cwd=root, env=env,
                       timeout=1800, check=False)
    res = _call_json(p.stdout, p.stderr)
    found = JSON_BLOCK.findall(res.get("result", ""))
    labels = json.loads(found[-1]).get("labels", []) if found else []
    if p.returncode or res.get("is_error") or {x.get("id") for x in labels} != set(new):
        raise RuntimeError(f"judge {case.name}: exit {p.returncode}, {len(labels)} of {len(new)} labels; nothing saved")
    judge_id = _model_id(res)
    out["ids"].update(new)
    out["labels"] += [{**x, "judge": judge_id} for x in labels]
    lab_file.write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out

def fails(v: dict) -> bool:
    """As devrl records it: must-fix items turn a pass into a fail (critic_contract.py, 16 Dec)."""
    return v.get("verdict") == "fail" or bool(v.get("must_fix"))


def _score(critic: str, cases: set[str] | None = None) -> dict[str, dict[str, float]]:
    """Per arm, from today's labels: verdict right (fail iff the case has a blocker), blocker groups found, noise
    items, minutes and output tokens."""
    by_arm: dict[str, dict[str, float]] = {}
    for lab_file in sorted((ROOT / "cases" / critic).glob("*/labels.json")):
        if cases is not None and lab_file.parent.name not in cases:
            continue
        lab = json.loads(lab_file.read_text(encoding="utf-8"))
        label = {x["id"]: x for x in lab["labels"]}
        blocker_groups = {x["group"] for x in lab["labels"] if x["label"] == "blocker"}
        arms = {r["arm"]: r for r in _runs(lab["case"])}
        arms["original"] = {"verdict": json.loads((lab_file.parent / "case.json").read_text(encoding="utf-8"))
                            ["verdict"], "minutes": 0}
        for arm, r in arms.items():
            mine_ids = [k for k, v in lab["ids"].items() if v["arm"] == arm]
            # the group counts, not the item's label: the judge can call one problem "blocker" in one list only
            groups = blocker_groups & {label[k]["group"] for k in mine_ids if k in label}
            noise = sum(1 for k in mine_ids if k in label and label[k]["group"] not in blocker_groups)
            s = by_arm.setdefault(arm, {"cases": 0, "verdict_right": 0, "blockers_found": 0, "blockers_all": 0,
                                        "noise": 0, "minutes": 0.0, "out_tokens": 0})
            s["cases"] += 1
            s["verdict_right"] += fails(r["verdict"]) == bool(blocker_groups)
            s["blockers_found"] += len(groups)
            s["blockers_all"] += len(blocker_groups)
            s["noise"] += noise
            s["minutes"] = round(s["minutes"] + (r.get("minutes") or 0), 1)
            s["out_tokens"] += (r.get("usage") or {}).get("output_tokens") or 0
    return by_arm


def score(critic: str, split: str | None) -> None:
    cases = None
    if split:
        cases = set(json.loads((ROOT / "splits" / f"{critic}.json").read_text(encoding="utf-8"))[split].values())
    for arm, s in sorted(_score(critic, cases).items()):
        print(arm, json.dumps(s))


def freeze(critic: str, heldout: int, train: int) -> dict:
    """Split by plan, newest plans held out. One round per plan, verdicts in turn, so rounds of one plan never
    leak between the lists and the held-out list never changes."""
    import random
    path = ROOT / "splits" / f"{critic}.json"
    if path.exists():
        raise RuntimeError(f"{path} exists; a held-out list never changes")
    plans: dict[str, list[dict]] = {}
    for f in (ROOT / "cases" / critic).glob("*/case.json"):
        m = json.loads(f.read_text(encoding="utf-8"))
        plans.setdefault(m["episode"], []).append({"case": f.parent.name, "t0": m["t0"], "v": m["verdict"]["verdict"]})
    newest = sorted(plans, key=lambda e: max(r["t0"] for r in plans[e]), reverse=True)
    rnd = random.Random(critic)

    def pick(eps: list[str]) -> dict[str, str]:
        out, want = {}, "fail"
        for e in eps:
            rounds = sorted([r for r in plans[e] if r["v"] == want] or plans[e], key=lambda r: r["t0"])
            r = rnd.choice(rounds)
            out[e], want = r["case"], ("pass" if r["v"] == "fail" else "fail")
        return out
    split = {"critic": critic, "frozen": time.strftime("%Y-%m-%d"), "heldout": pick(newest[:heldout]),
             "train": pick(newest[heldout:heldout + train])}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(split, indent=1), encoding="utf-8")
    return split


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("mine")
    m.add_argument("--critic", required=True)
    r = sub.add_parser("run")
    r.add_argument("cases", nargs="+")
    r.add_argument("--critic", default="critic-plan-eng")
    r.add_argument("--arm", required=True)
    r.add_argument("--prompt", type=Path, required=True)
    r.add_argument("--model")
    r.add_argument("--runner", choices=sorted(RUNNERS), default="claude")
    r.add_argument("--effort")
    r.add_argument("--parallel", type=int, default=PARALLEL)
    j = sub.add_parser("judge")
    j.add_argument("cases", nargs="+")
    j.add_argument("--critic", default="critic-plan-eng")
    j.add_argument("--model", default="opus")
    s = sub.add_parser("score")
    s.add_argument("--critic", default="critic-plan-eng")
    s.add_argument("--split", choices=("heldout", "train"))
    fz = sub.add_parser("freeze")
    fz.add_argument("--critic", default="critic-plan-eng")
    fz.add_argument("--heldout", type=int, default=12)
    fz.add_argument("--train", type=int, default=18)
    a = ap.parse_args(argv)
    if a.cmd == "mine":
        mine(a.critic)
        return 0
    if a.cmd == "freeze":
        split = freeze(a.critic, a.heldout, a.train)
        print(json.dumps({k: len(v) if isinstance(v, dict) else v for k, v in split.items()}))
        return 0
    if a.cmd == "score":
        score(a.critic, a.split)
        return 0
    with lock():
        if a.cmd == "judge":
            return judge_all(a.critic, a.cases, a.model)
        return run_arm(a.critic, a.cases, a.arm, a.prompt, a.model or DEFAULT_MODEL[a.runner], a.effort, a.parallel,
                       a.runner)


@contextlib.contextmanager
def lock() -> Iterator[None]:
    """One critic command at a time across processes, so the 3-run cap holds when a job and a manual run meet."""
    import msvcrt  # SHORTCUT: Windows only, the one box with a case store; fcntl.flock if it moves
    ROOT.mkdir(exist_ok=True)
    with open(ROOT / "critic.lock", "a+") as f:
        f.seek(0)
        while True:
            try:
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                time.sleep(30)
        try:
            yield
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)


def judge_all(critic: str, cases: list[str], model: str) -> int:
    def one(c: str) -> dict | str:
        try:
            return judge(ROOT / "cases" / critic / c, model)
        except (RuntimeError, subprocess.TimeoutExpired, json.JSONDecodeError) as e:
            return f"{c} FAILED: {e}"
    with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
        done = list(pool.map(one, cases))
    for d in done:
        print(d if isinstance(d, str) else f"{d['case']} {len(d['ids'])} findings, "
              f"{sum(x['label'] == 'blocker' for x in d['labels'])} blockers")
    return int(any(isinstance(d, str) for d in done))


def run_arm(critic: str, case_ids: list[str], arm: str, prompt: Path, model: str, effort: str | None,
            parallel: int = PARALLEL, runner: str = "claude") -> int:
    done = {c for c in case_ids if any(r["arm"] == arm for r in _runs(c))}  # rerun = resume
    cases = [ROOT / "cases" / critic / c for c in case_ids if c not in done]
    with ThreadPoolExecutor(max_workers=parallel) as pool:
        rows = list(pool.map(lambda c: replay_case(c, arm, prompt, model, effort, runner), cases))
    for row in rows:
        v = row["verdict"] or {}
        print(row["case"], row["arm"], v.get("verdict"), len(v.get("must_fix", [])), row["minutes"], "min",
              row.get("error", "")[-120:].replace("\n", " "))
    print(f"{len(done)} cases already had a verdict for {arm}; {sum(not r['verdict'] for r in rows)} failed now")
    return int(any(not r["verdict"] for r in rows))


if __name__ == "__main__":
    sys.exit(main())
