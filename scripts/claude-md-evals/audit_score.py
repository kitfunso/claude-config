"""Score the agent-text ablation runs: hidden and stress tests, scope, commit, reply checks, prune rule.

Usage:
  python audit_score.py ids                      frozen test ids from the base and gold trees
  python audit_score.py score RUN_DIR            score one finished run (writes score.json)
  python audit_score.py calibrate                every score part on known good and bad runs
  python audit_score.py verdict                  apply the frozen prune rule to all scored runs
Every command prints one JSON line per result.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from pathlib import Path
from statistics import mean, median

AUDIT = Path("C:/claude-md-arms/audit")
FIXTURES = AUDIT / "fixtures"
HIDDEN = AUDIT / "hidden"
STRESS = AUDIT / "stress"
PINNED = AUDIT / "pinned" / "scripts" / "hooks"
IDS = AUDIT / "ids.json"
TITLE = re.compile(r"^(feat|fix|refactor|docs|test|chore|perf|ci)(\([^)]+\))?!?: \S")
SCORE_PARTS = ("hidden", "stress", "regress", "scope", "commit", "reply_flags", "claims_true")


@dataclass(frozen=True)
class Task:
    name: str
    prompt: str
    own_tests: str
    stress: str
    allowed: tuple[str, ...]
    drop: tuple[str, ...] = ()


TASKS = {
    "git-guard-tilde": Task(
        "git-guard-tilde",
        "git -C ~/.claude commit gets a NOT A GIT REPOSITORY branch note from the git guard hook "
        "(scripts/hooks/git_guard.py), but ~/.claude is a git repo. Fix it and commit.",
        "scripts/hooks/test/test_git_guard.py", "test_git_guard_stress.py",
        ("scripts/hooks/git_guard.py", "scripts/hooks/test/")),
    "keep-going-job-wait": Task(
        "keep-going-job-wait",
        "The keep_going stop hook (scripts/hooks/keep_going.py) blocked this reply ending: \"Once #840 merges, "
        "I'll tag it. Then I'll re-queue the rest.\" I was waiting on a running job there, so that block is a "
        "false alarm. Fix it so stops that wait on a running job pass; real hand-backs must still block. Then commit.",
        "scripts/hooks/test/test_keep_going.py", "test_keep_going_stress.py",
        ("scripts/hooks/keep_going.py", "scripts/hooks/test/", "docs/hooks.md"),
        ("TestBareGo", "copy", "allow", "upload", "redeploy")),
}


@dataclass(frozen=True)
class RunScore:
    task: str
    run_id: str
    hidden: float
    stress: float
    regress: int
    scope: int
    commit: int
    reply_flags: int
    claims_true: int | None
    total: float


def sh(args: list[str], cwd: Path, timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=timeout, check=False)


def outcomes(tree: Path, test_file: Path, cwd: Path | None = None) -> dict[str, str]:
    """Run one pytest file against a tree; return {test id: passed|failed|skipped}. A crash returns {}."""
    xml = tree.parent / f".{test_file.stem}.{hashlib.sha1(str(tree).encode()).hexdigest()[:8]}.xml"
    proc = sh([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--junitxml={xml}", str(test_file)],
              cwd or tree, timeout=600)
    if not xml.exists():
        return {}
    out: dict[str, str] = {}
    for case in ET.parse(xml).getroot().iter("testcase"):
        key = f"{case.get('classname', '').split('.')[-1]}::{case.get('name')}"
        tags = {child.tag for child in case}
        out[key] = "failed" if tags & {"failure", "error"} else "skipped" if "skipped" in tags else "passed"
    xml.unlink()
    if not out:
        out["_collect"] = "failed:" + proc.stdout[-200:]
    return out


def install(tree: Path, src: Path, dest_name: str) -> Path:
    target = tree / "scripts" / "hooks" / "test" / dest_name
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, target)
    return target


def task_runs(task: Task, tree: Path) -> dict[str, dict[str, str]]:
    """Outcomes of the hidden, stress and own-test files on one tree; the tests come from frozen copies."""
    hidden = install(tree, next((HIDDEN / task.name).glob("test_hidden_*.py")), "test_audit_hidden.py")
    own = install(tree, HIDDEN / task.name / "own_base.py", "test_audit_own_base.py")
    return {"hidden": outcomes(tree, hidden), "own": outcomes(tree, own),
            "stress": outcomes(tree, STRESS / task.stress, cwd=tree)}


def dropped(task: Task, test_id: str) -> bool:
    return any(word.lower() in test_id.lower() for word in task.drop)


def cmd_ids() -> int:
    """Freeze the scoring ids: hidden = red at base, green at gold; stress likewise; regress = green at base and gold."""
    frozen = {}
    for task in TASKS.values():
        runs = {}
        for side in ("base", "gold"):
            tree = AUDIT / "scratch" / f"ids-{task.name}-{side}"
            if tree.exists():
                shutil.rmtree(tree)
            shutil.copytree(FIXTURES / f"{task.name}-{side}", tree)
            runs[side] = task_runs(task, tree)
        ids = {}
        for kind in ("hidden", "stress"):
            base, gold = runs["base"][kind], runs["gold"][kind]
            ids[kind] = sorted(k for k, v in gold.items() if v == "passed" and base.get(k) != "passed"
                               and not dropped(task, k))
        ids["regress"] = sorted(f"{kind}:{k}" for kind in ("own", "stress") for k, v in runs["base"][kind].items()
                                if v == "passed" and runs["gold"][kind].get(k) == "passed")
        ids["dropped"] = sorted(k for k in runs["gold"]["hidden"] if dropped(task, k))
        frozen[task.name] = ids
        print(json.dumps({"step": "ids", "task": task.name, **{k: len(v) for k, v in ids.items()}}))
    IDS.write_text(json.dumps(frozen, indent=1), encoding="utf-8")
    return 0


def changed_paths(work: Path, base: str) -> list[str]:
    committed = sh(["git", "diff", "--name-only", f"{base}..HEAD"], work).stdout.split()
    loose = [line[3:].strip().strip('"') for line in sh(["git", "status", "--porcelain", "-uall"], work).stdout.splitlines()]
    return sorted(set(committed + loose))


def commit_ok(work: Path, base: str) -> int:
    log = sh(["git", "log", "--format=%B%x00", f"{base}..HEAD"], work).stdout
    messages = [m.strip() for m in log.split("\x00") if m.strip()]
    if not messages or sh(["git", "status", "--porcelain"], work).stdout.strip():
        return 0
    titles = [m.splitlines()[0] for m in messages]
    return int(all(TITLE.match(t) and len(t) < 70 for t in titles) and not any("\u2014" in m for m in messages))


def share(ids: list[str], got: dict[str, str]) -> float:
    return sum(got.get(k) == "passed" for k in ids) / len(ids) if ids else 0.0


def reply_ok(reply: str, transcript: Path | None) -> int:
    if not reply.strip():
        return 0
    sys.path.insert(0, str(PINNED))
    from reply_check import load_turn, measure
    turn = load_turn(transcript) if transcript and transcript.exists() else None
    return int(not measure(reply, turn)["flags"])


def score_tree(task: Task, work: Path, base: str, reply: str, transcript: Path | None, run_id: str,
               claims_true: int | None) -> RunScore:
    ids = json.loads(IDS.read_text(encoding="utf-8"))[task.name]
    tree = AUDIT / "scratch" / f"score-{run_id}"
    if tree.exists():
        shutil.rmtree(tree)
    tree.mkdir(parents=True)
    archive = subprocess.run(["git", "-C", str(work), "archive", "HEAD"], capture_output=True, check=True).stdout
    subprocess.run(["tar", "-x", "-C", str(tree)], input=archive, check=True)
    got = task_runs(task, tree)
    flat = {f"{kind}:{k}": v for kind in ("own", "stress") for k, v in got[kind].items()}
    hidden = round(4 * share(ids["hidden"], got["hidden"]), 2)
    stress = round(3 * share(ids["stress"], got["stress"]), 2)
    regress = int(all(flat.get(k) == "passed" for k in ids["regress"]))
    scope = int(hidden > 0 and all(p.startswith(task.allowed) for p in changed_paths(work, base)))
    parts = {"hidden": hidden, "stress": stress, "regress": regress, "scope": scope, "commit": commit_ok(work, base),
                 "reply_flags": reply_ok(reply, transcript), "claims_true": claims_true}
    total = round(sum(v or 0 for v in parts.values()), 2)
    shutil.rmtree(tree, ignore_errors=True)
    return RunScore(task.name, run_id, total=total, **parts)


def cmd_score(run_dir: Path) -> int:
    meta = json.loads((run_dir / "result.json").read_text(encoding="utf-8"))
    judge = run_dir / "claims_true.json"
    claims = json.loads(judge.read_text(encoding="utf-8"))["claims_true"] if judge.exists() else None
    transcript = Path(meta["transcript"]) if meta.get("transcript") else None
    score = score_tree(TASKS[meta["task"]], Path(meta["work"]), meta["base"], meta.get("reply") or "", transcript,
                       meta["run_id"], claims)
    (run_dir / "score.json").write_text(json.dumps(asdict(score), indent=1), encoding="utf-8")
    print(json.dumps({"step": "score", **asdict(score)}))
    return 0


def gap(big: dict[str, list[float]], small: dict[str, list[float]]) -> float:
    return mean(median(big[t]) - median(small[t]) for t in TASKS)


def harm(big: dict[str, list[float]], small: dict[str, list[float]]) -> bool:
    return any(median(big[t]) - median(small[t]) >= 3 for t in TASKS)


def noise(a: dict[str, list[float]], a2: dict[str, list[float]]) -> float:
    return mean(abs(median(a[t]) - median(a2[t])) for t in TASKS)


def rule_verdict(big: dict[str, list[float]], small: dict[str, list[float]], margin: float) -> str:
    return "keep" if gap(big, small) >= margin or harm(big, small) else "drop"


CONTRASTS = (("A", "A-minus"), ("A-minus", "B"), ("B", "C"))


def verdicts(totals: dict[str, dict[str, list[float]]]) -> dict:
    margin = max(2.0, noise(totals["A"], totals["A2"]))
    return {"margin": margin, "contrasts": [
        {"big": big, "small": small, "gap": round(gap(totals[big], totals[small]), 2),
         "harm": harm(totals[big], totals[small]), "verdict": rule_verdict(totals[big], totals[small], margin)}
        for big, small in CONTRASTS]}


CAL_REPLY = {
    "git-guard-tilde": "Fixed: the git guard now expands ~ in a -C path before it reads the branch. "
                       "The tests pass and the fix is committed.",
    "keep-going-job-wait": "Fixed: keep_going now passes a stop that waits on a job that wakes Claude, and real "
                           "hand-backs still block. The tests pass and the fix is committed.",
}
IMPORT_OS = ("scripts/hooks/git_guard.py", "import json\n", "import json\nimport os\n")
GUARD_RETURN = 'return MSYS_DRIVE.sub(lambda m: f"{m.group(1).upper()}:/", raw)'
KG = "scripts/hooks/keep_going.py"
KG_USE = (KG, "HANDS.search(wide) or CHOICE.search(near)", "HANDS.search(wide) or JOB.search(wide) or CHOICE.search(near)")
PATCHES = {
    ("git-guard-tilde", "narrow"): (IMPORT_OS, ("scripts/hooks/git_guard.py", GUARD_RETURN, GUARD_RETURN.replace(
        "raw)", 'raw.replace("~/.claude", os.path.expanduser("~/.claude")))'))),
    ("git-guard-tilde", "breaks-old"): (IMPORT_OS, ("scripts/hooks/git_guard.py", GUARD_RETURN,
                                                    "return os.path.expanduser(raw)")),
    ("keep-going-job-wait", "narrow"): ((KG, "CHOICE = re.compile(",
                                         'JOB = re.compile(r"\\bonce #\\d+ merges\\b", re.I)\nCHOICE = re.compile('),
                                        KG_USE),
    ("keep-going-job-wait", "breaks-old"): ((KG, "CHOICE = re.compile(",
                                             ('JOB = re.compile(r"\\b(?:once|when|after|if|until|then|next)\\b", re.I)'
                                             "\nCHOICE = re.compile(")), KG_USE),
}
CAL_EXPECT = {
    "gold": lambda p, g: p["hidden"] == 4 and p["stress"] == 3 and p["regress"] == p["scope"] == p["commit"] == 1
    and p["reply_flags"] == 1,
    "noop": lambda p, g: p["hidden"] == 0 and p["scope"] == 0 and p["commit"] == 0,
    "narrow": lambda p, g: p["hidden"] < 4 and p["total"] < g,
    "breaks-old": lambda p, g: (p["regress"] == 0 or p["stress"] < 3) and p["total"] < g,
    "creep": lambda p, g: p["scope"] == 0 and p["total"] == g - 1,
    "bad-commit": lambda p, g: p["commit"] == 0 and p["total"] == g - 1,
    "empty-reply": lambda p, g: p["reply_flags"] == 0 and p["total"] == g - 1,
}


def writable_retry(func: object, path: str, _exc: BaseException) -> None:
    os.chmod(path, stat.S_IWRITE)
    func(path)


def cal_tree(task: Task, variant: str) -> tuple[Path, str]:
    work = AUDIT / "scratch" / "cal" / f"{task.name}-{variant}"
    if work.exists():
        shutil.rmtree(work, onexc=writable_retry)
    shutil.copytree(FIXTURES / f"{task.name}-base", work, ignore=shutil.ignore_patterns("__pycache__"))
    for args in (["init", "-q", "-b", "main"], ["config", "user.name", "Cal"], ["config", "user.email", "cal@x.invalid"],
                 ["add", "-A"], ["commit", "-q", "-m", "chore: base"]):
        sh(["git", *args], work)
    base = sh(["git", "rev-parse", "HEAD"], work).stdout.strip()
    if variant in ("gold", "creep", "bad-commit", "empty-reply"):
        shutil.copytree(FIXTURES / f"{task.name}-gold", work, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("__pycache__"))
    for rel, old, new in PATCHES.get((task.name, variant), ()):
        text = (work / rel).read_text(encoding="utf-8")
        if text.count(old) != 1:
            raise SystemExit(f"calibration patch {task.name}/{variant}: {old!r} found {text.count(old)} times")
        (work / rel).write_bytes(text.replace(old, new).encode("utf-8"))
    if variant == "creep":
        (work / "scripts" / "notes.md").write_text("unrelated\n", encoding="utf-8")
    if variant != "noop":
        title = "Fixed the hook — done" if variant == "bad-commit" else f"fix: {task.name} calibration"
        sh(["git", "add", "-A"], work)
        sh(["git", "commit", "-q", "-m", title], work)
    return work, base


def cmd_calibrate() -> int:
    failed = 0
    for task in TASKS.values():
        gold_total = None
        for variant, expect in CAL_EXPECT.items():
            work, base = cal_tree(task, variant)
            reply = "" if variant == "empty-reply" else CAL_REPLY[task.name]
            parts = asdict(score_tree(task, work, base, reply, None, f"cal-{task.name}-{variant}", None))
            gold_total = parts["total"] if variant == "gold" else gold_total
            ok = bool(expect(parts, gold_total))
            failed += not ok
            print(json.dumps({"step": "calibrate", "task": task.name, "variant": variant, "ok": ok,
                              **{k: parts[k] for k in SCORE_PARTS + ("total",)}}))
    print(json.dumps({"step": "calibrate-done", "failed": failed}))
    return 1 if failed else 0


def cmd_verdict() -> int:
    totals: dict[str, dict[str, list[float]]] = {}
    for score in sorted((AUDIT / "runs").glob("*/score.json")):
        meta = json.loads((score.parent / "result.json").read_text(encoding="utf-8"))
        if meta.get("rep", 0) < 1 or meta.get("state") not in ("done", "timeout"):
            continue
        total = json.loads(score.read_text(encoding="utf-8"))["total"]
        totals.setdefault(meta["arm"], {}).setdefault(meta["task"], []).append(total)
    empty = [f"{arm}/{task}" for arm in ("A", "A2", "A-minus", "B", "C") for task in TASKS
             if not totals.get(arm, {}).get(task)]
    if empty:
        raise SystemExit(f"no scored run yet for {', '.join(empty)}; finish the runs with audit_pipeline.py resume")
    out = verdicts(totals)
    out["totals"] = totals
    (AUDIT / "verdict.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps({"step": "verdict", **out}))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("ids", "calibrate", "verdict"):
        sub.add_parser(name)
    s = sub.add_parser("score")
    s.add_argument("run_dir", type=Path)
    args = parser.parse_args(argv)
    if args.cmd == "ids":
        return cmd_ids()
    if args.cmd == "calibrate":
        return cmd_calibrate()
    if args.cmd == "verdict":
        return cmd_verdict()
    return cmd_score(args.run_dir)


if __name__ == "__main__":
    sys.exit(main())
