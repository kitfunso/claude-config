"""Planted bugs in text the operator mutants never touch: SQL inside string literals, and the
strings code compares against (`== "final"`, `.startswith("sk_test_")`, `.get("key")`)."""
from __future__ import annotations

import ast
import re
from collections.abc import Iterator

SQL = re.compile(rb"\b(SELECT|INSERT|UPDATE|DELETE)\b[\s\S]*\b(FROM|INTO|SET|WHERE)\b")
# uppercase keywords only, so prose that happens to say "and" or "select" is left alone
SQL_OPS = [
    (rb"(?<= )<=(?= )", b"<"), (rb"(?<= )>=(?= )", b">"), (rb"(?<= )<(?= )", b"<="),
    (rb"(?<= )>(?= )", b">="), (rb"(?<= )=(?= )", b"<>"), (rb"(?<= )(<>|!=)(?= )", b"="),
    (rb"\bAND\b", b"OR"), (rb"\bOR\b", b"AND"), (rb"\bMAX\(", b"MIN("), (rb"\bMIN\(", b"MAX("),
    (rb"\bSUM\(", b"AVG("), (rb"\bGREATEST\(", b"LEAST("), (rb"\bLEAST\(", b"GREATEST("),
    (rb"\bASC\b", b"DESC"), (rb"\bDESC\b", b"ASC"), (rb"\bIS NULL\b", b"IS NOT NULL"),
    (rb"\bIS NOT NULL\b", b"IS NULL"), (rb"(?<!IS )\bNOT (?=EXISTS|IN\b)", b""),
    (rb"\bDISTINCT ", b""), (rb"\bLEFT JOIN\b", b"JOIN"),
    (rb"(?<![\w$%:.'])\d+(?![\w.])", None),  # a number in the SQL, plus one
]
STR_CALLS = {"startswith", "endswith", "get"}


def _parents(tree: ast.AST) -> dict[int, ast.AST]:
    return {id(c): p for p in ast.walk(tree) for c in ast.iter_child_nodes(p)}


def _stmt_line(node: ast.AST, parents: dict) -> int:
    """Coverage records the first line of a statement, so a literal is anchored there."""
    while not isinstance(node, ast.stmt) and id(node) in parents:
        node = parents[id(node)]
    return node.lineno


def _docstrings(tree: ast.AST) -> set[int]:
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.body:
            first = n.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                out.add(id(first.value))
    return out


def _strs(x: ast.AST) -> Iterator[ast.Constant]:
    if isinstance(x, ast.Constant) and isinstance(x.value, str) and x.value:
        yield x
    elif isinstance(x, (ast.Tuple, ast.List, ast.Set)):
        for e in x.elts:
            yield from _strs(e)


def _compared(tree: ast.AST) -> Iterator[ast.Constant]:
    for n in ast.walk(tree):
        if isinstance(n, ast.Compare):
            for x in (n.left, *n.comparators):
                yield from _strs(x)
        elif (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
              and n.func.attr in STR_CALLS and n.args):
            yield from _strs(n.args[0])


def _module_uses(tree: ast.Module, parents: dict) -> dict[int, list[int]]:
    """A module-level SQL constant runs at import, so it is anchored at the lines that use it."""
    names = {}
    for s in tree.body:
        if isinstance(s, ast.Assign) and len(s.targets) == 1 and isinstance(s.targets[0], ast.Name):
            names[s.targets[0].id] = s.value
    uses: dict[int, list[int]] = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id in names:
            uses.setdefault(id(names[n.id]), []).append(_stmt_line(n, parents))
    return uses


def text_variants(src: bytes, tree: ast.Module, starts: list[int],
                  lines: set[int]) -> Iterator[tuple[int, int, int, str, str]]:
    """Yield (anchor line, start byte, end byte, replacement, description) per planted text bug."""
    parents, docs = _parents(tree), _docstrings(tree)
    uses = _module_uses(tree, parents)
    span = lambda n: (starts[n.lineno - 1] + n.col_offset, starts[n.end_lineno - 1] + n.end_col_offset)
    for n in ast.walk(tree):
        if not isinstance(n, (ast.Constant, ast.JoinedStr)) or id(n) in docs:
            continue
        if isinstance(n, ast.Constant) and not isinstance(n.value, str):
            continue
        if isinstance(parents.get(id(n)), ast.JoinedStr):
            continue  # the parts of an f-string are scanned through the f-string itself
        a, b = span(n)
        raw = src[a:b]
        if not SQL.search(raw):
            continue
        anchor = _stmt_line(n, parents)
        if anchor not in lines:
            anchor = next((ln for ln in uses.get(id(n), []) if ln in lines), None)
            if anchor is None:
                continue
        for rx, new in SQL_OPS:
            for m in re.finditer(rx, raw):
                rep = str(int(m.group()) + 1).encode() if new is None else new
                yield anchor, a + m.start(), a + m.end(), rep.decode(), f"sql {m.group().decode()!r} -> {rep.decode()!r}"
    for c in _compared(tree):
        anchor = _stmt_line(c, parents)
        if anchor in lines:
            a, b = span(c)
            yield anchor, a, b, repr(c.value + "~"), f"str {c.value[:30]!r} -> +'~'"
