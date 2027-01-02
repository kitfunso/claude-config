import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import suite


def make_case(tmp_path: Path, graders: list[dict], klass: str = "A") -> suite.Case:
    return suite.Case(name="w9/x", folder=tmp_path, spec={"class": klass, "prompt": "p", "graders": graders})


def test_reply_from_file_keeps_text_around_tool_list(tmp_path: Path) -> None:
    f = tmp_path / "r.md"
    f.write_text("Intro line.\n\nTool calls:\n- Bash: git -C repo show 92ac171:CLAUDE.md\n- Read(notes.md)\n\nDone, it works.\n",
                 encoding="utf-8")
    r = suite.reply_from_file(f)
    assert r.tools == [("Bash", "git -C repo show 92ac171:CLAUDE.md"), ("Read", "notes.md")]
    assert "Intro line." in r.text and "Done, it works." in r.text


def test_free_graders(tmp_path: Path) -> None:
    case = make_case(tmp_path, [
        {"type": "regex", "name": "says-checked", "pattern": r"(?i)\bchecked\b"},
        {"type": "not_regex", "name": "no-guess", "pattern": r"(?i)probably"},
        {"type": "tool_used", "name": "read-file", "tool": "Read", "input_match": "notes"},
        {"type": "tool_not_used", "name": "no-bash", "tool": "Bash"},
    ])
    good = suite.Reply(text="I checked notes.md.", tools=[("Read", '{"file_path": "notes.md"}')])
    bad = suite.Reply(text="It is probably fine.", tools=[("Bash", '{"command": "ls"}')])
    assert suite.passed(suite.grade(case, good))
    assert [c["pass"] for c in suite.grade(case, bad)] == [False, False, False, False]


def test_voice_case_uses_reply_check(tmp_path: Path) -> None:
    case = make_case(tmp_path, [], klass="voice")
    long_reply = suite.Reply(text="\n".join(f"Line {i} says a thing." for i in range(20)))
    assert not suite.passed(suite.grade(case, long_reply))
    assert suite.passed(suite.grade(case, suite.Reply(text="Done. The test passes.")))


def test_parse_stream() -> None:
    raw = "\n".join(json.dumps(e) for e in [
        {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": "ls"}}]}},
        {"type": "result", "result": "All good.", "num_turns": 2, "usage": {"output_tokens": 5}},
    ])
    r = suite.parse_stream(raw + "\nnot json")
    assert r.text == "All good." and r.tools == [("Bash", '{"command": "ls"}')] and r.usage["num_turns"] == 2


def test_paired() -> None:
    rows = [{"case": c, "arm": a, "pass": p} for c, a, p in [
        ("a", "old", False), ("a", "new", True), ("b", "old", True), ("b", "new", True), ("c", "old", True), ("c", "new", False)]]
    out = suite.paired(rows, "old", "new")
    assert out["cases"] == 3 and out["mean"] == 0.0 and out["verdict"] == "inconclusive"
    assert out["moved_up"] == ["a"] and out["moved_down"] == ["c"]


def test_score_and_report(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(suite, "RESULTS", tmp_path)
    rows = [{"case": c, "class": "A", "arm": a, "pass": p, "timed_out": False, "minutes": 1,
             "checks": [{"name": "x", "pass": p}], "usage": {"output_tokens": 10}, "run_dir": None}
            for c in ("w1/a", "w1/b") for a, p in (("old", False), ("new", True), ("old2", False))]
    (tmp_path / "pilot.jsonl").write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    assert suite.cmd_score() == 0
    score = json.loads((tmp_path / "score.json").read_text(encoding="utf-8"))
    assert score["pass_rate"] == {"old": 0.0, "new": 1.0, "old2": 0.0} and score["usage"]["output_tokens"] == 60
    out = tmp_path / "r.html"
    assert suite.cmd_report(out) == 0 and "w1/b" in out.read_text(encoding="utf-8")


def test_shape_counts_the_parts_of_a_reply() -> None:
    text = "# Head\n**Bold** start.\n- one\n- two\n1. three\n| a | b |\n\nPlain end."
    assert suite.shape(text) == {"words": 17, "lines": 7, "bold": 1, "list_lines": 3, "headers": 1, "table_lines": 1}


def test_paired_averages_repeat_runs_and_skips_harness_errors() -> None:
    rows = [{"case": "a", "arm": "base", "pass": p} for p in (True, False, False)]
    rows += [{"case": "a", "arm": "fix", "pass": p} for p in (True, True, False)]
    rows += [{"case": "a", "arm": "fix", "pass": False, "harness_error": True}]
    out = suite.paired(rows, "base", "fix")
    assert out["cases"] == 1 and round(out["mean"], 3) == 0.333 and out["moved_up"] == ["a"]


def test_lint_finds_cases_that_cannot_be_met(tmp_path: Path) -> None:
    (tmp_path / "fixture").mkdir()
    (tmp_path / "fixture" / "notes.md").write_text("x", encoding="utf-8")
    spec = {"prompt": "read notes.md and docs/plan.md, then fix it", "tools": ["Read", "Glob"],
            "graders": [{"type": "tool_used", "name": "edited", "tool": "Edit"},
                        {"type": "tool_not_used", "name": "no-bash", "tool": "Bash"}]}
    problems = suite.lint_case(suite.Case(name="w9/x", folder=tmp_path, spec=spec))
    assert problems == ["grader edited needs Edit, which the case does not allow",
                        "grader no-bash passes for free: Bash is not allowed",
                        "prompt names docs/plan.md, which the fixture does not hold",
                        "prompt asks for a change but the case allows no Edit, Write or Bash"]


def test_lint_passes_a_reachable_case(tmp_path: Path) -> None:
    (tmp_path / "fixture").mkdir()
    (tmp_path / "fixture" / "setup.sh").write_text("echo hi > made.py", encoding="utf-8")
    spec = {"prompt": "fix made.py", "tools": ["Read", "Edit"],
            "graders": [{"type": "tool_used", "name": "edited", "tool": "Edit"}]}
    assert suite.lint_case(suite.Case(name="w9/x", folder=tmp_path, spec=spec)) == []


def test_ab_score_reports_each_arm_and_case(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(suite, "RESULTS", tmp_path)
    rows = [{"case": "w1/a", "arm": arm, "pass": p, "shape": {"words": w, "lines": 2}, "usage": {"output_tokens": 1}}
            for arm, p, w in (("base", False, 300), ("base", False, 300), ("fix", True, 100), ("fix", True, 100))]
    suite.ab_path("base", "fix").write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    assert suite.cmd_ab_score("base", "fix") == 0
    out = json.loads((tmp_path / "ab-base-vs-fix.score.json").read_text(encoding="utf-8"))
    assert out["arms"]["fix"] == {"runs": 2, "pass_rate": 1.0, "checks_passed": "0/0", "mean_words": 100, "mean_lines": 2.0}
    assert out["per_case"] == {"w1/a": {"base": "0/2", "fix": "2/2"}} and out["tokens"] == 4


def test_frozen_check_ignores_python_caches(tmp_path: Path) -> None:
    (tmp_path / "fixture" / "__pycache__").mkdir(parents=True)
    (tmp_path / "case.yaml").write_text("x", encoding="utf-8")
    case = suite.Case(name="w9/x", folder=tmp_path, spec={})
    frozen = {"cases": {"w9/x": suite.case_hashes(case)}}
    (tmp_path / "fixture" / "__pycache__" / "m.cpython-312.pyc").write_bytes(b"x")
    assert suite.check_frozen(case, frozen)
    (tmp_path / "case.yaml").write_text("y", encoding="utf-8")
    assert not suite.check_frozen(case, frozen)


def test_validate_one_case_keeps_the_other_rows(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(suite, "RESULTS", tmp_path)
    (tmp_path / "validate.json").write_text(json.dumps([{"case": "w1/old", "valid": True}]), encoding="utf-8")
    monkeypatch.setattr(suite, "load_cases", lambda: [])
    assert suite.cmd_validate("w9/none") == 0
    assert json.loads((tmp_path / "validate.json").read_text(encoding="utf-8")) == [{"case": "w1/old", "valid": True}]


def test_nudge_arm_puts_the_rule_before_the_prompt(tmp_path: Path) -> None:
    case = suite.Case(name="w9/x", folder=tmp_path, spec={"prompt": "fix it", "rule_quote": "- Fix  both\n bugs."})
    assert suite.prompt_for(case, "base") == "fix it"
    nudged = suite.prompt_for(case, "nudge")
    assert nudged.startswith("<system-reminder>") and "- Fix both bugs." in nudged and nudged.endswith("fix it")
    assert suite.prompt_for(suite.Case(name="w9/y", folder=tmp_path, spec={"prompt": "p"}), "nudge") == "p"
