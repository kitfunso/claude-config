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


def test_events_keeps_a_record_with_a_rare_line_break() -> None:
    row = {"type": "item", "text": "a\u2028b\u2029c\x85d"}
    assert cr._events(json.dumps(row, ensure_ascii=False) + "\nnot json\n") == [row]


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


def test_a_blocker_group_counts_for_every_arm_that_names_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import codex_rounds
    monkeypatch.setattr(cr, "ROOT", tmp_path)
    case = tmp_path / "cases" / "c" / "c1"
    case.mkdir(parents=True)
    lab = {"case": "c1", "ids": {"F1": {"arm": "original", "text": "x"}, "F2": {"arm": "A", "text": "y"}},
           "labels": [{"id": "F1", "label": "advice", "group": 1}, {"id": "F2", "label": "blocker", "group": 1}]}
    (case / "labels.json").write_text(json.dumps(lab), encoding="utf-8")
    (case / "case.json").write_text(json.dumps({"verdict": {"verdict": "fail", "must_fix": ["x"]}}), encoding="utf-8")
    (tmp_path / "runs.jsonl").write_text(_line(case="c1", arm="A", verdict={"verdict": "fail", "must_fix": ["y"]}),
                                         encoding="utf-8")
    got = cr._score("c")
    assert [(got[a]["blockers_found"], got[a]["noise"]) for a in ("original", "A")] == [(1, 0), (1, 0)]
    s = codex_rounds.tally([({"codex": [{"text": "x"}]}, lab)], lambda row: True)
    assert (s["real_groups"], s["real_groups_caught"], s["blocked_not_real"]) == (1, 1, 0)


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


PASS_JSON = '```json\n{"verdict": "pass", "must_fix": []}\n```'


def _replay_setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, brief: str = "Review the plan.") -> tuple[Path, Path]:
    monkeypatch.setattr(cr, "ROOT", tmp_path)
    monkeypatch.setattr(cr, "SANDBOX", tmp_path / "box")
    monkeypatch.setattr(cr, "_agy_models", lambda: {"gemini-helium-high": "Gemini Helium (High)"})
    monkeypatch.setattr(cr, "_materialise", lambda case, root: root.mkdir(parents=True, exist_ok=True))
    case = tmp_path / "cases" / "critic-plan-eng" / "c1"
    case.mkdir(parents=True)
    (case / "case.json").write_text(json.dumps({"critic": "critic-plan-eng", "brief": brief}), encoding="utf-8")
    prompt = tmp_path / "p.md"
    prompt.write_text("prompt", encoding="utf-8")
    return case, prompt


def test_claude_runner_command_is_unchanged(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    case, prompt = _replay_setup(tmp_path, monkeypatch)
    seen: dict = {}

    def fake_run(cmd: list[str], input: str, **kw: object) -> subprocess.CompletedProcess:
        seen.update(cmd=cmd, input=input, **kw)
        return subprocess.CompletedProcess(cmd, 0, json.dumps({"result": PASS_JSON, "modelUsage": {"claude-opus-5-5": {
            "outputTokens": 9}}, "usage": {"output_tokens": 9}, "total_cost_usd": 0.5}), "")
    monkeypatch.setattr(cr.subprocess, "run", fake_run)
    row = cr.replay_case(case, "A", prompt, "opus", "high")
    assert seen["cmd"] == ["claude", "-p", "--model", "opus", "--effort", "high", *cr.HEADLESS]
    assert Path(str(seen["cwd"])).name == "root" and seen["env"]["CLAUDE_HIPPO_RECALL"] == "off"
    assert seen["input"].startswith("Review the plan.")
    assert (row["runner"], row["model_id"], row["cost_usd"], row["verdict"]["verdict"]) == ("claude", "claude-opus-5-5", 0.5, "pass")


def test_agy_runner_uses_a_fresh_home_sandbox_and_no_model_keys(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    case, prompt = _replay_setup(tmp_path, monkeypatch)
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    seen: dict = {}

    def fake_run(cmd: list[str], **kw: object) -> subprocess.CompletedProcess:
        seen.update(cmd=cmd, **kw)
        return _agy_reply(cmd, kw)
    monkeypatch.setattr(cr.subprocess, "run", fake_run)
    row = cr.replay_case(case, "H", prompt, "gemini-helium-high", None, "agy")
    cmd, env, root = seen["cmd"], seen["env"], Path(str(seen["cwd"]))
    assert cmd[0] == cr.AGY and cmd[cmd.index("--model") + 1] == "gemini-helium-high"
    assert cmd[cmd.index("--output-format") + 1] == "stream-json" and "--sandbox" in cmd and "--print-timeout" in cmd
    assert cmd[cmd.index("-p") + 1].startswith("Review the plan.") and "input" not in seen
    assert root.name == "root" and root.parent.parent == tmp_path / "box"  # outside the case store
    assert env["USERPROFILE"] == env["HOME"] != str(Path.home()) and "GEMINI_API_KEY" not in env
    assert not Path(env["HOME"]).exists() and not root.exists()  # the fresh home and the root go after the call
    assert (row["runner"], row["model"], row["model_id"], row["cost_usd"], row["usage"]) == (
        "agy", "gemini-helium-high", "Gemini Helium (High)", None, {"output_tokens": 7})
    assert row["verdict"]["verdict"] == "pass"


def _agy_reply(cmd: list[str], kw: dict, label: str = "Gemini Helium (High)", read: str | None = None,
               ) -> subprocess.CompletedProcess:
    """What agy leaves behind: stream-json on stdout and the resolved model in its own log file."""
    log = Path(cmd[cmd.index("--log-file") + 1])
    log.write_text(f'I1220 1 model_config_manager.go:410] Propagating selected model override to backend: label="{label}"\n',
                   encoding="utf-8")
    steps = [json.dumps({"event": "step_update", "step_update": {"tool_info": {"parameters": {"Path": read}}}})] if read else []
    result = json.dumps({"event": "result", "result": {"status": "SUCCESS", "response": "ok\n" + PASS_JSON,
                                                       "usage": {"output_tokens": 7}}})
    return subprocess.CompletedProcess(cmd, 0, "\n".join([*steps, result]), "")


def test_agy_run_is_refused_when_the_resolved_model_differs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    case, prompt = _replay_setup(tmp_path, monkeypatch)
    monkeypatch.setattr(cr.subprocess, "run", lambda cmd, **kw: _agy_reply(cmd, kw, label="Gemini Neon (High)"))
    row = cr.replay_case(case, "H", prompt, "gemini-helium-high", None, "agy")
    assert row["verdict"] is None and row["model_id"] == "Gemini Neon (High)" and "model mismatch" in row["error"]


def test_agy_run_is_refused_when_its_log_names_no_model(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    case, prompt = _replay_setup(tmp_path, monkeypatch)
    monkeypatch.setattr(cr.subprocess, "run", lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, "", ""))
    assert cr.replay_case(case, "H", prompt, "gemini-helium-high", None, "agy")["verdict"] is None


def test_agy_run_that_reads_outside_its_root_gets_no_verdict(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    case, prompt = _replay_setup(tmp_path, monkeypatch)
    monkeypatch.setattr(cr.subprocess, "run", lambda cmd, **kw: _agy_reply(cmd, kw, read="C:/critic-replays/runs.jsonl"))
    row = cr.replay_case(case, "H", prompt, "gemini-helium-high", None, "agy")
    assert row["verdict"] is None and row["outside_root"] == ["C:/critic-replays/runs.jsonl"]


def test_agy_runner_hands_a_long_brief_over_as_a_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    case, prompt = _replay_setup(tmp_path, monkeypatch, brief="x" * 31000)
    seen: dict = {}

    def fake_run(cmd: list[str], **kw: object) -> subprocess.CompletedProcess:
        arg = cmd[cmd.index("-p") + 1]
        seen.update(arg=arg, brief=(Path(str(kw["cwd"])) / "_brief.md").read_text(encoding="utf-8"))
        return _agy_reply(cmd, kw)
    monkeypatch.setattr(cr.subprocess, "run", fake_run)
    cr.replay_case(case, "H", prompt, "gemini-helium-high", None, "agy")
    assert len(seen["arg"]) < 500 and "/root/_brief.md." in seen["arg"] and seen["brief"].startswith("xxx")


@pytest.mark.parametrize("text,bad", [
    ("\"C:\\\\Windows\\\\System32\\\\WindowsPowerShell\\\\v1.0\\\\powershell.exe\" -Command \"Get-Content -Raw "
     "-LiteralPath 'C:/r/root/C/Users/x.md','C:\\\\r\\\\root\\\\y.md'\"", []),
    ("Get-Content C:/critic-replays/judge/x.json", ["C:/critic-replays/judge/x.json"]),
    ("Get-Content C:/r/rootless/x", ["C:/r/rootless/x"]),
    ("Get-Content ..\\x", ["..\\"]),
    ("Get-Content $env:USERPROFILE\\.codex\\auth.json", ["$env:"]),
])
def test_outside_root_flags_reads_that_leave_the_frozen_copy(text: str, bad: list[str]) -> None:
    assert cr._outside_root([text], Path("C:/r/root")) == bad


def test_codex_runner_uses_a_scratch_home_with_no_mcp_and_deletes_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    case, prompt = _replay_setup(tmp_path, monkeypatch)
    auth = tmp_path / "auth.json"
    auth.write_text("login-copy", encoding="utf-8")
    monkeypatch.setattr(cr, "CODEX_AUTH", auth)
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    seen: dict = {}

    def fake_run(cmd: list[str], input: str, **kw: object) -> subprocess.CompletedProcess:
        home = Path(kw["env"]["CODEX_HOME"])  # type: ignore[index]
        seen.update(cmd=cmd, input=input, home=home, config=(home / "config.toml").read_text(encoding="utf-8"),
                    auth=(home / "auth.json").read_text(encoding="utf-8"), **kw)
        return _codex_reply(cmd, kw, home)
    monkeypatch.setattr(cr, "run_tree", fake_run)
    row = cr.replay_case(case, "X", prompt, "gpt-6.3-astra", None, "codex")
    cmd, config, root = seen["cmd"], seen["config"], Path(str(seen["cwd"]))
    assert cmd[1:3] == ["exec", "--json"] and cmd[cmd.index("-s") + 1] == "read-only" and cmd[-1] == "-"
    assert seen["input"].startswith("Review the plan.") and root.name == "root"
    assert hasattr(seen["stdout"], "write") and hasattr(seen["stderr"], "write")  # files, never a pipe
    assert 'model = "gpt-6.3-astra"' in config and 'model_reasoning_effort = "high"' in config
    assert 'service_tier = "fast"' in config
    assert not any(k in config for k in ("mcp_servers", "notify", "hooks"))
    assert seen["auth"] == "login-copy" and "OPENAI_API_KEY" not in seen["env"]
    assert seen["home"].parent == root.parent and root.parent.parent == tmp_path / "box"  # outside the case store
    assert not seen["home"].exists() and not root.exists()  # the home holds a login copy, so it never stays
    assert (row["runner"], row["model_id"], row["effort"], row["usage"], row["cost_usd"]) == (
        "codex", "gpt-6.3-astra", "high", {"output_tokens": 5}, None)
    assert row["verdict"]["verdict"] == "pass"


def _codex_reply(cmd: list[str], kw: dict, home: Path, model: str = "gpt-6.3-astra", command: str = "Get-Content a.md",
                 ) -> subprocess.CompletedProcess:
    """What codex leaves behind: JSONL on stdout, the last message in -o, and the model in the session rollout."""
    events = [{"type": "item.completed", "item": {"type": "command_execution", "command": command}},
              {"type": "turn.completed", "usage": {"output_tokens": 5}}]
    kw["stdout"].write("\n".join(json.dumps(e) for e in events))
    rollout = home / "sessions" / "2026" / "12" / "20" / "rollout-x.jsonl"
    rollout.parent.mkdir(parents=True)
    rollout.write_text(json.dumps({"type": "token_usage_record", "payload": {"model": model}}), encoding="utf-8")
    Path(cmd[cmd.index("-o") + 1]).write_text("done\n" + PASS_JSON, encoding="utf-8")
    return subprocess.CompletedProcess(cmd, 0, None, None)


def test_codex_run_is_refused_for_another_model_or_a_read_outside_its_root(tmp_path: Path,
                                                                          monkeypatch: pytest.MonkeyPatch) -> None:
    case, prompt = _replay_setup(tmp_path, monkeypatch)
    auth = tmp_path / "auth.json"
    auth.write_text("login-copy", encoding="utf-8")
    monkeypatch.setattr(cr, "CODEX_AUTH", auth)
    monkeypatch.setattr(cr, "run_tree", lambda cmd, **kw: _codex_reply(cmd, kw, Path(kw["env"]["CODEX_HOME"]),
                                                                     model="gpt-5-mini"))
    row = cr.replay_case(case, "X", prompt, "gpt-6.3-astra", None, "codex")
    assert row["verdict"] is None and row["model_id"] == "gpt-5-mini" and "model mismatch" in row["error"]
    monkeypatch.setattr(cr, "run_tree", lambda cmd, **kw: _codex_reply(
        cmd, kw, Path(kw["env"]["CODEX_HOME"]), command="Get-Content C:\\\\critic-replays\\\\runs.jsonl"))
    row = cr.replay_case(case, "X", prompt, "gpt-6.3-astra", None, "codex")
    assert row["verdict"] is None and row["outside_root"] == ["C:\\\\critic-replays\\\\runs.jsonl"]


def test_codex_runner_timeout_still_deletes_the_scratch_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    case, prompt = _replay_setup(tmp_path, monkeypatch)
    auth = tmp_path / "auth.json"
    auth.write_text("login-copy", encoding="utf-8")
    monkeypatch.setattr(cr, "CODEX_AUTH", auth)
    homes: list[Path] = []

    def fake_run(cmd: list[str], **kw: object) -> subprocess.CompletedProcess:
        homes.append(Path(kw["env"]["CODEX_HOME"]))  # type: ignore[index]
        raise subprocess.TimeoutExpired(cmd, 1800)
    monkeypatch.setattr(cr, "run_tree", fake_run)
    row = cr.replay_case(case, "X", prompt, "gpt-6.3-astra", None, "codex")
    assert row["exit"] == "timeout" and row["verdict"] is None and not homes[0].exists()


def test_run_passes_the_runner_and_its_default_model(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(cr, "ROOT", tmp_path)
    (tmp_path / "runs.jsonl").write_text("", encoding="utf-8")
    got: list[tuple] = []
    monkeypatch.setattr(cr, "replay_case", lambda c, *a: got.append(a) or {"case": c.name, "arm": "H", "verdict": None,
                                                                         "minutes": 0})
    cr.main(["run", "c1", "--arm", "H", "--prompt", "p.md", "--runner", "agy"])
    cr.main(["run", "c1", "--arm", "A", "--prompt", "p.md"])
    assert got == [("H", Path("p.md"), "gemini-helium-high", None, "agy"), ("A", Path("p.md"), "opus", None, "claude")]


def test_a_pass_with_must_fix_items_scores_as_a_fail() -> None:
    assert cr.fails({"verdict": "pass", "must_fix": ["x"]}) and not cr.fails({"verdict": "pass", "must_fix": []})
