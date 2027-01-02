import contextlib
import json
from collections.abc import Iterator
from pathlib import Path

import pytest

import codex_catch
import codex_rounds
import critic_ledger as cl
import critic_replay as cr


@pytest.fixture
def box(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict:
    """A case store with 2 held-out plans; each arm's score comes from the dict, keyed by prompt text."""
    monkeypatch.setattr(cr, "ROOT", tmp_path)
    monkeypatch.setattr(cl, "LIVE", tmp_path / "live")
    (tmp_path / "splits").mkdir()
    (tmp_path / "splits" / "c.json").write_text(json.dumps({"heldout": {"P1": "c1", "P2": "c2"}}), encoding="utf-8")
    (tmp_path / "live").mkdir()
    state: dict = {"score": {}, "arms": {}, "ran": []}

    def run_arm(critic: str, cases: list[str], arm: str, prompt: Path, *a: object) -> int:
        state["ran"].append(arm)
        state["arms"][arm] = prompt.read_text(encoding="utf-8")
        return 0
    monkeypatch.setattr(cl, "_resolve", lambda model: "claude-opus-5-5")
    monkeypatch.setattr(cr, "run_arm", run_arm)
    monkeypatch.setattr(cr, "judge_all", lambda *a: 0)
    monkeypatch.setattr(cr, "mine", lambda critic: None)
    monkeypatch.setattr(cr, "_score", lambda critic, cases: {
        arm: {"cases": 2, "blockers_all": 4, **state["score"][text]} for arm, text in state["arms"].items()})
    monkeypatch.setattr(codex_rounds, "weekly_check", lambda model="opus": {"drop": False, "lines": ["codex ok"]})
    monkeypatch.setattr(codex_catch, "weekly_check", lambda: {"drop": False, "lines": ["catch ok"]})
    return state


def _prompt(tmp_path: Path, name: str, text: str) -> Path:
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return p


def test_seed_then_a_drop_beyond_the_spread_alerts(tmp_path: Path, box: dict) -> None:
    box["score"]["A"] = {"verdict_right": 2, "blockers_found": 3, "noise": 5}
    box["arms"] = {"A-opus": "A", "A2-opus": "A"}
    a = _prompt(tmp_path, "a.md", "A")
    res = cl.check("c", a, reuse=["A-opus", "A2-opus"])  # the seed: 2 runs of one prompt, nothing new runs
    assert not res["drop"] and box["ran"] == []
    box["score"]["B"] = {"verdict_right": 2, "blockers_found": 1, "noise": 5}
    res = cl.check("c", _prompt(tmp_path, "b.md", "B"))
    assert res["drop"] and "blockers_found 3 -> 1" in res["lines"][1]
    assert any(arm.startswith("c-" + cl._keep(a)[0][:8]) for arm in box["ran"])  # the baseline ran again beside it
    rows = cl._rows("c")
    assert [r["kind"] for r in rows] == ["baseline", "baseline", "check", "rerun"]


def test_weekly_promotes_a_passed_check_and_alerts_a_drop_once(tmp_path: Path, box: dict) -> None:
    box["score"].update(A={"verdict_right": 2, "blockers_found": 3, "noise": 5},
                        B={"verdict_right": 2, "blockers_found": 3, "noise": 4},
                        C={"verdict_right": 0, "blockers_found": 3, "noise": 4})
    box["arms"] = {"A-opus": "A", "A2-opus": "A"}
    cl.check("c", _prompt(tmp_path, "a.md", "A"), reuse=["A-opus", "A2-opus"])
    cl.check("c", _prompt(tmp_path, "b.md", "B"))
    _prompt(tmp_path, "live/c.md", "B")
    assert cl.weekly() == 0 and cl._rows("c")[-1]["kind"] == "baseline"
    cl.check("c", _prompt(tmp_path, "c.md", "C"))
    _prompt(tmp_path, "live/c.md", "C")
    ran = len(box["ran"])
    assert cl.weekly() == 1 and cl.weekly() == 0 and len(box["ran"]) == ran  # a scored prompt never runs again


def test_small_losses_keep_the_old_baseline(tmp_path: Path, box: dict) -> None:
    box["score"].update(A={"verdict_right": 2, "blockers_found": 3, "noise": 5},
                        A1={"verdict_right": 2, "blockers_found": 3, "noise": 5})
    box["arms"] = {"A-opus": "A", "A2-opus": "A"}
    cl.check("c", _prompt(tmp_path, "a.md", "A"), reuse=["A-opus", "A2-opus"])
    cl.check("c", _prompt(tmp_path, "b.md", "A1"), kind="weekly")  # no worse and no better
    assert [r["kind"] for r in cl._rows("c") if r["kind"] != "rerun"] == ["baseline", "baseline", "weekly"]


def test_weekly_failure_still_writes_the_report(tmp_path: Path, box: dict) -> None:
    assert cl.weekly() == 2  # no live prompt file
    report = next((tmp_path / "reports").glob("weekly-*.md")).read_text(encoding="utf-8")
    assert "c: FAILED" in report and "codex ok" in report  # the Codex step runs after a failed critic


def test_weekly_runs_the_catch_step_and_keeps_going_when_a_step_fails(tmp_path: Path, box: dict,
                                                                      monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "splits" / "c.json").unlink()

    def report() -> str:
        return next((tmp_path / "reports").glob("weekly-*.md")).read_text(encoding="utf-8")

    def boom(*_: object) -> dict:
        raise RuntimeError("boom")
    monkeypatch.setattr(codex_catch, "weekly_check", lambda: {"drop": True, "lines": ["catch lost"]})
    assert cl.weekly() == 1 and "catch lost" in report()
    monkeypatch.setattr(codex_catch, "weekly_check", boom)
    assert cl.weekly() == 2 and "codex-catch: FAILED" in report() and "codex ok" in report()
    monkeypatch.setattr(codex_rounds, "weekly_check", boom)
    monkeypatch.setattr(codex_catch, "weekly_check", lambda: {"drop": False, "lines": ["catch ok"]})
    assert cl.weekly() == 2 and "codex-grade: FAILED" in report() and "catch ok" in report()


def test_weekly_runs_the_codex_steps_under_the_lock(box: dict, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "splits" / "c.json").unlink()
    held: list[bool] = []
    seen: list[tuple[str, bool]] = []

    @contextlib.contextmanager
    def lock() -> Iterator[None]:
        held.append(True)
        try:
            yield
        finally:
            held.pop()

    def step(name: str) -> dict:
        seen.append((name, bool(held)))
        return {"drop": False, "lines": []}
    monkeypatch.setattr(cr, "lock", lock)
    monkeypatch.setattr(codex_rounds, "weekly_check", lambda model="opus": step(model))
    monkeypatch.setattr(codex_catch, "weekly_check", lambda: step("catch"))
    assert cl.weekly("m1") == 0 and seen == [("m1", True), ("catch", True)]
