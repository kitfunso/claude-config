"""Self-check for text_mutants: run `python -m pytest test_text_mutants.py` in scripts/."""
import ast

from text_mutants import text_variants

SRC = b'''"""SELECT a FROM b WHERE c = 1 is a docstring."""
Q = "SELECT x FROM t WHERE a = 1 AND b IS NULL"


def f(conn, key):
    if key.startswith("sk_test_"):
        return conn.execute(Q)
    return conn.execute(
        f"SELECT MAX(v) FROM t WHERE k <= {key}")
'''


def _variants():
    starts = [0]
    for chunk in SRC.splitlines(keepends=True):
        starts.append(starts[-1] + len(chunk))
    return list(text_variants(SRC, ast.parse(SRC), starts, {6, 7, 8}))


def test_sql_in_a_constant_anchors_at_its_use_and_skips_the_docstring():
    used = {d for line, *_, d in _variants() if line == 7}
    assert {"sql '=' -> '<>'", "sql 'AND' -> 'OR'", "sql 'IS NULL' -> 'IS NOT NULL'", "sql '1' -> '2'"} <= used


def test_an_fstring_query_anchors_at_its_statement():
    assert {d for line, *_, d in _variants() if line == 8} >= {"sql 'MAX(' -> 'MIN('", "sql '<=' -> '<'"}


def test_a_compared_string_gets_a_changed_copy():
    rows = [r for r in _variants() if r[4].startswith("str")]
    assert [(r[0], r[3]) for r in rows] == [(6, "'sk_test_~'")]


def test_each_replacement_lands_inside_the_source():
    for _, a, b, new, _ in _variants():
        assert 0 <= a < b <= len(SRC) or (a == b and new == "")
        compile(SRC[:a] + new.encode() + SRC[b:], "x", "exec")
