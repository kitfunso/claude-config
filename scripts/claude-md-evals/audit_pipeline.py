"""Run the whole agent-text ablation in order and write the scorecard page; stop at the first failed step.

Usage:
  python audit_pipeline.py all --token-vars V1,V2             every step, then the page
  python audit_pipeline.py resume --token-vars V1,V2 --stop-at 0.4 [--workers 2]
      the slots not yet run, on the same snapshot, then the rest; runs move to the next token at the stop share
  python audit_pipeline.py smoke --token-vars V1              snapshot, arms and the smoke check only, on the first token
  python audit_pipeline.py report                             rebuild the page from what is on disk
Each step's JSON lines go to C:/claude-md-arms/audit/pipeline/<step>.jsonl.
"""
from __future__ import annotations

import argparse
import html
import json
import subprocess
import sys
import time
from pathlib import Path
from statistics import mean, median

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from audit_score import AUDIT, SCORE_PARTS, TASKS

LOG = AUDIT / "pipeline"
PAGE = Path.home() / ".claude" / "docs" / "agent-text-audit-2026-12-05" / "scorecard.html"
ARMS = ("A", "A2", "A-minus", "B", "C")


def step(name: str, script: str, *args: str) -> list[dict]:
    LOG.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    proc = subprocess.run([sys.executable, str(HERE / script), *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", check=False)
    (LOG / f"{name}.jsonl").write_text(proc.stdout, encoding="utf-8")
    (LOG / f"{name}.err").write_text(proc.stderr, encoding="utf-8")
    rows = [json.loads(l) for l in proc.stdout.splitlines() if l.startswith("{")]
    line = {"step": name, "exit": proc.returncode, "minutes": round((time.monotonic() - started) / 60, 1)}
    with (LOG / "steps.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(line) + "\n")
    print(json.dumps(line), flush=True)
    if proc.returncode:
        raise SystemExit(f"step {name} failed (exit {proc.returncode}); see {LOG / (name + '.err')}")
    return rows


def finished_runs() -> list[Path]:
    out = []
    for result in sorted((AUDIT / "runs").glob("*/result.json")):
        meta = json.loads(result.read_text(encoding="utf-8"))
        if meta.get("rep", 0) >= 1 and meta.get("state") in ("done", "timeout"):
            out.append(result.parent)
    return out


def prepare_arms(token_vars: str) -> None:
    step("snapshot", "ablation.py", "snapshot")
    step("arms", "ablation.py", "arms")
    step("smoke", "ablation.py", "smoke", "--token-var", token_vars.split(",")[0])


def run_all(token_vars: str, stop_at: str, workers: str) -> None:
    prepare_arms(token_vars)
    step("calibrate", "audit_score.py", "calibrate")
    step("judge-cal", "audit_judge.py", "calibrate")
    finish(token_vars, stop_at, workers)


def finish(token_vars: str, stop_at: str, workers: str) -> None:
    step("run", "ablation.py", "run", "--token-vars", token_vars, "--stop-at", stop_at, "--workers", workers)
    for run in finished_runs():
        step(f"score-{run.name}", "audit_score.py", "score", str(run))
    step("pack", "audit_judge.py", "pack")
    step("judge", "audit_judge.py", "judge")
    step("unblind", "audit_judge.py", "unblind")
    step("verdict", "audit_score.py", "verdict")


def jsonl(name: str) -> list[dict]:
    path = LOG / f"{name}.jsonl"
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.startswith("{")]


def table(head: list[str], rows: list[list[object]]) -> str:
    th = "".join(f"<th>{html.escape(h)}</th>" for h in head)
    body = "".join("<tr>" + "".join(f"<td>{html.escape(str(v))}</td>" for v in r) + "</tr>" for r in rows)
    return f"<table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>"


def scores() -> list[dict]:
    out = []
    for run in finished_runs():
        if (run / "score.json").exists():
            meta = json.loads((run / "result.json").read_text(encoding="utf-8"))
            out.append({**json.loads((run / "score.json").read_text(encoding="utf-8")), "arm": meta["arm"],
                        "spent": meta["spent"], "minutes": meta["minutes"]})
    return out


def first(name: str, kind: str, key: str) -> object:
    return next((r[key] for r in jsonl(name) if r["step"] == kind), "not run")


def report() -> int:
    rows = scores()
    verdict_file, ledger_file = AUDIT / "verdict.json", AUDIT / "runs.jsonl"
    verdict = json.loads(verdict_file.read_text(encoding="utf-8")) if verdict_file.exists() else {}
    ledger = [json.loads(l) for l in ledger_file.read_text(encoding="utf-8").splitlines()] if ledger_file.exists() else []
    medians = [[arm] + [median([r["total"] for r in rows if r["arm"] == arm and r["task"] == t] or [float("nan")])
                        for t in TASKS] + [len([r for r in rows if r["arm"] == arm])] for arm in ARMS]
    parts = [[arm] + [round(mean([r[p] or 0 for r in rows if r["arm"] == arm] or [0]), 2) for p in SCORE_PARTS]
             for arm in ARMS]
    contrasts = [[c["big"], c["small"], c["gap"], c["harm"], c["verdict"]] for c in verdict.get("contrasts", [])]
    states: dict[str, int] = {}
    for r in ledger:
        states[r["state"]] = states.get(r["state"], 0) + 1
    checks = [["scorer calibration failures", first("calibrate", "calibrate-done", "failed")],
              ["judge calibration failures", first("judge-cal", "judge-cal-done", "failed")],
              ["smoke parity ok", first("smoke", "parity", "ok")],
              ["run states", json.dumps(states)],
              ["tokens spent", sum(r.get("spent") or 0 for r in ledger)]]
    cuts = json.loads((AUDIT / "snapshot" / "cuts.json").read_text(encoding="utf-8"))
    every = [[r["run_id"], r["arm"], r["task"], r["total"]] + [r[p] for p in SCORE_PARTS] + [r["spent"], r["minutes"]]
             for r in sorted(rows, key=lambda r: (r["arm"], r["task"]))]
    notes = "".join(f"<h2>{html.escape(title)}</h2><pre style=\"white-space:pre-wrap\">"
                    f"{html.escape((PAGE.parent / name).read_text(encoding='utf-8'))}</pre>"
                    for title, name in (("Reading", "result-reading.md"), ("Astra result review, verbatim",
                                        "result-review-astra.md"), ("Neon result review, verbatim",
                                        "result-review-neon.md"), ("Astra review of the round 2 plan, verbatim",
                                        "plan-round2-review-astra.md"), ("Neon review of the round 2 plan, verbatim",
                                        "plan-round2-review-neon.md")) if (PAGE.parent / name).exists())
    page = f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>Agent text ablation scorecard</title>
<style>body{{font:15px/1.5 system-ui,sans-serif;max-width:1100px;margin:2rem auto;padding:0 1rem;color:#1d1d1f}}
table{{border-collapse:collapse;margin:.5rem 0 1.5rem;width:100%}}th,td{{border:1px solid #ddd;padding:4px 8px;
text-align:left;vertical-align:top;font-size:14px}}th{{background:#f4f4f5}}code{{background:#f4f4f5;padding:0 3px}}</style>
<h1>Agent text ablation scorecard</h1>
<p>Two tasks, five arms, three runs each. A run scores out of 12. The bigger arm keeps its text if the mean median gap
is at least the margin ({verdict.get("margin", "not run")}) or it beats the smaller arm by 3 points on one task.</p>
{notes}
<h2>Contrasts</h2>{table(["bigger arm", "smaller arm", "gap", "harm (3+ on a task)", "verdict"], contrasts)}
<h2>Median score per arm and task</h2>{table(["arm"] + list(TASKS) + ["scored runs"], medians)}
<h2>Mean of each score part</h2>{table(["arm"] + list(SCORE_PARTS), parts)}
<h2>Harness checks</h2>{table(["check", "result"], checks)}
<h2>Text cut from arm A-minus</h2>{table(["claim", "file", "removed text"],
                                         [[c["claims"], c["file"], c["removed"].strip()[:120]] for c in cuts])}
<h2>Every run</h2>{table(["run", "arm", "task", "total"] + list(SCORE_PARTS) + ["tokens", "minutes"], every)}
<p>Docs and skills with no observed opens: <code>report.html</code>, tab "No observed opens". Data:
<code>C:/claude-md-arms/audit</code>. Rebuild: <code>python scripts/claude-md-evals/audit_pipeline.py report</code>.</p>
</html>"""
    PAGE.write_text(page, encoding="utf-8")
    print(json.dumps({"step": "report", "page": str(PAGE), "scored": len(rows), "contrasts": contrasts}))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("all", "resume", "smoke"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--token-vars", required=True, help="comma list of token env names, in the order to use them")
        cmd.add_argument("--stop-at", default="0.4", help="weekly-use share of each token to stop at")
        cmd.add_argument("--workers", default="2")
    sub.add_parser("report")
    args = parser.parse_args(argv)
    if args.cmd == "all":
        run_all(args.token_vars, args.stop_at, args.workers)
    elif args.cmd == "resume":
        finish(args.token_vars, args.stop_at, args.workers)
    elif args.cmd == "smoke":
        prepare_arms(args.token_vars)
    return report()


if __name__ == "__main__":
    sys.exit(main())
