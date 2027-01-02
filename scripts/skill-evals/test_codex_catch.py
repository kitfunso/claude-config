import json
import subprocess
import sys
import traceback
from pathlib import Path

import pytest

import codex_catch as cc
import critic_ledger as cl


def _proc(seen: list[str], error: BaseException | None = None) -> type:
    """A stand-in for Popen: keeps the command, and raises `error` in place of an answer."""
    class Proc:
        pid = 4242

        def __init__(self, command: list[str], **_: object) -> None:
            seen.extend(command)

        def __enter__(self) -> "Proc":
            return self

        def __exit__(self, *_: object) -> None:
            pass

        def communicate(self, *_: object, **__: object) -> None:
            if error:
                raise error

        def kill(self) -> None:
            pass
    return Proc


REAL_CODEX = cc._codex


@pytest.fixture(scope="module")
def home(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A home folder with one source repo: a base, a buggy change and a later fix. The set holds two cases on it."""
    top = tmp_path_factory.mktemp("home")
    git = ["git", "-C", str(top / "src"), "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    subprocess.run(["git", "init", "-q", str(top / "src")], check=True)
    for text in ("base", "BUG", "FIXED"):
        (top / "src" / "a.txt").write_text(text, encoding="utf-8")
        subprocess.run([*git, "add", "."], check=True)
        subprocess.run([*git, "commit", "-qm", text], check=True)
    log = subprocess.run([*git, "log", "--reverse", "--format=%H"], check=True, capture_output=True, text=True).stdout.split()
    case = {"repo": "src", "start": log[0], "tree": log[1], "goal": "ship {x}"}
    (top / "set").mkdir()
    (top / "set" / "set.json").write_text(json.dumps([
        {**case, "name": "one", "bugs": [{"id": "B1", "file": "a.txt", "line": 1, "what": "wrong text"}]},
        {**case, "name": "clean", "bugs": []}]), encoding="utf-8")
    return top


@pytest.fixture
def lab(home: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(cc.Path, "home", lambda: home)
    monkeypatch.setattr(cc, "SET", home / "set")
    monkeypatch.setattr(cc, "BOX", home / "box")
    monkeypatch.setattr(cc.cr, "ROOT", home / "store")
    monkeypatch.setattr(cl, "_resolve", lambda _: "j1")
    return home


def test_repo_holds_the_change_and_not_the_later_fix(lab: Path) -> None:
    root = lab / "box" / "root"
    base, head = cc.build_repo(cc.cases()[0], root)
    assert (root / "a.txt").read_text(encoding="utf-8") == "BUG"
    assert b"-base" in cc._git(root, "diff", base, head)
    every = cc._git(root, "cat-file", "--batch-all-objects", "--batch")
    assert b"BUG" in every and b"FIXED" not in every
    cc.drop(lab / "box")
    assert not (lab / "box").exists()  # git leaves read-only files, and this folder holds private code


def test_run_saves_looks_skips_void_ones_and_finishes_on_rerun(lab: Path, monkeypatch: pytest.MonkeyPatch,
                                                               capsys: pytest.CaptureFixture) -> None:
    prompts: list[str] = []

    def codex(root: Path, repo: str, prompt: str, *_: object) -> tuple[list[dict] | None, str]:
        prompts.append(prompt)
        if limited:
            return None, "You've hit your usage limit"
        return [{"title": "t", "body": "b", "priority": 1}], ""

    def build(_: dict, root: Path) -> tuple[str, str]:
        root.mkdir(parents=True)
        (root / "REVIEW.md").write_text("rules", encoding="utf-8")
        return "b1", "h1"
    monkeypatch.setattr(cc, "_codex", codex)
    monkeypatch.setattr(cc, "build_repo", build)
    monkeypatch.setattr(cc, "PARALLEL", 1)
    limited = True
    assert cc.main(["run", "--arm", "a", "--looks", "2"]) == 1
    assert len(prompts) == 1 and not (lab / "set" / "arms").exists()  # a limit stop saves nothing and ends the run
    limited = False
    assert cc.main(["run", "--arm", "a", "--looks", "2"]) == 0
    assert len(prompts) == 4  # two looks at the bug, one at the clean change
    assert cc.main(["run", "--arm", "a", "--looks", "2"]) == 0
    assert len(prompts) == 4
    assert "ship {x}" in prompts[1] and cc.REVIEW_FILE in prompts[1] and "git diff b1...h1." in prompts[1]
    assert not list((lab / "box").glob("*"))
    capsys.readouterr()
    hits = lab / "set" / "arms" / "a" / "one.hits.json"
    hits.write_text(json.dumps({"bugs": cc.cases()[0]["bugs"], "judge": "j1", "hits": [["B1"], []]}), encoding="utf-8")
    assert cc.main(["score", "a"]) == 0
    out = capsys.readouterr().out
    assert "caught 50% of 1 known bugs" in out and "1 blocking findings on 1 clean" in out
    monkeypatch.setattr(cc.subprocess, "run", lambda *_, **__: subprocess.CompletedProcess([], 0, '{"result": "no"}', ""))
    hits.write_text(json.dumps({"bugs": [], "hits": [["B1"], []]}), encoding="utf-8")
    with pytest.raises(RuntimeError, match="nothing saved"):  # the bug list changed, so the judge must run again
        cc.main(["score", "a"])


def test_a_new_judge_model_judges_the_saved_looks_again(lab: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    case, calls, now = cc.cases()[0], [], ["j1"]
    arm = lab / "set" / "arms" / "judged"
    arm.mkdir(parents=True)
    (arm / "one.0.json").write_text(json.dumps([{"title": "t", "body": "b", "where": "a:1"}]), encoding="utf-8")
    real = subprocess.run

    def run(command: list[str], **kw: object) -> subprocess.CompletedProcess:
        if command[0] != "claude":
            return real(command, **kw)
        calls.append(now[0])
        answer = '```json\n{"matches": [{"finding": "0.0", "bug": "B1"}]}\n```'
        out = json.dumps({"result": answer, "modelUsage": {now[0]: {"outputTokens": 1}}})
        return subprocess.CompletedProcess(command, 0, out, "")
    monkeypatch.setattr(cc.subprocess, "run", run)
    assert cc.match("judged", case, "j1") == [["B1"]] and cc.match("judged", case, "j1") == [["B1"]]
    now[0] = "j2"
    assert cc.match("judged", case, "j2") == [["B1"]] and calls == ["j1", "j2"]
    assert json.loads((arm / "one.hits.json").read_text(encoding="utf-8"))["judge"] == "j2"


def test_a_built_case_outlives_git_clean_up(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    src = tmp_path / "src"
    subprocess.run(["git", "init", "-q", str(src)], check=True)
    case = {"repo": str(src), "name": "loose"}
    for key in ("start", "tree"):
        blob = cc._git(src, "hash-object", "-w", "--stdin", data=key.encode()).decode().strip()
        case[key] = cc._git(src, "mktree", data=f"100644 blob {blob}\ta.txt\n".encode()).decode().strip()
    who = ("-c", "user.name=t", "-c", "user.email=t@example.invalid")  # a commit and a tree that nothing holds
    case["start"] = cc._git(src, *who, "commit-tree", case["start"], "-m", "loose").decode().strip()
    monkeypatch.setattr(cc, "SET", tmp_path)
    monkeypatch.setattr(cc, "CODEX_HOME", tmp_path)
    (tmp_path / "config.toml").write_text('model = "m"\nmodel_reasoning_effort = "e"\n', encoding="utf-8")
    (tmp_path / "set.json").write_text(json.dumps([case]), encoding="utf-8")
    arm = cc._live(cc._parser().parse_args(["run"])).arm
    monkeypatch.setattr(cl, "_rows", lambda _: [{"arm": arm}])
    assert "already scored" in cc.weekly_check()["lines"][0]
    cc._git(src, "gc", "-q", "--prune=now")
    cc.build_repo(case, tmp_path / "two")
    assert (tmp_path / "two" / "a.txt").read_text(encoding="utf-8") == "tree"
    with pytest.raises(subprocess.CalledProcessError) as bad:  # an illegal ref name fails, it is not rewritten
        cc.hold({**case, "name": "a b"})
    report = "".join(traceback.format_exception(bad.value))  # what the weekly report prints
    assert "fatal: " in report and "refs/codex-catch/a b/start" in report and case["start"] in report


def test_git_tries_a_refused_write_again_and_no_other_error(monkeypatch: pytest.MonkeyPatch) -> None:
    errors: list[bytes] = []
    calls: list[list[str]] = []
    waits: list[float] = []

    def run(command: list[str], **_: object) -> subprocess.CompletedProcess:
        calls.append(command)
        if errors:
            raise subprocess.CalledProcessError(128, command, stderr=errors.pop(0))
        return subprocess.CompletedProcess(command, 0, b"ok", b"")
    monkeypatch.setattr(cc.subprocess, "run", run)
    monkeypatch.setattr(cc.time, "sleep", waits.append)
    refused = b"error: unable to write file .git/objects/ab/cd: Permission denied"
    errors[:] = [refused]
    assert cc._git(Path("r"), "x") == b"ok" and len(calls) == 2 and waits == [0.5]
    for errors[:], tries in (([b"fatal: bad object"], 1), ([refused] * 3, 3)):
        calls.clear()
        with pytest.raises(subprocess.CalledProcessError):
            cc._git(Path("r"), "x")
        assert len(calls) == tries


def test_live_prompt_matches_what_the_ledger_sends() -> None:
    """The baseline must be the prompt in use; a ledger edit changes both or fails here."""
    source = Path(sys.modules["review_ledger"].__file__).read_text(encoding="utf-8")
    body = source.split("def cmd_prompt", 1)[1].split("\ndef ", 1)[0]
    assert "Review only these changes: " in body and "Goal of the change:" in body
    assert cc.TEMPLATE.index("Goal of the change:") < cc.TEMPLATE.index("{review_file}") < cc.TEMPLATE.index(cc.FORMAT)


def test_a_look_at_a_live_copy_is_void_but_the_skill_folder_is_not(lab: Path) -> None:
    home = lab.as_posix()
    assert cc.saw_fixes([f"cat {home}/src/a.txt".replace("/", "\\\\")], "src")
    assert cc.saw_fixes(["cat ~/.codex/sessions/x.jsonl"], "src")
    assert cc.saw_fixes(["type $HOME/src"], "src")
    assert not cc.saw_fixes([f"cat {home}/.codex/skills/code-review/SKILL.md", "rg src a.txt", f"ls {home}/src-notes"], "src")


def test_score_counts_a_change_as_one_draw_and_can_say_cannot_tell() -> None:
    even = [[0.2] * 5 for _ in range(12)]
    assert cc.verdict(*cc.mean_and_margin(even)) == "better"
    assert cc.verdict(*cc.mean_and_margin([[-g for g in gs] for gs in even])) == "worse"
    one_big = [[0.6] * 20] + [[0.0]] * 11  # 20 bugs caught in one change is one lucky change, not 20
    assert cc.verdict(*cc.mean_and_margin(one_big)) == "cannot tell"
    assert cc.verdict(*cc.mean_and_margin([[1.0]])) == "cannot tell"


@pytest.fixture
def live(lab: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict:
    """A live Codex home, a fresh set with six buggy changes, and a fake review that reports what `state` says."""
    state: dict = {"catch": True, "why": "", "calls": 0, "judges": [], "home": tmp_path / "codex", "ledger": tmp_path / "store"}
    (state["home"] / "skills" / "code-review" / "evals").mkdir(parents=True)
    (state["home"] / "config.toml").write_text('model = "m"\nmodel_reasoning_effort = "xhigh"\n', encoding="utf-8")
    (state["home"] / "AGENTS.md").write_text("agents", encoding="utf-8")
    (state["home"] / "skills" / "code-review" / "SKILL.md").write_text("skill", encoding="utf-8")
    (tmp_path / "set").mkdir()
    state["ledger"].mkdir()
    cases = [{"name": f"c{i}", "goal": "g", "bugs": [{"id": "B1", "file": "a", "line": 1, "what": "w"}]} for i in range(6)]
    (tmp_path / "set" / "set.json").write_text(json.dumps([{**c, "repo": "src"} for c in cases]), encoding="utf-8")

    def codex(*_: object) -> tuple[list[dict] | None, str]:
        state["calls"] += 1
        if state["why"]:
            return None, state["why"]
        return [{"title": "BUG" if state["catch"] else "other", "body": "b"}], ""

    def build(_: dict, root: Path) -> tuple[str, str]:
        root.mkdir(parents=True)
        return "b1", "h1"

    def match(arm: str, case: dict, judge: str) -> list[list[str]]:
        state["judges"].append((arm, judge))
        return [["B1"] if any(f["title"] == "BUG" for f in fs) else [] for fs in cc.looks(arm, case)]
    monkeypatch.setattr(cc, "SET", tmp_path / "set")
    monkeypatch.setattr(cc, "CODEX_HOME", state["home"])
    monkeypatch.setattr(cc, "_codex", codex)
    monkeypatch.setattr(cc, "build_repo", build)
    monkeypatch.setattr(cc, "match", match)
    monkeypatch.setattr(cc, "hold", lambda _: None)  # these cases name no git objects
    monkeypatch.setattr(cc, "PARALLEL", 1)
    monkeypatch.setattr(cc.cr, "ROOT", state["ledger"])
    monkeypatch.setattr(cl, "_resolve", lambda _: "j1")
    return state


def _change(state: dict, text: str) -> None:
    (state["home"] / "AGENTS.md").write_text(text, encoding="utf-8")


def test_the_arm_name_changes_with_each_part_under_test(live: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    home = live["home"]
    skill = home / "skills" / "code-review"

    def name(prompt: str = "p", model: str = "m", effort: str = "e") -> str:
        return cc.fingerprint(prompt, model, effort, home)
    first = name()
    assert len(first) == 8 and name() == first and name(" p\r\n") == first
    assert name("a\r\nb") == name("a\nb")
    assert name("p", "me", "") != name("p", "m", "e")  # without the length of each part these two are equal
    for constant, value in (("REVIEW_FILE", "r"), ("CONFIG", "c"), ("COMMAND", ("x",))):
        with monkeypatch.context() as m:
            m.setattr(cc, constant, value)
            assert name() != first
    (skill / "evals" / "x.json").write_text("not read", encoding="utf-8")
    assert name() == first
    others = [name("q"), name(model="n"), name(effort="f")]
    for path in (home / "AGENTS.md", skill / "SKILL.md"):
        old = path.read_bytes()
        path.write_bytes(old + b".")
        others.append(name())
        path.write_bytes(old)
    (skill / "SKILL.md").rename(skill / "OTHER.md")
    others.append(name())
    assert first not in others and len(set(others)) == len(others)


def test_review_gets_the_skill_without_its_evals(lab: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for f in ("auth.json", "rev/skills/code-review/ref/a.md", "rev/skills/code-review/evals/x.json"):
        (tmp_path / f).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / f).write_text("x", encoding="utf-8")
    (tmp_path / "work" / "root").mkdir(parents=True)
    monkeypatch.setattr(cc, "CODEX_HOME", tmp_path)
    seen: list[str] = []
    monkeypatch.setattr(cc.subprocess, "Popen", _proc(seen))
    cc._codex(tmp_path / "work" / "root", "src", "p", "m", "e", tmp_path / "rev")
    copied = tmp_path / "work" / "codex-home" / "skills" / "code-review"
    assert (copied / "ref" / "a.md").is_file() and not (copied / "evals").exists()
    assert seen[1:] == list(cc.COMMAND)


def test_run_takes_the_live_config_and_sunday_does_not_repeat_it(live: dict, capsys: pytest.CaptureFixture) -> None:
    assert cc.main(["run"]) == 0
    arm = cc.fingerprint(cc.TEMPLATE, "m", "xhigh", live["home"])
    out = capsys.readouterr().out
    assert f"arm {arm}" in out and "holds the review lock" in out and (cc.SET / "arms" / arm).is_dir()
    calls = live["calls"]
    res = cc.weekly_check()
    assert live["calls"] == calls and not res["drop"] and "first baseline" in res["lines"][0]
    assert cc.weekly_check()["lines"] == [f"codex-catch: reviewer {arm} already scored"]


def test_a_clear_loss_alerts_once_and_keeps_the_old_baseline(live: dict) -> None:
    res = cc.weekly_check()
    assert not res["drop"] and "caught 100% (+/- 0) of 6 known bugs" in res["lines"][0]
    base = cl._rows("codex-catch")[0]["arm"]
    _change(live, "worse")
    live["catch"] = False
    res = cc.weekly_check()
    assert res["drop"] and f"against {base}: -100 points (+/- 0), worse" in res["lines"][0]
    assert not cc.weekly_check()["drop"]
    _change(live, "good again")
    live["catch"] = True
    res = cc.weekly_check()
    assert f"against {base}" in res["lines"][0] and "cannot tell" in res["lines"][0]
    _change(live, "after cannot tell")
    assert f"against {base}" in cc.weekly_check()["lines"][0]
    assert [r["kind"] for r in cl._rows("codex-catch")] == ["baseline", "weekly", "weekly", "weekly"]


def test_a_clear_gain_becomes_the_baseline(live: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    live["catch"] = False
    cc.weekly_check()
    _change(live, "better")
    live["catch"] = True
    ids = iter(("j2", "j3"))  # a second look-up in one compare would give the arms two judges
    monkeypatch.setattr(cl, "_resolve", lambda _: next(ids))
    live["judges"].clear()
    assert "better" in cc.weekly_check()["lines"][0]
    assert len({a for a, _ in live["judges"]}) == 2 and {j for _, j in live["judges"]} == {"j2"}
    monkeypatch.setattr(cl, "_resolve", lambda _: "j1")
    gain = cl._rows("codex-catch")[-1]
    assert gain["kind"] == "baseline"
    _change(live, "next")
    assert f"against {gain['arm']}" in cc.weekly_check()["lines"][0]


def test_a_look_that_times_out_is_void_and_the_rest_are_saved(live: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    fake, first = cc._codex, [True]

    def codex(*a: object) -> tuple[list[dict] | None, str]:
        return REAL_CODEX(*a) if first and first.pop() else fake(*a)

    def stuck(box: Path) -> None:
        raise PermissionError(f"{box} is in use")
    killed: list[int] = []
    (live["home"] / "auth.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(cc, "_codex", codex)
    monkeypatch.setattr(cc.subprocess, "Popen", _proc([], subprocess.TimeoutExpired("codex", 1800)))
    monkeypatch.setattr(cc, "kill_tree", killed.append)
    monkeypatch.setattr(cc, "drop", stuck)
    left, total, limited, why = cc.review(cc._live(cc._parser().parse_args(["run"])))
    assert (left, total, limited) == (1, 18, False) and why.endswith("no answer in 30 minutes")
    assert killed == [4242]
    assert list(cc.BOX.glob("c-*/codex-home/config.toml")) and not list(cc.BOX.glob("c-*/codex-home/auth.json"))


def test_a_change_during_a_run_voids_it_and_a_broken_look_is_named(live: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    def codex(*_: object) -> tuple[list[dict], str]:
        live["calls"] += 1
        _change(live, "edited mid-run")
        return [], ""
    monkeypatch.setattr(cc, "_codex", codex)
    with pytest.raises(RuntimeError, match="run void, the reviewer changed"):
        cc.main(["run", "--arm", "a"])
    assert live["calls"] == 1 and not (cc.SET / "arms").exists()

    def broken(*_: object) -> tuple[str, str]:
        raise OSError("git gone")
    monkeypatch.setattr(cc, "build_repo", broken)
    with pytest.raises(RuntimeError, match="a: c0 look 1: .*git gone"):
        cc.main(["run", "--arm", "a"])


def test_the_second_pass_can_hit_the_limit(live: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    def codex(*_: object) -> tuple[None, str]:
        live["calls"] += 1
        return None, "bad login" if live["calls"] <= 18 else "You've hit your usage limit"
    monkeypatch.setattr(cc, "_codex", codex)
    res = cc.weekly_check()
    assert live["calls"] == 19 and "the Codex limit stopped" in res["lines"][0] and not cl._rows("codex-catch")


def test_the_ledger_row_holds_the_whole_score(live: dict) -> None:
    rows = cc.cases()
    rows[0]["bugs"].append({"id": "B2", "file": "a", "line": 2, "what": "x"})
    rows.append({"name": "clean", "goal": "g", "bugs": [], "repo": "src"})
    (cc.SET / "set.json").write_text(json.dumps(rows), encoding="utf-8")
    cc.weekly_check()
    _change(live, "worse")
    live["catch"] = False
    line = cc.weekly_check()["lines"][0]
    first, last = cl._rows("codex-catch")
    mean, margin = cc.mean_and_margin([[1, 0]] + [[1]] * 5)
    gain, gain_margin = cc.mean_and_margin([[-1, 0]] + [[-1]] * 5)
    assert {k: v for k, v in last.items() if k != "date"} == {
        "critic": "codex-catch", "kind": "weekly", "arm": cc.fingerprint(cc.TEMPLATE, "m", "xhigh", live["home"]),
        "model": "m", "effort": "xhigh", "catch": 0, "margin": 0, "bugs": 7, "judge": "j1", "false_alarms": 1,
        "clean": 1, "gain": gain, "gain_margin": gain_margin, "verdict": "worse"}
    assert (first["catch"], first["margin"], first["bugs"]) == (mean, margin, 7)
    assert "1 blocking findings on 1 clean changes" in line


def test_a_return_to_a_worse_scored_reviewer_alerts(live: dict) -> None:
    live["catch"] = False
    cc.weekly_check()
    _change(live, "better")
    live["catch"] = True
    cc.weekly_check()
    _change(live, "agents")  # back to the first reviewer
    calls = live["calls"]
    res = cc.weekly_check()
    assert res["drop"] and "worse" in res["lines"][0] and live["calls"] == calls
    assert not cc.weekly_check()["drop"]
    _change(live, "better")  # the baseline itself
    res = cc.weekly_check()
    assert not res["drop"] and res["lines"][0].endswith("; the baseline reviewer is live again")
    assert cl._rows("codex-catch")[-1]["arm"] == cl._rows("codex-catch")[1]["arm"]


def test_a_config_with_a_bom_is_read(live: dict) -> None:
    (live["home"] / "config.toml").write_text('model = "b"\nmodel_reasoning_effort = "low"\n', encoding="utf-8-sig")
    args = cc._live(cc._parser().parse_args(["run"]))
    assert (args.model, args.effort) == ("b", "low")


def test_a_limit_stop_saves_and_goes_on_and_a_stuck_look_fails(live: dict) -> None:
    live["why"] = "You've hit your usage limit"
    res = cc.weekly_check()
    assert not res["drop"] and res["lines"] == [
        "codex-catch: 0 of 18 reviews saved, the Codex limit stopped the rest; it goes on next week"]
    assert live["calls"] == 1 and not cl._rows("codex-catch")
    live["why"], live["calls"] = "bad login", 0
    arm = cc.fingerprint(cc.TEMPLATE, "m", "xhigh", live["home"])
    with pytest.raises(RuntimeError, match=f"{arm}.*bad login"):
        cc.weekly_check()
    assert live["calls"] == 36 and not cl._rows("codex-catch")  # two passes
    live["why"] = ""
    assert "first baseline" in cc.weekly_check()["lines"][0]


@pytest.mark.parametrize("text", ['model_reasoning_effort = "xhigh"\n', 'model = "m"\n', None])
def test_a_config_without_model_or_effort_names_the_file(live: dict, text: str | None) -> None:
    path = live["home"] / "config.toml"
    path.unlink() if text is None else path.write_text(text, encoding="utf-8")
    with pytest.raises((RuntimeError, FileNotFoundError), match="config.toml"):
        cc.weekly_check()
    assert live["calls"] == 0


def test_a_rare_line_break_in_the_review_log_keeps_the_findings(lab: Path, tmp_path: Path,
                                                                monkeypatch: pytest.MonkeyPatch) -> None:
    odd = "a\u2028b\u2029c\x85d"
    items = [{"type": "CommandExecution", "command": ["rg", odd], "aggregated_output": odd},
             {"type": "ExitedReviewMode", "review_output": {"findings": [{"title": odd}]}}]

    class Review(_proc([])):
        def communicate(self, *_: object, **__: object) -> None:
            log = tmp_path / "work" / "codex-home" / "sessions" / "rollout-1.jsonl"
            log.parent.mkdir(parents=True)
            log.write_text("".join(json.dumps({"payload": {"item": i}}, ensure_ascii=False) + "\n" for i in items),
                           encoding="utf-8")
    (tmp_path / "auth.json").write_text("{}", encoding="utf-8")
    (tmp_path / "work" / "root").mkdir(parents=True)
    monkeypatch.setattr(cc, "CODEX_HOME", tmp_path)
    real = subprocess.Popen  # git runs through Popen too, so only codex is faked
    monkeypatch.setattr(cc.subprocess, "Popen",
                        lambda c, *a, **k: (Review if c[0] == str(cc.CODEX) else real)(c, *a, **k))
    assert REAL_CODEX(tmp_path / "work" / "root", "src", "p", "m", "e", tmp_path / "rev") == ([{"title": odd}], "")
