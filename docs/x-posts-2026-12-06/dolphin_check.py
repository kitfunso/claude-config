from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

from scipy.stats import fisher_exact

sys.path.insert(0, str(Path.home() / ".claude" / "scripts" / "claude-md-evals"))
from run import emit

HF_ARCHIVE = "https://huggingface.co/datasets/clavia-labs/agent-memory-benchmarks/resolve/main/dolphinbench.tar.gz"
OFFICIAL_REPO = "https://github.com/mem0ai/dolphinbench"
OFFICIAL_RUNS = "results/hermes/gpt-5.6-luna"
SYSTEMS = ("mem0", "builtin", "hindsight", "honcho", "supermemory")
HATCH_RUNS = {"raw-log gpt-5.6-luna": "dolphinbench_log_gpt-5.6-luna_high_20261124",
              "raw-log gpt-6-luna": "dolphinbench_log_gpt-6-luna_high_20261124",
              "raw-log gpt-6.1-terra": "dolphinbench_log_gpt-6.1-terra_high_20261124",
              "raw-log gpt-6.1-sol": "dolphinbench_log_gpt-6.1-sol_high_20261124",
              "ICL gpt-6-luna": "dolphinbench_icl_gpt-6-luna_high_20261124",
              "ICL gpt-6.1-terra": "dolphinbench_icl_gpt-6.1-terra_high_20261124",
              "ICL gpt-6.1-sol": "dolphinbench_icl_gpt-6.1-sol_high_20261124"}
BUCKETS = (("1", 1, 1), ("2-3", 2, 3), ("4-6", 4, 6), ("7+", 7, 99))


def download_sources(root: Path) -> tuple[Path, Path]:
    hatch, repo = root / "hatchery", root / "dolphinbench"
    if not hatch.exists():
        hatch.mkdir(parents=True)
        archive = root / "dolphinbench.tar.gz"
        urllib.request.urlretrieve(HF_ARCHIVE, archive)
        subprocess.run(["tar", "-xzf", str(archive), "-C", str(hatch)], check=True)
    if not repo.exists():
        subprocess.run(["git", "clone", "-q", "--depth", "1", "--filter=blob:none", "--sparse", OFFICIAL_REPO, str(repo)],
                       check=True)
        subprocess.run(["git", "-C", str(repo), "sparse-checkout", "set", OFFICIAL_RUNS, "tests"], check=True)
    return hatch / "dolphinbench", repo


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return round(100 * (c - h), 1), round(100 * (c + h), 1)


def hatch_passes(hatch: Path, run: str) -> dict[str, bool]:
    return {g.stem: bool(json.loads(g.read_text(encoding="utf-8")).get("passed"))
            for g in (hatch / run / "grades").glob("*.json")}


def official_passes(repo: Path, system: str) -> dict[str, bool]:
    out = {}
    for persona in ("morgan", "alex", "riley"):
        text = (repo / OFFICIAL_RUNS / system / persona / "README.md").read_text(encoding="utf-8")
        for num, result in re.findall(r"^\| (\d{3}) \| (Pass|Fail) \|", text, re.MULTILINE):
            out[f"{persona}_{num}"] = result == "Pass"
    return out


def official_phases(repo: Path, system: str) -> dict:
    runs = repo / OFFICIAL_RUNS / system
    text = (runs / "README.md").read_text(encoding="utf-8")
    test = sum(float(x) for x in re.findall(r"^\| \w+ \| \d+ / \d+ \| \$([\d.]+) \|", text, re.MULTILINE))
    messages = sum(int(re.search(r"Ingestion evidence: ([\d,]+) messages",
                                 (runs / p / "README.md").read_text(encoding="utf-8")).group(1).replace(",", ""))
                   for p in ("morgan", "alex", "riley"))
    return {"test_agent_usd": round(test, 2), "ingestion_messages": messages}


def exact_mcnemar(a: dict[str, bool], b: dict[str, bool]) -> dict:
    keys = sorted(set(a) & set(b))
    only_a = sum(1 for k in keys if a[k] and not b[k])
    only_b = sum(1 for k in keys if b[k] and not a[k])
    n = only_a + only_b
    p = min(1.0, 2 * sum(math.comb(n, i) for i in range(min(only_a, only_b) + 1)) / 2 ** n) if n else 1.0
    return {"tasks": len(keys), "only_first": only_a, "only_second": only_b, "p": float(f"{p:.2g}")}


def fact_counts(repo: Path) -> dict[str, int]:
    out = {}
    for f in (repo / "tests").glob("*/*.yaml"):
        block = re.search(r"^load_bearing_facts:\n((?:- .*\n)+)", f.read_text(encoding="utf-8"), re.MULTILINE)
        out[f"{f.parent.name}_{f.stem}"] = len(block.group(1).splitlines()) if block else 0
    return out


MEMORY_TOOL = re.compile(r'"(?:name|tool|tool_name)"\s*:\s*"((?:log|sessions)__\w+)"')


def raw_log_tool_calls(hatch: Path, run: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for f in (hatch / run / "audit").glob("*.json"):
        for name in MEMORY_TOOL.findall(f.read_text(encoding="utf-8", errors="replace")):
            counts[name] = counts.get(name, 0) + 1
    return dict(sorted(counts.items()))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Recount Hatchery's DolphinBench runs from their published grades, "
                                     "pair them task by task with the official runs, and split pass rates by the "
                                     "number of facts each task needs. One JSON line per result.")
    parser.add_argument("--root", type=Path, required=True, help="empty scratch folder for the downloads")
    args = parser.parse_args(argv)
    args.root.mkdir(parents=True, exist_ok=True)
    hatch, repo = download_sources(args.root)
    runs = {name: hatch_passes(hatch, run) for name, run in HATCH_RUNS.items()}
    for name, run in HATCH_RUNS.items():
        summary = json.loads((hatch / run / "summary.json").read_text(encoding="utf-8"))
        k, n = sum(runs[name].values()), len(runs[name])
        emit(kind="recount", run=name, passed=k, total=n, pct=round(100 * k / n, 1), ci95=wilson(k, n),
             summary_passed=summary.get("passed"), cost_usd=round(summary.get("total_cost_usd", 0), 2),
             ingestion_cost_usd=summary.get("ingestion_cost_usd"))
    totals: dict[str, int] = {}
    for name, run in HATCH_RUNS.items():
        if name.startswith("raw-log"):
            calls = raw_log_tool_calls(hatch, run)
            emit(kind="memory-tool-calls", run=name, calls=calls)
            for tool, n in calls.items():
                totals[tool] = totals.get(tool, 0) + n
    emit(kind="memory-tool-calls-total", calls=dict(sorted(totals.items())))
    for model in ("gpt-6-luna", "gpt-6.1-terra", "gpt-6.1-sol"):
        emit(kind="raw-log-vs-icl", model=model,
             paired=exact_mcnemar(runs[f"raw-log {model}"], runs[f"ICL {model}"]))
    official = {s: official_passes(repo, s) for s in SYSTEMS}
    for system, passes in official.items():
        k = sum(passes.values())
        cost_file = repo / OFFICIAL_RUNS / system / "cost.json"
        cost = json.loads(cost_file.read_text(encoding="utf-8")) if cost_file.exists() else {}
        emit(kind="official", system=system, passed=k, total=len(passes), pct=round(100 * k / len(passes), 1),
             ci95=wilson(k, len(passes)), paired_vs_raw_log=exact_mcnemar(runs["raw-log gpt-5.6-luna"], passes),
             cost_usd={key: round(cost[key], 2) for key in ("total_usd", "agent_usd", "memory_usd") if key in cost},
             **official_phases(repo, system))
    facts = fact_counts(repo)
    arms = {"raw-log gpt-5.6-luna": runs["raw-log gpt-5.6-luna"], **official, "ICL gpt-6.1-sol": runs["ICL gpt-6.1-sol"],
            "raw-log gpt-6.1-sol": runs["raw-log gpt-6.1-sol"]}
    for label, lo, hi in BUCKETS:
        ids = [t for t, n in facts.items() if lo <= n <= hi]
        emit(kind="by-facts", facts=label, tasks=len(ids),
             pass_pct={a: round(100 * sum(p.get(t, False) for t in ids) / len(ids)) for a, p in arms.items()})
    few = [t for t, n in facts.items() if 1 <= n <= 3]
    many = [t for t, n in facts.items() if 4 <= n <= 6]
    for arm, passes in arms.items():
        k_few, k_many = sum(passes.get(t, False) for t in few), sum(passes.get(t, False) for t in many)
        emit(kind="by-facts-test", arm=arm, few_facts=f"{k_few}/{len(few)}", many_facts=f"{k_many}/{len(many)}",
             drop_points=round(100 * (k_few / len(few) - k_many / len(many)), 1),
             fisher_p=float(f"{fisher_exact([[k_few, len(few) - k_few], [k_many, len(many) - k_many]])[1]:.2g}"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
