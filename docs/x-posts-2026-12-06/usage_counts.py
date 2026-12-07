from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path.home() / ".claude" / "scripts" / "claude-md-evals"))
from run import emit

PROJECTS = Path.home() / ".claude" / "projects"


def row_time(row: dict) -> datetime | None:
    stamp = row.get("timestamp")
    return datetime.fromisoformat(stamp.replace("Z", "+00:00")) if stamp else None


def rows_of(path: Path):
    with path.open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            try:
                yield json.loads(line)
            except ValueError:
                continue


def main_session_counts(start: datetime, end: datetime) -> dict:
    tools: Counter = Counter()
    prompts = 0
    for path in PROJECTS.glob("*/*.jsonl"):
        if datetime.fromtimestamp(path.stat().st_mtime, timezone.utc) < start:
            continue
        for row in rows_of(path):
            when = row_time(row)
            if when is None or not start <= when < end:
                continue
            content = (row.get("message") or {}).get("content")
            if (row.get("type") == "user" and isinstance(content, str) and not row.get("isMeta")
                    and not content.lstrip().startswith("<")):
                prompts += 1
            if row.get("type") == "assistant" and isinstance(content, list):
                tools.update(b.get("name") for b in content if isinstance(b, dict) and b.get("type") == "tool_use")
    return {"typed_prompts": prompts, "bash": tools["Bash"], "powershell": tools["PowerShell"],
            "edit": tools["Edit"], "write": tools["Write"], "agent": tools["Agent"], "all_tools": sum(tools.values())}


def subagent_first_context(start: datetime, end: datetime) -> dict[str, list[int]]:
    by_type: dict[str, list[int]] = defaultdict(list)
    for path in PROJECTS.glob("*/*/subagents/*.jsonl"):
        if datetime.fromtimestamp(path.stat().st_mtime, timezone.utc) < start:
            continue
        meta = path.with_suffix(".meta.json")
        agent = json.loads(meta.read_text(encoding="utf-8")).get("agentType") if meta.exists() else None
        for row in rows_of(path):
            usage = (row.get("message") or {}).get("usage")
            if row.get("type") != "assistant" or not usage:
                continue
            when = row_time(row)
            if when is not None and start <= when < end:
                by_type[agent or "unknown"].append(usage.get("input_tokens", 0)
                                                   + usage.get("cache_creation_input_tokens", 0)
                                                   + usage.get("cache_read_input_tokens", 0))
            break
    return by_type


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Count main-session tool calls and typed prompts over a window, and "
                                     "the first-call context of each subagent type, from Claude Code transcripts. "
                                     "One JSON line per result.")
    parser.add_argument("--until", required=True, help="window end, ISO time in UTC, e.g. 2026-12-06T16:00:00Z")
    parser.add_argument("--days", type=int, default=7, help="main-session window in days")
    parser.add_argument("--subagent-days", type=int, default=14, help="subagent window in days")
    args = parser.parse_args(argv)
    end = datetime.fromisoformat(args.until.replace("Z", "+00:00"))
    emit(kind="main-sessions", start=(end - timedelta(days=args.days)).isoformat(), end=end.isoformat(),
         **main_session_counts(end - timedelta(days=args.days), end))
    by_type = subagent_first_context(end - timedelta(days=args.subagent_days), end)
    emit(kind="subagents", days=args.subagent_days, transcripts=sum(len(v) for v in by_type.values()))
    for agent, values in sorted(by_type.items(), key=lambda kv: -len(kv[1])):
        emit(kind="subagent-type", agent=agent, n=len(values), median_first_context=int(statistics.median(values)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
