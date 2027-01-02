"""Stage 5: delete the cut tests from a slim worktree.

A test function goes only when every one of its collected cases is cut; a partly cut parametrize
table stays whole (the safe direction) and is listed. Helpers and fixtures that nothing uses any
more go too, and a test file left with no tests goes unless another file imports it.
"""
from __future__ import annotations

import argparse
import ast
import bisect
import json
import os
import re
import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path

import runner


def _span(node: ast.AST) -> range:
    first = min([d.lineno for d in getattr(node, "decorator_list", [])] + [node.lineno])
    return range(first, node.end_lineno + 1)


def _drop_lines(path: Path, spans: list[range]) -> None:
    lines = path.read_bytes().splitlines(keepends=True)
    gone = {ln for s in spans for ln in s}
    kept = [x for i, x in enumerate(lines, 1) if i not in gone]
    out, blank = [], 0
    for x in kept:  # at most two blank lines in a row, as black writes them
        blank = blank + 1 if not x.strip() else 0
        if blank <= 2:
            out.append(x)
    while out and not out[-1].strip():  # a cut at the end of the file leaves no blank tail
        out.pop()
    path.write_bytes(b"".join(out))


def _drop_tests(path: Path, paths: set[tuple[str, ...]]) -> None:
    tree = ast.parse(path.read_bytes())
    spans = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and (node.name,) in paths:
            spans.append(_span(node))
        elif isinstance(node, ast.ClassDef):
            meths = [m for m in node.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))]
            dead = [m for m in meths if (node.name, m.name) in paths]
            tests = [m for m in meths if m.name.startswith("test")]
            spans += [_span(node)] if dead and len(dead) == len(tests) else [_span(m) for m in dead]
    _drop_lines(path, spans)


def _unused_helpers(src: str, others: str) -> dict[str, range]:
    tree = ast.parse(src)
    spans = {}
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or node.name.startswith(("test", "pytest_")):
            continue
        if any("autouse" in ast.unparse(d) for d in node.decorator_list):
            continue
        rest = "".join(x for i, x in enumerate(src.splitlines(keepends=True), 1) if i not in _span(node))
        word = re.compile(rf"\b{re.escape(node.name)}\b")
        if not word.search(rest) and not word.search(others):
            spans[node.name] = _span(node)
    return spans


def _case_indices(python: str, slim: Path) -> dict[str, dict[str, int]]:
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "cases.json"
        env = {**runner._env(slim), "PRUNE_CASES": str(out),
               "PYTHONPATH": os.pathsep.join(filter(None, [str(runner.SCRIPTS), os.environ.get("PYTHONPATH")]))}
        subprocess.run([python, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", "-p", "prune_plugin"],
                       cwd=slim, env=env, capture_output=True)
        return json.loads(out.read_text(encoding="utf-8"))


def _param_table(d: ast.expr) -> tuple[str | None, ast.expr | None]:
    """First argname and the literal rows of a @pytest.mark.parametrize decorator."""
    if not (isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and d.func.attr == "parametrize"):
        return None, None
    kw = {k.arg: k.value for k in d.keywords}
    names = d.args[0] if d.args else kw.get("argnames")
    rows = d.args[1] if len(d.args) > 1 else kw.get("argvalues")
    if isinstance(names, ast.Constant) and isinstance(names.value, str):
        first = names.value.split(",")[0].strip()
    elif isinstance(names, (ast.List, ast.Tuple)) and names.elts and isinstance(names.elts[0], ast.Constant):
        first = names.elts[0].value
    else:
        return None, None
    ok = isinstance(rows, (ast.List, ast.Tuple)) and not any(isinstance(e, ast.Starred) for e in rows.elts)
    return (first, rows) if ok else (None, None)


def _row_spans(seq: ast.expr, drop: set[int], starts: list[int], src: bytes) -> list[tuple[int, int]]:
    st = [starts[e.lineno - 1] + e.col_offset for e in seq.elts]
    en = [starts[e.end_lineno - 1] + e.end_col_offset for e in seq.elts]
    line = lambda pos: bisect.bisect_right(starts, pos) - 1
    after = lambda pos: starts[line(pos) + 1] if line(pos) + 1 < len(starts) else len(src)
    opened = starts[seq.lineno - 1] + seq.col_offset + 1
    spans, k, n = [], 0, len(seq.elts)
    while k < n:
        if k in drop:
            s = k
            while k + 1 < n and k + 1 in drop:
                k += 1
            prev = en[s - 1] if s else opened
            own_lines = line(st[s]) > line(prev)
            if own_lines:  # rows on their own lines: whole lines go, with their comments
                a = after(prev)
                closing = starts[seq.end_lineno - 1] + seq.end_col_offset - 1
                if k + 1 < n:
                    b = after(en[k]) if line(st[k + 1]) > line(en[k]) else st[k + 1]
                elif line(closing) > line(en[k]):
                    b = after(en[k])
                else:  # the bracket shares the last row's line: keep it, drop that row's comma
                    b = en[k] + (src[en[k]:en[k] + 1] == b",")
            else:  # rows inline: a run that ends the table takes the comma before it, others the one after
                a, b = (st[s], st[k + 1]) if k + 1 < n else (en[s - 1], en[k])
            spans.append((a, b))
            tail = src[en[k]:after(en[k])]
            if own_lines and k + 1 == n and b <= en[k] + 1 and b"#" in tail:  # its comment must not stay on the bracket
                cut_at = en[k] + len(tail[:tail.index(b"#")].rstrip())
                spans.append((cut_at, en[k] + len(tail.rstrip(b"\r\n"))))
        k += 1
    return spans


def _drop_cases(path: Path, names: tuple[str, ...], cases: dict, cut: set[str]) -> set[str]:
    """Delete table rows whose every case is cut; return the node ids that went."""
    src = path.read_bytes()
    starts = [0]
    for chunk in src.splitlines(keepends=True):
        starts.append(starts[-1] + len(chunk))
    body = ast.parse(src).body
    node = None
    for name in names:
        node = next((n for n in body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                     and n.name == name), None)
        body = node.body if node else []
    spans, gone = [], set()
    for d in getattr(node, "decorator_list", []):
        first, rows = _param_table(d)
        if first is None:
            continue
        by_row = defaultdict(set)
        for nid, idx in cases.items():
            if first in idx:
                by_row[idx[first]].add(nid)
        if len(by_row) != len(rows.elts):
            continue  # rows and collected cases do not line up: leave the table whole
        drop = {i for i, ids in by_row.items() if ids <= cut}
        if not drop or len(drop) == len(rows.elts):
            continue
        spans += _row_spans(rows, drop, starts, src)
        ids = next((k.value for k in d.keywords if k.arg == "ids"), None)
        if isinstance(ids, (ast.List, ast.Tuple)) and len(ids.elts) == len(rows.elts):
            spans += _row_spans(ids, drop, starts, src)
        gone |= {n for i in drop for n in by_row[i]}
    for a, b in sorted(spans, reverse=True):
        src = src[:a] + src[b:]
    compile(src, str(path), "exec")
    path.write_bytes(src)
    return gone


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--repo", required=True, help="scratch worktree of the base commit")
    p.add_argument("--plan", required=True)
    p.add_argument("--profile", required=True, help="profile-before.json: every collected node id")
    p.add_argument("--keep", help="node ids the ledger judgement keeps, one per line")
    p.add_argument("--python", required=True, help="the repo's venv interpreter, to collect the table rows")
    p.add_argument("--removed", required=True, help="writes the node ids that went, one per line")
    a = p.parse_args()
    slim = Path(a.repo).resolve()
    runner.require_scratch_worktree(slim)
    cases = _case_indices(a.python, slim)
    keep = set(filter(None, Path(a.keep).read_text(encoding="utf-8").splitlines())) if a.keep else set()
    cut = {r["test"] for r in runner.read_json(a.plan)["cut"]} - keep
    by_fn = defaultdict(set)
    for t in runner.read_json(a.profile)["tests"]:
        by_fn[t.split("[")[0]].add(t)
    whole = {fn for fn, ts in by_fn.items() if ts <= cut}
    partial = sorted({t.split("[")[0] for t in cut} - whole)
    per_file = defaultdict(set)
    for fn in whole:
        f, *names = fn.split("::")
        per_file[f].add(tuple(names))
    before = {f: (slim / f).read_text(encoding="utf-8") for f in per_file}
    for f, names in sorted(per_file.items()):
        _drop_tests(slim / f, names)
    gone = {t for fn in whole for t in by_fn[fn]}
    whole_tables = []
    for fn in partial:
        f, *names = fn.split("::")
        went = _drop_cases(slim / f, tuple(names), {k: v for k, v in cases.items() if k.startswith(fn + "[")}, cut)
        gone |= went
        if not went:
            whole_tables.append(fn)
    Path(a.removed).write_text("".join(t + "\n" for t in sorted(gone)), encoding="utf-8")
    test_files = {f: (slim / f).read_text(encoding="utf-8") for f in runner.git(slim, "ls-files", "*.py").split()
                  if Path(f).name.startswith(("test_", "conftest"))}
    removed = []
    for f in sorted(per_file):
        path = slim / f
        others = "".join(s for g, s in test_files.items() if g != f)
        # helpers already unused before the cut are not this change's to remove
        dead = frozenset(_unused_helpers(before[f], others))
        while True:  # a helper can be the last user of another helper
            spans = [s for n, s in _unused_helpers(path.read_text(encoding="utf-8"), others).items() if n not in dead]
            if not spans:
                break
            _drop_lines(path, spans)
        test_files[f] = path.read_text(encoding="utf-8")
        mod = Path(f).stem
        imported = any(re.search(rf"\b(from|import) {mod}\b", s) for g, s in test_files.items() if g != f)
        if not re.search(r"^\s*(async )?def test|^class Test", test_files[f], re.M) and not imported:
            path.unlink()
            removed.append(f)
            del test_files[f]
    print(f"cut {len(gone)} tests: {sum(len(v) for v in per_file.values())} whole functions in {len(per_file)} "
          f"files, rows of {len(partial) - len(whole_tables)} tables; deleted {len(removed)} files; "
          f"{len(whole_tables)} partly cut tables kept whole")
    for fn in whole_tables:
        print("  partly cut, kept whole:", fn)


if __name__ == "__main__":
    main()
