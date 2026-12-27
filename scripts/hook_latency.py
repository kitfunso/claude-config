from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import sqlite3
import statistics
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from scipy.stats import t as student_t

CLAUDE = Path.home() / ".claude"
sys.path.insert(0, str(CLAUDE / "scripts" / "claude-md-evals"))
from run import emit, user_env

HIPPO = Path.home() / ".hippo"
GIT_BASH = Path(os.environ.get("CLAUDE_CODE_GIT_BASH_PATH") or "C:/Program Files/Git/bin/bash.exe")
FINDSTR = Path("C:/Windows/System32/findstr.exe")
NOOP = Path("C:/Windows/System32/sort.exe")
HOOK_LINE = re.compile(r"^(\S+) \[DEBUG\] Hooks: PreToolUse:Bash \[.*\] finished with status \d+ \((\d+)ms\)")
DISPATCH_LINE = re.compile(r"^(\S+) \[INFO\] \[Stall\] tool_dispatch_start tool=Bash toolUseId=(\S+)")
SESSION = "hooklat0-0000-4000-8000-000000000000"
FRESH = {"state", "cache", "projects", "sessions", "session-env", "shell-snapshots", "todos", "tasks", "file-history",
         "debug", "telemetry", "logs", "statsig", "paste-cache", "backups", "ide", "downloads", "uploads", "scorecard",
         "mirror", "coord-state", "plans", "shell-history"}
EVENTS = (("PreToolUse", "Bash"), ("PreToolUse", "Edit"), ("UserPromptSubmit", None), ("Stop", None),
          ("SessionStart", "startup"))


@dataclass(frozen=True)
class Hook:
    name: str
    argv: tuple[str, ...]


def mirror(root: Path) -> Path:
    config = root / "config"
    if config.exists():
        return config
    config.mkdir(parents=True)
    for child in CLAUDE.iterdir():
        target = config / child.name
        if child.name in FRESH or child.name.startswith(".credentials"):
            if child.is_dir():
                target.mkdir()
            continue
        if child.is_dir():
            subprocess.run(["cmd", "/c", "mklink", "/J", str(target), str(child)], check=True, capture_output=True)
        else:
            shutil.copy2(child, target)
    return config


def hippo_copy(root: Path) -> Path:
    home = root / "hippo"
    if (home / "hippo.db").exists():
        return home
    home.mkdir(parents=True)
    if (HIPPO / "config.json").exists():
        shutil.copy2(HIPPO / "config.json", home / "config.json")
    source = sqlite3.connect(f"file:{HIPPO / 'hippo.db'}?mode=ro", uri=True)
    target = sqlite3.connect(home / "hippo.db")
    with target:
        source.backup(target)
    source.close()
    target.close()
    return home


def matcher_hits(matcher: str | None, value: str | None) -> bool:
    if matcher in (None, "", "*") or value is None:
        return True
    return re.fullmatch(matcher, value) is not None


def hooks_for(event: str, value: str | None) -> list[Hook]:
    settings = json.loads((CLAUDE / "settings.json").read_text(encoding="utf-8"))
    out = []
    for block in settings.get("hooks", {}).get(event, []):
        if not matcher_hits(block.get("matcher"), value):
            continue
        for hook in block.get("hooks", []):
            if hook.get("type") != "command":
                continue
            if "args" in hook:
                argv = (shutil.which(hook["command"]) or hook["command"], *hook["args"])
                words = [Path(a).name for a in hook["args"] if not a.startswith("-")][:2]
                name = " ".join(words) or hook["command"]
            else:
                argv = (str(GIT_BASH), "-c", hook["command"])
                name = " ".join(hook["command"].split()[:2])
            out.append(Hook(name, argv))
    return out


def payload(event: str, value: str | None, transcript: Path, cwd: str, scratch: Path) -> bytes:
    base = {"session_id": SESSION, "transcript_path": str(transcript), "cwd": cwd, "hook_event_name": event,
            "permission_mode": "bypassPermissions"}
    if event == "PreToolUse" and value == "Bash":
        base.update(tool_name="Bash", tool_use_id="toolu_hooklat",
                    tool_input={"command": "git status", "description": "Show working tree status"})
    elif event == "PreToolUse":
        target = scratch / "edit_target.py"
        target.write_text("def total(values: list[int]) -> int:\n    return sum(values)\n", encoding="utf-8")
        base.update(tool_name="Edit", tool_use_id="toolu_hooklat",
                    tool_input={"file_path": str(target), "old_string": "sum(values)", "new_string": "sum(values or [])"})
    elif event == "UserPromptSubmit":
        base.update(prompt="So what are we applying here, be concise plainly")
    elif event == "Stop":
        base.update(stop_hook_active=False)
    elif event == "SessionStart":
        base.update(source=value or "startup")
    return json.dumps(base).encode("utf-8")


def timed(argv: tuple[str, ...], data: bytes, env: dict[str, str], cwd: str) -> tuple[float, int]:
    started = time.perf_counter()
    proc = subprocess.run(argv, input=data, capture_output=True, env=env, cwd=cwd, timeout=120, check=False)
    return (time.perf_counter() - started) * 1000, proc.returncode


def timed_together(hooks: list[Hook], data: bytes, env: dict[str, str], cwd: str) -> float:
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=len(hooks)) as pool:
        list(pool.map(lambda h: timed(h.argv, data, env, cwd), hooks))
    return (time.perf_counter() - started) * 1000


def spread(values: list[float]) -> dict:
    ordered = sorted(values)
    p90 = ordered[min(len(ordered) - 1, round(0.9 * (len(ordered) - 1)))]
    return {"n": len(values), "median_ms": round(statistics.median(values), 1), "p90_ms": round(p90, 1),
            "min_ms": round(ordered[0], 1), "mean_ms": round(statistics.fmean(values), 1)}


def bench_env(root: Path) -> dict[str, str]:
    env = dict(os.environ)
    env.update(CLAUDE_CONFIG_DIR=str(mirror(root)), HIPPO_HOME=str(hippo_copy(root)),
               COORD_HOME=str(root / "coord-state"))
    return env


def cmd_startup(root: Path, n: int) -> None:
    env = bench_env(root)
    probes = {"python -c pass": (shutil.which("python"), "-c", "pass"),
              "python -I -S -c pass": (shutil.which("python"), "-I", "-S", "-c", "pass"),
              "node -e 0": (shutil.which("node"), "-e", "0"),
              "git bash -c true": (str(GIT_BASH), "-c", "true"),
              "findstr.exe (native)": (str(FINDSTR), "/C:rm -rf /")}
    data = b'{"tool_input":{"command":"git status"}}'
    times: dict[str, list[float]] = {name: [] for name in probes}
    for i in range(n + 2):
        for name, argv in probes.items():
            ms, _ = timed(argv, data, env, str(CLAUDE))
            if i >= 2:
                times[name].append(ms)
    for name, values in times.items():
        emit(kind="startup", probe=name, **spread(values))


def cmd_spawn(root: Path, n: int, width: int) -> None:
    env = bench_env(root)
    native = Hook("findstr", (str(FINDSTR), "/C:rm -rf /"))
    data = b'{"tool_input":{"command":"git status"}}'
    one, many = [], []
    for i in range(n + 2):
        ms, _ = timed(native.argv, data, env, str(CLAUDE))
        wide = timed_together([native] * width, data, env, str(CLAUDE))
        if i >= 2:
            one.append(ms)
            many.append(wide)
    slow = 300.0
    emit(kind="spawn", shape="1 native process", slow_share=round(sum(v > slow for v in one) / n, 3), **spread(one))
    emit(kind="spawn", shape=f"{width} native processes at once", slow_share=round(sum(v > slow for v in many) / n, 3),
         **spread(many))


def cmd_hippo(root: Path, n: int, cwd: str) -> None:
    env = bench_env(root)
    entry = Path(shutil.which("hippo") or "").parent / "node_modules" / "hippo-memory" / "bin" / "hippo.js"
    node = shutil.which("node") or "node"
    stdin = json.dumps({"session_id": SESSION, "cwd": cwd, "hook_event_name": "UserPromptSubmit",
                        "prompt": "So what are we applying here, be concise plainly"}).encode("utf-8")
    cli = (entry.parent.parent / "dist" / "cli.js").resolve().as_uri()
    probes = {"node -e 0": ((node, "-e", "0"), b""),
              "node: import dist/cli.js only": ((node, "--input-type=module", "-e", f"await import('{cli}')"), b""),
              "node hippo.js --version": ((node, str(entry), "--version"), b""),
              "node hippo.js context --pinned-only (recall from stdin)":
                  ((node, str(entry), "context", "--pinned-only", "--format", "additional-context"), stdin)}
    times: dict[str, list[float]] = {name: [] for name in probes}
    for i in range(n + 2):
        for name, (argv, data) in probes.items():
            ms, _ = timed(argv, data, env, cwd)
            if i >= 2:
                times[name].append(ms)
    for name, values in times.items():
        emit(kind="hippo", probe=name, **spread(values))


def cmd_hooks(root: Path, n: int, transcript: Path, cwd: str) -> None:
    env = bench_env(root)
    scratch = root / "work"
    scratch.mkdir(exist_ok=True)
    local = mirror(root) / "projects" / "hooklat" / f"{SESSION}.jsonl"
    local.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(transcript, local)
    emit(kind="setup", transcript_bytes=local.stat().st_size, cwd=cwd, config=env["CLAUDE_CONFIG_DIR"],
         hippo_home=env["HIPPO_HOME"])
    for event, value in EVENTS:
        hooks = hooks_for(event, value)
        data = payload(event, value, local, cwd, scratch)
        alone: dict[str, list[float]] = {h.name: [] for h in hooks}
        codes: dict[str, set[int]] = {h.name: set() for h in hooks}
        together: list[float] = []
        for i in range(n + 2):
            for hook in hooks:
                ms, code = timed(hook.argv, data, env, cwd)
                if i >= 2:
                    alone[hook.name].append(ms)
                    codes[hook.name].add(code)
            ms = timed_together(hooks, data, env, cwd)
            if i >= 2:
                together.append(ms)
        label = f"{event}:{value}" if value else event
        for hook in hooks:
            emit(kind="hook", event=label, hook=hook.name, exits=sorted(codes[hook.name]), **spread(alone[hook.name]))
        emit(kind="event", event=label, hooks=len(hooks),
             sum_of_medians_ms=round(sum(statistics.median(v) for v in alone.values()), 1), parallel=spread(together))


def epoch(value: str) -> float:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()


def long_path(path: Path) -> Path:
    return Path("\\\\?\\" + str(path.resolve())) if os.name == "nt" else path


def transcript_times(projects: Path, ids: set[str]) -> dict[str, tuple[float, float]]:
    used: dict[str, float] = {}
    done: dict[str, float] = {}
    for path in long_path(projects).rglob("*.jsonl"):
        text = path.read_text(encoding="utf-8", errors="replace")
        if not any(i in text for i in ids):
            continue
        # not splitlines(): it also cuts at U+2028, which JSON allows inside a string
        for line in filter(str.strip, text.split("\n")):
            row = json.loads(line)
            content = (row.get("message") or {}).get("content")
            if not isinstance(content, list) or "timestamp" not in row:
                continue
            for block in content:
                if block.get("type") == "tool_use" and block.get("id") in ids:
                    used[block["id"]] = epoch(row["timestamp"])
                elif block.get("type") == "tool_result" and block.get("tool_use_id") in ids:
                    done[block["tool_use_id"]] = epoch(row["timestamp"])
    return {i: (used[i], done[i]) for i in ids if i in used and i in done}


def harness_calls(log: Path) -> dict[str, tuple[float, float]]:
    calls: dict[str, tuple[float, float]] = {}
    spans: list[tuple[float, float]] = []
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
        hook = HOOK_LINE.match(line)
        start = DISPATCH_LINE.match(line)
        if hook:
            end = epoch(hook.group(1))
            spans.append((end - int(hook.group(2)) / 1000, end))
        elif start:
            wall = (max(e for _, e in spans) - min(s for s, _ in spans)) * 1000 if spans else 0.0
            calls[start.group(2)] = (wall, epoch(start.group(1)))
            spans = []
    return calls


def native_noop(column: int) -> dict:
    return {"type": "command", "command": str(NOOP), "args": [f"/+{column}", "/O", "NUL"]}


NOOP_ARMS = {
    "0-native-hooks": [],
    "1-native-hook": [native_noop(1)],
    "6-native-hooks": [native_noop(i + 1) for i in range(6)],
    "1-node-hook": [{"type": "command", "command": "node", "args": ["-e", "require('fs').readFileSync(0)"]}],
    "1-python-hook": [{"type": "command", "command": "python", "args": ["-c", "import sys; sys.stdin.read()"]}],
}


TWIN_OFF = "hooks-off-twin"
TWIN_FLAG = "hooks-off-flag-twin"
TWIN_ARMS = (*NOOP_ARMS, TWIN_OFF, TWIN_FLAG)


def arm_config(root: Path, arm: str) -> Path:
    config = mirror(root / "arms" / arm)
    settings = json.loads((config / "settings.json").read_text(encoding="utf-8"))
    settings["enabledPlugins"] = {name: False for name in settings.get("enabledPlugins", {})}
    env = settings.setdefault("env", {})
    env.pop("CLAUDE_CODE_PLUGIN_DIRS", None)
    env["CLAUDE_COORD"] = "off"
    if arm == TWIN_OFF:
        settings["disableAllHooks"] = True
    elif arm != TWIN_FLAG:
        hooks = NOOP_ARMS[arm]
        settings["hooks"] = {"PreToolUse": [{"matcher": "Bash", "hooks": hooks}]} if hooks else {}
    (config / "settings.json").write_text(json.dumps(settings, indent=2), encoding="utf-8")
    return config


Sessions = list[tuple[str, list[float]]]


def flat(sessions: Sessions) -> list[float]:
    return [v for _, series in sessions for v in series]


def session_means(sessions: Sessions, batch: str) -> list[float]:
    return [statistics.fmean(series) for name, series in sessions if name == batch]


def t_interval(diff: float, terms: list[tuple[float, int]], count: dict[str, int], method: str) -> dict:
    variance = sum(term for term, _ in terms)
    df = variance ** 2 / sum(term ** 2 / dof for term, dof in terms)
    half = student_t.ppf(0.975, df) * math.sqrt(variance)
    return {"diff": round(diff, 1), "ci95": [round(diff - half, 1), round(diff + half, 1)], **count,
            "df": round(df, 1), "method": method}


def diff_ci(a: Sessions, b: Sessions) -> dict:
    groups = [(session_means(a, batch), session_means(b, batch)) for batch in sorted({name for name, _ in a})]
    total = sum(len(ma) + len(mb) for ma, mb in groups)
    diff, terms = 0.0, []
    for ma, mb in groups:
        weight = (len(ma) + len(mb)) / total
        diff += weight * (statistics.fmean(ma) - statistics.fmean(mb))
        terms += [(weight ** 2 * statistics.variance(m) / len(m), len(m) - 1) for m in (ma, mb)]
    return t_interval(diff, terms, {"sessions": total}, "Welch t interval on session means, stratified by batch")


def e2e_configs(root: Path) -> dict[str, Path]:
    live = root / "config"
    return {"live-hooks": live, "hooks-off": live, **{arm: root / "arms" / arm / "config" for arm in TWIN_ARMS}}


def cmd_e2e(root: Path, calls: int, reps: int, token_var: str, model: str, batch: str, chosen: list[str]) -> None:
    base = bench_env(root)
    base["CLAUDE_CODE_OAUTH_TOKEN"] = user_env(token_var)
    off = ["--settings", json.dumps({"disableAllHooks": True})]
    arms = {arm: (arm_config(root, arm) if arm in TWIN_ARMS else config, off if arm in ("hooks-off", TWIN_FLAG) else [])
            for arm, config in e2e_configs(root).items() if arm in chosen}
    work, logs = root / "e2e-work", root / "e2e-debug" / batch
    work.mkdir(exist_ok=True)
    logs.mkdir(parents=True, exist_ok=True)
    prompt = (f"Use the Bash tool exactly {calls} times, one call per message, never two calls in one message. "
              "Each call runs exactly this command: echo hooklat. Write no text between calls. After the last call, "
              "reply with the single word: done.")

    def session(arm: str, rep: int, log: Path) -> None:
        config, extra = arms[arm]
        argv = ["claude", "-p", *extra, "--debug-file", str(log), "--model", model, "--allowedTools", "Bash",
                "--max-turns", str(calls + 3), prompt]
        started = time.perf_counter()
        env = {**base, "CLAUDE_CONFIG_DIR": str(config)}
        if arm in TWIN_ARMS:
            env.pop("CLAUDE_CODE_PLUGIN_DIRS", None)
        proc = subprocess.run(argv, env=env, cwd=str(work),
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900,
                              check=False)
        emit(kind="e2e-session", batch=batch, arm=arm, rep=rep, exit=proc.returncode,
             session_seconds=round(time.perf_counter() - started, 1), reply=proc.stdout.strip()[-40:])

    names = list(arms)
    warmup = root / "e2e-warmup"
    warmup.mkdir(exist_ok=True)
    session(names[0], -1, warmup / f"{batch}.log")
    for rep in range(reps):
        for arm in names if rep % 2 == 0 else names[::-1]:
            session(arm, rep, logs / f"{arm}-{rep}.log")
    cmd_e2e_read(root)


Runs = dict[tuple[str, str], dict[int, dict[str, list[float]]]]
MEASURES = ("hook_wall", "pre_dispatch", "after_dispatch", "call_gap")


def pool(runs: Runs, arm: str, batches: set[str], measure: str) -> Sessions:
    return [(batch, sessions[rep][measure]) for (batch, name), sessions in sorted(runs.items())
            if name == arm and batch in batches for rep in sorted(sessions)]


def paired_ci(runs: Runs, arm: str, base: str, batches: set[str], measure: str) -> dict | None:
    groups = []
    for batch in sorted(batches):
        a, b = runs[(batch, arm)], runs[(batch, base)]
        gaps = [statistics.fmean(a[rep][measure]) - statistics.fmean(b[rep][measure]) for rep in sorted(a.keys() & b.keys())]
        if len(gaps) > 1:
            groups.append(gaps)
    if not groups:
        return None
    total = sum(len(gaps) for gaps in groups)
    weights = [len(gaps) / total for gaps in groups]
    diff = sum(w * statistics.fmean(gaps) for w, gaps in zip(weights, groups))
    terms = [(w ** 2 * statistics.variance(gaps) / len(gaps), len(gaps) - 1) for w, gaps in zip(weights, groups)]
    return t_interval(diff, terms, {"pairs": total},
                      "paired by rep: t interval on within-rep gaps of session means, stratified by batch")


def cmd_e2e_read(root: Path) -> None:
    configs = e2e_configs(root)
    runs: Runs = {}
    for log in sorted((root / "e2e-debug").rglob("*.log")):
        arm, rep = log.stem.rsplit("-", 1)
        calls = harness_calls(log)
        times = transcript_times(configs[arm] / "projects", set(calls))
        ordered = sorted((i for i in calls if i in times), key=lambda i: calls[i][1])[1:]
        run = {"hook_wall": [calls[i][0] for i in ordered],
               "pre_dispatch": [(calls[i][1] - times[i][0]) * 1000 for i in ordered],
               "after_dispatch": [(times[i][1] - calls[i][1]) * 1000 for i in ordered],
               "call_gap": [(times[i][1] - times[i][0]) * 1000 for i in ordered]}
        runs.setdefault((log.parent.name, arm), {})[int(rep)] = run
        emit(kind="e2e-run", batch=log.parent.name, arm=arm, rep=int(rep),
             **{f"{m}_ms": [round(v) for v in series] for m, series in run.items()})
    for batch, arm in sorted(runs):
        emit(kind="e2e-batch", batch=batch, arm=arm,
             **{m: spread(flat(pool(runs, arm, {batch}, m))) for m in MEASURES})
    every = {batch for batch, _ in runs}
    for arm in configs:
        if any(name == arm for _, name in runs):
            emit(kind="e2e", arm=arm, batches=sorted(b for b, a in runs if a == arm),
                 **{m: spread(flat(pool(runs, arm, every, m))) for m in MEASURES})
    pairs = ((TWIN_OFF, "0-native-hooks"), (TWIN_FLAG, TWIN_OFF), ("hooks-off", TWIN_FLAG), ("live-hooks", "hooks-off"), ("live-hooks", "0-native-hooks"), ("1-native-hook", "0-native-hooks"), ("6-native-hooks", "0-native-hooks"),
             ("6-native-hooks", "1-native-hook"), ("hooks-off", "0-native-hooks"), ("1-node-hook", "1-native-hook"),
             ("1-python-hook", "1-native-hook"), ("1-node-hook", "0-native-hooks"), ("1-python-hook", "0-native-hooks"))
    for arm, base in pairs:
        shared = {b for b, a in runs if a == arm} & {b for b, a in runs if a == base}
        if shared:
            emit(kind="e2e-diff", arm=arm, against=base, batches=sorted(shared),
                 **{f"{m}_mean": diff_ci(pool(runs, arm, shared, m), pool(runs, base, shared, m))
                    for m in MEASURES[1:]},
                 **{f"{m}_paired": paired_ci(runs, arm, base, shared, m) for m in MEASURES[1:]})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Time this box's Claude Code hooks the way Claude Code runs them. "
                                     "Hooks run against a mirror config folder and a copy of the hippo store, so no "
                                     "live log or memory changes. Prints one JSON line per result.")
    parser.add_argument("--root", type=Path, required=True, help="scratch folder for the mirror, the hippo copy and runs")
    sub = parser.add_subparsers(dest="cmd", required=True)
    startup = sub.add_parser("startup", help="process start cost: python, node, git bash, a native exe")
    startup.add_argument("--n", type=int, default=30)
    hooks = sub.add_parser("hooks", help="each hook alone, then every hook of the event at once, per event")
    hooks.add_argument("--n", type=int, default=30)
    hooks.add_argument("--transcript", type=Path, required=True, help="a real session transcript to copy and feed")
    hooks.add_argument("--cwd", default=str(CLAUDE))
    spawn = sub.add_parser("spawn", help="one native process against several at once: how often a start runs slow")
    spawn.add_argument("--n", type=int, default=100)
    spawn.add_argument("--width", type=int, default=6)
    hippo = sub.add_parser("hippo", help="hippo's per-prompt cost split into node start and recall")
    hippo.add_argument("--n", type=int, default=20)
    hippo.add_argument("--cwd", default=str(CLAUDE))
    e2e = sub.add_parser("e2e", help="claude -p sessions per arm (live hooks, hooks off, 0, 1 and 6 native "
                         "no-op hooks, 1 Node, 1 Python, and hooks off in a twin folder by settings file or by flag), then e2e-read")
    e2e.add_argument("--calls", type=int, default=10)
    e2e.add_argument("--reps", type=int, default=3)
    e2e.add_argument("--token-var", default="Z0_SUB_TOKEN_2")
    e2e.add_argument("--model", default="sonnet")
    e2e.add_argument("--batch", required=True, help="folder name under e2e-debug for this batch of sessions")
    e2e.add_argument("--arms", nargs="+", default=["live-hooks", "hooks-off", *NOOP_ARMS],
                     choices=["live-hooks", "hooks-off", *TWIN_ARMS])
    sub.add_parser("e2e-read", help="per Bash call from saved debug logs and transcripts: hook wall time, wait from "
                   "the tool call to the command start, and tool call to result")
    args = parser.parse_args(argv)
    args.root.mkdir(parents=True, exist_ok=True)
    if args.cmd == "startup":
        cmd_startup(args.root, args.n)
    elif args.cmd == "hooks":
        cmd_hooks(args.root, args.n, args.transcript, args.cwd)
    elif args.cmd == "spawn":
        cmd_spawn(args.root, args.n, args.width)
    elif args.cmd == "hippo":
        cmd_hippo(args.root, args.n, args.cwd)
    elif args.cmd == "e2e-read":
        cmd_e2e_read(args.root)
    else:
        cmd_e2e(args.root, args.calls, args.reps, args.token_var, args.model, args.batch, args.arms)
    return 0


if __name__ == "__main__":
    sys.exit(main())
