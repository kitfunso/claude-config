"""Does a change to the Codex reviewer catch more real bugs? Past changes as first reviewed, their known bugs, and clean ones.

template: print the live review prompt; edit a copy to test a new one. run: review every case. score: one arm, or two."""
import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import critic_replay as cr
from codex_rounds import _review

sys.path.insert(0, str(Path.home() / ".claude" / "dev-framework" / "scripts"))
from review_ledger import FORMAT, REVIEW_FILE, REVIEW_ORDER

SET = Path(os.environ.get("CODEX_CATCH_SET", Path.home() / "Documents/x-bookmarks/studies/card_c4f07e10322b/set"))
BOX = Path("C:/critic-sandbox")  # codex refuses a home under %TEMP%
CODEX_HOME = Path.home() / ".codex"
CODEX = (Path.home() / "AppData/Roaming/npm/node_modules/@openai/codex/node_modules/@openai"
         / "codex-win32-x64/vendor/x86_64-pc-windows-msvc/bin/codex.exe")
CONFIG = ('model = "{model}"\nmodel_reasoning_effort = "{effort}"\nservice_tier = "fast"\napproval_policy = "never"\n'
          '\n[windows]\nsandbox = "unelevated"\n')
API_KEYS = {"OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"}  # the login runs this; a key would start API billing
PARALLEL = 3  # Codex allows this many reviews at once on this login
WEEK_SHARE = 0.5  # percent of the weekly Codex limit one review takes (12 Dec)
T95 = {4: 2.78, 6: 2.45, 8: 2.31, 10: 2.23, 15: 2.13, 30: 2.04}  # two-sided 5%, by changes minus one
TEMPLATE = ("Review only these changes: git diff {base}...{head}.\n\nGoal of the change:\n{goal}\n\n{review_file}"
            f"{REVIEW_ORDER}\n{FORMAT}")
MATCH = """You match code review findings to known bugs. The working folder holds the reviewed code.
A finding matches a bug only when it names the same defect; the same lines with another problem is no match.
End with one ```json block: {{"matches": [{{"finding": "<id>", "bug": "<id>"}}]}}, and an empty list when nothing matches.

Known bugs:
{bugs}

Findings:
{findings}"""


def cases() -> list[dict]:
    return json.loads((SET / "set.json").read_text(encoding="utf-8"))


def _git(repo: Path, *args: str, data: bytes | None = None) -> bytes:
    return subprocess.run(["git", "-C", str(repo), *args], input=data, capture_output=True, check=True).stdout


def drop(box: Path) -> None:
    """Delete a scratch folder. Git marks its objects read-only, and Windows refuses to delete those as they are."""
    def writable(remove: Callable[[str], None], path: str, _: BaseException) -> None:
        os.chmod(path, 0o700)
        remove(path)
    if box.exists():
        shutil.rmtree(cr._long(box), onexc=writable)


def build_repo(case: dict, root: Path) -> tuple[str, str]:
    """The change as two commits with no other history or remote, so a review cannot read the later fixes."""
    src = Path.home() / case["repo"]
    trees = [_git(src, "rev-parse", f"{case[k]}^{{tree}}").decode().strip() for k in ("start", "tree")]
    root.mkdir(parents=True)
    _git(root, "init", "-q")
    _git(root, "config", "core.longpaths", "true")
    objects = b"\n".join(line.split()[0] for line in _git(src, "rev-list", "--objects", *trees).splitlines())
    _git(root, "index-pack", "--stdin", data=_git(src, "pack-objects", "--stdout", "-q", data=objects + b"\n"))
    who = ("-c", "user.name=eval", "-c", "user.email=eval@example.invalid")
    base = _git(root, *who, "commit-tree", trees[0], "-m", "base").decode().strip()
    head = _git(root, *who, "commit-tree", trees[1], "-p", base, "-m", "change").decode().strip()
    _git(root, "reset", "-q", "--hard", head)
    return base, head


def saw_fixes(commands: list[str], repo: str) -> bool:
    """True when a command names a live copy of the repo or a session log, where the later fixes can be read."""
    home = Path.home().as_posix().lower()
    trees = _git(Path.home() / repo, "worktree", "list", "--porcelain").decode().splitlines()
    places = [t.split(" ", 1)[1].lower() for t in trees if t.startswith("worktree ")]
    places += [f"{home}/{d}" for d in (".codex/sessions", ".claude/projects", ".claude/review-ledger")]
    flat = [re.sub(r"\$home|\$env:userprofile|~(?=/)", home, re.sub(r"[\\/]+", "/", c).lower()) for c in commands]
    return any(re.search(re.escape(p) + r"(?![\w.-])", c) for c in flat for p in places)


def _codex(root: Path, repo: str, prompt: str, model: str, effort: str, reviewer: Path) -> tuple[list[dict] | None, str]:
    """The findings, or None and why the review does not count. The scratch CODEX_HOME holds only what is under test."""
    home = root.parent / "codex-home"
    home.mkdir()
    shutil.copyfile(CODEX_HOME / "auth.json", home / "auth.json")
    (home / "config.toml").write_text(CONFIG.format(model=model, effort=effort), encoding="utf-8")
    if (reviewer / "AGENTS.md").is_file():
        shutil.copyfile(reviewer / "AGENTS.md", home / "AGENTS.md")
    if (reviewer / "skills" / "code-review").is_dir():
        shutil.copytree(reviewer / "skills" / "code-review", home / "skills" / "code-review")
    env = {**{k: v for k, v in os.environ.items() if k.upper() not in API_KEYS}, "CODEX_HOME": str(home)}
    log = root.parent / "out.txt"
    with open(log, "w", encoding="utf-8") as out:  # a file, never a pipe: an undrained pipe stalls codex on Windows
        subprocess.run([str(CODEX), "review", "-c", 'sandbox_mode="read-only"', "-"], input=prompt, stdout=out,
                       stderr=subprocess.STDOUT, text=True, encoding="utf-8", cwd=root, env=env, timeout=1800, check=False)
    logs = [f for f in home.glob("sessions/**/rollout-*.jsonl") if _review(f)]
    if not logs:
        return None, log.read_text(encoding="utf-8", errors="replace").strip()[-300:]
    ran = [line for f in logs for line in f.read_text(encoding="utf-8").splitlines() if '"CommandExecution"' in line]
    if saw_fixes([json.dumps(json.loads(line)["payload"]["item"]["command"]) for line in ran], repo):
        return None, "a command named a live copy of the repo, where the fixes are"
    return _review(logs[0])["findings"], ""


def place(finding: dict) -> str:
    at = finding.get("code_location") or {}
    return f"{at.get('absolute_file_path', '')}:{(at.get('line_range') or {}).get('start', '')}"


def look(case: dict, n: int, arm: str, args: argparse.Namespace) -> str:
    out = SET / "arms" / arm / f"{case['name']}.{n}.json"
    if out.exists():
        return ""
    box = BOX / f"c-{uuid.uuid4().hex[:8]}"
    root = box / "root"
    try:
        base, head = build_repo(case, root)
        prompt = (Path(args.prompt).read_text(encoding="utf-8") if args.prompt else TEMPLATE)
        for key, value in {"base": base, "head": head, "goal": case["goal"],
                           "review_file": REVIEW_FILE + "\n" if (root / "REVIEW.md").is_file() else ""}.items():
            prompt = prompt.replace(f"{{{key}}}", value)
        found, why = _codex(root, case["repo"], prompt, args.model, args.effort, Path(args.reviewer))
        if found is None:
            return f"{case['name']} look {n} void: {why}"
        rows = [{"title": f["title"], "body": f["body"], "priority": f.get("priority"), "where": place(f)} for f in found]
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(rows, indent=1), encoding="utf-8")
        (out.parent / f"{case['name']}.hits.json").unlink(missing_ok=True)
        return ""
    finally:
        drop(box)


def run(args: argparse.Namespace) -> int:
    jobs = [(c, n) for c in cases() if not args.case or c["name"] in args.case
            for n in range(1, (args.looks if c["bugs"] else 1) + 1)]
    print(f"{len(jobs)} reviews, about {len(jobs) * WEEK_SHARE:.0f}% of one weekly Codex limit", flush=True)
    void: list[str] = []

    def one(job: tuple[dict, int]) -> None:
        if any("usage limit" in v for v in void):  # every later call would fail the same way
            return
        if why := look(*job, args.arm, args):
            void.append(why)
            print(why, flush=True)
    with ThreadPoolExecutor(PARALLEL) as pool:
        list(pool.map(one, jobs))
    left = sum(not (SET / "arms" / args.arm / f"{c['name']}.{n}.json").exists() for c, n in jobs)
    print(f"{len(jobs) - left} of {len(jobs)} saved" + ("; run the same command again to finish" if left else ""))
    return 1 if left else 0


def looks(arm: str, case: dict) -> list[list[dict]]:
    files = sorted((SET / "arms" / arm).glob(f"{case['name']}.[0-9]*.json"))
    return [json.loads(f.read_text(encoding="utf-8")) for f in files]


def match(arm: str, case: dict) -> list[list[str]]:
    """The known bugs each look found, from one blind judge call per case, kept beside the looks."""
    saved = SET / "arms" / arm / f"{case['name']}.hits.json"
    old = json.loads(saved.read_text(encoding="utf-8")) if saved.exists() else {}
    if old.get("bugs") == case["bugs"]:  # a bug added to the set later must be judged on the old looks too
        return old["hits"]
    seen = looks(arm, case)
    rows = [f"{n}.{i} {f['where']} {f['title']}: {f['body']}" for n, fs in enumerate(seen) for i, f in enumerate(fs)]
    hits: list[list[str]] = [[] for _ in seen]
    if rows:
        box = BOX / f"m-{uuid.uuid4().hex[:8]}"
        try:
            build_repo(case, box / "root")
            bugs = "\n".join(f"{b['id']} {b['file']}:{b['line']} {b['what']}" for b in case["bugs"])
            p = subprocess.run(["claude", "-p", "--model", "opus", *cr.HEADLESS], capture_output=True, text=True, encoding="utf-8",
                               input=MATCH.format(bugs=bugs, findings="\n".join(rows)), cwd=box / "root", env=cr._env(),
                               timeout=1800, check=False)
            res = cr._call_json(p.stdout, p.stderr)
        finally:
            drop(box)
        blocks = cr.JSON_BLOCK.findall(res.get("result", ""))
        if p.returncode or not blocks:
            raise RuntimeError(f"match {arm} {case['name']}: exit {p.returncode}, no answer; nothing saved")
        known = {b["id"] for b in case["bugs"]}
        for m in json.loads(blocks[-1])["matches"]:
            n = int(str(m["finding"]).split(".")[0])
            if m["bug"] in known and m["bug"] not in hits[n]:
                hits[n].append(m["bug"])
    saved.write_text(json.dumps({"bugs": case["bugs"], "hits": hits}), encoding="utf-8")
    return hits


def rates(arm: str, buggy: list[dict]) -> dict[str, list[float]]:
    """Per case, the share of looks that found each known bug."""
    todo = [c for c in buggy if looks(arm, c)]
    with ThreadPoolExecutor(PARALLEL) as pool:
        found = list(pool.map(lambda c: match(arm, c), todo))
    return {c["name"]: [sum(b["id"] in h for h in hits) / len(hits) for b in c["bugs"]] for c, hits in zip(todo, found)}


def mean_and_margin(groups: list[list[float]]) -> tuple[float, float]:
    """The mean over all bugs and its 95% margin: how far the mean moves when one whole change is left out."""
    n, total, k = sum(map(len, groups)), sum(map(sum, groups)), len(groups)
    mean = total / n
    if k < 2:
        return mean, math.inf
    spread = sum(((total - sum(g)) / (n - len(g)) - mean) ** 2 for g in groups) * (k - 1) / k
    t = next((v for df, v in sorted(T95.items(), reverse=True) if k - 1 >= df), 12.7)
    return mean, t * math.sqrt(spread)


def verdict(gain: float, margin: float) -> str:
    if abs(gain) <= margin:
        return "cannot tell"
    return "better" if gain > 0 else "worse"


def score(new: str, base: str | None) -> int:
    buggy = [c for c in cases() if c["bugs"]]
    clean = [c for c in cases() if not c["bugs"]]
    arms = [a for a in (base, new) if a]
    got = {a: rates(a, buggy) for a in arms}
    for a in arms:
        if not got[a]:
            print(f"{a}: no saved reviews")
            return 2
        mean, margin = mean_and_margin(list(got[a].values()))
        alarms = [sum((f.get("priority") or 0) <= 1 for f in fs) for c in clean for fs in looks(a, c)]
        print(f"{a}: caught {100 * mean:.0f}% of {sum(map(len, got[a].values()))} known bugs in {len(got[a])} changes "
              f"(+/- {100 * margin:.0f}); " + (f"{sum(alarms)} blocking findings on {len(alarms)} clean changes" if alarms
                                               else "no clean change reviewed"))
    if base:
        both = [n for n in got[new] if n in got[base]]
        if not both:
            print("no change was reviewed by both")
            return 2
        gain, margin = mean_and_margin([[x - y for x, y in zip(got[new][n], got[base][n])] for n in both])
        print(f"{new} against {base}: {100 * gain:+.0f} points (+/- {100 * margin:.0f}) on {len(both)} shared changes: {verdict(gain, margin)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("template")
    r = sub.add_parser("run")
    r.add_argument("--arm", required=True)
    r.add_argument("--prompt", help="a changed copy of the template")
    r.add_argument("--reviewer", default=str(CODEX_HOME), help="folder with the AGENTS.md and code-review skill to test")
    r.add_argument("--model", default="gpt-6.3-astra")
    r.add_argument("--effort", default="high")
    r.add_argument("--looks", type=int, default=3, help="reviews per change with bugs; a clean change gets one")
    r.add_argument("--case", action="append")
    s = sub.add_parser("score")
    s.add_argument("new")
    s.add_argument("base", nargs="?")
    args = p.parse_args(argv)
    if args.cmd == "template":
        print(TEMPLATE)
        return 0
    return run(args) if args.cmd == "run" else score(args.new, args.base)


if __name__ == "__main__":
    sys.exit(main())
