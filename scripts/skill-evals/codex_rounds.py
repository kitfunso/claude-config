"""Codex review rounds as blind-judge cases: does the rule that picks which Codex findings block a merge block real problems?

mine: one case per review-ledger round whose Codex session log still holds the review (tags kept out of the judge's view).
score: each blocking policy against the judge's labels, on older rounds (train) and the newest 40% (held out)."""
import argparse
import json
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path

import critic_replay as cr
import jsonl

sys.path.insert(0, str(Path.home() / ".claude" / "dev-framework" / "scripts"))
from ledger_store import blocks

CRITIC = "codex-rounds"
GRADE = "codex-grade"
PROMPT = "C:/Users/skf_s/.claude/dev-framework/prompts/critic-codex-review.md"
ID = re.compile(r"^\s*C(\d+)\b")
LEDGERS = Path.home() / ".claude" / "review-ledger"
SESSIONS = Path.home() / ".codex" / "sessions"
REPOS = {"kitfunso__hippo-memory": "hippo", "kitfunso__MR3A_Report": "MR3A_Report",
         "kitfunso__hippo-enterprise": "hippo-enterprise"}
TAG = re.compile(r"^\[P\d\]\s*")
SKIP = (":!package-lock.json", ":!*.lock", ":!*.min.js")


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", check=True).stdout


def _review(log: Path) -> dict | None:
    out = None
    for line in jsonl.lines(log.read_text(encoding="utf-8")):
        if '"ExitedReviewMode"' in line:
            out = json.loads(line)["payload"]["item"].get("review_output") or out
    return out


def _write(path: Path, text: str) -> None:
    path = cr._long(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def join(found: list[dict], entries: list[dict]) -> list[dict]:
    """Each Codex finding with the ledger entry of the same title: its tag and the fixer's marks."""
    by_title = {e["title"].strip(): e for e in entries}
    rows = []
    for f in found:
        title = TAG.sub("", f["title"]).strip()
        e = by_title.get(title)
        rows.append({"text": f"{title} ({e['path'] + ':' + str(e['start']) if e else 'location not recorded'}): "
                             f"{f.get('body', '').strip()}", "priority": f.get("priority"),
                     "confidence": f.get("confidence_score"), "tag": e and e["tag"],
                     "marks": sorted((e or {}).get("mark", {})),
                     "blocks_now": blocks(e) if e else f.get("priority", 3) <= 1})
    return rows


def mine() -> None:
    logs = {f.stem[-36:]: f for f in SESSIONS.rglob("rollout-*.jsonl")}
    out = cr.ROOT / "cases" / CRITIC
    kept = 0
    for ledger in LEDGERS.rglob("*.json"):
        doc = json.loads(ledger.read_text(encoding="utf-8"))
        repo = Path.home() / REPOS.get(doc["repo"], "?")
        branch = urllib.parse.unquote(ledger.stem)
        for r in doc["rounds"]:
            review = r.get("session") in logs and _review(logs[r["session"]])
            if not review or not r.get("start") or not repo.exists():
                continue
            case = out / re.sub(r"[^A-Za-z0-9._-]", "_", f"{repo.name}-{branch}-r{r['n']}")
            if (case / "case.json").exists():
                continue
            try:
                diff = _git(repo, "diff", r["start"], r["tree"], "--", ".", *SKIP)
                names = _git(repo, "diff", "--name-only", "--diff-filter=d", r["start"], r["tree"], "--", ".", *SKIP)
            except subprocess.CalledProcessError:
                continue  # the reviewed commit is gone from the local repo
            entries = [e for e in doc["findings"] if e["id"] in set(r.get("findings", []))]
            rows = join(review.get("findings") or [], entries)
            paths = set(names.split()) | {e["path"] for e in entries}
            _write(case / "files" / "_shell" / "001.txt", f"$ git diff {r['start'][:12]} HEAD\n{diff}")
            for p in sorted(paths):
                try:
                    text = _git(repo, "show", f"{r['tree']}:{p}")
                except subprocess.CalledProcessError:
                    continue
                if "\x00" not in text and len(text) < 400_000:
                    _write(case / "files" / "repo" / p, text)
            goal = doc.get("goal") or {}
            brief = (goal.get("text") if isinstance(goal, dict) else str(goal)) or f"Branch {branch} of {repo.name}."
            _write(case / "case.json", json.dumps({
                "critic": CRITIC, "episode": f"{repo.name}/{branch}", "t0": r["at"], "brief": brief +
                "\n\nThe change is the diff in _shell/001.txt; the changed files as reviewed are under repo/.",
                "verdict": {"verdict": "fail" if rows else "pass", "must_fix": [x["text"] for x in rows]},
                "codex": rows}, indent=1))
            kept += 1
    print(f"{kept} new cases in {out}")


POLICIES = {
    "now: tags plus fixer marks": lambda x: x["blocks_now"],
    "P1 only": lambda x: (x["priority"] if x["priority"] is not None else 3) <= 1,
    "P1 and P2 (before 24 Nov)": lambda x: (x["priority"] if x["priority"] is not None else 3) <= 2,
}


def tally(cases: list[tuple[dict, dict]], policy) -> dict[str, int]:
    """Blocker groups caught or missed, and findings that blocked without being a real blocker."""
    s = {"blocked": 0, "blocked_not_real": 0, "real_groups": 0, "real_groups_caught": 0}
    for meta, lab in cases:
        label = {lab["ids"][x["id"]]["text"]: x for x in lab["labels"] if lab["ids"][x["id"]]["arm"] == "original"}
        blocker_groups = {x["group"] for x in lab["labels"] if x["label"] == "blocker"}  # from every list, as in _score
        real: dict[int, bool] = {}
        for row in meta["codex"]:
            got, hit = label.get(row["text"]), policy(row)
            s["blocked"] += hit
            if got and got["group"] in blocker_groups:
                real[got["group"]] = real.get(got["group"], False) or hit
            else:
                s["blocked_not_real"] += hit
        s["real_groups"] += len(real)
        s["real_groups_caught"] += sum(real.values())
    return s


def _splits() -> dict[str, list[tuple[str, dict, dict]]]:
    root = cr.ROOT / "cases" / CRITIC
    cases = sorted(((c.name, json.loads((c / "case.json").read_text(encoding="utf-8")),
                     json.loads((c / "labels.json").read_text(encoding="utf-8")))
                    for c in root.iterdir() if (c / "labels.json").exists()), key=lambda m: m[1]["t0"])
    cut = int(len(cases) * 0.6)
    return {"train": cases[:cut], "held": cases[cut:]}


def grade_cases() -> None:
    """The same rounds as replays of the Codex critic: Codex's findings with their tags, numbered C1, C2, ..."""
    for name, meta, _ in _splits()["train"] + _splits()["held"]:
        case = cr.ROOT / "cases" / GRADE / f"g-{name}"
        if (case / "case.json").exists() or not meta["codex"]:
            continue
        shutil.copytree(cr._long(cr.ROOT / "cases" / CRITIC / name / "files"), cr._long(case / "files"))
        found = "\n".join(f"C{i}: [P{r['priority']}] {r['text']}" for i, r in enumerate(meta["codex"], 1))
        brief = (f"You are the codex-review-critic. Read your prompt first: {PROMPT}. Codex already reviewed this change, "
                 f"so do not run it. Its findings, with Codex's own priority tags:\n{found}\n\nThe task the change "
                 f"answers:\n{meta['brief']}\n\nReturn the verdict JSON your prompt asks for. Start each must_fix item "
                 'with its finding id, like "C2: ...".')
        _write(case / "case.json", json.dumps({**meta, "critic": "critic-codex-review", "brief": brief}, indent=1))


def _arm_policy(arm: str) -> tuple[set[str], dict[str, bool]]:
    """The rounds an arm ran, and for each finding text whether the arm put it in must_fix."""
    ran, hit = set(), {}
    for x in jsonl.lines((cr.ROOT / "runs.jsonl").read_text(encoding="utf-8")):
        r = json.loads(x)
        if r.get("arm") != arm or not r.get("case", "").startswith("g-") or not r.get("verdict"):
            continue
        name = r["case"][2:]
        meta = json.loads((cr.ROOT / "cases" / CRITIC / name / "case.json").read_text(encoding="utf-8"))
        ids = {int(m.group(1)) for t in r["verdict"].get("must_fix", []) if (m := ID.match(t))}
        ran.add(name)
        hit.update({row["text"]: i in ids for i, row in enumerate(meta["codex"], 1)})
    return ran, hit


def _merged(spec: str) -> tuple[set[str], dict[str, bool]]:
    """'F+F2' blocks a finding when either run blocks it, on the rounds both runs ran."""
    parts = [_arm_policy(a) for a in spec.split("+")]
    ran = set.intersection(*(p[0] for p in parts))
    return ran, {t: any(p[1].get(t, False) for p in parts) for t in set().union(*(p[1] for p in parts))}


def score(arms: list[str]) -> None:
    got = {a: _merged(a) for a in arms}
    for split, cases in _splits().items():
        if arms:  # compare every rule on the rounds each arm ran
            cases = [c for c in cases if all(c[0] in got[a][0] or not c[1]["codex"] for a in arms)]
        part = [(m, lab) for _, m, lab in cases]
        print(f"{split}: {len(part)} rounds, {sum(len(m['codex']) for m in (p[0] for p in part))} findings")
        rules = {**POLICIES, **{f"arm {a}": lambda x, h=got[a][1]: h.get(x["text"], False) for a in arms}}
        for pname, pol in rules.items():
            s = tally(part, pol)
            print(f"  {pname:34} real blockers caught {s['real_groups_caught']}/{s['real_groups']}, blocked "
                  f"{s['blocked']} findings, {s['blocked_not_real']} of them not real")


HELD = cr.ROOT / "splits-codex" / "heldout.json"  # outside splits/: the plan/code weekly loop reads every file there
SPREAD = {"real_groups_caught": 1, "blocked_not_real": 1}  # F against F2 on the newest rounds (16 Dec)


def _held() -> list[str]:
    """The newest rounds, frozen on first use so later rounds never move the weekly comparison."""
    if not HELD.exists():
        HELD.parent.mkdir(parents=True, exist_ok=True)
        HELD.write_text(json.dumps([f"g-{n}" for n, m, _ in _splits()["held"] if m["codex"]], indent=1),
                        encoding="utf-8")
    return json.loads(HELD.read_text(encoding="utf-8"))


def weekly_check(model: str = "opus") -> dict:
    """Score the live Codex reviewer prompt on the frozen newest rounds when the prompt or the model changed."""
    import critic_ledger as cl
    held = _held()
    sha, path = cl._keep(Path(PROMPT))
    model_id = cl._resolve(model)
    rows = cl._rows(GRADE)
    if any(r["prompt_sha256"] == sha and r["model_id"] == model_id for r in rows):
        return {"drop": False, "lines": [f"{GRADE}: prompt {sha[:8]} on {model_id} already scored"]}
    arm = f"{GRADE}-{sha[:8]}-{model_id}-{time.strftime('%Y%m%d')}"
    if cr.run_arm(GRADE, held, arm, path, model, None):
        raise RuntimeError(f"{arm}: some runs gave no verdict; run again to resume")
    names, hits = {h[2:] for h in held}, _merged(arm)[1]
    s = tally([(m, lab) for n, m, lab in _splits()["train"] + _splits()["held"] if n in names],
              lambda x: hits.get(x["text"], False))
    base = next((r for r in reversed(rows) if r["kind"] == "baseline"), None)
    drops = [f"{k} {base[k]} -> {s[k]} (limit {SPREAD[k]})" for k in SPREAD if base and
             (base[k] - s[k] if k == "real_groups_caught" else s[k] - base[k]) > SPREAD[k]]
    cl._add({"critic": GRADE, "kind": "weekly" if drops else "baseline", "arm": arm, "prompt_sha256": sha,
             "model_id": model_id, "drops": drops, **s})
    return {"drop": bool(drops), "lines": [
        f"{GRADE}: prompt {sha[:8]} on {model_id}, {len(held)} newest rounds: real blockers {s['real_groups_caught']}/"
        f"{s['real_groups']}, blocked {s['blocked']}, not real {s['blocked_not_real']}; "
        + ("; ".join(drops) if drops else "no drop beyond the spread" if base else "new baseline")]}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=["mine", "grade-cases", "names", "score", "weekly"])
    ap.add_argument("--split", choices=["train", "held"], default="train")
    ap.add_argument("--arms", nargs="*", default=[])
    a = ap.parse_args()
    if a.cmd == "names":
        print(" ".join(f"g-{n}" for n, m, _ in _splits()[a.split] if m["codex"]))
    else:
        {"mine": mine, "grade-cases": grade_cases, "score": lambda: score(a.arms),
         "weekly": lambda: print("\n".join(weekly_check()["lines"]))}[a.cmd]()
