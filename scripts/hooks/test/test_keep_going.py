"""Tests for the keep_going Stop hook and the bare-go sentence do_it_properly.py adds.

Run: python -m pytest scripts/hooks/test -q -p no:cacheprovider
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HOOKS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HOOKS))

import do_it_properly  # noqa: E402
import keep_going as hook  # noqa: E402

ALL_DONE = "<command-message>all-done</command-message>\n<command-name>/all-done</command-name>\n<command-args>?</command-args>"
ASK = "Chart rebuilt. Say go and I'll rerun the model."


def human(text: str) -> dict:
    return {"type": "user", "isSidechain": False, "origin": {"kind": "human"},
            "message": {"role": "user", "content": [{"type": "text", "text": text}]}}


def transcript(tmp_path: Path, prompt: str) -> Path:
    path = tmp_path / "session.jsonl"
    path.write_text(json.dumps(human(prompt), separators=(",", ":")) + "\n", encoding="utf-8")
    return path


def stop_payload(path: Path, reply: str, active: bool = False) -> dict:
    return {"session_id": "s1", "transcript_path": str(path), "cwd": str(path.parent),
            "hook_event_name": "Stop", "stop_hook_active": active, "last_assistant_message": reply}


def run(script: str, payload: object, **env: str) -> subprocess.CompletedProcess:
    data = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
    full_env = {**os.environ, "CLAUDE_KEEP_GOING": "", "CLAUDE_DO_IT_PROPERLY": "", **env}
    return subprocess.run([sys.executable, str(HOOKS / script)], input=data, capture_output=True,
                          env=full_env, timeout=30)


class TestAsking:
    @pytest.mark.parametrize(("reply", "hit"), [
        ("Nothing is built yet. Go?", "Go?"),
        ("Say go and I'll open the report.", "Say go"),
        ("Tests pass. Want me to fix the other two?", "Want me to"),
        ("The chart is fixed.\n**Next:** Task 11, the legend.", "Next:"),
        ('Reply "apply consolidated" and I\'ll patch the plan.', 'Reply "apply'),
        ("The deploy is done. Should I tidy the page?", "Should I"),
        ("Say go and I'll build it. It drops one record at midnight, which costs nothing.", "Say go"),
        ("The rows are fixed. The page shows them after the next scheduled run.", "next scheduled"),
        ("Tell me if you want the old folder kept.", "me if you want"),
        ("Tests pass.\nThen I'll write the amendment and the git commands.", "Then I'll"),
        ("My pick is to merge both and skip the quiz. Then I'll start the SIEM export on top.", "Then I'll"),
        ("I'll check the repo rules and how the rating code works today. Then I'll build it.", "Then I'll"),
        ("With Chrome back, I'll pull the files. After that I'll start hunting for the second idea.", "After that I'll"),
        ("Then I'll fix it when I'm done with the page.", "Then I'll"),
        ("The draft is half written. After that I'll finish the write-up.", "After that I'll"),
        ("I'd check the log after a week before calling it finished. Then I'll close the item.", "Then I'll"),
        ("Then I'll fix it if the report shows a bug.", "Then I'll"),
        ("Then I'll merge it if the fix is in the branch.", "Then I'll"),
    ])
    def test_a_reply_that_ends_on_an_ask_is_caught(self, reply: str, hit: str) -> None:
        assert hook.asking(reply) == hit

    @pytest.mark.parametrize(("reply", "hit"), [
        ("Once the build finishes, say go and I'll tag it.", "say go"),
        ("Once it finishes, say go and I'll tag it.", "say go"),
        ("Want me to tag it once it lands?", "Want me to"),
        ("The watcher has stopped. Say go.", "Say go"),
        ("CI is still running. Then I'll tag it if you say go.", "say go"),
        ("CI is still running. Say go.", "Say go"),
        ("The eval is still running. Say go and I'll tag it.", "Say go"),
        ("CI is still running. I'll wait until 09:00.", "until 09:00"),
        ("Once a week passes, I'll tag it. Then I'll re-queue the rest.", "Then I'll"),
        ("Once the build scheduled for tomorrow finishes, I'll tag it. Then I'll re-queue the rest.", "Then I'll"),
        ("1. Shall I fix it so those 9 replies are blocked, with each one added as a test? My pick is yes.\n"
         "2. Shall I delete nothing now, or plan round 2 with harder tasks? My pick is round 2.\n\n"
         "State: waiting on you for the fix and round 2; Astra and Neon reviews running", "Shall I"),
    ])
    def test_a_running_job_never_excuses_a_request_for_a_go_or_a_clock_wait(
            self, reply: str, hit: str) -> None:
        assert hook.asking(reply) == hit

    @pytest.mark.parametrize("reply", [
        'Say "go deploy" and I\'ll ship it to the VM.',
        "Say go and I'll send it to the external tracker.",
        "Should I push it to origin?",
        "Tell me when both are seated, and tell me what the labels say. Then I'll wire them.",
        "If rows 6 and 7 are unreachable, say so and I'll move to the second bus.",
        "Paste me two real posts. Say go after that and I'll draft the rest.",
        'Still waiting on you: say "yes" to make the video public.',
        "Send me one photo of the board. Then I'll give you exact positions.",
        "That's a half-day build and a few dollars of calls. Say go and I'll run it.",
        "The deploy is the one action on my ask-first list. Say go and I'll rebuild it.",
        "Say the word on September vs Dec-8 and I'll have the scorer ready.",
        "Next is Task 7. That step needs compliance approval first.",
        "I say yes; the hook is worth it.",
        "Say A or B and I'll carry on.",
        'Say "go 1" or "go 2".',
        "Should I keep the log, or switch to the tool?",
        "Tell me when it has run and I will re-hash the VM.",
        "The watcher is running. When it finishes I'll report the numbers, next is the page.",
        "Set them in git config if you want that to match.",
        "Done: 128 tests pass and the hook is wired.",
        "Paste this:\n```\nsay go\n```\nThat is the whole change.",
        "Should I fix it?\nThe fix is in.\nTests pass.",
        "When the audit reports, I'll commit its page. Then I'll rebuild the report.",
        "Once all 36 are in, I'll unblind the scores. Then I'll write the report.",
        "When all 36 are back I'll work out the medians. Then I'll write the report.",
        "Both snapshots stay masked until every score is in. After that I'll take the medians.",
        "I'll merge #38 once its review is back and CI is green. Then I'll list the routes still on 501.",
        "The Z0 test run is still finishing. After that, I'll rerun the slow test alone.",
        "If the rerun passes, I'll merge #413. Then I'll run Lighthouse on the site.",
        "Once both finish, I'll mark the lessons by hand. Then I'll fix whatever Codex finds.",
        "Next, I'll review each slice's diff as it lands. Then I'll rerun the checks.",
        "A background watcher is on that run. Then I'll update the global install.",
        "You copy the token from Codemagic settings. After that, I'll check it against the API.",
        "Add the allow rules `Write(C:/z0-runs/**)` with `/permissions`. Then I'll run the Codex probe.",
        "Then I'll bring you the numbers. Nothing gets uploaded without your go.",
        "Then I'll redeploy the site from master and run Lighthouse.",
    ])
    def test_a_plain_report_or_a_real_reason_to_stop_passes(self, reply: str) -> None:
        assert hook.asking(reply) == ""


class TestVerdict:
    def test_the_second_stop_always_passes(self) -> None:
        assert hook.verdict({"last_assistant_message": ASK}, "rebuild the chart") == "Say go"
        assert hook.verdict({"last_assistant_message": ASK, "stop_hook_active": True}, "rebuild the chart") == ""

    def test_a_skill_that_waits_for_keith_passes(self) -> None:
        assert hook.verdict({"last_assistant_message": ASK}, ALL_DONE) == ""
        assert hook.verdict({"last_assistant_message": ASK}, "<command-name>/grill-me</command-name>") == ""

    @pytest.mark.parametrize(("prompt", "hit"), [
        ("how did the model do against the baseline?", ""),
        ("explain why any of these matter in plain English", ""),
        ("progress?", "Say go"),
        ("continue", "Say go"),
    ])
    def test_an_answer_to_a_question_passes_but_a_poke_does_not(self, prompt: str, hit: str) -> None:
        assert hook.verdict({"last_assistant_message": ASK}, prompt) == hit


class TestMain:
    def test_an_ask_is_blocked_once_and_logged(self, tmp_path: Path) -> None:
        path = transcript(tmp_path, "rebuild the chart")
        out = run("keep_going.py", stop_payload(path, ASK), CLAUDE_CONFIG_DIR=str(tmp_path))
        decision = json.loads(out.stdout)
        assert out.returncode == 0 and decision["decision"] == "block" and "'Say go'" in decision["reason"]
        rec = json.loads((tmp_path / "state" / "keep_going.jsonl").read_text(encoding="utf-8"))
        assert list(rec) == ["ts", "session", "hit"] and (rec["session"], rec["hit"]) == ("s1", "Say go")
        again = run("keep_going.py", stop_payload(path, ASK, active=True), CLAUDE_CONFIG_DIR=str(tmp_path))
        assert (again.returncode, again.stdout) == (0, b"")

    def test_a_plain_report_and_an_all_done_turn_pass_silently(self, tmp_path: Path) -> None:
        plain = run("keep_going.py", stop_payload(transcript(tmp_path, "rebuild it"), "Rebuilt; 12 tests pass."),
                    CLAUDE_CONFIG_DIR=str(tmp_path))
        gate = run("keep_going.py", stop_payload(transcript(tmp_path, ALL_DONE), "NO\n\nWant me to fix it?"),
                   CLAUDE_CONFIG_DIR=str(tmp_path))
        assert (plain.returncode, plain.stdout, gate.returncode, gate.stdout) == (0, b"", 0, b"")
        assert not (tmp_path / "state").exists()

    def test_bad_input_and_the_escape_hatch_never_block(self, tmp_path: Path) -> None:
        bad = run("keep_going.py", b"not json", CLAUDE_CONFIG_DIR=str(tmp_path))
        assert (bad.returncode, bad.stdout) == (0, b"") and bad.stderr.startswith(b"keep_going: ")
        off = run("keep_going.py", stop_payload(transcript(tmp_path, "rebuild it"), ASK),
                  CLAUDE_CONFIG_DIR=str(tmp_path), CLAUDE_KEEP_GOING="off")
        assert (off.returncode, off.stdout) == (0, b"") and not (tmp_path / "state").exists()

    def test_a_missing_transcript_still_checks_the_reply(self, tmp_path: Path) -> None:
        out = run("keep_going.py", stop_payload(tmp_path / "gone.jsonl", ASK), CLAUDE_CONFIG_DIR=str(tmp_path))
        assert json.loads(out.stdout)["decision"] == "block"


class TestBareGo:
    @pytest.mark.parametrize("prompt", ["go", "continue", "Yes, carry on", "apply consolidated"])
    def test_a_bare_go_adds_the_keep_going_sentence(self, prompt: str) -> None:
        expected = f"{do_it_properly.RULE}\n{do_it_properly.BARE_GO}"
        assert do_it_properly.context(json.dumps({"prompt": prompt})) == expected

    @pytest.mark.parametrize("raw", [
        json.dumps({"prompt": "build the scorecard"}),
        json.dumps({"prompt": "yes, and also change every button on the settings page to blue"}),
        json.dumps({"prompt": ""}),
        "not json",
        "[]",
    ])
    def test_anything_else_gets_nothing(self, raw: str) -> None:
        assert do_it_properly.context(raw) == ""

    def test_the_script_adds_it_too(self) -> None:
        out = run("do_it_properly.py", {"session_id": "s1", "prompt": "go"})
        context = json.loads(out.stdout)["hookSpecificOutput"]["additionalContext"]
        assert out.returncode == 0 and context.endswith(do_it_properly.BARE_GO)
