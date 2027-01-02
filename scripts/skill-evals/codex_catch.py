"""Does a change to the Codex reviewer catch more real bugs? Past changes as first reviewed, their known bugs, and clean ones.

template: print the live review prompt; edit a copy to test a new one. run: review every case. score: one arm, or two.
The weekly critic job calls weekly_check, which scores a changed reviewer."""
import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
import tomllib
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import critic_replay as cr
import jsonl
from codex_rounds import _review
from replay import kill_tree

sys.path.insert(0, str(Path.home() / ".claude" / "dev-framework" / "scripts"))
from review_ledger import FORMAT, REVIEW_FILE, REVIEW_ORDER

SET = Path(os.environ.get("CODEX_CATCH_SET", Path.home() / "Documents/x-bookmarks/studies/card_c4f07e10322b/set"))
BOX = Path("C:/critic-sandbox")  # codex refuses a home under %TEMP%
CODEX_HOME = Path.home() / ".codex"
CODEX = (Path.home() / "AppData/Roaming/npm/node_modules/@openai/codex/node_modules/@openai"
         / "codex-win32-x64/vendor/x86_64-pc-windows-msvc/bin/codex.exe")
CONFIG = ('model = "{model}"\nmodel_reasoning_effort = "{effort}"\nservice_tier = "fast"\napproval_policy = "never"\n'
          '\n[windows]\nsandbox = "unelevated"\n')
COMMAND = ("review", "-c", 'sandbox_mode="read-only"', "-")
API_KEYS = {"OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"}  # the login runs this; a key would start API billing
PARALLEL = 3  # Codex allows this many reviews at once on this login
WEEK_SHARE = 0.5  # percent of the weekly Codex limit one review takes (12 Dec)
CRITIC = "codex-catch"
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
    command = ["git", "-C", str(repo), *args]
    for more in (2, 1, 0):
        try:
            return subprocess.run(command, input=data, capture_output=True, check=True).stdout
        except subprocess.CalledProcessError as e:
            if not more or b"unable to write file" not in e.stderr:
                raise
            time.sleep(0.5)  # Windows antivirus can refuse the write of a fresh object for a moment


def drop(box: Path) -> None:
    """Delete a scratch folder. Git marks its objects read-only, and Windows refuses to delete those as they are."""
    def writable(remove: Callable[[str], None], path: str, _: BaseException) -> None:
        os.chmod(path, 0o700)
        remove(path)
    if box.exists():
        shutil.rmtree(cr._long(box), onexc=writable)


def _tidy(box: Path) -> None:
    """For `finally`: a scratch folder that will not go must not replace the reason the work failed."""
    try:
        (box / "codex-home" / "auth.json").unlink(missing_ok=True)  # a folder that will not go keeps no login
        drop(box)
    except OSError as e:
        print(f"left {box}: {e}", flush=True)


def hold(case: dict) -> None:
    """A ref on the very object each id names: git gc deletes one that nothing holds."""
    for key in ("start", "tree"):
        try:
            _git(Path.home() / case["repo"], "update-ref", f"refs/codex-catch/{case['name']}/{key}", case[key])
        except subprocess.CalledProcessError as e:
            e.add_note(e.stderr.decode(errors="replace").strip().rsplit("\n", 1)[-1])  # the report shows notes
            raise


def build_repo(case: dict, root: Path) -> tuple[str, str]:
    """The change as two commits with no other history or remote, so a review cannot read the later fixes."""
    src = Path.home() / case["repo"]
    trees = [_git(src, "rev-parse", f"{case[key]}^{{tree}}").decode().strip() for key in ("start", "tree")]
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
    flat = [re.sub(r"\$home|\$env:userprofile|%userprofile%|~(?=/)", home, re.sub(r"[\\/]+", "/", c).lower())
            for c in commands]
    # No drive letter in the search, so /c/Users and ../../Users count too; the bare home covers `cd home; cat repo/x`.
    seen = [re.escape(re.sub(r"^[a-z]:", "", p)) + r"(?![\w.-])" for p in places]
    seen.append(re.escape(re.sub(r"^[a-z]:", "", home)) + r"(?![\w.-]|/[\w.])")
    return any(re.search(p, c) for c in flat for p in seen)


def _skill_files(skill: Path) -> list[Path]:
    """The files of a skill that a review reads, relative to it; evals/ is never read."""
    found = (f.relative_to(skill) for f in skill.rglob("*") if f.is_file())
    return sorted((f for f in found if f.parts[0] != "evals"), key=Path.as_posix)


def fingerprint(prompt: str, model: str, effort: str, reviewer: Path) -> str:
    """A short name for everything a review puts under test."""
    skill = reviewer / "skills" / "code-review"
    text = prompt.replace("\r\n", "\n").replace("\r", "\n").strip()
    parts = [p.encode("utf-8") for p in (text, REVIEW_FILE, model, effort, CONFIG, *COMMAND)]
    agents = reviewer / "AGENTS.md"
    files = [agents] if agents.is_file() else []
    for f in files + [skill / f for f in _skill_files(skill)]:
        parts += [f.relative_to(reviewer).as_posix().encode("utf-8"), f.read_bytes()]
    # each part carries its length, so text cannot move into the next part unseen
    return hashlib.sha256(b"".join(len(p).to_bytes(8, "big") + p for p in parts)).hexdigest()[:8]


def _codex(root: Path, repo: str, prompt: str, model: str, effort: str, reviewer: Path) -> tuple[list[dict] | None, str]:
    """The findings, or None and why the review does not count. The scratch CODEX_HOME holds only what is under test."""
    home = root.parent / "codex-home"
    home.mkdir()
    shutil.copyfile(CODEX_HOME / "auth.json", home / "auth.json")
    (home / "config.toml").write_text(CONFIG.format(model=model, effort=effort), encoding="utf-8")
    if (reviewer / "AGENTS.md").is_file():
        shutil.copyfile(reviewer / "AGENTS.md", home / "AGENTS.md")
    skill = reviewer / "skills" / "code-review"
    for f in _skill_files(skill):
        (home / "skills" / "code-review" / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(skill / f, home / "skills" / "code-review" / f)
    env = {**{k: v for k, v in os.environ.items() if k.upper() not in API_KEYS}, "CODEX_HOME": str(home)}
    log = root.parent / "out.txt"
    with open(log, "w", encoding="utf-8") as out:  # a file, never a pipe: an undrained pipe stalls codex on Windows
        with subprocess.Popen([str(CODEX), *COMMAND], stdin=subprocess.PIPE, stdout=out, stderr=subprocess.STDOUT,
                              text=True, encoding="utf-8", cwd=root, env=env, start_new_session=True) as proc:
            try:
                proc.communicate(prompt, timeout=1800)
            except BaseException as e:  # a child of codex that lives on keeps the scratch folder open
                kill_tree(proc.pid)
                proc.kill()
                if isinstance(e, subprocess.TimeoutExpired):
                    return None, "no answer in 30 minutes"
                raise
    logs = [f for f in home.glob("sessions/**/rollout-*.jsonl") if _review(f)]
    if not logs:
        return None, log.read_text(encoding="utf-8", errors="replace").strip()[-300:]
    ran = [line for f in logs for line in jsonl.lines(f.read_text(encoding="utf-8")) if '"CommandExecution"' in line]
    if saw_fixes([json.dumps(json.loads(line)["payload"]["item"]["command"]) for line in ran], repo):
        return None, "a command named a live copy of the repo, where the fixes are"
    return _review(logs[0])["findings"], ""


def place(finding: dict) -> str:
    at = finding.get("code_location") or {}
    return f"{at.get('absolute_file_path', '')}:{(at.get('line_range') or {}).get('start', '')}"


def _prompt(args: argparse.Namespace) -> str:
    return Path(args.prompt).read_text(encoding="utf-8") if args.prompt else TEMPLATE


def _mark(args: argparse.Namespace) -> str:
    return fingerprint(_prompt(args), args.model, args.effort, Path(args.reviewer))


def _live(args: argparse.Namespace) -> argparse.Namespace:
    """Fill the model, effort and arm name that were not given, from the reviewer as it is now."""
    path = CODEX_HOME / "config.toml"
    for name, key in (("model", "model"), ("effort", "model_reasoning_effort")):
        if not getattr(args, name):
            config = tomllib.loads(path.read_text(encoding="utf-8-sig"))
            if not config.get(key):
                raise RuntimeError(f"{path}: no {key}")
            setattr(args, name, config[key])
    args.mark = _mark(args)  # what is under test at the start of the run
    args.arm = args.arm or args.mark
    return args


def look(case: dict, n: int, arm: str, args: argparse.Namespace) -> str:
    out = SET / "arms" / arm / f"{case['name']}.{n}.json"
    if out.exists():
        return ""
    box = BOX / f"c-{uuid.uuid4().hex[:8]}"
    root = box / "root"
    try:
        base, head = build_repo(case, root)
        prompt = _prompt(args)
        for key, value in {"base": base, "head": head, "goal": case["goal"],
                           "review_file": REVIEW_FILE + "\n" if (root / "REVIEW.md").is_file() else ""}.items():
            prompt = prompt.replace(f"{{{key}}}", value)
        found, why = _codex(root, case["repo"], prompt, args.model, args.effort, Path(args.reviewer))
        if found is None:
            return f"{case['name']} look {n} void: {why}"
        if _mark(args) != args.mark:
            return f"{case['name']} look {n} void: the reviewer changed during the run"
        rows = [{"title": f["title"], "body": f["body"], "priority": f.get("priority"), "where": place(f)} for f in found]
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(rows, indent=1), encoding="utf-8")
        (out.parent / f"{case['name']}.hits.json").unlink(missing_ok=True)
        return ""
    finally:
        _tidy(box)


def review(args: argparse.Namespace) -> tuple[int, int, bool, str]:
    """Run the looks not yet saved: how many are left, of how many, whether the usage limit stopped it, the last reason."""
    jobs = [(c, n) for c in cases() if not args.case or c["name"] in args.case
            for n in range(1, (args.looks if c["bugs"] else 1) + 1)]
    print(f"{len(jobs)} reviews, about {len(jobs) * WEEK_SHARE:.0f}% of one weekly Codex limit", flush=True)
    void: list[str] = []

    def limited() -> bool:
        return any("usage limit" in v for v in void)

    def one(job: tuple[dict, int]) -> None:
        if limited() or _mark(args) != args.mark:  # every later call would be wasted
            return
        try:
            why = look(*job, args.arm, args)
        except Exception as e:
            raise RuntimeError(f"{args.arm}: {job[0]['name']} look {job[1]}: {e!r}") from e
        if why:
            void.append(why)
            print(why, flush=True)
    with ThreadPoolExecutor(PARALLEL) as pool:
        list(pool.map(one, jobs))
    if _mark(args) != args.mark:
        raise RuntimeError(f"{args.arm}: run void, the reviewer changed during it; looks after the change are not saved")
    left = sum(not (SET / "arms" / args.arm / f"{c['name']}.{n}.json").exists() for c, n in jobs)
    return left, len(jobs), limited(), void[-1] if void else ""


def run(args: argparse.Namespace) -> int:
    print(f"arm {args.arm}", flush=True)
    print("waiting here if the Sunday job holds the review lock", flush=True)
    with cr.lock():  # the Sunday job holds it too, so at most PARALLEL reviews run
        left, total, *_ = review(args)
    print(f"{total - left} of {total} saved" + ("; run the same command again to finish" if left else ""))
    return 1 if left else 0


def looks(arm: str, case: dict) -> list[list[dict]]:
    files = sorted((SET / "arms" / arm).glob(f"{case['name']}.[0-9]*.json"))
    return [json.loads(f.read_text(encoding="utf-8")) for f in files]


def match(arm: str, case: dict, judge: str) -> list[list[str]]:
    """The known bugs each look found, from one blind judge call per case, kept beside the looks."""
    saved = SET / "arms" / arm / f"{case['name']}.hits.json"
    old = json.loads(saved.read_text(encoding="utf-8")) if saved.exists() else {}
    # a bug added to the set later, or a new judge model, must judge the old looks again
    if old.get("bugs") == case["bugs"] and old.get("judge") == judge:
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
            _tidy(box)
        judge = cr._model_id(res)
        blocks = cr.JSON_BLOCK.findall(res.get("result", ""))
        if p.returncode or not blocks:
            raise RuntimeError(f"match {arm} {case['name']}: exit {p.returncode}, no answer; nothing saved")
        known = {b["id"] for b in case["bugs"]}
        for m in json.loads(blocks[-1])["matches"]:
            n = int(str(m["finding"]).split(".")[0])
            if m["bug"] in known and m["bug"] not in hits[n]:
                hits[n].append(m["bug"])
    saved.write_text(json.dumps({"bugs": case["bugs"], "judge": judge, "hits": hits}), encoding="utf-8")
    return hits


def rates(arm: str, buggy: list[dict], judge: str) -> dict[str, list[float]]:
    """Per case, the share of looks that found each known bug."""
    todo = [c for c in buggy if looks(arm, c)]
    with ThreadPoolExecutor(PARALLEL) as pool:
        found = list(pool.map(lambda c: match(arm, c, judge), todo))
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


def compare(new: str, base: str | None) -> dict:
    """Each arm's catch numbers, then the gain over base on the changes both reviewed. Stops at an arm with no reviews."""
    buggy = [c for c in cases() if c["bugs"]]
    clean = [c for c in cases() if not c["bugs"]]
    import critic_ledger as cl
    judge = cl._resolve("opus")
    got = {a: rates(a, buggy, judge) for a in (base, new) if a}
    res: dict = {"arms": {}, "verdict": None, "judge": judge}
    for a in got:
        if not got[a]:
            res["arms"][a] = None
            return res
        mean, margin = mean_and_margin(list(got[a].values()))
        alarms = [sum((f.get("priority") or 0) <= 1 for f in fs) for c in clean for fs in looks(a, c)]
        res["arms"][a] = {"mean": mean, "margin": margin, "bugs": sum(map(len, got[a].values())),
                          "changes": len(got[a]), "alarms": alarms}
    both = [n for n in got[new] if n in got[base]] if base else []
    if both:
        gain, margin = mean_and_margin([[x - y for x, y in zip(got[new][n], got[base][n])] for n in both])
        res.update(shared=len(both), gain=gain, gain_margin=margin, verdict=verdict(gain, margin))
    return res


def score(new: str, base: str | None) -> int:
    res = compare(new, base)
    for a, got in res["arms"].items():
        if got is None:
            print(f"{a}: no saved reviews")
            return 2
        alarms = got["alarms"]
        print(f"{a}: caught {100 * got['mean']:.0f}% of {got['bugs']} known bugs in {got['changes']} changes "
              f"(+/- {100 * got['margin']:.0f}); " + (f"{sum(alarms)} blocking findings on {len(alarms)} clean changes"
                                                      if alarms else "no clean change reviewed"))
    if base:
        if not res["verdict"]:
            print("no change was reviewed by both")
            return 2
        print(f"{new} against {base}: {100 * res['gain']:+.0f} points (+/- {100 * res['gain_margin']:.0f}) on "
              f"{res['shared']} shared changes: {res['verdict']}")
    return 0


def weekly_check() -> dict:
    """Score the live reviewer when it changed. A clear loss against the last baseline is a drop."""
    import critic_ledger as cl
    for case in cases():  # before the early return, so a new row is held while the reviewer is unchanged
        hold(case)
    args = _live(_parser().parse_args(["run"]))
    rows = cl._rows(CRITIC)
    # a return to an older arm is compared again from its saved looks
    if rows and rows[-1]["arm"] == args.arm:
        return {"drop": False, "lines": [f"{CRITIC}: reviewer {args.arm} already scored"]}
    left, total, limited, why = review(args)
    if left and not limited:  # one more pass for the void looks
        left, total, limited, why = review(args)
    if limited:
        return {"drop": False, "lines": [f"{CRITIC}: {total - left} of {total} reviews saved, the Codex limit stopped "
                                         "the rest; it goes on next week"]}
    if left:
        raise RuntimeError(f"{args.arm}: {left} of {total} reviews not saved: {why}")
    base = next((r["arm"] for r in reversed(rows) if r["kind"] == "baseline"), None)
    res = compare(args.arm, base)
    new = res["arms"].get(args.arm)
    if new is None or base and not res["verdict"]:
        raise RuntimeError(f"{args.arm}: no saved reviews to compare with {base}")
    # only a clear gain moves the baseline, so small losses cannot add up unseen
    row = {"critic": CRITIC, "kind": "baseline" if not base or res["verdict"] == "better" else "weekly", "arm": args.arm,
           "model": args.model, "effort": args.effort, "catch": new["mean"], "margin": new["margin"],
           "bugs": new["bugs"], "judge": res["judge"], "false_alarms": sum(new["alarms"]), "clean": len(new["alarms"])}
    line = (f"{CRITIC}: reviewer {args.arm} caught {100 * new['mean']:.0f}% (+/- {100 * new['margin']:.0f}) "
            f"of {new['bugs']} known bugs, {row['false_alarms']} blocking findings on {row['clean']} clean changes; ")
    if base:
        row.update(gain=res["gain"], gain_margin=res["gain_margin"], verdict=res["verdict"])
        line += "the baseline reviewer is live again" if base == args.arm else (f"against {base}: {100 * res['gain']:+.0f} points (+/- {100 * res['gain_margin']:.0f}), "
                 f"{res['verdict']}")
    else:
        line += "first baseline"
    cl._add(row)
    return {"drop": res["verdict"] == "worse", "lines": [line]}


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("template")
    r = sub.add_parser("run")
    r.add_argument("--arm", help="default: a hash of the prompt, model, effort and reviewer files")
    r.add_argument("--prompt", help="a changed copy of the template")
    r.add_argument("--reviewer", default=str(CODEX_HOME), help="folder with the AGENTS.md and code-review skill to test")
    r.add_argument("--model", help="default: the live Codex config")
    r.add_argument("--effort", help="default: the live Codex config")
    r.add_argument("--looks", type=int, default=3, help="reviews per change with bugs; a clean change gets one")
    r.add_argument("--case", action="append")
    s = sub.add_parser("score")
    s.add_argument("new")
    s.add_argument("base", nargs="?")
    return p


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.cmd == "template":
        print(TEMPLATE)
        return 0
    return run(_live(args)) if args.cmd == "run" else score(args.new, args.base)


if __name__ == "__main__":
    sys.exit(main())
