#!/usr/bin/env python3
"""Stop hook: a reply that says CI is pending needs a fresh CI command and a live watcher, else the stop is blocked.

It ignores stop_hook_active on purpose: one check plus one watcher always clears it. Escape hatch: CLAUDE_CI_WAIT=off.
"""

from __future__ import annotations

import json
import logging
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from reply_check import SENTENCE_END, TRANSCRIPT_TAIL, parse, prose, read_tail

LOG = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "state" / "ci_wait.jsonl"
FRESH = timedelta(minutes=10)
CI = r"(?:CI|(?:the|its|their|required|PR) checks|lander|release run|#\d+'s checks)"
BUSY = r"(?:is |are |still |now |both |again )+(?:running|pending|queued|testing|in progress)"
PENDING = re.compile("|".join((
    rf"\b{CI}\b[^.,;:?!]{{0,40}}\b(?:{BUSY}|reruns?|runs? (?:now|again))\b",
    r"(?<!no )\bCI runs?(?=[,.;]|$)",
    r"\bchecks (?:are )?still running\b",
    rf"(?:\bPRs?\b|#\d+)[^.,;:?!]{{0,40}}\b{BUSY}\b",
    r"\b(?:is|are|still|now) (?:in|on) CI\b",
    r"\bwait(?:s|ing)? (?:on|for) (?:the )?(?:CI|checks|lander)\b",
    rf"\b(?:once|when|until|after|while|as soon as) {CI}\b[^.?!]{{0,40}}\b(?:green|finish(?:es)?|done|pass(?:es)?|runs?)\b",
    r"\b(?:once|when|until|after|as soon as) (?:PR )?#\d+\b[^.?!]{0,40}\b(?:lands?|merges?|is green|passes)\b",
    r"\b(?:watching|working on) CI\b",
)), re.I)
SETTLED = re.compile(r"\b(?:not|no longer|nothing|never|neither|stopped|wasn['’]?t|isn['’]?t|was) (?:\w+ )?(?:running|pending|waiting)\b", re.I)
CI_COMMAND = re.compile(r"\bgh\s+(?:pr\s+(?:checks|view|status)|run\s+(?:view|list|watch)|api\b)|\blander\b", re.I)
WATCHES_CI = re.compile(r"\bgh\s+(?:pr|run|api)\b|\blander\b|\bCI\b|\bchecks\b|\bPR\b|#\d+", re.I)
REASON = ("ci_wait: your reply says CI is pending ({hit!r}), but {faults}. Keith lost 3 hours to this on 16 Dec 2026. "
          "Run `gh pr checks <n>` now and report what it says. If CI is still pending, start a bounded watcher with "
          "run_in_background. If the harness kills watchers for low memory, use CronCreate or ScheduleWakeup instead.")


def pending(reply: str) -> str:
    """The first phrase that says CI is in progress, or empty."""
    for line in prose(reply):
        for sentence in SENTENCE_END.split(line):
            hit = PENDING.search(sentence)
            if hit and not SETTLED.search(sentence):
                return hit.group(0).strip()
    return ""


def checked(rows: list[bytes], now: datetime) -> bool:
    """True when a CI command ran within FRESH of now."""
    for raw in reversed(rows):
        if b'"tool_use"' not in raw:
            continue
        row = parse(raw)
        if not row.get("timestamp"):
            continue  # api-request-blob rows repeat old messages and carry no time
        at = datetime.fromisoformat(str(row["timestamp"]).replace("Z", "+00:00"))
        if now - at > FRESH:
            return False
        for block in (row.get("message") or {}).get("content") or []:
            if isinstance(block, dict) and CI_COMMAND.search(str((block.get("input") or {}).get("command") or "")):
                return True
    return False


def watched(payload: dict) -> bool:
    """True when a live task or wake-up looks at CI; an absent list is unknown, so it passes."""
    if "background_tasks" not in payload and "session_crons" not in payload:
        return True
    live = [f"{t.get('command') or ''} {t.get('description') or ''}" for t in payload.get("background_tasks") or []]
    live += [str(c.get("prompt") or "") for c in payload.get("session_crons") or []]
    return any(WATCHES_CI.search(text) for text in live)


def verdict(payload: dict, now: datetime) -> str:
    """The block reason, or empty when the stop is fine."""
    hit = pending(str(payload.get("last_assistant_message") or ""))
    if not hit:
        return ""
    faults = []
    if not checked(read_tail(Path(payload["transcript_path"]), TRANSCRIPT_TAIL), now):
        faults.append("no CI command ran in the last 10 minutes")
    if not watched(payload):
        faults.append("no live watcher or wake-up will bring you back")
    return REASON.format(hit=hit, faults=" and ".join(faults)) if faults else ""


def main() -> None:
    if os.environ.get("CLAUDE_CI_WAIT", "").lower() == "off":
        return
    payload = json.loads(sys.stdin.buffer.read())
    now = datetime.now(timezone.utc)
    reason = verdict(payload, now)
    if not reason:
        return
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"ts": now.isoformat(timespec="seconds"), "session": payload.get("session_id"), "reason": reason[:160]}) + "\n")
    json.dump({"decision": "block", "reason": reason}, sys.stdout)


if __name__ == "__main__":
    logging.basicConfig(format="%(name)s: %(message)s")
    try:
        main()
    except Exception as exc:  # noqa: BLE001 - a guard must never break the session
        logging.getLogger("ci_wait").error("%s: %s", type(exc).__name__, exc)
    sys.exit(0)
