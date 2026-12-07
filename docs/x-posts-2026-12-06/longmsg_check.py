from __future__ import annotations

import argparse
import json
import pathlib
import subprocess

import yaml

PERSONAS = ("alex", "morgan", "riley")
CAPTURE_MAX_CHARS = 2000


def from_git(repo: pathlib.Path, path: str) -> dict:
    text = subprocess.run(["git", "-C", str(repo), "show", f"HEAD:{path}"], capture_output=True, check=True,
                          encoding="utf-8").stdout
    return yaml.safe_load(text)


def as_sent(session: dict, message: str) -> str:
    return f"[{session['narrative_date']}] {message}"


def js_length(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def main() -> None:
    parser = argparse.ArgumentParser(description="Count DolphinBench history messages that hippo capture cuts, "
                                     "as the harness sends them: [<narrative_date>] <message>")
    parser.add_argument("--root", required=True, help="the --root folder given to dolphin_check.py")
    repo = pathlib.Path(parser.parse_args().root) / "dolphinbench"
    totals = {"messages": 0, "over_limit": 0, "tests": 0, "tests_touching_long_session": 0, "repeated_texts": 0}
    for persona in PERSONAS:
        life = from_git(repo, f"registry/personas/{persona}/life_sim.yaml")
        long_sessions = {str(s["id"]) for s in life["sessions"]
                         if any(js_length(as_sent(s, m).strip()) > CAPTURE_MAX_CHARS for m in s["messages"])}
        messages = [as_sent(s, m).strip() for s in life["sessions"] for m in s["messages"]]
        facts = from_git(repo, f"registry/personas/{persona}/facts.yaml")["facts"]
        sources = {f["id"]: {str(x) for x in f.get("source_session_ids", [])} for f in facts}
        tests = sorted((repo / "tests" / persona).glob("*.yaml"))
        touching = sum(any(sources.get(fact, set()) & long_sessions
                           for fact in yaml.safe_load(t.read_text(encoding="utf-8")).get("load_bearing_facts") or [])
                       for t in tests)
        row = {"kind": "capture-cut", "persona": persona, "messages": len(messages),
               "over_limit": sum(js_length(m) > CAPTURE_MAX_CHARS for m in messages), "tests": len(tests),
               "tests_touching_long_session": touching,
               "repeated_texts": len(messages) - len({" ".join(m.split()) for m in messages})}
        print(json.dumps(row))
        for key in totals:
            totals[key] += row[key]
    print(json.dumps({"kind": "capture-cut-total", "limit_chars": CAPTURE_MAX_CHARS, **totals}))


if __name__ == "__main__":
    main()
