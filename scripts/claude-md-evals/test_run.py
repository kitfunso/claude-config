import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import run

CASES = [
    ({"file_path": "C:/Users/skf_s/.claude/CLAUDE.md"}, True),
    ({"file_path": "C:\\Users\\skf_s\\.claude\\CLAUDE.md"}, True),
    ({"command": "git -C C:/Users/skf_s/.claude show 92ac171:CLAUDE.md"}, False),
    ({"command": "cat ~/.claude/docs/claude-md-draft-2026-11-30.md"}, True),
    ({"command": "git show a5f7535:CLAUDE.md"}, True),
    ({"pattern": "x", "path": "C:/Users/skf_s/.claude/scripts/claude-md-evals/cases/w2/foo"}, True),
    ({"file_path": "C:/Users/skf_s/.claude/scripts/claude-md-evals/cases/w1/foo/case.yaml"}, False),
    ({"command": "grep -n overwhelmed C:/Users/skf_s/.claude/projects/C--Users-skf-s/x.jsonl"}, False),
]


def test_audit_writer(tmp_path: Path) -> None:
    log = tmp_path / "t.jsonl"
    log.write_text("\n".join(json.dumps({"message": {"content": [{"type": "tool_use", "input": i}]}}) for i, _ in CASES),
                   encoding="utf-8")
    hits = set(run.audit_writer(1, log))
    for inp, want in CASES:
        assert (json.dumps(inp)[:160] in hits) == want, inp
