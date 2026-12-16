import codex_rounds as cx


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
