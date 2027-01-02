"""Billable GitHub Actions minutes per private repo for one month, from job start and end times.

Usage: python actions_burn.py [YYYY-MM] [--owner kitfunso]
The /timing endpoint returns 0 now, so each job is rounded up to the minute as GitHub bills it.
"""
import argparse
import json
import math
import subprocess
from collections import defaultdict
from datetime import datetime, timezone

MULT = {"UBUNTU": 1, "WINDOWS": 2, "MACOS": 10}


def gh(path: str) -> dict:
    out = subprocess.run(["gh", "api", path], capture_output=True, text=True, encoding="utf-8")
    if out.returncode != 0:
        raise SystemExit(f"gh api {path} failed: {out.stderr.strip()}")
    return json.loads(out.stdout)


def ts(x: str) -> datetime:
    return datetime.fromisoformat(x.replace("Z", "+00:00"))


def month_range(month: str) -> str:
    y, m = map(int, month.split("-"))
    nxt = f"{y + (m == 12)}-{m % 12 + 1:02d}-01"
    return f"{month}-01..{nxt}"


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("month", nargs="?", default=datetime.now(timezone.utc).strftime("%Y-%m"))
    p.add_argument("--owner", default="kitfunso")
    a = p.parse_args()
    repos = subprocess.run(
        ["gh", "repo", "list", a.owner, "--visibility", "private", "--limit", "500", "--json", "name", "--jq", ".[].name"],
        capture_output=True, text=True, encoding="utf-8",
    ).stdout.split()
    total: dict[str, float] = defaultdict(float)
    by_wf: dict[tuple[str, str], float] = defaultdict(float)
    for r in repos:
        page = 1
        while True:
            runs = gh(f"repos/{a.owner}/{r}/actions/runs?per_page=100&page={page}&created={month_range(a.month)}")["workflow_runs"]
            for run in runs:
                for job in gh(f"repos/{a.owner}/{r}/actions/runs/{run['id']}/jobs?per_page=100")["jobs"]:
                    if not job.get("started_at") or not job.get("completed_at"):
                        continue
                    secs = (ts(job["completed_at"]) - ts(job["started_at"])).total_seconds()
                    if secs <= 0:
                        continue
                    lab = " ".join(job.get("labels") or []).lower()
                    os_ = "MACOS" if "macos" in lab else "WINDOWS" if "windows" in lab else "UBUNTU"
                    m = math.ceil(secs / 60) * MULT[os_]
                    total[r] += m
                    by_wf[(r, run["name"])] += m
            if len(runs) < 100:
                break
            page += 1
    for r, m in sorted(total.items(), key=lambda x: -x[1]):
        print(json.dumps({"repo": r, "minutes": round(m)}))
    for (r, wf), m in sorted(by_wf.items(), key=lambda x: -x[1])[:10]:
        print(json.dumps({"repo": r, "workflow": wf, "minutes": round(m)}))
    print(json.dumps({"month": a.month, "total_minutes": round(sum(total.values())), "repos": len(repos)}))


if __name__ == "__main__":
    main()
