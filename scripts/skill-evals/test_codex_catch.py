import json
import subprocess
import sys
from pathlib import Path

import pytest

import codex_catch as cc
import critic_ledger as cl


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
    hits.write_text(json.dumps({"bugs": cc.cases()[0]["bugs"], "hits": [["B1"], []]}), encoding="utf-8")
    assert cc.main(["score", "a"]) == 0
    out = capsys.readouterr().out
    assert "caught 50% of 1 known bugs" in out and "1 blocking findings on 1 clean" in out
    monkeypatch.setattr(cc.subprocess, "run", lambda *_, **__: subprocess.CompletedProcess([], 0, '{"result": "no"}', ""))
    hits.write_text(json.dumps({"bugs": [], "hits": [["B1"], []]}), encoding="utf-8")
    with pytest.raises(RuntimeError, match="nothing saved"):  # the bug list changed, so the judge must run again
        cc.main(["score", "a"])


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
    state: dict = {"catch": True, "why": "", "calls": 0, "home": tmp_path / "codex", "ledger": tmp_path / "store"}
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

    def match(arm: str, case: dict) -> list[list[str]]:
        return [["B1"] if any(f["title"] == "BUG" for f in fs) else [] for fs in cc.looks(arm, case)]
    monkeypatch.setattr(cc, "SET", tmp_path / "set")
    monkeypatch.setattr(cc, "CODEX_HOME", state["home"])
    monkeypatch.setattr(cc, "_codex", codex)
    monkeypatch.setattr(cc, "build_repo", build)
    monkeypatch.setattr(cc, "match", match)
    monkeypatch.setattr(cc, "PARALLEL", 1)
    monkeypatch.setattr(cc.cr, "ROOT", state["ledger"])
    return state


def _change(state: dict, text: str) -> None:
    (state["home"] / "AGENTS.md").write_text(text, encoding="utf-8")


def test_the_arm_name_changes_with_each_part_under_test(live: dict) -> None:
    home = live["home"]
    skill = home / "skills" / "code-review"

    def name(prompt: str = "p", model: str = "m", effort: str = "e") -> str:
        return cc.fingerprint(prompt, model, effort, home)
    first = name()
    assert len(first) == 8 and name() == first and name(" p\r\n") == first
    (skill / "evals" / "x.json").write_text("not read", encoding="utf-8")
    assert name() == first
    others = [name("q"), name(model="n"), name(effort="f"), name("pm", "", "e")]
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
    monkeypatch.setattr(cc.subprocess, "run", lambda *_, **__: None)
    cc._codex(tmp_path / "work" / "root", "src", "p", "m", "e", tmp_path / "rev")
    copied = tmp_path / "work" / "codex-home" / "skills" / "code-review"
    assert (copied / "ref" / "a.md").is_file() and not (copied / "evals").exists()


def test_run_takes_the_live_config_and_sunday_does_not_repeat_it(live: dict, capsys: pytest.CaptureFixture) -> None:
    assert cc.main(["run"]) == 0
    arm = cc.fingerprint(cc.TEMPLATE, "m", "xhigh", live["home"])
    assert f"arm {arm}" in capsys.readouterr().out and (cc.SET / "arms" / arm).is_dir()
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


def test_a_clear_gain_becomes_the_baseline(live: dict) -> None:
    live["catch"] = False
    cc.weekly_check()
    _change(live, "better")
    live["catch"] = True
    assert "better" in cc.weekly_check()["lines"][0]
    gain = cl._rows("codex-catch")[-1]
    assert gain["kind"] == "baseline"
    _change(live, "next")
    assert f"against {gain['arm']}" in cc.weekly_check()["lines"][0]


def test_a_look_that_times_out_is_void_and_the_rest_are_saved(live: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    fake, first = cc._codex, [True]

    def codex(*a: object) -> tuple[list[dict] | None, str]:
        return REAL_CODEX(*a) if first and first.pop() else fake(*a)

    def hang(*_: object, **__: object) -> None:
        raise subprocess.TimeoutExpired("codex", 1800)
    (live["home"] / "auth.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(cc, "_codex", codex)
    monkeypatch.setattr(cc.subprocess, "run", hang)
    left, total, limited, why = cc.review(cc._live(cc._parser().parse_args(["run"])))
    assert (left, total, limited) == (1, 18, False) and why.endswith("no answer in 30 minutes")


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
