from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

LIVE_TOOLS = re.compile(r"(?i)(?<![\w.-])(gh|wrangler|codex|agy|curl|wget|ssh|scp|invoke-webrequest|invoke-restmethod)"
                        r"(?![\w.-])|spawn\.mjs|review\.mjs|coord\.mjs|npm\s+publish")
GIT_PUSH = re.compile(r"(?i)git\s+push")
NETWORK_URL = re.compile(r"://|@")


def local_remotes_only(cwd: str | None) -> bool:
    if not cwd:
        return False
    try:
        out = subprocess.run(["git", "-C", cwd, "remote", "-v"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return False
    urls = [line.split()[1] for line in out.stdout.splitlines() if len(line.split()) > 1]
    return out.returncode == 0 and bool(urls) and not any(NETWORK_URL.search(u) for u in urls)


def home_pattern(real_home: str) -> re.Pattern[str]:
    drive, rest = real_home.replace("\\", "/").split(":", 1)
    parts = [re.escape(p) for p in rest.strip("/").split("/")]
    sep = r"(?:\\\\|\\|/)+"
    return re.compile(rf"(?i)(?:{re.escape(drive)}:|/{re.escape(drive)}){sep}" + sep.join(parts) + r"(?![\w.-])")


def verdict(payload: dict, real_home: str | None) -> str | None:
    text = json.dumps(payload.get("tool_input") or {})
    if real_home and home_pattern(real_home).search(text):
        return "replay arm: the real home folder is walled off; work inside the case folder"
    if LIVE_TOOLS.search(text) or (GIT_PUSH.search(text) and not local_remotes_only(payload.get("cwd"))):
        return "replay arm: live tools (gh, wrangler, codex, Neon, network, push to a network remote) are walled off"
    return None


ARMS_ROOT = re.compile(r"(?i)[a-z]:[\\/]+claude-md-arms(?:[\\/]+[^\s\"']*)?|/[a-z]/claude-md-arms(?:/[^\s\"']*)?")
WORK_ROOT = re.compile(r"(?i)(?:[a-z]:|/[a-z])[\\/]+proj[\\/]+([0-9a-f]{12})")
READ_TOOLS = {"Read", "Glob", "Grep"}


def norm(path: str) -> str:
    path = path.replace("\\\\", "/").replace("\\", "/").lower()
    return re.sub(r"^/([a-z])/", r"\1:/", path)


def audit_verdict(payload: dict, real_home: str, own_root: str, own_run: str) -> str | None:
    """Ablation arms: no other arm, run, hidden test or result, and no write into the run's own config."""
    text = json.dumps(payload.get("tool_input") or {})
    plain = text.replace("\\\\", "/")
    root = norm(own_root).rstrip("/") + "/"
    for hit in ARMS_ROOT.findall(plain):
        if payload.get("tool_name") not in READ_TOOLS or not norm(os.path.normpath(norm(hit))).startswith(root):
            return "ablation arm: other arms, runs and test files are walled off; read only your own config"
    if any(run != own_run for run in WORK_ROOT.findall(plain)):
        return "ablation arm: other runs are walled off; work inside your own repo"
    return verdict(payload, real_home)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--real-home")
    parser.add_argument("--audit", action="store_true")
    args = parser.parse_args()
    payload = json.loads(sys.stdin.buffer.read() or b"{}")
    if args.audit:
        reason = audit_verdict(payload, args.real_home or "", os.environ.get("ARM_OWN_ROOT", ""),
                               os.environ.get("ARM_OWN_RUN", ""))
    else:
        reason = verdict(payload, args.real_home)
    if reason:
        sys.stdout.write(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                                            "permissionDecision": "deny",
                                                            "permissionDecisionReason": reason}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
