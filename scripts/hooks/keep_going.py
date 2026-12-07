#!/usr/bin/env python3
"""Stop hook: backstop for the Decisiveness rule in ~/.claude/CLAUDE.md ("a go covers the whole plan").

When the last sentences of a reply ask for a go ("say go", "shall I", "want me to", "next is X",
a bare "Go?") or wait for a schedule, the stop is blocked once and Claude carries on. It passes when
that sentence or the next names an ASK-FIRST reason (deploy, push, delete, cost, an outside service,
sign-off), waits on Keith's hands, or offers a choice between named options. A running job that wakes
Claude when it ends (an agent, CI, a watcher) excuses only a next step ("Then I'll tag it"), never a
request for his go or a wait on a clock or a schedule. It also passes when his prompt
was a question, or a turn of a skill whose contract is to wait for him (all-done, grill-me).
The second stop always passes (stop_hook_active), so a block cannot loop. Each block is logged to
~/.claude/state/keep_going.jsonl. Escape hatch: CLAUDE_KEEP_GOING=off. Always exits 0.
"""

from __future__ import annotations

import json
import logging
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from reply_check import last_prompt, prose

LOG = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "state" / "keep_going.jsonl"
TAIL_LINES = 2
GO_REQUEST = re.compile("|".join((
    r"(?<!\bI )\b(?:say|reply|type)\s+[*\"“'`]*(?:go|yes|apply)\b|\bsay (?:the word|so)\b",
    r"[\"“*]+(?:go|yes|apply(?: consolidated)?)[\"”*]+\s+(?:makes|starts|runs|applies|kicks)\b",
    r"\b(?:want|would you like|do you want) me to\b",
    r"\b(?:shall|should) I\b",
    r"\bif you(?:'d| would)? (?:want|like|prefer)\b(?=[^.?!]*\b(?:I|me)\b)",
    r"\b(?:I|me)\b[^.?!]*\bif you(?:'d| would)? (?:want|like|prefer)\b",
    r"\blet me know (?:if|whether|when|which)\b",
    r"\bwhenever you(?:'re ready| want| like)\b",
    r"\b(?:tell me|when you say)\b[^.?!]{0,60}\bI(?:'ll| will)\b",
    r"\bneeds? (?:your|a|its own) (?:second |own )?(?:go|yes|ok)\b|\bwait(?:s|ing)? (?:on|for) your (?:go|yes)\b",
    r"(?:^|\s)(?:go|proceed|ok(?:ay)?|shall we)\?\W*$",
)), re.I)
SCHEDULE = re.compile(r"\bnext scheduled\b|\b(?:until|about|around) \d{1,2}:\d{2}\b", re.I)
NEXT_STEP = re.compile(r"\bnext (?:is|up|step)\b|\bnext\b\W{0,2}:|\bcomes next\b|^\W*(?:then|after that),? I(?:'ll| will)\b",
                       re.I)
TIMED = re.compile(r"\b(?:once|when|after|until) (?:a|an|one|two|few|\d+|the) (?:minute|hour|day|week|month)s? "
                   r"(?:pass(?:es)?|is up|goes by|go by)\b|\bscheduled\b|\btomorrow\b|\btonight\b", re.I)
ASK_FIRST = re.compile(
    r"\b(?:(?:re)?deploy|promot|delet|overwrit|migrat|irreversib|destructiv|publi[sc]|credential|complian|approval|ruling)"
    r"|\b(?:push(?:ed|ing)?|force|schema|prod|production|live data|costs?(?! nothing)|paid|spend|money|billing|outside|external|"
    r"third[- ]party|send|sent|email|sign(?:ed)?[- ]?off|fork|taste|your call|password|secret|only you|yourself|"
    r"needs? you to|new conversation|restart|sudo|log ?in|permission mode|submit(?:ted)?|ship(?:ped)?|"
    r"upload(?:ed)?|release[sd]?)\b", re.I)
HANDS = re.compile(
    r"\b(?:once|when|after) you\b[^.?!]{0,40}\b(?:done|run|ran|finished|pasted|switched|installed|on)\b"
    r"|\b(?:once|when|after) (?:it|that|this|the (?!next)\w+)\b[^.?!]{0,40}\b(?:pasted|switched|installed|plugged|on)\b"
    r"|\bonce pasted\b"
    r"|\btell me (?:when )?(?:it's|it is|it has|you've|you have)\b"
    r"|\btell me (?:what|which|whether|how|the|once)\b|\bpaste (?:me|in|it)\b|\bsend me\b|\bplug\b|\bclick your\b"
    r"|\bwaiting on you\b|\bif\b[^.?!]*,\s*say so\b|\bask-first\b|\bsign[- ]?in\b|\bnext step is yours\b"
    r"|\byou (?:copy|paste|enter)\b|\ballow rules?\b|\b(?:dollars?|pounds?)\b|[$£]\d", re.I)
JOB = re.compile(
    r"\b(?:once|when|after|if|until|as) (?!the next\b)(?:(?!\bI\b)[^.?!]){0,40}?\b(?:(?:finish(?:es)?|passes|merges|"
    r"pushes|publishes|lands?|arrives?)\b|reports?(?= back|,)|(?:is|are) (?:in|back|green)(?=[,.;]|\s+(?:and|I)\b|$))"
    r"|\bstill (?:running|finishing)\b|\bwatcher\b|\bbackground (?:job|task|run)\b|\bwakes me\b", re.I)
CHOICE = re.compile(
    r"\b(?:go )?(?:\d|[A-D])\b[\"”'`*]*\s+or\s+[\"“'`*]*(?:go )?(?:\d|[A-D]|both)\b|\bwhich (?:one|option)\b"
    r"|\b(?:should I|shall I|want me to)\b[^?]*,\s+or\s+[^?]*\?|\bshortlist\b|\byou meant\b"
    r"|\bvs\.?\s|\bif you take\b", re.I)
QUESTION = re.compile(r"^(?:\S+\s+){2,}\S*\?\s*$|^(?:what|why|how|is|are|can|could|does|do|did|where|which|who|"
                      r"explain|describe|tell me|rate|compare)\b(?:\s+\S+){2,}", re.I | re.S)
WAITING_SKILL = re.compile(r"<command-name>/?(?:all-done|grill-me)\b")
SENTENCE = re.compile(r"(?<=[.!?])\s+")
STATE_LINE = re.compile(r"^\W*State:", re.I)
REASON = ("keep_going: your reply stops on {hit!r}, handing the next step back to Keith or waiting on a schedule. "
          "His rule: a go covers the whole plan, and jobs get driven instead of waited for, so never end on "
          "'Next is X', 'Say go' or 'Should I'. If that step is inside what he asked for, do it now. If it is on the "
          "ASK-FIRST list or needs his hands (deploy, cost, destructive, a genuine fork), say which in one line and "
          "stop. Don't repeat the question.")

def asking(reply: str) -> str:
    """The first go-seeking phrase in the reply's last lines with no reason to stop in its sentence or the next.

    A wait on Keith's hands or a cost also counts from the sentence before: "Paste me X. Say go after that."
    """
    lines = [line for line in prose(reply) if not STATE_LINE.match(line)]
    sentences = SENTENCE.split(" ".join(lines[-TAIL_LINES:]))
    for i, sentence in enumerate(sentences):
        near = " ".join(sentences[i:i + 2])
        wide = " ".join(sentences[max(i - 1, 0):i + 2])
        if ASK_FIRST.search(near) or HANDS.search(wide) or CHOICE.search(near):
            continue
        job_wait = JOB.search(wide) and not TIMED.search(wide)
        for pattern, job_excuses in ((GO_REQUEST, False), (SCHEDULE, False), (NEXT_STEP, True)):
            hit = pattern.search(sentence)
            if hit and not (job_excuses and job_wait):
                return hit.group(0).strip()
    return ""


def verdict(payload: dict, prompt: str) -> str:
    """The go-seeking phrase that blocks this stop, or empty when it passes."""
    if payload.get("stop_hook_active") or WAITING_SKILL.search(prompt) or QUESTION.search(prompt.strip()):
        return ""
    return asking(str(payload.get("last_assistant_message") or ""))


def main() -> None:
    if os.environ.get("CLAUDE_KEEP_GOING", "").lower() == "off":
        return
    payload = json.loads(sys.stdin.buffer.read())
    try:
        prompt = last_prompt(Path(payload["transcript_path"]))
    except (KeyError, TypeError, OSError):
        prompt = ""
    hit = verdict(payload, prompt)
    if not hit:
        return
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"ts": stamp, "session": payload.get("session_id"), "hit": hit}) + "\n")
    json.dump({"decision": "block", "reason": REASON.format(hit=hit)}, sys.stdout)


if __name__ == "__main__":
    logging.basicConfig(format="%(name)s: %(message)s")
    try:
        main()
    except Exception as exc:  # noqa: BLE001 - a guard must never break the session
        logging.getLogger("keep_going").error("%s: %s", type(exc).__name__, exc)
    sys.exit(0)
