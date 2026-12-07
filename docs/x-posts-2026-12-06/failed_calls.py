import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

PROJECTS = Path.home() / ".claude" / "projects"
END = datetime(2026, 12, 6, 16, tzinfo=timezone.utc)
START = END - timedelta(days=7)


def tool_results(path: Path):
    names: dict[str, str] = {}
    with path.open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            stamp = row.get("timestamp")
            content = (row.get("message") or {}).get("content")
            if not stamp or not isinstance(content, list):
                continue
            if not START <= datetime.fromisoformat(stamp.replace("Z", "+00:00")) < END:
                continue
            for block in content:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "tool_use":
                    names[block.get("id")] = block.get("name")
                elif block.get("type") == "tool_result":
                    yield names.get(block.get("tool_use_id"), "?"), bool(block.get("is_error"))


def main() -> None:
    total: dict[str, int] = {}
    failed: dict[str, int] = {}
    for path in PROJECTS.glob("*/*.jsonl"):
        if datetime.fromtimestamp(path.stat().st_mtime, timezone.utc) < START:
            continue
        for name, is_error in tool_results(path):
            total[name] = total.get(name, 0) + 1
            failed[name] = failed.get(name, 0) + is_error
    tools = {name: {"calls": total.get(name, 0), "failed": failed.get(name, 0)} for name in ("Bash", "PowerShell", "Edit", "Write", "Read")}
    print(json.dumps({"kind": "failed-tool-calls", "scope": "main sessions", "start": START.isoformat(), "end": END.isoformat(),
                      "calls": sum(total.values()), "failed": sum(failed.values()), "tools": tools}))


if __name__ == "__main__":
    main()
