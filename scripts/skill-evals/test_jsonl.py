import json

from jsonl import lines


def test_lines_keeps_rare_line_breaks_inside_a_string() -> None:
    rows = [{"t": "a\u2028b\u2029c\x85d"}, {"t": "e"}]
    text = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    assert [json.loads(x) for x in lines(text)] == rows
