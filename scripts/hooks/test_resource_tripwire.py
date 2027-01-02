#!/usr/bin/env python3
"""Self-check for the tripwire's deadline scan: `python test_resource_tripwire.py`.

The break must never report more bytes than it parsed, or the cached offset skips
un-scanned transcript lines and the counters silently undercount forever.
"""

from __future__ import annotations

import importlib.util
import json
import random
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load(budget: str) -> object:
    import os
    os.environ["TRIPWIRE_BUDGET_S"] = budget
    spec = importlib.util.spec_from_file_location("rt", HERE / "resource_tripwire.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def line(name: str) -> bytes:
    rec = {"message": {"content": [{"type": "tool_use", "name": name, "id": name, "input": {}}]}}
    return json.dumps(rec).encode("utf-8")


def main() -> None:
    data = b"\n".join(line(f"Bash{i}") for i in range(20000)) + b"\n"

    m = load("60")
    blocks: list[dict] = []
    used = m.scan(data, blocks)
    assert used == len(data), f"full scan consumed {used} of {len(data)}"
    assert len(blocks) == 20000, len(blocks)

    m = load("-1")  # already past the deadline: break on the first check
    blocks = []
    used = m.scan(data, blocks)
    assert used == 0, f"expired budget consumed {used} bytes"
    assert blocks == [], blocks

    assert m.count_tools([{"name": "Bash"}, {"name": "Bash"}, {"name": "Skill"}]) == {"Bash": 2, "Skill": 1}
    fable_guard(m)
    two_hooks_at_once()
    broken_caches()
    print("ok")


def two_hooks_at_once() -> None:
    """For all: a second hook runs while the first one reads. The count is right and no saved step is taken back."""
    m = load("60")
    rng = random.Random(3)
    real_scan = m.scan
    with tempfile.TemporaryDirectory() as folder:
        m.CACHE_DIR = Path(folder) / "cache"
        for number in range(60):
            transcript = Path(folder) / f"t{number}.jsonl"
            cache = m.CACHE_DIR / f"t{number}.json"
            transcript.write_bytes(b"")
            made = 0
            for _ in range(rng.randint(2, 6)):
                inner = [rng.randint(0, 3) for _ in range(rng.randint(0, 2))]  # calls added before each inner hook

                def add(calls: int) -> None:
                    nonlocal made
                    with transcript.open("ab") as fh:
                        fh.write(b"".join(line(f"Bash{made + i}") + b"\n" for i in range(calls)))
                    made += calls

                def scan(data: bytes, blocks: list[dict]) -> int:
                    m.scan = real_scan
                    for calls in inner:
                        add(calls)
                        assert len(m.load_tool_uses(transcript)) == made
                    if inner and cache.exists():
                        scan.saved = cache.read_bytes()
                    return real_scan(data, blocks)

                scan.saved = b""
                add(rng.randint(1, 4))
                m.scan = scan
                m.load_tool_uses(transcript)
                m.scan = real_scan
                assert cache.read_bytes().startswith(scan.saved), "a line that the second hook saved is gone"
                assert [b["name"] for b in m.load_tool_uses(transcript)] == [f"Bash{i}" for i in range(made)]


def broken_caches() -> None:
    """The old form, a cut line, junk and a shorter transcript: the count stays right, and the next call reads the cache."""
    m = load("60")
    full = b"".join(line(f"Bash{i}") + b"\n" for i in range(5))
    two = b"".join(line(f"Bash{i}") + b"\n" for i in range(2))
    old = json.dumps({"offset": len(two), "blocks": [{"name": "Bash0"}, {"name": "Bash1"}], "v": 2}).encode()
    with tempfile.TemporaryDirectory() as folder:
        m.CACHE_DIR = Path(folder)
        transcript, cache = Path(folder) / "t.jsonl", Path(folder) / "t.json"
        for saved in (old, old[:-9], old + b"\n{\"from\": 1", b"[]\n7\nnull\n{}", b"\xff\xfe", old + b"\n" + old,
                      json.dumps({"offset": 10 ** 9, "blocks": [{"name": "x"}], "v": 2}).encode()):
            cache.write_bytes(saved)
            transcript.write_bytes(full)
            for _ in range(2):
                assert [b["name"] for b in m.load_tool_uses(transcript)] == [f"Bash{i}" for i in range(5)], saved
            assert m.read_cache(cache, len(full))[1] == len(full), saved


def user(text: object) -> bytes:
    return json.dumps({"type": "user", "message": {"content": text}}).encode("utf-8")


def asst(model: str, tool: str) -> bytes:
    rec = {"type": "assistant", "message": {"model": model,
           "content": [{"type": "tool_use", "name": tool, "id": tool, "input": {}}]}}
    return json.dumps(rec).encode("utf-8")


def fable_guard(m: object) -> None:
    """Markers land in the scan; the deny fires at budget+1, resets on a human turn or Agent."""
    m = load("60")  # the caller's module is past its deadline
    m.FABLE_EXEC_BUDGET = "3"
    data = b"\n".join([user("go"), asst("claude-fable-5-1", "Bash"), asst("claude-fable-5-1", "Edit"),
                       user([{"type": "text", "text": "<task-notification>x"}]),
                       asst("claude-fable-5-1", "Read")]) + b"\n"
    blocks: list[dict] = []
    m.scan(data, blocks)
    assert m.current_model(blocks) == "claude-fable-5-1", blocks
    assert m.count_tools(blocks) == {"Bash": 1, "Edit": 1, "Read": 1}, blocks
    assert m.exec_calls_this_leg(blocks) == 2, blocks  # task notifications never reset

    main = {"tool_name": "Bash"}
    assert m.fable_guard(main, blocks) is None  # call 3 of 3
    blocks.append({"name": "mcp__claude-in-chrome__computer"})
    denied = m.fable_guard(main, blocks)
    assert denied and "FABLE ORCHESTRATOR" in denied["hookSpecificOutput"]["permissionDecisionReason"]
    assert m.fable_guard({"tool_name": "Bash", "agent_id": "a1"}, blocks) is None  # sub-agent
    blocks.append({"name": "Agent"})
    assert m.fable_guard(main, blocks) is None  # a delegation resets the leg
    blocks.append({"name": "__user__"})
    assert m.exec_calls_this_leg(blocks) == 0

    sonnet: list[dict] = []
    m.scan(b"\n".join([user("go")] + [asst("claude-sonnet-5", "Bash")] * 9) + b"\n", sonnet)
    assert m.fable_guard(main, sonnet) is None  # only Fable is budgeted
    m.FABLE_EXEC_BUDGET = "off"
    assert m.fable_guard(main, blocks + [{"name": "Bash"}] * 9) is None


if __name__ == "__main__":
    main()
