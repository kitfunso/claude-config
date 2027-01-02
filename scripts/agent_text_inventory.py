#!/usr/bin/env python3
"""Inventory every agent-facing text file and count how often agents really open it.

Usage: python agent_text_inventory.py [--days 90] [--out PATH]
Prints one JSON line per file, then one summary line. Writes the full table to --out.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from measure_context import CLAUDE_DIR, HOME, PROJECT_KEY, frontmatter, tokens  # noqa: E402

MEMORY_DIR = CLAUDE_DIR / "projects" / PROJECT_KEY / "memory"
ALWAYS = ("CLAUDE.md", "rules/*.md")
ON_DEMAND = ("docs/**/*.md", "voice/*.md", "agents/*.md", "dev-framework/**/*.md", "commands/*.md")
VENDORED_DIRS = ("gstack", "arcads-claude-code", "higgsfield-claude-skills", "media-use", "remotion-to-hyperframes")
VENDORED_PREFIXES = ("hyperframes",)
RELATIVE_TOOLS = ("Read", "Edit", "Write", "Glob", "Grep", "NotebookEdit")
PATH_RE = re.compile(r"\.claude[\\/]+((?:skills|docs|rules|agents|voice|dev-framework|commands|plugins)[\\/][^\s\"'`|;<>)]*|CLAUDE\.md)", re.I)
MEM_RE = re.compile(r"memory[\\/]+([A-Za-z0-9_.-]+\.md)")
PREFILTER = r'\.claude[\\/]+(skills|docs|rules|agents|voice|dev-framework|commands|plugins)|"name":"(Skill|Agent|Task)"|<command-name>|memory[\\/]+[A-Za-z0-9_-]+\.md|"cwd":"[^"]*\.claude(\\\\[^"]*)?"'


@dataclass
class Item:
    key: str
    path: str
    kind: str
    load: str
    owner: str
    bytes: int
    tokens: int
    listing_tokens: int = 0
    opens: int = 0
    sessions: int = 0
    last_open: str = ""
    session_ids: set[str] = field(default_factory=set, repr=False)


def rel(path: Path) -> str:
    return path.relative_to(CLAUDE_DIR).as_posix() if CLAUDE_DIR in path.parents else path.as_posix()


def skill_owner(skill_dir: Path, meta: dict[str, str]) -> str:
    if skill_dir.name in VENDORED_DIRS or skill_dir.name.startswith(VENDORED_PREFIXES) or "(gstack)" in meta.get("description", ""):
        return "vendored"
    if (skill_dir / ".git").exists():
        return "vendored"
    return "keith"


def add(items: dict[str, Item], key: str, path: Path, kind: str, load: str, owner: str, listing: int = 0) -> None:
    text = path.read_text(encoding="utf-8", errors="replace")
    items[key] = Item(key, rel(path), kind, load, owner, len(text.encode("utf-8")), tokens(text), listing)


def collect() -> dict[str, Item]:
    items: dict[str, Item] = {}
    add(items, "~/CLAUDE.md", HOME / "CLAUDE.md", "root", "always", "keith")
    for pattern in ALWAYS:
        for path in sorted(CLAUDE_DIR.glob(pattern)):
            add(items, rel(path), path, "rules" if "rules" in pattern else "root", "always", "keith")
    add(items, "memory/MEMORY.md", MEMORY_DIR / "MEMORY.md", "memory-index", "always", "keith")
    for path in sorted(MEMORY_DIR.glob("*.md")):
        if path.name != "MEMORY.md":
            add(items, f"memory/{path.name}", path, "memory", "on-demand", "keith")
    for pattern in ON_DEMAND:
        for path in sorted(CLAUDE_DIR.glob(pattern)):
            if {"trajectories", "scratch", "node_modules", ".git"} & set(path.parts):
                continue
            kind = pattern.split("/")[0]
            if kind == "agents":
                meta = frontmatter(path)
                listing = tokens(f"- {meta.get('name', path.stem)}: {meta.get('description', '')}")
                add(items, rel(path), path, "agent", "listing+on-demand", "keith", listing)
            else:
                add(items, rel(path), path, kind, "on-demand", "keith")
    for skill_md in sorted(CLAUDE_DIR.glob("skills/*/SKILL.md")):
        skill_dir = skill_md.parent
        meta = frontmatter(skill_md)
        owner = skill_owner(skill_dir, meta)
        hidden = meta.get("disable-model-invocation", "").lower() == "true"
        listing = 0 if hidden else tokens(f"- /{meta.get('name') or skill_dir.name}: {meta.get('description', '')}")
        load = "on-demand" if hidden else "listing+on-demand"
        add(items, f"skill:{skill_dir.name}", skill_md, "skill", load, owner, listing)
        extra = [p for p in skill_dir.rglob("*.md") if p != skill_md and "node_modules" not in p.parts and ".git" not in p.parts]
        if extra:
            text_bytes = sum(p.stat().st_size for p in extra)
            text_tokens = sum(tokens(p.read_text(encoding="utf-8", errors="replace")) for p in extra)
            items[f"skillref:{skill_dir.name}"] = Item(f"skillref:{skill_dir.name}", rel(skill_dir), "skill-refs",
                                                      "on-demand", owner, text_bytes, text_tokens)
    for hook in sorted((CLAUDE_DIR / "scripts" / "hooks").glob("*.*")):
        if hook.suffix in (".py", ".js", ".mjs", ".sh", ".ps1"):
            add(items, rel(hook), hook, "hook-code", "runs", "keith")
    return items


def key_for(raw: str) -> str | None:
    norm = raw.replace("\\", "/")
    match = PATH_RE.search(norm)
    if match:
        sub = re.sub(r"/+", "/", match.group(1))
        parts = sub.split("/")
        if parts[0].lower() == "skills" and len(parts) >= 2:
            return f"skill:{parts[1]}" if len(parts) >= 3 and parts[2] == "SKILL.md" else f"skillref:{parts[1]}"
        return sub
    mem = MEM_RE.search(norm)
    if mem and "/memory/" in norm:
        return "memory/MEMORY.md" if mem.group(1) == "MEMORY.md" else f"memory/{mem.group(1)}"
    return None


def relative_paths(name: str, inp: dict, cwd: str) -> list[str]:
    if name not in RELATIVE_TOOLS or not cwd:
        return []
    values = [str(inp.get(k) or "") for k in ("file_path", "path", "notebook_path")]
    return [f"{cwd}/{v}" for v in values if v and not re.match(r"^([A-Za-z]:|[\\/~])", v)]


def keys_in_tool(block: dict, cwd: str = "") -> list[str]:
    name, inp = block.get("name"), block.get("input") or {}
    if name == "Skill" and inp.get("skill"):
        return [f"skill:{str(inp['skill']).split(':')[-1]}"]
    if name in ("Agent", "Task") and inp.get("subagent_type"):
        return [f"agents/{inp['subagent_type']}.md"]
    parts = [str(inp.get(k, "")) for k in ("file_path", "path", "command", "pattern", "notebook_path")]
    raw = " ".join(parts + relative_paths(str(name), inp, cwd))
    found = {key_for(m.group(0)) for m in PATH_RE.finditer(raw.replace("\\", "/"))}
    found |= {key_for(m.group(0)) for m in re.finditer(r"[^\s\"']*memory[\\/]+[A-Za-z0-9_.-]+\.md", raw)}
    return [k for k in found if k]


def scan(items: dict[str, Item], since: datetime) -> dict[str, int]:
    root = CLAUDE_DIR / "projects"
    proc = subprocess.Popen(["rg", "-N", "--no-ignore", "--with-filename", "--glob", "*.jsonl", "-e", PREFILTER, str(root)],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace")
    stats = defaultdict(int)
    unknown: dict[str, int] = defaultdict(int)
    assert proc.stdout is not None
    for line in proc.stdout:
        fname, _, body = line.partition(".jsonl:")
        if not body.startswith("{"):
            continue
        try:
            row = json.loads(body)
        except ValueError:
            stats["bad_json"] += 1
            continue
        ts = row.get("timestamp", "")
        if not ts or datetime.fromisoformat(ts.replace("Z", "+00:00")) < since:
            continue
        session = row.get("sessionId") or Path(fname).name
        msg = row.get("message") or {}
        content = msg.get("content")
        keys: list[str] = []
        if row.get("type") == "user" and isinstance(content, str):
            keys += [f"skill:{m.split(':')[-1]}" for m in re.findall(r"<command-name>/?([\w:.-]+)</command-name>", content)]
        if row.get("type") == "assistant" and isinstance(content, list):
            for block in content:
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    keys += keys_in_tool(block, str(row.get("cwd") or ""))
        for key in keys:
            item = items.get(key)
            if item is None and key.startswith("skillref:"):
                item = items.get("skill:" + key.split(":", 1)[1])
            if item is None:
                unknown[key] += 1
                continue
            item.opens += 1
            item.session_ids.add(session)
            item.last_open = max(item.last_open, ts[:10])
            stats["opens"] += 1
    proc.wait()
    for item in items.values():
        item.sessions = len(item.session_ids)
    stats["unknown_keys"] = len(unknown)
    stats["top_unknown"] = sorted(unknown.items(), key=lambda kv: -kv[1])[:15]
    return dict(stats)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days", type=int, default=90)
    parser.add_argument("--out", type=Path, default=CLAUDE_DIR / "docs" / "agent-text-audit-2026-12-05" / "inventory.json")
    args = parser.parse_args(argv)
    since = datetime.now(timezone.utc) - timedelta(days=args.days)
    items = collect()
    stats = scan(items, since)
    rows = [{k: v for k, v in asdict(i).items() if k != "session_ids"} for i in items.values()]
    for row in rows:
        print(json.dumps(row))
    summary = {"files": len(rows), "days": args.days, "since": since.date().isoformat(), **stats}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({"summary": summary, "rows": rows}, indent=1), encoding="utf-8")
    print(json.dumps({"summary": summary, "out": str(args.out)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
