#!/usr/bin/env python3
"""Render the agent-text inventory and claim classes as one local HTML page.

Usage: python agent_text_report.py [--dir PATH]
Reads inventory.json and, when present, claims.json from --dir; writes report.html there.
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path

DEFAULT_DIR = Path.home() / ".claude" / "docs" / "agent-text-audit-2026-12-05"
STYLE = """body{font:14px/1.45 system-ui,sans-serif;margin:24px;color:#1c1b19;max-width:1200px}
h1{font-size:20px}h2{font-size:16px;margin-top:28px}table{border-collapse:collapse;width:100%;font-size:12.5px}
th,td{padding:4px 8px;border-bottom:1px solid #eee;text-align:left;vertical-align:top}th{cursor:pointer;background:#faf8f3;position:sticky;top:0}
td.n{text-align:right;font-variant-numeric:tabular-nums}.zero{color:#b42318;font-weight:600}.tabs button{margin-right:6px;padding:6px 10px}
.kpi{display:flex;gap:18px;flex-wrap:wrap}.kpi div{background:#faf8f3;padding:10px 14px;border-radius:8px}.kpi b{display:block;font-size:18px}
input{padding:5px 8px;width:260px;margin:8px 0}"""
SCRIPT = """function sortBy(th){const t=th.closest('table'),i=[...th.parentNode.children].indexOf(th),b=t.tBodies[0];
const asc=th.dataset.asc!=='1';th.dataset.asc=asc?'1':'0';const rows=[...b.rows];
rows.sort((x,y)=>{const a=x.cells[i].dataset.v??x.cells[i].textContent,c=y.cells[i].dataset.v??y.cells[i].textContent;
const na=parseFloat(a),nc=parseFloat(c);const r=(!isNaN(na)&&!isNaN(nc))?na-nc:a.localeCompare(c);return asc?r:-r});rows.forEach(r=>b.appendChild(r))}
function show(id){document.querySelectorAll('section').forEach(s=>s.hidden=s.id!==id)}
function filt(inp){const q=inp.value.toLowerCase();inp.nextElementSibling.querySelectorAll('tbody tr').forEach(r=>r.hidden=!r.textContent.toLowerCase().includes(q))}"""


def cell(value: object) -> str:
    if isinstance(value, (int, float)):
        cls = "n zero" if value == 0 else "n"
        return f'<td class="{cls}" data-v="{value}">{value:,}</td>'
    return f"<td>{html.escape(str(value if value is not None else ''))}</td>"


def table(rows: list[dict], cols: list[str]) -> str:
    head = "".join(f'<th onclick="sortBy(this)">{html.escape(c)}</th>' for c in cols)
    body = "".join("<tr>" + "".join(cell(r.get(c)) for c in cols) + "</tr>" for r in rows)
    return f'<input placeholder="filter" oninput="filt(this)"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'


def kpis(rows: list[dict]) -> str:
    always = sum(r["tokens"] for r in rows if r["load"] == "always")
    listing = sum(r["listing_tokens"] for r in rows)
    skills = [r for r in rows if r["kind"] == "skill"]
    unused = sum(1 for r in skills if r["sessions"] == 0)
    tiles = [("always-loaded tokens", f"{always:,}"), ("listing tokens", f"{listing:,}"),
             ("skills unused 90d", f"{unused} of {len(skills)}"), ("files", f"{len(rows):,}")]
    return '<div class="kpi">' + "".join(f"<div><b>{v}</b>{k}</div>" for k, v in tiles) + "</div>"


def render(folder: Path) -> Path:
    inv = json.loads((folder / "inventory.json").read_text(encoding="utf-8"))
    rows = [r for r in inv["rows"] if r["kind"] != "hook-code"]
    claims_path = folder / "claims.json"
    claims = json.loads(claims_path.read_text(encoding="utf-8"))["rows"] if claims_path.exists() else []
    never = [r for r in rows if r["sessions"] == 0 and r["load"] != "always"]
    file_cols = ["key", "kind", "load", "owner", "bytes", "tokens", "listing_tokens", "sessions", "opens", "last_open"]
    claim_cols = ["id", "file", "line_start", "section", "claim", "class", "evidence", "box", "proposed_check", "fp_risk",
                  "duplicate_of", "contradicts", "stale_ref"]
    s = inv["summary"]
    parts = [f"<h1>Agent-facing text in ~/.claude</h1><p>Opens counted from transcripts since {s['since']} "
             f"({s['days']} days, {s['opens']:,} opens). A file in the system prompt is loaded, not opened.</p>",
             kpis(inv["rows"]),
             '<p class="tabs"><button onclick="show(\'files\')">Files</button><button onclick="show(\'never\')">No observed opens</button>'
             '<button onclick="show(\'claims\')">Claims</button></p>',
             f'<section id="files"><h2>Every file ({len(rows)})</h2>{table(rows, file_cols)}</section>',
             f'<section id="never" hidden><h2>No observed opens in {s["days"]} days ({len(never)})</h2>'
             f'<p>Zero observed opens is not proof of no use. Loads by the system prompt are not counted.</p>'
             f'{table(never, file_cols)}</section>',
             f'<section id="claims" hidden><h2>Always-loaded claims ({len(claims)})</h2>'
             + (table(claims, claim_cols) if claims else "<p>claims.json not written yet.</p>") + "</section>"]
    out = folder / "report.html"
    out.write_text(f"<!doctype html><meta charset=utf-8><title>Agent text audit</title><style>{STYLE}</style>"
                   f"<script>{SCRIPT}</script>{''.join(parts)}", encoding="utf-8")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", type=Path, default=DEFAULT_DIR)
    args = parser.parse_args(argv)
    out = render(args.dir)
    print(json.dumps({"report": str(out)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
