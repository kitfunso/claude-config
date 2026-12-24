import json
import subprocess
import sys
from pathlib import Path

import pytest

import codex_catch as cc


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
