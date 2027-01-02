#!/usr/bin/env python3
"""Self-check for the hippo mirror Stop hook: `python test_hippo_mirror.py`."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import hippo_mirror  # noqa: E402

MEM = "C:\\Users\\k\\.claude\\projects\\C--Users-k\\memory\\"
HUMAN = {"type": "user", "origin": {"kind": "human"}, "message": {"content": "note it"}}


def assistant(*blocks: dict, side: bool = False) -> dict:
    return {"type": "assistant", "isSidechain": side, "message": {"content": list(blocks)}}


def write(path: str, tool: str = "Edit") -> dict:
    return {"type": "tool_use", "name": tool, "id": "t", "input": {"file_path": path}}


def shell(command: str, tool: str = "Bash") -> dict:
    return {"type": "tool_use", "name": tool, "id": "t", "input": {"command": command}}


def verdict(rows: list[dict], active: bool = False) -> list[str]:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "t.jsonl"
        path.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
        return hippo_mirror.verdict({"transcript_path": str(path), "stop_hook_active": active})


def main() -> None:
    note = write(MEM + "project_x.md")
    assert verdict([HUMAN, assistant(note)]) == ["project_x.md"], "an unmirrored write must block"
    assert verdict([HUMAN, assistant(write(MEM + "p.md", "Write"))]) == ["p.md"], "Write counts too"
    assert verdict([HUMAN, assistant(note), assistant(shell('hippo remember "x"'))]) == [], "a later remember passes"
    assert verdict([HUMAN, assistant(note), assistant(shell('hippo decide "x"', "PowerShell"))]) == [], "decide passes"
    assert verdict([HUMAN, assistant(shell('hippo remember "x"')), assistant(note)]) == ["project_x.md"], \
        "a remember before the write must not count"
    assert verdict([HUMAN, assistant(write(MEM + "MEMORY.md"))]) == [], "the index alone passes"
    assert verdict([HUMAN, assistant(write("C:\\repo\\memory\\notes.md"))]) == [], "a repo memory folder passes"
    assert verdict([HUMAN, assistant(note, side=True)]) == [], "a sub-agent write is not this turn's"
    assert verdict([HUMAN, assistant(note)], active=True) == [], "the second stop always passes"
    assert verdict([assistant(note), HUMAN]) == [], "a write before the prompt is an earlier turn"
    assert verdict([HUMAN, assistant(shell("hippo recall memory")), assistant(note)]) == ["project_x.md"], \
        "recall is not a mirror"
    print("hippo_mirror: all checks pass")


if __name__ == "__main__":
    main()
