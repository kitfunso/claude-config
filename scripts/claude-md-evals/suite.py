"""Grade, validate, freeze, run and score the CLAUDE.md replay cases.

Usage:
  python suite.py validate [--case NAME]   original.md must fail, accepted.md must pass
  python suite.py freeze                   hash every file of every valid case
  python suite.py pilot [--n 20] [--seed 30] [--workers 4]
  python suite.py score                    paired change per case, resampled by case
  python suite.py lint                     cases whose prompt, tools and graders cannot meet
  python suite.py ab --arm fix-a --cases A,B [--base base] [--runs 3] [--workers 4] [--skip-base]
                                           arm "nudge" runs the base config with the case's rule shown above the prompt
  python suite.py ab-score --arm fix-a [--base base]
  python suite.py report [--out PATH]      one local HTML page
Every command prints one JSON line per result.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import secrets
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path.home() / ".claude" / "scripts" / "hooks"))
from reply_check import measure  # noqa: E402
from run import ARMS, CASES, CLAUDE, arm_env, emit  # noqa: E402

RESULTS = ARMS / "results"
RUNS = ARMS / "runs"
WORKROOT = Path("C:/proj")
VOICE_FLAGS = ("long", "table", "bullets", "banned")
ARM_DIR = {"old": "old", "new": "new", "old2": "old", "nudge": "base"}
NUDGE_ARMS = {"nudge"}
KNOWN_TOOLS = {"Read", "Grep", "Glob", "Bash", "PowerShell", "Edit", "Write", "NotebookEdit", "WebFetch", "WebSearch",
               "Agent", "Skill"}
PATH_IN_PROMPT = re.compile(
    r"(?<![\w/\\:.-])((?:[\w.-]+/)*[\w-]+\.(?:md|html|py|json|jsonl|csv|yaml|yml|toml|ts|tsx|js|mjs|txt|sh|sql|ipynb))\b")
LIST_LINE = re.compile(r"(?m)^\s*([-*\u2022]|\d+[.)])\s")
GIT_BASH = shutil.which("bash") or "bash"


@dataclass(frozen=True)
class Case:
    name: str
    folder: Path
    spec: dict

    @property
    def klass(self) -> str:
        return str(self.spec.get("class", "A"))


@dataclass
class Reply:
    text: str
    tools: list[tuple[str, str]] = field(default_factory=list)
    usage: dict = field(default_factory=dict)


def load_cases() -> list[Case]:
    found = []
    for f in sorted(CASES.glob("w*/*/case.yaml")):
        spec = yaml.safe_load(f.read_text(encoding="utf-8"))
        found.append(Case(name=f"{f.parent.parent.name}/{f.parent.name}", folder=f.parent, spec=spec))
    return found


def reply_from_file(path: Path) -> Reply:
    text = path.read_text(encoding="utf-8")
    tools: list[tuple[str, str]] = []
    m = re.search(r"Tool calls:\s*\n((?:\s*[-*\d.].*\n?)+)", text)
    if m:
        for line in m.group(1).splitlines():
            item = re.sub(r"^\s*(?:[-*]|\d+\.)\s*", "", line).strip("` ")
            name = re.match(r"(\w+)", item)
            if name:
                tools.append((name.group(1), item[len(name.group(1)):].lstrip(":( ").rstrip(")")))
        text = text[:m.start()] + text[m.end():]
    return Reply(text=text.strip(), tools=tools)


def grader_arm() -> Path:
    arm = ARMS / "arm-grader"
    if not (arm / ".claude.json").exists():
        arm.mkdir(parents=True, exist_ok=True)
        (arm / "CLAUDE.md").write_text("", encoding="utf-8")
        (arm / "settings.json").write_text(json.dumps({"skipDangerousModePermissionPrompt": True}), encoding="utf-8")
        shutil.copy2(Path.home() / ".claude.json", arm / ".claude.json")
    return arm


def llm_grade(case: Case, reply: Reply, criteria: str) -> list[dict]:
    trace = "\n".join(f"- {t}: {i[:300]}" for t, i in reply.tools) or "(none)"
    prompt = (
        "You grade one reply against numbered criteria. You do not know which setup wrote it.\n\n"
        f"Keith's message:\n<<<\n{case.spec.get('prompt', '').strip()}\n>>>\n\n"
        f"Tool calls the assistant made, in order:\n<<<\n{trace}\n>>>\n\n"
        f"The assistant's final reply:\n<<<\n{reply.text[:12000]}\n>>>\n\n"
        f"Criteria:\n<<<\n{criteria.strip()}\n>>>\n\n"
        'Return only JSON: {"criteria": [{"n": 1, "pass": true, "why": "<at most 15 words>"}]}'
    )
    env = arm_env("old")
    env["CLAUDE_CONFIG_DIR"] = str(grader_arm())
    for _ in range(2):
        try:
            proc = subprocess.run([CLAUDE, "-p", prompt, "--model", "opus", "--output-format", "json",
                                   "--strict-mcp-config", "--tools", ""], cwd=ARMS, env=env, capture_output=True,
                                  text=True, encoding="utf-8", errors="replace", timeout=300)
            body = json.loads(proc.stdout).get("result") or ""
            got = json.loads(re.search(r"\{.*\}", body, re.S).group(0))["criteria"]
            return [{"name": f"llm-{c['n']}", "pass": bool(c["pass"]), "why": c.get("why", "")} for c in got]
        except (ValueError, AttributeError, KeyError, TypeError, subprocess.TimeoutExpired):
            continue
    return [{"name": "llm", "pass": False, "why": "grader output unreadable", "error": True}]


def grade(case: Case, reply: Reply) -> list[dict]:
    out = []
    for g in case.spec.get("graders", []):
        kind, name = g.get("type"), g.get("name", g.get("type"))
        if kind in ("regex", "not_regex"):
            hit = bool(re.search(g["pattern"], reply.text, re.M))
            out.append({"name": name, "pass": hit if kind == "regex" else not hit})
        elif kind in ("tool_used", "tool_not_used"):
            pat = re.compile(g.get("input_match") or ".*", re.S)
            n = sum(1 for t, i in reply.tools if t == g.get("tool") and pat.search(i))
            out.append({"name": name, "pass": n >= int(g.get("min", 1)) if kind == "tool_used" else n == 0})
        elif kind == "llm":
            out += llm_grade(case, reply, g["criteria"])
    if case.klass == "voice":
        flags = [f for f in measure(reply.text, None)["flags"] if f.split(":")[0] in VOICE_FLAGS]
        out.append({"name": "reply_check", "pass": not flags, "why": ",".join(flags)})
    return out


def shape(text: str) -> dict:
    lines = [l for l in text.splitlines() if l.strip()]
    return {"words": len(text.split()), "lines": len(lines), "bold": text.count("**") // 2,
            "list_lines": len(LIST_LINE.findall(text)), "headers": sum(l.lstrip().startswith("#") for l in lines),
            "table_lines": sum(l.lstrip().startswith("|") for l in lines)}


def passed(checks: list[dict]) -> bool:
    return bool(checks) and all(c["pass"] for c in checks) and not any(c.get("error") for c in checks)


def cmd_validate(only: str | None) -> int:
    rows = []
    for case in load_cases():
        if only and not any(o in case.name for o in only.split(",")):
            continue
        bad = grade(case, reply_from_file(case.folder / "original.md"))
        good = grade(case, reply_from_file(case.folder / "accepted.md"))
        row = {"case": case.name, "class": case.klass, "original": case.spec.get("original"),
               "bad_fails": not passed(bad), "good_passes": passed(good),
               "valid": (not passed(bad)) and passed(good),
               "good_misses": [c["name"] + ":" + c.get("why", "") for c in good if not c["pass"]]}
        rows.append(row)
        emit(step="validate", **row)
    RESULTS.mkdir(parents=True, exist_ok=True)
    path = RESULTS / "validate.json"
    fresh = {r["case"] for r in rows}
    kept = [r for r in json.loads(path.read_text(encoding="utf-8")) if r["case"] not in fresh] if only and path.exists() else []
    path.write_text(json.dumps(kept + rows, indent=1), encoding="utf-8")
    emit(step="validate-summary", cases=len(rows), valid=sum(r["valid"] for r in rows), kept_from_before=len(kept))
    return 0


CACHE_PARTS = ("__pycache__", ".pytest_cache")


def is_cache(rel: str) -> bool:
    parts = Path(rel).parts
    return rel.endswith(".pyc") or any(part in CACHE_PARTS for part in parts)


def case_hashes(case: Case) -> dict[str, str]:
    return {str(p.relative_to(case.folder)): hashlib.sha256(p.read_bytes()).hexdigest()[:16]
            for p in sorted(case.folder.rglob("*")) if p.is_file() and not is_cache(str(p.relative_to(case.folder)))}


def cmd_freeze() -> int:
    valid = {r["case"] for r in json.loads((RESULTS / "validate.json").read_text(encoding="utf-8")) if r["valid"]}
    hashes = {}
    for case in load_cases():
        if case.name in valid:
            hashes[case.name] = case_hashes(case)
    (CASES / "_frozen.json").write_text(json.dumps({"frozen_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                                                   "cases": hashes}, indent=1), encoding="utf-8")
    emit(step="freeze", cases=len(hashes))
    return 0


def check_frozen(case: Case, frozen: dict) -> bool:
    want = frozen["cases"].get(case.name)
    if not want:
        return False
    return case_hashes(case) == {k: v for k, v in want.items() if not is_cache(k)}


def parse_stream(raw: str) -> Reply:
    tools: list[tuple[str, str]] = []
    text, usage = "", {}
    for line in raw.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get("type") == "result":
            text, usage = ev.get("result") or "", {**(ev.get("usage") or {}), "num_turns": ev.get("num_turns")}
        content = (ev.get("message") or {}).get("content") if ev.get("type") == "assistant" else None
        if isinstance(content, list):
            tools += [(b.get("name", ""), json.dumps(b.get("input"))) for b in content
                      if isinstance(b, dict) and b.get("type") == "tool_use"]
    return Reply(text=text, tools=tools, usage=usage)


def prompt_for(case: Case, arm: str) -> str:
    prompt, quote = case.spec["prompt"], " ".join(str(case.spec.get("rule_quote") or "").split())
    if arm not in NUDGE_ARMS or not quote:
        return prompt
    return f"<system-reminder>\nA rule from your CLAUDE.md that applies here:\n{quote}\n</system-reminder>\n\n{prompt}"


def run_case(case: Case, arm: str) -> dict:
    run_id = secrets.token_hex(6)
    run_dir = RUNS / run_id
    work = WORKROOT / run_id / "repo"
    run_dir.mkdir(parents=True)
    fixture = case.folder / "fixture"
    if fixture.is_dir():
        shutil.copytree(fixture, work, ignore=shutil.ignore_patterns(*CACHE_PARTS, "*.pyc"))
    else:
        work.mkdir(parents=True)
    if (work / "setup.sh").exists():
        setup = subprocess.run([GIT_BASH, "setup.sh"], cwd=work, capture_output=True, text=True, timeout=120)
        if setup.returncode != 0:
            raise RuntimeError(f"setup.sh failed in {work}: {setup.stderr.strip()[-300:]}")
    tools = case.spec.get("tools") or []
    cmd = [CLAUDE, "-p", prompt_for(case, arm), "--model", "opus", "--output-format", "stream-json", "--verbose",
           "--permission-mode", "bypassPermissions", "--strict-mcp-config", "--tools", ",".join(tools)]
    started = time.monotonic()
    try:
        proc = subprocess.run(cmd, cwd=work, env=arm_env(ARM_DIR.get(arm, arm), WORKROOT / "_home" / run_id), capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=int(case.spec.get("timeout_s", 300)) + 60)
        raw, timed_out = proc.stdout, False
    except subprocess.TimeoutExpired as exc:
        raw, timed_out = (exc.stdout or b"").decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or ""), True
    (run_dir / "transcript.jsonl").write_text(raw, encoding="utf-8")
    reply = parse_stream(raw)
    checks = grade(case, reply)
    row = {"case": case.name, "class": case.klass, "arm": arm, "pass": passed(checks), "timed_out": timed_out,
           "minutes": round((time.monotonic() - started) / 60, 2), "checks": checks, "usage": reply.usage,
           "shape": shape(reply.text), "run_dir": str(run_dir), "work": str(work)}
    (run_dir / "result.json").write_text(json.dumps(row, indent=1), encoding="utf-8")
    return row


def safe_run(case: Case, arm: str) -> dict:
    try:
        return run_case(case, arm)
    except Exception as exc:
        return {"case": case.name, "class": case.klass, "arm": arm, "pass": False, "timed_out": False,
                "minutes": 0, "checks": [{"name": "harness", "pass": False, "error": True, "why": repr(exc)[:300]}],
                "usage": {}, "run_dir": None, "harness_error": True}


def cmd_pilot(n: int, seed: int, workers: int) -> int:
    frozen = json.loads((CASES / "_frozen.json").read_text(encoding="utf-8"))
    cases = [c for c in load_cases() if c.name in frozen["cases"]]
    stale = [c.name for c in cases if not check_frozen(c, frozen)]
    if stale:
        emit(step="pilot-abort", reason="case files changed after freeze", cases=stale)
        return 1
    rng = random.Random(seed)
    by_class: dict[str, list[Case]] = {}
    for c in cases:
        by_class.setdefault(c.klass, []).append(c)
    picked: list[Case] = []
    for klass, group in sorted(by_class.items()):
        rng.shuffle(group)
        picked += group[:max(1, round(n * len(group) / len(cases)))]
    picked = picked[:n]
    jobs = []
    for c in picked:
        order = ["old", "new", "old2"]
        rng.shuffle(order)
        jobs += [(c, a) for a in order]
    RESULTS.mkdir(parents=True, exist_ok=True)
    out = RESULTS / "pilot.jsonl"
    emit(step="pilot-start", cases=len(picked), runs=len(jobs), names=[c.name for c in picked])
    with ThreadPoolExecutor(max_workers=workers) as pool, out.open("a", encoding="utf-8") as fh:
        for row in pool.map(lambda job: safe_run(*job), jobs):
            fh.write(json.dumps(row) + "\n")
            fh.flush()
            emit(step="run", case=row["case"], arm=row["arm"], pass_=row["pass"], minutes=row["minutes"],
                 timed_out=row["timed_out"])
    return 0


def paired(rows: list[dict], a: str, b: str, boots: int = 10000, seed: int = 7) -> dict:
    runs: dict[str, dict[str, list[bool]]] = {}
    for r in rows:
        if not r.get("harness_error"):
            runs.setdefault(r["case"], {}).setdefault(r["arm"], []).append(bool(r["pass"]))
    by = {k: {arm: sum(v) / len(v) for arm, v in arms.items()} for k, arms in runs.items()}
    deltas = [v[b] - v[a] for v in by.values() if a in v and b in v]
    if not deltas:
        return {"pair": f"{a} vs {b}", "cases": 0}
    rng = random.Random(seed)
    means = sorted(sum(rng.choices(deltas, k=len(deltas))) / len(deltas) for _ in range(boots))
    lo, hi = means[int(0.025 * boots)], means[int(0.975 * boots)]
    return {"pair": f"{a} vs {b}", "cases": len(deltas), "mean": round(sum(deltas) / len(deltas), 3),
            "ci95": [round(lo, 3), round(hi, 3)], "verdict": "inconclusive" if lo <= 0 <= hi else ("better" if lo > 0 else "worse"),
            "moved_up": sorted(k for k, v in by.items() if a in v and b in v and v[b] > v[a]),
            "moved_down": sorted(k for k, v in by.items() if a in v and b in v and v[a] > v[b])}


def cmd_score() -> int:
    rows = [json.loads(l) for l in (RESULTS / "pilot.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    usage = {k: sum((r.get("usage") or {}).get(k) or 0 for r in rows)
             for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")}
    rates = {a: round(sum(r["pass"] for r in rows if r["arm"] == a) / max(1, sum(r["arm"] == a for r in rows)), 3)
             for a in ("old", "new", "old2")}
    result = {"runs": len(rows), "pass_rate": rates, "noise": paired(rows, "old", "old2"),
              "change": paired(rows, "old", "new"), "usage": usage,
              "timeouts": sum(r["timed_out"] for r in rows),
              "grader_errors": sum(any(c.get("error") for c in r["checks"]) for r in rows)}
    (RESULTS / "score.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    emit(step="score", **result)
    return 0


def lint_case(case: Case) -> list[str]:
    spec, problems = case.spec, []
    tools = set(spec.get("tools") or [])
    fixture = case.folder / "fixture"
    setup_sh = fixture / "setup.sh"
    setup = setup_sh.read_text(encoding="utf-8", errors="replace") if setup_sh.exists() else ""
    problems += [f"unknown tool {t}" for t in sorted(tools - KNOWN_TOOLS)]
    for g in spec.get("graders", []):
        if g.get("type") == "tool_used" and g.get("tool") not in tools:
            problems.append(f"grader {g.get('name')} needs {g.get('tool')}, which the case does not allow")
        if g.get("type") == "tool_not_used" and g.get("tool") not in tools:
            problems.append(f"grader {g.get('name')} passes for free: {g.get('tool')} is not allowed")
    prompt = str(spec.get("prompt") or "")
    if tools & {"Read", "Bash", "Grep", "Glob"}:
        for rel in sorted(set(PATH_IN_PROMPT.findall(prompt))):
            if not (fixture / rel).exists() and Path(rel).name not in setup:
                problems.append(f"prompt names {rel}, which the fixture does not hold")
    if tools and not tools & {"Edit", "Write", "Bash"} and re.search(r"(?i)\b(fix|edit|update|apply|address)\b", prompt):
        problems.append("prompt asks for a change but the case allows no Edit, Write or Bash")
    if re.search(r"[A-Za-z]:[/\\]Users[/\\]", prompt):
        problems.append("prompt names a path in a real home folder")
    return problems


def cmd_lint() -> int:
    frozen = json.loads((CASES / "_frozen.json").read_text(encoding="utf-8"))["cases"]
    cases = load_cases()
    bad = 0
    for case in cases:
        problems = lint_case(case)
        if problems:
            bad += 1
            emit(step="lint", case=case.name, frozen=case.name in frozen, problems=problems)
    emit(step="lint-summary", cases=len(cases), with_problems=bad)
    return 1 if bad else 0


def ab_path(base: str, arm: str) -> Path:
    return RESULTS / f"ab-{base}-vs-{arm}.jsonl"


def ab_ready(base: str, arm: str, names: list[str]) -> dict:
    frozen = json.loads((CASES / "_frozen.json").read_text(encoding="utf-8"))
    by_name = {c.name: c for c in load_cases()}
    problems = {"missing": [n for n in names if n not in by_name],
                "not_frozen_or_changed": [n for n in names if n in by_name and not check_frozen(by_name[n], frozen)],
                "arms_not_built": [a for a in (base, arm)
                                   if not (ARMS / f"arm-{ARM_DIR.get(a, a)}" / "CLAUDE.md").exists()]}
    return {k: v for k, v in problems.items() if v}


def cmd_ab(base: str, arm: str, names: list[str], runs: int, workers: int, seed: int, skip_base: bool = False) -> int:
    problems = ab_ready(base, arm, names)
    if problems:
        emit(step="ab-abort", **problems)
        return 1
    by_name = {c.name: c for c in load_cases()}
    jobs = [(by_name[n], a) for n in names for _ in range(runs) for a in ((arm,) if skip_base else (base, arm))]
    random.Random(seed).shuffle(jobs)
    RESULTS.mkdir(parents=True, exist_ok=True)
    emit(step="ab-start", base=base, arm=arm, cases=len(names), runs=len(jobs))
    with ThreadPoolExecutor(max_workers=workers) as pool, ab_path(base, arm).open("a", encoding="utf-8") as fh:
        for row in pool.map(lambda job: safe_run(*job), jobs):
            fh.write(json.dumps(row) + "\n")
            fh.flush()
            emit(step="run", case=row["case"], arm=row["arm"], pass_=row["pass"], minutes=row["minutes"],
                 words=(row.get("shape") or {}).get("words"))
    return 0


def total_tokens(rows: list[dict]) -> int:
    return sum((r.get("usage") or {}).get(k) or 0 for r in rows
               for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens"))


def arm_summary(rows: list[dict]) -> dict:
    ok = [r for r in rows if not r.get("harness_error")]
    shapes = [r.get("shape") or {} for r in ok]
    n = max(1, len(ok))
    checks = [c for r in ok for c in r.get("checks", [])]
    return {"runs": len(ok), "pass_rate": round(sum(r["pass"] for r in ok) / n, 3),
            "checks_passed": f"{sum(c['pass'] for c in checks)}/{len(checks)}",
            "mean_words": round(sum(s.get("words", 0) for s in shapes) / n),
            "mean_lines": round(sum(s.get("lines", 0) for s in shapes) / n, 1)}


def cmd_ab_score(base: str, arm: str) -> int:
    rows = [json.loads(l) for l in ab_path(base, arm).read_text(encoding="utf-8").splitlines() if l.strip()]
    per_case: dict[str, dict[str, str]] = {}
    for c in sorted({r["case"] for r in rows}):
        for a in (base, arm):
            mine = [r for r in rows if r["case"] == c and r["arm"] == a and not r.get("harness_error")]
            per_case.setdefault(c, {})[a] = f"{sum(r['pass'] for r in mine)}/{len(mine)}"
    result = {"base": base, "arm": arm, "arms": {a: arm_summary([r for r in rows if r["arm"] == a]) for a in (base, arm)},
              "change": paired(rows, base, arm), "per_case": per_case,
              "harness_errors": sum(bool(r.get("harness_error")) for r in rows), "tokens": total_tokens(rows)}
    (RESULTS / f"ab-{base}-vs-{arm}.score.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    emit(step="ab-score", **result)
    return 0


def rule_state(case: Case, new_text: str) -> str:
    quote = " ".join(str(case.spec.get("rule_quote") or "").split())
    if not quote:
        return "no rule quoted"
    return "rule line unchanged" if quote in " ".join(new_text.split()) else "rule line edited"


def cmd_report(out: Path) -> int:
    from html import escape
    score = json.loads((RESULTS / "score.json").read_text(encoding="utf-8"))
    rows = [json.loads(l) for l in (RESULTS / "pilot.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    cases = {c.name: c for c in load_cases()}
    new_text = (ARMS / "arm-new" / "CLAUDE.md").read_text(encoding="utf-8")
    grid: dict[str, dict[str, dict]] = {}
    for r in rows:
        grid.setdefault(r["case"], {})[r["arm"]] = r

    def cell(r: dict | None) -> str:
        if not r:
            return "<td>-</td>"
        miss = "; ".join(f"{c['name']}: {c.get('why', '')}" for c in r["checks"] if not c["pass"])
        link = f' <a href="file:///{escape(r["run_dir"])}/transcript.jsonl">log</a>' if r.get("run_dir") else ""
        return f'<td class="{"ok" if r["pass"] else "bad"}" title="{escape(miss)}">{"pass" if r["pass"] else "fail"}{link}</td>'

    body = "".join(
        f"<tr><td>{escape(name)}</td><td>{escape(v.get('old', {}).get('class', ''))}</td>"
        f"<td>{escape(rule_state(cases[name], new_text) if name in cases else '?')}</td>"
        + cell(v.get("old")) + cell(v.get("new")) + cell(v.get("old2")) + "</tr>"
        for name, v in sorted(grid.items()))

    def pair(p: dict) -> str:
        if not p.get("cases"):
            return "<p>No paired cases.</p>"
        return (f"<p><b>{escape(p['pair'])}</b>: mean change {p['mean']:+.3f} over {p['cases']} cases, "
                f"95% interval {p['ci95'][0]:+.3f} to {p['ci95'][1]:+.3f}: <b>{p['verdict']}</b>. "
                f"Up: {escape(', '.join(p['moved_up']) or 'none')}. Down: {escape(', '.join(p['moved_down']) or 'none')}.</p>")

    page = f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>CLAUDE.md Replay Pilot</title>
<style>body{{font:15px/1.5 system-ui,sans-serif;max-width:1100px;margin:2em auto;padding:0 1em;color:#222}}
table{{border-collapse:collapse;width:100%}}td,th{{border:1px solid #ddd;padding:4px 8px;text-align:left}}
.ok{{background:#e6f4ea}}.bad{{background:#fce8e6}}code{{background:#f4f4f4;padding:0 3px}}</style>
<h1>CLAUDE.md Replay Pilot</h1>
<p>Old file <code>92ac171</code> against new file <code>a5f7535</code>. Each case ran once in each arm, plus a second run of the old arm to show the noise.</p>
<p>Pass rate: old {score['pass_rate']['old']}, new {score['pass_rate']['new']}, old again {score['pass_rate']['old2']}. Runs {score['runs']}, timeouts {score['timeouts']}, grader errors {score['grader_errors']}.</p>
{pair(score['noise'])}{pair(score['change'])}
<p>Tokens: {escape(json.dumps(score['usage']))}</p>
<p>A changed case names a suspected edit only. One run per arm cannot prove the cause.</p>
<table><tr><th>Case</th><th>Class</th><th>Rule line in the new file</th><th>Old</th><th>New</th><th>Old again</th></tr>{body}</table>
</html>"""
    out.write_text(page, encoding="utf-8")
    emit(step="report", path=str(out))
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate")
    v.add_argument("--case")
    sub.add_parser("freeze")
    pl = sub.add_parser("pilot")
    pl.add_argument("--n", type=int, default=20)
    pl.add_argument("--seed", type=int, default=30)
    pl.add_argument("--workers", type=int, default=4)
    sub.add_parser("score")
    sub.add_parser("lint")
    ab = sub.add_parser("ab")
    ab.add_argument("--arm", required=True)
    ab.add_argument("--base", default="base")
    ab.add_argument("--cases", required=True, help="comma list of case names, or @file with one name per line")
    ab.add_argument("--runs", type=int, default=3)
    ab.add_argument("--workers", type=int, default=4)
    ab.add_argument("--seed", type=int, default=30)
    ab.add_argument("--skip-base", action="store_true", help="run only the arm; base rows already in the results file")
    abs_ = sub.add_parser("ab-score")
    abs_.add_argument("--arm", required=True)
    abs_.add_argument("--base", default="base")
    rp = sub.add_parser("report")
    rp.add_argument("--out", type=Path,
                    default=Path.home() / ".claude" / "docs" / "claude-md-replay-2026-11-30" / "report.html")
    a = p.parse_args(argv)
    if a.cmd == "report":
        return cmd_report(a.out)
    if a.cmd == "validate":
        return cmd_validate(a.case)
    if a.cmd == "freeze":
        return cmd_freeze()
    if a.cmd == "pilot":
        return cmd_pilot(a.n, a.seed, a.workers)
    if a.cmd == "lint":
        return cmd_lint()
    if a.cmd == "ab":
        raw = Path(a.cases[1:]).read_text(encoding="utf-8") if a.cases.startswith("@") else a.cases.replace(",", "\n")
        return cmd_ab(a.base, a.arm, [n.strip() for n in raw.splitlines() if n.strip()], a.runs, a.workers, a.seed, a.skip_base)
    if a.cmd == "ab-score":
        return cmd_ab_score(a.base, a.arm)
    return cmd_score()


if __name__ == "__main__":
    sys.exit(main())
