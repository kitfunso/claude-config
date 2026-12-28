import json
import subprocess
from pathlib import Path

import pytest

import critic_replay as cr


def _line(**kw: object) -> str:
    return json.dumps(kw)


def test_parse_transcript_rebuilds_partial_reads_and_takes_last_verdict(tmp_path: Path) -> None:
    def read(path: str, start: int, text: str) -> str:
        return _line(type="user", toolUseResult={"type": "text", "file": {"filePath": path, "content": text,
                                                                          "startLine": start}})
    t = tmp_path / "agent-x.jsonl"
    t.write_text("\n".join([
        _line(type="user", timestamp="2026-12-14T19:00:00Z", message={"content": "Review the plan."}),
        read("C:\\Users\\skf_s\\.claude\\dev-framework\\prompts\\critic-plan-eng.md", 1, "brief"),
        read("C:/repo/plan.md", 1, "a\nb"),
        read("C:/repo/plan.md", 4, "d"),
        _line(type="assistant", message={"id": "m1", "model": "claude-opus-5-5", "usage": {"output_tokens": 5},
                                         "content": [{"type": "text", "text":
                                                      '```json\n{"verdict": "fail", "must_fix": ["x"]}\n```\n'
                                                      '```json\n{"verdict": "pass", "must_fix": []}\n```'}]}),
        _line(type="assistant", message={"id": "m1", "usage": {"output_tokens": 5}, "content": []}),
    ]), encoding="utf-8")
    run = cr.parse_transcript(t, "critic-plan-eng")
    assert run is not None
    assert run["verdict"]["verdict"] == "pass"
    assert run["usage"]["output_tokens"] == 5  # a repeated message id counts once
    plan = run["files"]["C:/repo/plan.md"]
    assert [plan.get(i, "") for i in range(1, 5)] == ["a", "b", "", "d"]


def test_parse_transcript_keeps_a_run_with_a_rare_line_break_in_a_message(tmp_path: Path) -> None:
    t = tmp_path / "agent-u.jsonl"
    said = 'a\u2028b\u2029c\x85d\n```json\n{"verdict": "pass", "must_fix": []}\n```'
    rows = [{"type": "user", "message": {"content": "critic-plan-eng.md"}},
            {"type": "assistant", "message": {"id": "m1", "content": [{"type": "text", "text": said}]}}]
    t.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    assert cr.parse_transcript(t, "critic-plan-eng") is not None


def test_parse_transcript_skips_other_agents(tmp_path: Path) -> None:
    t = tmp_path / "agent-y.jsonl"
    t.write_text(_line(type="user", message={"content": "Review this diff with critic-code-review.md"}),
                 encoding="utf-8")
    assert cr.parse_transcript(t, "critic-plan-eng") is None


def test_parse_transcript_skips_a_cut_transcript(tmp_path: Path) -> None:
    t = tmp_path / "agent-z.jsonl"
    t.write_text(_line(type="user", message={"content": "critic-plan-eng.md"}) + '\n{"type": "assistant", "mess',
                 encoding="utf-8")
    assert cr.parse_transcript(t, "critic-plan-eng") is None


def test_parse_transcript_keeps_read_only_shell_output_and_drops_own_writes(tmp_path: Path) -> None:
    def bash(i: str, cmd: str, out: str) -> list[str]:
        return [_line(type="assistant", message={"id": f"m{i}", "content": [
                    {"type": "tool_use", "id": i, "name": "Bash", "input": {"command": cmd}}]}),
                _line(type="user", toolUseResult={"stdout": out, "stderr": ""},
                      message={"content": [{"type": "tool_result", "tool_use_id": i}]})]
    t = tmp_path / "agent-c.jsonl"
    t.write_text("\n".join([
        _line(type="user", timestamp="2026-12-14T19:00:00Z", message={"content": "Read critic-code-review.md"}),
        *bash("t1", "cd C:/wt && git diff base...HEAD 2>/dev/null", "diff --git a/x b/x"),
        *bash("t2", "cd C:/wt && npx vitest run", "1 failed"),
        *bash("t3", "git diff > C:/tmp/d.patch", ""),
        _line(type="assistant", message={"id": "m4", "content": [
            {"type": "tool_use", "id": "t4", "name": "Write", "input": {"file_path": "C:\\Tmp\\repro.test.ts"}}]}),
        _line(type="user", toolUseResult={"type": "text", "file": {"filePath": "C:/tmp/repro.test.ts", "content": "x"}}),
        _line(type="assistant", message={"id": "m5", "content": [
            {"type": "text", "text": '```json\n{"verdict": "pass", "must_fix": []}\n```'}]}),
    ]), encoding="utf-8")
    run = cr.parse_transcript(t, "critic-code-review")
    assert run is not None
    assert run["shell"] == ["$ cd C:/wt && git diff base...HEAD 2>/dev/null\ndiff --git a/x b/x"]
    assert run["files"] == {}  # a file the critic wrote itself would show the replay its own repro


def test_localise_moves_every_drive_path_under_the_run_root() -> None:
    root = Path("C:/critic-replays/runs/r1/root")
    text = cr._localise("see C:\\Users\\skf_s\\plan.md and D:/data/x", root)
    assert text == "see C:/critic-replays/runs/r1/root/C/Users\\skf_s\\plan.md and C:/critic-replays/runs/r1/root/D/data/x"


def _judge_setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, replies: list[str]) -> tuple[Path, list[str]]:
    monkeypatch.setattr(cr, "ROOT", tmp_path)
    monkeypatch.setattr(cr, "_materialise", lambda case, root: root.mkdir(parents=True, exist_ok=True))
    case = tmp_path / "cases" / "critic-plan-eng" / "c1"
    case.mkdir(parents=True)
    (case / "case.json").write_text(json.dumps({"brief": "b", "verdict": {"verdict": "fail", "must_fix": ["x"]}}),
                                    encoding="utf-8")
    (tmp_path / "runs.jsonl").write_text(_line(case="c1", arm="A", verdict={"verdict": "fail", "must_fix": ["y"]}),
                                         encoding="utf-8")
    prompts: list[str] = []

    def fake_run(cmd: list[str], input: str, **kw: object) -> subprocess.CompletedProcess:
        prompts.append(input)
        # The judge may read only its own frozen copy: a judge that read live repos labelled on later code (16 Dec).
        assert "--restricted" in cmd and "bypassPermissions" not in cmd and Path(str(kw["cwd"])).name == "root"
        return subprocess.CompletedProcess(cmd, 0, json.dumps({"result": replies.pop(0), "is_error": False,
                                                               "modelUsage": {"claude-opus-5-5": {"outputTokens": 9}}}), "")
    monkeypatch.setattr(cr.subprocess, "run", fake_run)
    return case, prompts


def test_judge_failed_call_saves_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    case, _ = _judge_setup(tmp_path, monkeypatch, ["no json here"])
    with pytest.raises(RuntimeError):
        cr.judge(case, "opus")
    assert not (case / "labels.json").exists()


def test_judge_second_call_sends_only_new_findings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lab = '```json\n{"labels": [%s]}\n```'
    row = '{"id": "%s", "label": "blocker", "group": %d, "why": "w"}'
    case, prompts = _judge_setup(tmp_path, monkeypatch, [lab % ",".join([row % ("F1", 1), row % ("F2", 2)]),
                                                         lab % (row % ("F3", 1))])
    cr.judge(case, "opus")
    with open(tmp_path / "runs.jsonl", "a", encoding="utf-8") as f:
        f.write("\n" + _line(case="c1", arm="B", verdict={"verdict": "fail", "must_fix": ["z"]}))
    out = cr.judge(case, "opus")
    assert "F3: z" in prompts[1] and "F1:" not in prompts[1].split("Findings:")[1].split("Groups")[0]
    assert sorted(out["ids"]) == ["F1", "F2", "F3"] and out["ids"]["F3"]["arm"] == "B"
    assert {x["judge"] for x in out["labels"]} == {"claude-opus-5-5"}


def test_a_case_with_no_findings_is_still_scored(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cr, "ROOT", tmp_path)
    case = tmp_path / "cases" / "c" / "c1"
    case.mkdir(parents=True)
    (case / "case.json").write_text(json.dumps({"verdict": {"verdict": "pass", "must_fix": []}}), encoding="utf-8")
    (tmp_path / "runs.jsonl").write_text(_line(case="c1", arm="A", verdict={"verdict": "pass", "must_fix": []}),
                                         encoding="utf-8")
    cr.judge(case, "opus")  # no claude call: nothing to label
    assert cr._score("c")["A"] == {"cases": 1, "verdict_right": 1, "blockers_found": 0, "blockers_all": 0,
                                   "noise": 0, "minutes": 0.0, "out_tokens": 0}


def test_episode_comes_from_the_trajectory_path_then_the_open_window() -> None:
    wins = [("2026-11-10T10:00:00+00:00", "01AAAAAAAAAAAAAAAAAAAAAAAA"), ("2026-11-10T12:00:00+00:00", "01BBBBBBBBBBBBBBBBBBBBBBBB")]
    run = {"brief": "Review C:/x/trajectories/01CCCCCCCCCCCCCCCCCCCCCCCC/plan.md", "files": {}, "t0": "2026-11-10T11:00:00Z"}
    assert cr._episode(run, wins) == "01CCCCCCCCCCCCCCCCCCCCCCCC"
    assert cr._episode({**run, "brief": "Review the plan."}, wins) == "01AAAAAAAAAAAAAAAAAAAAAAAA"
    assert cr._episode({**run, "brief": "x", "t0": "2026-11-10T13:00:00Z"}, wins) == "01BBBBBBBBBBBBBBBBBBBBBBBB"


def test_freeze_holds_out_whole_newest_plans_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cr, "ROOT", tmp_path)
    for plan, day, verdicts in (("P1", 1, "fp"), ("P2", 2, "ff"), ("P3", 3, "pf")):
        for i, v in enumerate(verdicts):
            case = tmp_path / "cases" / "c" / f"{plan}-{i}"
            case.mkdir(parents=True)
            (case / "case.json").write_text(json.dumps({"episode": plan, "t0": f"2026-11-0{day}T0{i}:00:00Z",
                                                        "verdict": {"verdict": "fail" if v == "f" else "pass"}}),
                                            encoding="utf-8")
    split = cr.freeze("c", heldout=1, train=2)
    assert list(split["heldout"]) == ["P3"] and split["heldout"]["P3"] == "P3-1"  # the newest plan, its fail round
    assert sorted(split["train"]) == ["P1", "P2"]
    with pytest.raises(RuntimeError):
        cr.freeze("c", heldout=1, train=2)


def test_run_resumes_and_skips_cases_with_a_verdict(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cr, "ROOT", tmp_path)
    (tmp_path / "runs.jsonl").write_text(_line(case="c1", arm="A", verdict={"verdict": "pass"}) + "\n"
                                         + _line(case="c2", arm="A", verdict=None), encoding="utf-8")
    ran: list[str] = []
    monkeypatch.setattr(cr, "replay_case", lambda c, *a: ran.append(c.name) or {"case": c.name, "arm": "A",
                                                                               "verdict": None, "minutes": 0})
    assert cr.main(["run", "c1", "c2", "--arm", "A", "--prompt", "p.md"]) == 1  # c2 failed again
    assert ran == ["c2"]


def test_a_pass_with_must_fix_items_scores_as_a_fail() -> None:
    assert cr.fails({"verdict": "pass", "must_fix": ["x"]}) and not cr.fails({"verdict": "pass", "must_fix": []})
