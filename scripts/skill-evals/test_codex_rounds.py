import json
from pathlib import Path

import pytest

import codex_rounds as cx
import critic_ledger as cl
import critic_replay as cr


def test_weekly_check_sets_a_baseline_then_alerts_on_more_wrong_blocks(tmp_path: Path,
                                                                       monkeypatch: pytest.MonkeyPatch) -> None:
    rows = [{"text": t, "priority": 2} for t in ("real", "w1", "w2", "w3")]
    lab = {"ids": {f"F{i}": {"arm": "original", "text": r["text"]} for i, r in enumerate(rows)},
           "labels": [{"id": "F0", "label": "blocker", "group": 1}] +
                     [{"id": f"F{i}", "label": "advice", "group": i + 1} for i in (1, 2, 3)]}
    blocked = {"real"}
    prompt = tmp_path / "live.md"
    prompt.write_text("v1", encoding="utf-8")
    monkeypatch.setattr(cr, "ROOT", tmp_path)
    monkeypatch.setattr(cx, "HELD", tmp_path / "held.json")
    monkeypatch.setattr(cx, "PROMPT", str(prompt))
    monkeypatch.setattr(cx, "_splits", lambda: {"train": [], "held": [("r1", {"codex": rows}, lab)]})
    monkeypatch.setattr(cx, "_merged", lambda arm: ({"r1"}, {r["text"]: r["text"] in blocked for r in rows}))
    monkeypatch.setattr(cl, "_resolve", lambda model: "claude-opus-5-5")
    monkeypatch.setattr(cr, "run_arm", lambda *a: 0)
    assert not cx.weekly_check()["drop"] and json.loads(cx.HELD.read_text(encoding="utf-8")) == ["g-r1"]
    assert "already scored" in cx.weekly_check()["lines"][0]  # the same prompt and model never run again
    prompt.write_text("v2", encoding="utf-8")
    blocked |= {"w1", "w2"}  # 2 more wrong blocks, past the spread of 1
    res = cx.weekly_check()
    assert res["drop"] and "blocked_not_real 0 -> 2" in res["lines"][0]


def test_join_hides_the_tag_and_tally_counts_blocker_groups() -> None:
    found = [{"title": "[P1] Keep the lock", "body": "b1", "priority": 1, "confidence_score": 0.9},
             {"title": "[P2] Check the row", "body": "b2", "priority": 2},
             {"title": "[P2] Rename x", "body": "b3", "priority": 2}]
    entries = [{"title": "Keep the lock", "tag": "P1", "path": "a.ts", "start": 3, "mark": {"edge": "rare"}},
               {"title": "Check the row", "tag": "P2", "path": "b.ts", "start": 9, "mark": {"normal_use": "yes"}},
               {"title": "Rename x", "tag": "P2", "path": "c.ts", "start": 1}]
    rows = cx.join(found, entries)
    assert rows[0]["text"] == "Keep the lock (a.ts:3): b1" and "[P1]" not in rows[0]["text"]
    assert [r["blocks_now"] for r in rows] == [False, True, False]  # P1 marked edge, P2 in normal use, plain P2
    lab = {"ids": {f"F{i}": {"arm": "original", "text": r["text"]} for i, r in enumerate(rows)},
           "labels": [{"id": "F0", "label": "blocker", "group": 1}, {"id": "F1", "label": "blocker", "group": 1},
                      {"id": "F2", "label": "advice", "group": 2}]}
    assert cx.tally([({"codex": rows}, lab)], cx.POLICIES["now: tags plus fixer marks"]) == {
        "blocked": 1, "blocked_not_real": 0, "real_groups": 1, "real_groups_caught": 1}
    assert cx.tally([({"codex": rows}, lab)], cx.POLICIES["P1 and P2 (before 24 Nov)"])["blocked_not_real"] == 1
