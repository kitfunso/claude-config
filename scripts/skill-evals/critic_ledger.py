"""Score critic prompts on the frozen held-out plans; one ledger row per scored prompt and model.

Usage:
  python critic_ledger.py check critic-plan-eng [--prompt draft.md] [--reuse ARM ARM]
  python critic_ledger.py weekly
Exit codes: 0 no drop, 1 a score dropped by more than the measured run-to-run spread, 2 the job failed.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import subprocess
import sys
import time
import traceback
from collections.abc import Callable
from pathlib import Path

import critic_replay as cr
import jsonl

LIVE = Path.home() / ".claude" / "dev-framework" / "prompts"
UP_IS_GOOD = {"verdict_right": True, "blockers_found": True, "noise": False}


def _resolve(model: str) -> str:
    """The full id a model alias means today."""
    p = subprocess.run(["claude", "-p", "--model", model, "--output-format", "json", "--disallowedTools", "Bash",
                        "Write", "Edit"], input="Reply with the single word ok.", capture_output=True, text=True,
                       encoding="utf-8", timeout=300, cwd=cr.ROOT, env=cr._env(), check=False)
    model_id = cr._model_id(cr._call_json(p.stdout, p.stderr))
    if not model_id:
        raise RuntimeError(f"cannot resolve {model}: {(p.stdout + p.stderr)[-300:]}")
    return model_id


def _rows(critic: str) -> list[dict]:
    path = cr.ROOT / "ledger.jsonl"
    rows = [json.loads(x) for x in jsonl.lines(path.read_text(encoding="utf-8"))] if path.exists() else []
    return [r for r in rows if r["critic"] == critic]


def _add(row: dict) -> None:
    with open(cr.ROOT / "ledger.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({**row, "date": time.strftime("%Y-%m-%dT%H:%M")}) + "\n")


def _keep(prompt: Path) -> tuple[str, Path]:
    """A copy per scored sha, so the baseline prompt can run again after the live file changes."""
    text = prompt.read_bytes()
    sha = hashlib.sha256(text).hexdigest()
    copy = cr.ROOT / "prompts" / f"{sha}.md"
    if not copy.exists():
        copy.parent.mkdir(parents=True, exist_ok=True)
        copy.write_bytes(text)
    return sha, copy


def _drop(base: dict, new: dict, limit: dict) -> list[str]:
    """Each metric that moved the wrong way by more than the spread of two runs of one prompt."""
    out = []
    for k, up in UP_IS_GOOD.items():
        worse = (base[k] - new[k]) if up else (new[k] - base[k])
        if worse > limit.get(k, 0):
            out.append(f"{k} {base[k]} -> {new[k]} (limit {limit.get(k, 0)})")
    return out


def check(critic: str, prompt: Path, model: str = "opus", reuse: list[str] | None = None, kind: str = "check") -> dict:
    """Score one prompt on the held-out plans. With no baseline yet it runs twice to measure the spread; else it runs
    beside a fresh run of the baseline prompt on the same model and day."""
    cases = list(json.loads((cr.ROOT / "splits" / f"{critic}.json").read_text(encoding="utf-8"))["heldout"].values())
    sha, path = _keep(prompt)
    model_id, day = _resolve(model), time.strftime("%Y%m%d")
    base = next((r for r in reversed(_rows(critic)) if r["kind"] == "baseline"), None)
    new = f"{critic}-{sha[:8]}-{model_id}-{day}"
    arms = {a: (sha, path) for a in reuse} if reuse else {new: (sha, path)}
    if not reuse and base is None:
        arms[new + "-r2"] = (sha, path)
    if base is not None and base["prompt_sha256"] != sha:
        old = base["prompt_sha256"]
        arms[f"{critic}-{old[:8]}-{model_id}-{day}"] = (old, cr.ROOT / "prompts" / f"{old}.md")
    todo = [a for a in arms if a not in (reuse or [])]
    print(f"{len(todo)} prompts x {len(cases)} cases = {len(todo) * len(cases)} runs, about "
          f"{round(len(todo) * len(cases))} min", flush=True)  # 56 min for 30 runs at 3 in parallel (16 Dec); now 6 run at once
    for arm in todo:
        if cr.run_arm(critic, cases, arm, arms[arm][1], model, None):
            raise RuntimeError(f"{arm}: some runs gave no verdict; run again to resume")
    if cr.judge_all(critic, cases, "opus"):
        raise RuntimeError("the judge failed on some cases; run again to resume")
    scores = cr._score(critic, set(cases))
    short = [a for a in arms if scores.get(a, {}).get("cases") != len(cases)]
    if short:
        raise RuntimeError(f"no score on every held-out case for {short}")
    same = [a for a in arms if arms[a][0] == sha]
    spread = ({k: abs(scores[same[0]][k] - scores[same[1]][k]) for k in UP_IS_GOOD} if len(same) == 2 else
              next((r["spread"] for r in reversed(_rows(critic)) if r.get("spread")), {}))
    ref = next((a for a in arms if arms[a][0] != sha), base["arm"] if base else None)
    drops = _drop(scores[ref], scores[same[0]], spread) if ref else []
    gain = bool(ref) and bool(_drop(scores[same[0]], scores[ref], spread))
    for a in arms:
        mine = arms[a][0] == sha
        # only a clear gain moves the baseline, so small losses cannot add up unseen
        _add({"critic": critic, "kind": ("baseline" if base is None or kind == "weekly" and gain and not drops else kind)
              if mine else "rerun", "arm": a, "prompt_sha256": arms[a][0], "model_id": model_id, "spread": spread,
              "drops": drops if mine else [], **scores[a]})
    s = scores[same[0]]
    lines = [(f"{critic}: prompt {sha[:8]} on {model_id}, {len(cases)} held-out plans: verdict {s['verdict_right']}/"
              f"{len(cases)}, blockers {s['blockers_found']}/{s['blockers_all']}, noise {s['noise']}")]
    lines += [f"  against {ref}: " + ("; ".join(drops) if drops else "no drop beyond the spread")] if ref else []
    return {"drop": bool(drops), "lines": lines}


def _weekly_one(critic: str, model: str) -> dict:
    before = len(list((cr.ROOT / "cases" / critic).glob("*/case.json")))
    cr.mine(critic)
    lines = [f"{critic}: {len(list((cr.ROOT / 'cases' / critic).glob('*/case.json'))) - before} new cases"]
    sha, model_id = hashlib.sha256((LIVE / f"{critic}.md").read_bytes()).hexdigest(), _resolve(model)
    seen = [r for r in _rows(critic) if r["prompt_sha256"] == sha and r["model_id"] == model_id and r["kind"] != "rerun"]
    if not seen:
        res = check(critic, LIVE / f"{critic}.md", model, kind="weekly")
        return {"drop": res["drop"], "lines": lines + res["lines"]}
    last = seen[-1]
    if last["kind"] != "check":
        return {"drop": False, "lines": lines + [f"{critic}: prompt {sha[:8]} on {model_id} already scored"]}
    # A draft that a check scored is live now: it becomes the baseline, or its drop alerts once.
    base = next((r for r in reversed(_rows(critic)) if r["kind"] == "baseline"), None)
    gain = not last["drops"] and (base is None or bool(_drop(last, base, last.get("spread", {}))))
    _add({**last, "kind": "baseline" if gain else "weekly"})
    return {"drop": bool(last["drops"]), "lines": lines + [
        f"{critic}: live prompt {sha[:8]} was scored by a check: " + ("; ".join(last["drops"]) or "no drop")]}


def _step(name: str, run: Callable[[], dict]) -> tuple[bool, bool, list[str]]:
    """Drop, failed and report lines of one step. A failure never stops the next step; the report and exit 2 carry it."""
    try:
        with cr.lock():
            res = run()
        return res["drop"], False, res["lines"]
    except Exception:  # noqa: BLE001
        return False, True, [f"{name}: FAILED", "```", traceback.format_exc()[-1500:], "```"]


def weekly(model: str = "opus") -> int:
    lines, drops, failed = [f"# Critic test {time.strftime('%Y-%m-%d %H:%M')}", ""], 0, 0
    steps = [(split.stem, lambda critic=split.stem: _weekly_one(critic, model))
             for split in sorted((cr.ROOT / "splits").glob("*.json"))]
    steps += [("codex-grade", lambda: importlib.import_module("codex_rounds").weekly_check(model)),
              ("codex-catch", lambda: importlib.import_module("codex_catch").weekly_check())]
    for name, run in steps:
        drop, fail, out = _step(name, run)
        drops += drop
        failed += fail
        lines += out
    reports = cr.ROOT / "reports"
    reports.mkdir(parents=True, exist_ok=True)  # written on every run: the learn job's receipt goes red without it
    (reports / f"weekly-{time.strftime('%Y%m%d')}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 2 if failed else int(drops > 0)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("critic")
    c.add_argument("--prompt", type=Path)
    c.add_argument("--model", default="opus")
    c.add_argument("--reuse", nargs="*", default=[], help="arms that already ran this prompt on every held-out case")
    w = sub.add_parser("weekly")
    w.add_argument("--model", default="opus")
    a = ap.parse_args(argv)
    if a.cmd == "weekly":
        return weekly(a.model)
    try:
        with cr.lock():
            res = check(a.critic, a.prompt or LIVE / f"{a.critic}.md", a.model, a.reuse)
    except Exception:  # noqa: BLE001 - exit 2, not 1, so a failed run never reads as a score drop
        traceback.print_exc()
        return 2
    print("\n".join(res["lines"]))
    return int(res["drop"])


if __name__ == "__main__":
    sys.exit(main())
