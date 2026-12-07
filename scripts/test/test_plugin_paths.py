from __future__ import annotations

import json
import os
from pathlib import Path

CLAUDE = Path(__file__).resolve().parents[2]
INSTALLED = CLAUDE / "plugins" / "installed_plugins.json"


def literal(path: str | Path) -> Path:
    return Path(os.path.normcase(os.path.abspath(path)))


def paths_outside(data: dict, root: Path) -> list[str]:
    return [f"{name}: {entry['installPath']}" for name, entries in data.get("plugins", {}).items()
            for entry in entries
            if entry.get("installPath") and not literal(entry["installPath"]).is_relative_to(literal(root))]


def test_live_plugins_load_from_this_config_dir() -> None:
    if not INSTALLED.exists():
        return
    bad = paths_outside(json.loads(INSTALLED.read_text(encoding="utf-8")), CLAUDE)
    assert not bad, (f"installPath outside {CLAUDE}: reading plugin files there loads that folder's CLAUDE.md "
                     f"as nested memory. Point each at {CLAUDE / 'plugins'}: {bad}")


def test_a_path_in_another_config_dir_is_caught() -> None:
    alt = str(CLAUDE.parent / ".claude-alt" / "plugins" / "cache" / "x" / "1.0.0")
    ok = str(CLAUDE / "plugins" / "cache" / "y" / "1.0.0")
    data = {"plugins": {"x@m": [{"installPath": alt}], "y@m": [{"installPath": ok}]}}
    assert paths_outside(data, CLAUDE) == [f"x@m: {alt}"]
