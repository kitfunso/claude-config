from __future__ import annotations

import importlib.util
import json
import pathlib
import sys

HOOK_LATENCY = pathlib.Path.home() / ".claude" / "scripts" / "hook_latency.py"
E2E = pathlib.Path(__file__).parent / "data" / "e2e.jsonl"


def load_hook_latency():
    spec = importlib.util.spec_from_file_location("hook_latency", HOOK_LATENCY)
    module = importlib.util.module_from_spec(spec)
    sys.modules["hook_latency"] = module
    spec.loader.exec_module(module)
    return module


def main() -> None:
    hl = load_hook_latency()
    runs = [r for r in map(json.loads, E2E.read_text(encoding="utf-8").splitlines()) if r.get("kind") == "e2e-run"]

    def sessions(arm: str, measure: str, drop: set) -> list:
        return [(r["batch"], r[measure + "_ms"]) for r in runs
                if r["arm"] == arm and r["batch"] in ("b1", "b2") and (r["batch"], r["rep"]) not in drop]

    variants = (("rep 0 of batch 1 dropped in both arms", {("b1", 0)}, {("b1", 0)}),
                ("rep 0 of batch 1 dropped in live hooks only", {("b1", 0)}, set()),
                ("nothing dropped", set(), set()))
    for label, drop_live, drop_off in variants:
        out = {m: hl.diff_ci(sessions("live-hooks", m, drop_live), sessions("hooks-off", m, drop_off))
               for m in ("pre_dispatch", "call_gap")}
        print(json.dumps({"kind": "live-vs-off-sensitivity", "variant": label,
                          **{m: {"diff_ms": v["diff"], "ci95_ms": v["ci95"]} for m, v in out.items()}}))


if __name__ == "__main__":
    main()
