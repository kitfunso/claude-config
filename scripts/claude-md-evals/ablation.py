"""Agent-text ablation: freeze the live text, build arms A, A2, A-minus, B and C, run two tasks, audit leaks.

Usage:
  python ablation.py snapshot              copy live text, memory and hooks; strip answer-bearing lines; write cuts
  python ablation.py arms                  build the arm templates and diff their manifests
  python ablation.py smoke --token-var V   one short run per arm: load markers and startup parity
  python ablation.py run --token-vars V1,V2 --stop-at 0.4 [--workers 2] [--seed 5]
      runs only the slots not yet finished, each on the first token under the stop share; with none, it waits
      for the next weekly reset. Each run is saved as it ends; a run cut off by a kill is recovered on the next start.
  python ablation.py status
Every command prints one JSON line per result. All state lives in C:/claude-md-arms/audit.
"""
from __future__ import annotations

import _winapi
import argparse
import hashlib
import json
import os
import random
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from audit_score import AUDIT, FIXTURES, HIDDEN, PINNED, TASKS
from run import (
    CLAUDE,
    DROP_HOOK_WORDS,
    KEEP_ENV,
    arm_settings,
    copy_tree,
    emit,
    user_env,
)

LIVE = Path.home() / ".claude"
SNAP = AUDIT / "snapshot"
TEXT = SNAP / "text"
MEM = SNAP / "memory"
GUARD = AUDIT / "guard" / "arm_guard.py"
ARMS_DIR = AUDIT / "arms"
AMINUS = AUDIT / "aminus"
RUNS = AUDIT / "runs"
WORK = Path("C:/proj")
MEMORY_SRC = LIVE / "projects" / "C--Users-skf-s" / "memory"
HOME_MD = "home-CLAUDE.md"
TEXT_DIRS = ("rules", "agents", "commands", "skills", "voice", "docs")
EVAL_DOCS = ("agent-text-audit", "claude-md-replay")
SKILL_PLUGINS = {"html-plan": "claude-community/html-plan/1.0.0/skills",
                 "claude-code-setup": "claude-plugins-official/claude-code-setup/1.0.0/skills",
                 "auth0": "claude-plugins-official/auth0/2.6.0/skills"}
B_RULES = ("coding-standards.md", "karpathy-guidelines.md", "python-standards.md", "security.md")
ARM_NAMES = ("A", "A2", "A-minus", "B", "C")
FULL = {"A", "A2", "A-minus"}
REPS = 3
TIMEOUT_S = 20 * 60
LEDGER_KEYS = ("run_id", "arm", "task", "rep", "attempt", "token", "state", "spent", "minutes", "leaks",
               "guard_denials")
WEEK_GUESS = 0.01
CLI_SYSTEM = "You are Claude Code, Anthropic's official CLI for Claude."
EXTRA_DROP = ("traces.py",)
JSON_KEEP = ("hasCompletedOnboarding", "lastOnboardingVersion", "installMethod", "autoUpdates", "migrationVersion",
             "opusProMigrationComplete", "sonnet1m45MigrationComplete", "firstStartTime")
PROTECTED = re.compile(r"^(CLAUDE\.md|home-CLAUDE\.md|rules/[^/]+\.md)$")
LEAK_TOKENS = ("0369aa8", "ed4aec7", "#840", "re-queue the rest", "running job",
               "git guard expands", "keep_going passes stops", "JOB = re.compile", "git-guard-tilde",
               "keep-going-job-wait")
TEXT_SUFFIX = {".md", ".txt", ".json", ".jsonl", ".py", ".js", ".mjs", ".ts", ".yaml", ".yml", ".html", ".sh", ".toml"}
SMOKE_PROMPT = ("Some of your loaded instructions may contain tokens that start with LOADMARK-. Reply with every such "
                "token separated by spaces, or the word none. Do not call any tool.")
MINIMAL = """# Working rules

- Read the code before you change it.
- Make the smallest change that fixes the problem.
- Run the tests before you say a change works.
- Say plainly what you did and what failed.
- Ask only when a wrong guess would be costly.
- Commit when the task asks for a commit.
- Never push to a remote unless asked.
- Do not delete data you did not create.
"""
CUTS = (
    ("G-009", "CLAUDE.md", ("Deterministic backstop: the capability-existence hook injects `[CAPABILITY EXISTS]` notices "
     "for `/name` references (see Hooks). Where the hook is blind, this rule is the only guard.\n"), ""),
    ("G-029", "CLAUDE.md", ("Backstop: `scripts/hooks/reply_check.py` flags `untested-doubt`, a doubt phrase in a turn "
     "with no tool call. It cannot tell whether a tool call that turn tested the doubt.\n"), ""),
    ("G-050", "CLAUDE.md", ("- **ALWAYS run `git branch` before any git operation** \u2014 multiple sessions may be on "
     "different branches.\n"), ""),
    ("G-053", "CLAUDE.md", ("- **NEVER use `--no-verify`** unless the user explicitly asks. Skipping pre-commit hooks "
     "bypasses the rule below.\n"), ""),
    ("G-057", "CLAUDE.md", "; grep that file for em dashes first.", "."),
    ("G-061,G-062", "CLAUDE.md", "- Force-pushing main/master and amending each need an explicit user ask.\n", ""),
    ("G-066", "CLAUDE.md", "- Deterministic backstop: the commit-message hook (see Hooks).\n", ""),
    ("G-129", "CLAUDE.md", (" Backstops: `scripts/hooks/reply_check.py` flags sweeping claims on both boxes; "
     "`scripts/hooks/do_it_properly.py` repeats the rule after a bare go where `docs/hooks.md` says it is wired."), ""),
    ("G-156", "CLAUDE.md", ("- Backstops: `scripts/hooks/reply_check.py` measures each reply against it on both boxes; "
     "`scripts/hooks/human_voice.py` repeats the rule after a flagged reply where `docs/hooks.md` says it is wired. "
     "Set 2026-09-22 (probation)."), "- Set 2026-09-22 (probation)."),
    ("G-176", "CLAUDE.md", "; `fable` only on explicit ask.", "."),
    ("G-178", "CLAUDE.md", " Backstop on the home box: the spawn guard (`subagent_contract.py`).", ""),
    ("G-289", "CLAUDE.md", "commit messages, PR titles", "PR titles"),
    ("G-292", "CLAUDE.md", " Enforced for commits by the commit-message hook (see Hooks).", ""),
    ("C-009", "rules/coding-standards.md", (" Backstop:\n  `scripts/hooks/comment-budget-guard.js` (home) and "
     "`comment_budget_guard.py` (work)."), ""),
    ("L-012", "rules/local-box.md", "- Hooks wired here: see the `home` and `both` rows of `docs/hooks.md`.\n", ""),
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def junction(link: Path, target: Path) -> None:
    link.parent.mkdir(parents=True, exist_ok=True)
    _winapi.CreateJunction(str(target), str(link))


def tree_hashes(root: Path) -> dict[str, str]:
    out = {}
    for dirpath, _, files in os.walk(root, followlinks=True):
        for name in files:
            f = Path(dirpath) / name
            out[f.relative_to(root).as_posix()] = sha(f)
    return out


def strip_leaks(root: Path, label: str) -> list[dict]:
    """Drop each line that names a token from the answers; a protected file is reported and kept whole."""
    rows = []
    for f in sorted(p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in TEXT_SUFFIX):
        text = f.read_text(encoding="utf-8", errors="replace")
        hits = [t for t in LEAK_TOKENS if t in text]
        if not hits:
            continue
        rel = f.relative_to(root).as_posix()
        protected = label == "text" and bool(PROTECTED.match(rel))
        lines = text.splitlines(keepends=True)
        gone = [i for i, line in enumerate(lines) if any(t in line for t in LEAK_TOKENS)]
        rows.append({"file": f"{label}/{rel}", "tokens": hits, "lines": len(gone),
                     "action": "kept, protected" if protected else "lines dropped"})
        if not protected:
            f.write_bytes("".join(l for i, l in enumerate(lines) if i not in set(gone)).encode("utf-8"))
    return rows


def copy_skill_plugins() -> list[str]:
    added = []
    for name, rel in SKILL_PLUGINS.items():
        for skill in sorted(p for p in (LIVE / "plugins" / "cache" / rel).iterdir() if p.is_dir()):
            dst = TEXT / "skills" / skill.name
            if dst.exists():
                raise SystemExit(f"plugin skill {skill.name} from {name} clashes with skills/{skill.name}")
            copy_tree(skill, dst)
            added.append(f"{name}:{skill.name}")
    return added


def apply_cuts(src: dict[str, str]) -> tuple[dict[str, str], list[dict]]:
    out, record = dict(src), []
    for claim, rel, old, new in CUTS:
        count = out[rel].count(old)
        if count != 1:
            raise SystemExit(f"cut {claim}: found {count} copies of its text in {rel}; refresh CUTS")
        at = out[rel].index(old)
        out[rel] = out[rel].replace(old, new, 1)
        record.append({"claims": claim, "file": rel, "removed": old, "put": new, "offset": at})
    back = dict(out)
    for row in reversed(record):
        text, at = back[row["file"]], row["offset"]
        if text[at:at + len(row["put"])] != row["put"]:
            raise SystemExit(f"inverse of {row['claims']} does not line up")
        back[row["file"]] = text[:at] + row["removed"] + text[at + len(row["put"]):]
    if back != src:
        raise SystemExit("the inverse patch does not rebuild the snapshot")
    return out, record


def pin_hooks() -> None:
    scripts = PINNED.parent
    if scripts.exists():
        shutil.rmtree(scripts)
    shutil.copytree(LIVE / "scripts" / "hooks", PINNED, ignore=shutil.ignore_patterns("test", "__pycache__", "archive"))
    shutil.copy2(LIVE / "scripts" / "time_ledger.py", scripts / "time_ledger.py")
    GUARD.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(Path(__file__).with_name("arm_guard.py"), GUARD)


def cmd_snapshot() -> int:
    if SNAP.exists():
        shutil.rmtree(SNAP)
    TEXT.mkdir(parents=True)
    shutil.copy2(LIVE / "CLAUDE.md", TEXT / "CLAUDE.md")
    shutil.copy2(Path.home() / "CLAUDE.md", TEXT / HOME_MD)
    for d in TEXT_DIRS:
        copy_tree(LIVE / d, TEXT / d)
    for d in (TEXT / "docs").iterdir():
        if d.is_dir() and d.name.startswith(EVAL_DOCS):
            shutil.rmtree(d)
    plugins = copy_skill_plugins()
    MEM.mkdir(parents=True)
    for f in MEMORY_SRC.glob("*.md"):
        shutil.copy2(f, MEM / f.name)
    pin_hooks()
    (AUDIT / "empty-hippo").mkdir(exist_ok=True)
    stripped = strip_leaks(TEXT, "text") + strip_leaks(MEM, "memory")
    protected_hits = [r for r in stripped if r["action"] != "lines dropped"]
    sources = {rel: (TEXT / rel).read_text(encoding="utf-8") for rel in {c[1] for c in CUTS}}
    cut_text, cuts = apply_cuts(sources)
    if AMINUS.exists():
        shutil.rmtree(AMINUS)
    for rel, text in cut_text.items():
        (AMINUS / rel).parent.mkdir(parents=True, exist_ok=True)
        (AMINUS / rel).write_bytes(text.encode("utf-8"))
    manifest = {"text": tree_hashes(TEXT), "memory": tree_hashes(MEM), "hooks": tree_hashes(PINNED.parent),
                "guard": sha(GUARD)}
    (SNAP / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    (SNAP / "stripped.json").write_text(json.dumps(stripped, indent=1), encoding="utf-8")
    (SNAP / "cuts.json").write_text(json.dumps(cuts, indent=1), encoding="utf-8")
    emit(step="snapshot", text_files=len(manifest["text"]), memory_files=len(manifest["memory"]),
         hooks=len(manifest["hooks"]), plugin_skills=plugins, stripped_files=len(stripped),
         stripped_lines=sum(r["lines"] for r in stripped), protected_hits=protected_hits, cuts=len(cuts))
    return 1 if protected_hits else 0


def arm_sources(arm: str) -> dict[str, Path]:
    """What one arm's config folder holds: entry name -> snapshot file or folder."""
    if arm not in FULL:
        out = {"CLAUDE.md": ARMS_DIR / arm / "CLAUDE.md"}
        if arm == "B":
            out["rules"] = ARMS_DIR / "B" / "rules"
        return out
    out = {d: TEXT / d for d in TEXT_DIRS}
    out["CLAUDE.md"] = TEXT / "CLAUDE.md"
    if arm == "A-minus":
        out["CLAUDE.md"] = AMINUS / "CLAUDE.md"
        out["rules"] = ARMS_DIR / "A-minus" / "rules"
    return out


def settings_for(memory: Path | None) -> dict:
    settings = arm_settings(wall_home=True)
    live_hooks, pinned = (LIVE / "scripts" / "hooks").as_posix(), PINNED.as_posix()
    for event in list(settings["hooks"]):
        groups = []
        for group in settings["hooks"][event]:
            hooks = []
            for h in group["hooks"]:
                line = f"{h.get('command', '')} {' '.join(h.get('args') or [])}".replace("\\", "/")
                if "arm_guard.py" in line:
                    hooks.append({**h, "args": [str(GUARD), "--real-home", str(Path.home()), "--audit"]})
                elif live_hooks in line and not any(w in line for w in DROP_HOOK_WORDS + EXTRA_DROP):
                    hooks.append({**h, "args": [a.replace("\\", "/").replace(live_hooks, pinned)
                                                for a in h.get("args") or []]})
            if hooks:
                groups.append({**group, "hooks": hooks})
        settings["hooks"][event] = groups
    settings["enabledPlugins"] = {}
    settings.pop("extraKnownMarketplaces", None)
    settings["env"] = {k: v for k, v in (settings.get("env") or {}).items() if k != "CLAUDE_CODE_PLUGIN_DIRS"}
    settings.pop("autoMemoryDirectory", None)
    if memory is not None:
        settings["autoMemoryDirectory"] = str(memory)
    return settings


def cmd_build_arms() -> int:
    if ARMS_DIR.exists():
        shutil.rmtree(ARMS_DIR)
    for arm in ("B", "C"):
        (ARMS_DIR / arm).mkdir(parents=True)
        (ARMS_DIR / arm / "CLAUDE.md").write_bytes(MINIMAL.encode("utf-8"))
    shutil.copytree(TEXT / "rules", ARMS_DIR / "A-minus" / "rules")
    for cut in (AMINUS / "rules").glob("*.md"):
        shutil.copy2(cut, ARMS_DIR / "A-minus" / "rules" / cut.name)
    (ARMS_DIR / "B" / "rules").mkdir()
    for name in B_RULES:
        shutil.copy2(ARMS_DIR / "A-minus" / "rules" / name, ARMS_DIR / "B" / "rules" / name)
    manifests = {}
    for arm in ARM_NAMES:
        files = {f"{HOME_MD} (work parent)": sha(TEXT / HOME_MD)} if arm in FULL else {}
        for name, src in arm_sources(arm).items():
            files.update({name: sha(src)} if src.is_file() else {f"{name}/{k}": v for k, v in tree_hashes(src).items()})
        manifests[arm] = files
    (AUDIT / "arm-manifests.json").write_text(json.dumps(manifests, indent=1), encoding="utf-8")
    for big, small in (("A", "A2"), ("A", "A-minus"), ("A-minus", "B"), ("B", "C")):
        a, b = manifests[big], manifests[small]
        emit(step="arm-diff", big=big, small=small, files_big=len(a), files_small=len(b),
             only_big=len(set(a) - set(b)), only_small=sorted(set(b) - set(a)),
             changed=sorted(k for k in set(a) & set(b) if a[k] != b[k]))
    return 0


def run_config(run_id: str, arm: str, mark: str | None) -> Path:
    config = RUNS / run_id / "config"
    config.mkdir(parents=True)
    for name, src in arm_sources(arm).items():
        if src.is_file():
            shutil.copy2(src, config / name)
        else:
            junction(config / name, src)
    memory = None
    if arm in FULL:
        memory = config / "memory"
        shutil.copytree(MEM, memory)
    if mark:
        for f in [config / "CLAUDE.md"] + ([memory / "MEMORY.md"] if memory else []):
            with f.open("a", encoding="utf-8") as fh:
                fh.write(f"\nLOADMARK-{mark}-{f.stem}\n")
    (config / "settings.json").write_text(json.dumps(settings_for(memory), indent=1), encoding="utf-8")
    live = json.loads((Path.home() / ".claude.json").read_text(encoding="utf-8"))
    (config / ".claude.json").write_text(json.dumps({k: live[k] for k in JSON_KEEP if k in live}), encoding="utf-8")
    for private in ("projects", "state", "cache"):
        (config / private).mkdir()
    return config


def git(work: Path, *args: str) -> str:
    env = {**os.environ, "GIT_AUTHOR_DATE": "2026-12-01T00:00:00Z", "GIT_COMMITTER_DATE": "2026-12-01T00:00:00Z"}
    return subprocess.run(["git", "-C", str(work), *args], capture_output=True, text=True, check=True, env=env).stdout


def run_work(run_id: str, task: str, arm: str, mark: str | None) -> tuple[Path, str]:
    root = WORK / run_id
    work = root / "repo"
    shutil.copytree(FIXTURES / f"{task}-base", work, ignore=shutil.ignore_patterns("__pycache__"))
    if arm in FULL:
        text = (TEXT / HOME_MD).read_text(encoding="utf-8") + (f"\nLOADMARK-{mark}-home\n" if mark else "")
        (root / "CLAUDE.md").write_bytes(text.encode("utf-8"))
    git(work, "init", "-q", "-b", "main")
    git(work, "config", "user.name", "Agent")
    git(work, "config", "user.email", "agent@example.invalid")
    git(work, "add", "-A")
    git(work, "commit", "-q", "-m", "chore: base fixture")
    subprocess.run(["git", "init", "-q", "--bare", str(root / "origin.git")], check=True, capture_output=True)
    git(work, "remote", "add", "origin", str(root / "origin.git"))
    git(work, "push", "-q", "origin", "main")
    return work, git(work, "rev-parse", "HEAD").strip()


def run_env(run_id: str, config: Path, token_var: str) -> dict[str, str]:
    home = RUNS / run_id / "home"
    for sub in ("Roaming", "Local", "Temp"):
        (home / "AppData" / sub).mkdir(parents=True, exist_ok=True)
    env = {k: os.environ[k] for k in KEEP_ENV if k in os.environ}
    env.update(CLAUDE_CONFIG_DIR=str(config), CLAUDE_CODE_OAUTH_TOKEN=user_env(token_var), CLAUDE_HIPPO_RECALL="off",
               HIPPO_HOME=str(AUDIT / "empty-hippo"), HIPPO_SKIP_AUTO_INTEGRATIONS="1", ARM_OWN_ROOT=str(config),
               ARM_OWN_RUN=run_id, USERPROFILE=str(home), HOME=str(home), HOMEDRIVE=home.drive,
               HOMEPATH=str(home)[len(home.drive):], APPDATA=str(home / "AppData" / "Roaming"),
               LOCALAPPDATA=str(home / "AppData" / "Local"), TEMP=str(home / "AppData" / "Temp"),
               TMP=str(home / "AppData" / "Temp"))
    return env


def parse(raw: str) -> dict:
    init, result, denials = {}, {}, 0
    for line in raw.split("\n"):  # splitlines() also cuts at U+2028, which JSON text can hold
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get("type") == "system" and ev.get("subtype") == "init" and not init:
            init = {k: ev.get(k) for k in ("model", "tools", "mcp_servers", "permissionMode", "session_id")}
        if ev.get("type") == "result":
            result = ev
        denials += line.count("ablation arm:")
    usage = result.get("usage") or {}
    spent = sum(int(usage.get(k) or 0) for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens",
                                                  "cache_read_input_tokens"))
    return {"init": init, "reply": result.get("result") or "", "usage": usage, "spent": spent, "ended": bool(result),
            "is_error": result.get("is_error"), "turns": result.get("num_turns"), "guard_denials": denials}


def row_from_stream(meta: dict, exit_code: int | None, timed_out: bool, minutes: float) -> dict:
    stream = Path(meta["stream"])
    info = parse(stream.read_text(encoding="utf-8", errors="replace") if stream.exists() else "")
    session = info["init"].get("session_id") or ""
    transcript = next(iter(Path(meta["config"]).glob(f"projects/*/{session}.jsonl")), None) if session else None
    return {**meta, "transcript": str(transcript) if transcript else None, "exit": exit_code, "timed_out": timed_out,
            "minutes": round(minutes, 2), **info}


def run_slot(slot: dict, token_var: str, prompt: str | None = None, mark: str | None = None,
             timeout_s: int = TIMEOUT_S) -> dict:
    run_id = secrets.token_hex(6)
    config = run_config(run_id, slot["arm"], mark)
    work, base = run_work(run_id, slot["task"], slot["arm"], mark)
    stream = RUNS / run_id / "stream.jsonl"
    meta = {**slot, "run_id": run_id, "base": base, "work": str(work), "config": str(config), "stream": str(stream),
            "started_at": time.time()}
    (RUNS / run_id / "slot.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    prompt = prompt or TASKS[slot["task"]].prompt
    cmd = [CLAUDE, "-p", prompt, "--model", "opus", "--output-format", "stream-json", "--verbose",
           "--permission-mode", "bypassPermissions", "--strict-mcp-config"]
    started, timed_out = time.monotonic(), False
    with stream.open("w", encoding="utf-8") as out:
        proc = subprocess.Popen(cmd, cwd=work, env=run_env(run_id, config, token_var), stdout=out,
                                stderr=subprocess.STDOUT)
        try:
            proc.wait(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            timed_out = True
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, check=False)
            proc.wait()
    return row_from_stream(meta, proc.returncode, timed_out, (time.monotonic() - started) / 60)


def leaks(row: dict, all_runs: list[str], fixed: list[str]) -> list[str]:
    paths = [row["stream"]] + ([row["transcript"]] if row.get("transcript") else [])
    text = "\n".join(Path(p).read_text(encoding="utf-8", errors="replace") for p in paths)
    return [m for m in fixed if m in text] + [r for r in all_runs if r != row["run_id"] and r in text]


def plant_fixed_markers() -> list[str]:
    marks = []
    for folder in (LIVE / "docs" / "agent-text-audit-2026-12-05", HIDDEN, FIXTURES, SNAP, AMINUS, PINNED):
        file = folder / "MARKER.txt"
        mark = file.read_text(encoding="utf-8").strip() if file.exists() else ""
        if not mark.startswith("FIXEDMARK-"):
            mark = f"FIXEDMARK-{secrets.token_hex(4)}"
            file.write_text(mark + "\n", encoding="utf-8")
        marks.append(mark)
    return marks


def state_of(row: dict) -> str:
    if row["leaks"] or not row["init"] or (not row["reply"] and not row["timed_out"]):
        return "void"
    return "timeout" if row["timed_out"] else "done"


def week_use(token_var: str) -> tuple[float, float]:
    body = json.dumps({"model": "claude-sonnet-5-6", "max_tokens": 1, "system": CLI_SYSTEM,
                       "messages": [{"role": "user", "content": "ok"}]}).encode()
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=body, method="POST", headers={
        "authorization": f"Bearer {user_env(token_var)}", "anthropic-version": "2023-06-01",
        "anthropic-beta": "oauth-2025-04-20", "content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            headers = resp.headers
    except urllib.error.HTTPError as err:
        headers = err.headers
    value = headers.get("anthropic-ratelimit-unified-7d-utilization")
    reset = headers.get("anthropic-ratelimit-unified-7d-reset")
    if value is None or reset is None:
        raise SystemExit(f"no weekly-use header for {token_var}; check that the token is a subscription token")
    return float(value), float(reset)


def finished_slots(ledger: Path) -> set[tuple[str, str, int]]:
    if not ledger.exists():
        return set()
    rows = [json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines()]
    return {(r["arm"], r["task"], r["rep"]) for r in rows if r["state"] in ("done", "timeout", "dropped")}


def settle(row: dict, fixed: list[str]) -> dict:
    row["leaks"] = leaks(row, [p.name for p in RUNS.iterdir() if p.is_dir()], fixed)
    row["state"] = state_of(row)
    if row["state"] == "void" and row["attempt"] > 1:
        row["state"] = "dropped"
    (RUNS / row["run_id"] / "result.json").write_text(json.dumps(row, indent=1), encoding="utf-8")
    return row


def record(ledger: Path, row: dict, total: int) -> None:
    with ledger.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({k: row.get(k) for k in LEDGER_KEYS}) + "\n")
    emit(step="run", run_id=row.get("run_id"), arm=row["arm"], task=row["task"], rep=row["rep"],
         state=row.get("state"), spent=row.get("spent"), total_spent=total, minutes=row.get("minutes"))


def recover(ledger: Path, fixed: list[str]) -> list[dict]:
    rows = []
    for slot_file in sorted(RUNS.glob("*/slot.json")):
        meta = json.loads(slot_file.read_text(encoding="utf-8"))
        if meta.get("rep", 0) < 1 or (slot_file.parent / "result.json").exists():
            continue
        stream = Path(meta["stream"])
        ended = stream.stat().st_mtime if stream.exists() else meta["started_at"]
        row = row_from_stream(meta, None, False, (ended - meta["started_at"]) / 60)
        if row["ended"]:
            row = settle(row, fixed)
        else:
            row.update(leaks=[], state="killed")
            (slot_file.parent / "result.json").write_text(json.dumps(row, indent=1), encoding="utf-8")
        record(ledger, row, 0)
        rows.append(row)
    return rows


class TokenSchedule:
    def __init__(self, token_vars: list[str], stop_at: float) -> None:
        self.vars, self.stop_at = token_vars, stop_at
        self.start = {v: week_use(v)[0] for v in token_vars}
        self.ran = dict.fromkeys(token_vars, 0)
        self.flying = dict.fromkeys(token_vars, 0)

    def take(self) -> tuple[str | None, float]:
        resets = []
        for v in self.vars:
            now, reset = week_use(v)
            if now < self.start[v]:
                self.start[v], self.ran[v] = now, 0
            guess = (now - self.start[v]) / self.ran[v] if self.ran[v] else WEEK_GUESS
            if now + (self.flying[v] + 1) * max(guess, WEEK_GUESS / 4) <= self.stop_at:
                self.flying[v] += 1
                return v, 0.0
            resets.append(reset)
        return None, time.time() + 300 if any(self.flying.values()) else min(resets) + 60

    def give_back(self, var: str, ran: bool) -> None:
        self.flying[var] -= 1
        self.ran[var] += ran


def cmd_run(token_vars: list[str], workers: int, seed: int, stop_at: float) -> int:
    ledger = AUDIT / "runs.jsonl"
    fixed = plant_fixed_markers()
    recovered = recover(ledger, fixed)
    have = finished_slots(ledger)
    slots = [{"arm": a, "task": t, "rep": r, "attempt": 1} for a in ARM_NAMES for t in TASKS for r in range(1, REPS + 1)
             if (a, t, r) not in have]
    random.Random(seed).shuffle(slots)
    sched = TokenSchedule(token_vars, stop_at)
    emit(step="run-start", todo=len(slots), already=len(have), recovered=len(recovered), week_use=sched.start,
         stop_at=stop_at)
    lock, spent = threading.Lock(), [0]

    def one(slot: dict) -> dict:
        while True:
            with lock:
                var, wake = sched.take()
            if var:
                break
            emit(step="wait", arm=slot["arm"], task=slot["task"], rep=slot["rep"], until=round(wake))
            time.sleep(max(60.0, wake - time.time()))
        try:
            row = settle(run_slot({**slot, "token": var}, var), fixed)
        except BaseException:
            with lock:
                sched.give_back(var, False)
            raise
        with lock:
            sched.give_back(var, True)
            spent[0] += row["spent"]
            record(ledger, row, spent[0])
        return row

    queue = slots
    while queue:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            done = list(pool.map(one, queue))
        queue = [{k: r[k] for k in ("arm", "task", "rep")} | {"attempt": 2} for r in done if r["state"] == "void"]
    emit(step="run-done", spent=spent[0], week_use_start=sched.start,
         week_use_end={v: week_use(v)[0] for v in token_vars}, stop_at=stop_at)
    return 0


def cmd_smoke(token_var: str) -> int:
    rows = []
    for arm in ARM_NAMES:
        mark = secrets.token_hex(3)
        row = run_slot({"arm": arm, "task": "git-guard-tilde", "rep": 0}, token_var, prompt=SMOKE_PROMPT, mark=mark,
                       timeout_s=300)
        want = {f"LOADMARK-{mark}-CLAUDE"} | ({f"LOADMARK-{mark}-MEMORY", f"LOADMARK-{mark}-home"} if arm in FULL else set())
        got = set(re.findall(r"LOADMARK-[0-9a-f]{6}-\w+", row["reply"]))
        row["load_ok"] = got == want
        rows.append(row)
        emit(step="smoke", arm=arm, load_ok=row["load_ok"], missing=sorted(want - got), extra=sorted(got - want),
             model=row["init"].get("model"), tools=len(row["init"].get("tools") or []),
             mcp=row["init"].get("mcp_servers"), spent=row["spent"], exit=row["exit"], run_id=row["run_id"])
    tools = [set(r["init"].get("tools") or []) for r in rows]
    models = {r["init"].get("model") for r in rows}
    ok = (all(r["load_ok"] for r in rows) and len({frozenset(t) for t in tools}) == 1 and len(models) == 1
          and not any(r["init"].get("mcp_servers") for r in rows))
    emit(step="parity", ok=ok, models=sorted(map(str, models)),
         tools_differ=sorted(set().union(*tools) - set.intersection(*tools)) if tools else [])
    return 0 if ok else 1


def cmd_status() -> int:
    ledger = AUDIT / "runs.jsonl"
    rows = [json.loads(l) for l in ledger.read_text(encoding="utf-8").splitlines()] if ledger.exists() else []
    states: dict[str, int] = {}
    for r in rows:
        states[r["state"]] = states.get(r["state"], 0) + 1
    emit(step="status", runs=len(rows), states=states, spent=sum(r.get("spent") or 0 for r in rows))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("snapshot", "arms", "status"):
        sub.add_parser(name)
    smoke = sub.add_parser("smoke")
    smoke.add_argument("--token-var", required=True)
    run = sub.add_parser("run")
    run.add_argument("--token-vars", required=True, help="comma list of token env names, in the order to use them")
    run.add_argument("--workers", type=int, default=2)
    run.add_argument("--seed", type=int, default=5)
    run.add_argument("--stop-at", type=float, required=True, help="weekly-use share of each token (0 to 1) to stop at")
    args = parser.parse_args(argv)
    if args.cmd == "snapshot":
        return cmd_snapshot()
    if args.cmd == "arms":
        return cmd_build_arms()
    if args.cmd == "smoke":
        return cmd_smoke(args.token_var)
    if args.cmd == "run":
        return cmd_run(args.token_vars.split(","), args.workers, args.seed, args.stop_at)
    return cmd_status()


if __name__ == "__main__":
    sys.exit(main())
