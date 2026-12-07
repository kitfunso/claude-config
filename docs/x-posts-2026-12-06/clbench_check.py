from __future__ import annotations

import gzip
import json
import pathlib
import re
import statistics as st
import sys

from scipy.stats import ttest_ind

MODELS = ("gpt-6-luna", "gpt-6.1-terra", "gpt-6.1-sol")
CHART_MODELS = ("Opus 5.5", "GPT-6.1 Terra", "GPT-6.1 Sol", "GPT-6 Luna", "Sonnet 5.5", "Haiku 5.5")


def run_cost(run: dict) -> float:
    return run["execution"]["usage"]["interaction"]["cost_usd"]


def clbench_scores_by_task(folder: pathlib.Path) -> dict:
    out = {}
    for path in sorted((folder / "tasks").glob("*.json.gz")):
        runs = json.load(gzip.open(path, "rt", encoding="utf-8"))["summary"]["runs"]
        out[path.name.removesuffix(".json.gz")] = ([r["score"] for r in runs], [run_cost(r) for r in runs])
    return out


def icl_against_raw_row(model: str, task: str, raw: tuple, icl: tuple) -> dict:
    (raw_score, raw_cost), (icl_score, icl_cost) = raw, icl
    test = ttest_ind(icl_score, raw_score, equal_var=False)
    return {"kind": "icl-vs-raw-log", "model": model, "task": task, "raw_log_mean": round(st.fmean(raw_score), 3),
            "icl_mean": round(st.fmean(icl_score), 3), "diff": round(st.fmean(icl_score) - st.fmean(raw_score), 3),
            "welch_p": round(float(test.pvalue), 4), "runs": [len(raw_score), len(icl_score)],
            "raw_log_cost_per_run": round(st.fmean(raw_cost), 4), "icl_cost_per_run": round(st.fmean(icl_cost), 4),
            "icl_cost_ratio": round(st.fmean(icl_cost) / st.fmean(raw_cost), 2)}


def public_runs(root: pathlib.Path) -> None:
    folders = sorted(p.name for p in root.glob("*_2026*"))
    print(json.dumps({"kind": "public-folders", "folders": folders}))
    rows = []
    for model in MODELS:
        raw = clbench_scores_by_task(root / f"tardigrade_sessions_{model}_20261124")
        icl = clbench_scores_by_task(root / f"icl_{model}_20261124")
        rows += [icl_against_raw_row(model, task, raw[task], icl[task]) for task in sorted(raw.keys() & icl.keys())]
    for row in sorted(rows, key=lambda r: (r["task"] != "database_exploration", r["task"], r["model"])):
        print(json.dumps(row))
    print(json.dumps({"kind": "icl-vs-raw-log-all-tasks", "pairs": len(rows),
                      "icl_higher": sum(r["diff"] > 0 for r in rows),
                      "icl_higher_p_under_0_05": sum(r["diff"] > 0 and r["welch_p"] < 0.05 for r in rows),
                      "raw_log_higher": sum(r["diff"] < 0 for r in rows),
                      "raw_log_higher_p_under_0_05": sum(r["diff"] < 0 and r["welch_p"] < 0.05 for r in rows),
                      "icl_cost_ratio_range": [min(r["icl_cost_ratio"] for r in rows),
                                               max(r["icl_cost_ratio"] for r in rows)]}))


def chart_whiskers(essay_html: pathlib.Path) -> None:
    page = essay_html.read_text(encoding="utf-8")
    end = page.find("whiskers show min-max")
    fig = page[page.rfind("<figure", 0, end):end]
    value = lambda y: (284 - float(y)) / 240
    rects = [(c, float(x) + 10.5, value(y)) for c, x, y in
             re.findall(r'<rect class="(cl-fill-log|cl-fill-wiki|cl-bar-baseline)" x="([\d.]+)" y="([\d.]+)"', fig)]
    spread = {round(float(cx)): (value(lo), value(hi)) for hi, cx, lo in
              re.findall(r'class="cl-spread" d="M [\d.]+ ([\d.]+) H [\d.]+ M ([\d.]+) [\d.]+ V ([\d.]+)', fig)}
    for k, model in enumerate(CHART_MODELS):
        arms = {c: (mean, spread[round(cx)]) for c, cx, mean in rects[3 * k:3 * k + 3] if c != "cl-bar-baseline"}
        (raw, (raw_lo, raw_hi)), (wiki, (wiki_lo, wiki_hi)) = arms["cl-fill-log"], arms["cl-fill-wiki"]
        print(json.dumps({"kind": "chart-whiskers", "model": model,
                          "raw_log_mean_min_max": [round(raw, 3), round(raw_lo, 3), round(raw_hi, 3)],
                          "wiki_mean_min_max": [round(wiki, 3), round(wiki_lo, 3), round(wiki_hi, 3)],
                          "diff": round(wiki - raw, 3), "ranges_overlap": not (wiki_lo > raw_hi or wiki_hi < raw_lo)}))


if __name__ == "__main__":
    public_runs(pathlib.Path(sys.argv[1]))
    chart_whiskers(pathlib.Path(sys.argv[2]))
