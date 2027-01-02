#!/usr/bin/env python3
"""Stop hook: every Claude memory write gets a hippo copy in the same turn (Keith, 2026-11-19).

Blocks a stop once when the turn wrote a file under ~/.claude/projects/<p>/memory/ (MEMORY.md, the
index, excluded) and ran no `hippo remember` or `hippo decide` after the last such write. Hippo's own
agent-memory import keeps only the first 1,500 characters of a note, so facts appended to a long file
never reach it. The second stop always passes (stop_hook_active). Blocks are logged to
~/.claude/state/hippo_mirror.jsonl. Escape hatch: CLAUDE_HIPPO_MIRROR=off. Always exits 0.
"""

from __future__ import annotations

import json
import logging
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from reply_check import TRANSCRIPT_TAIL, parse, read_tail, split_turn

LOG = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "state" / "hippo_mirror.jsonl"
MEMORY_FILE = re.compile(r"[\\/]\.claude[\\/]projects[\\/][^\\/]+[\\/]memory[\\/]([^\\/]+\.md)$", re.I)
MIRROR = re.compile(r"\bhippo(?:\.cmd)?\s+(?:remember|decide)\b")
WRITE_TOOLS = {"Edit", "Write", "MultiEdit"}
SHELL_TOOLS = {"Bash", "PowerShell"}
REASON = (
    "[HIPPO MIRROR] This turn wrote memory file(s) {files} and ran no `hippo remember` after the last "
    "write. Keith (2026-11-19): every memory write goes to hippo too. Run `hippo remember \"<the new "
    "fact>\"` (add --error for a gotcha) for each new fact, then finish. Hippo's own import keeps only "
    "the first 1,500 characters of a file, so it does not cover this."
)


def unmirrored(rows: list[bytes]) -> list[str]:
    """Memory files written after the turn's last hippo remember or decide; empty when none."""
    pending: list[str] = []
    for raw in rows:
        if b'"tool_use"' not in raw:
            continue
        row = parse(raw)
        if row.get("type") != "assistant" or row.get("isSidechain"):
            continue
        for block in (row.get("message") or {}).get("content") or []:
            if not isinstance(block, dict) or block.get("type") != "tool_use":
                continue
            name, args = block.get("name"), block.get("input") or {}
            if name in WRITE_TOOLS:
                hit = MEMORY_FILE.search(str(args.get("file_path") or ""))
                if hit and hit.group(1).lower() != "memory.md" and hit.group(1) not in pending:
                    pending.append(hit.group(1))
            elif name in SHELL_TOOLS and MIRROR.search(str(args.get("command") or "")):
                pending = []
    return pending


def verdict(payload: dict) -> list[str]:
    """Files that block this stop, or an empty list when it passes."""
    if payload.get("stop_hook_active"):
        return []
    _, rows = split_turn(read_tail(Path(payload["transcript_path"]), TRANSCRIPT_TAIL))
    return unmirrored(rows)


def main() -> None:
    if os.environ.get("CLAUDE_HIPPO_MIRROR", "").lower() == "off":
        return
    payload = json.loads(sys.stdin.buffer.read())
    try:
        files = verdict(payload)
    except (KeyError, TypeError, OSError):
        return
    if not files:
        return
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"ts": stamp, "session": payload.get("session_id"), "files": files}) + "\n")
    json.dump({"decision": "block", "reason": REASON.format(files=", ".join(files))}, sys.stdout)


if __name__ == "__main__":
    logging.basicConfig(format="%(name)s: %(message)s")
    try:
        main()
    except Exception as exc:  # noqa: BLE001 - a guard must never break the session
        logging.getLogger("hippo_mirror").error("%s: %s", type(exc).__name__, exc)
    sys.exit(0)
