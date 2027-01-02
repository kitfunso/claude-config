"""Shared helpers for prune-tests: run pytest with the plugin, read its log, guard worktrees."""
from __future__ import annotations

import hashlib
import json
import os
import signal
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

try:
    import psutil
except ImportError:  # shortcut: without psutil in the repo's venv there is no memory cap
    psutil = None

SCRIPTS = Path(__file__).resolve().parent
OMIT = "*test_*.py,*_test.py,*conftest.py,*/tests/*,*/site-packages/*,.venv/*"
# a planted bug can grow memory without end and starve the box; past the cap the run counts as timed out
MEM_CAP = float(os.environ.get("PRUNE_MEM_GB", "6")) * 2**30


@dataclass(frozen=True)
class Run:
    rc: int
    seconds: float
    timed_out: bool
    outcomes: dict = field(default_factory=dict)  # nodeid -> passed|failed|skipped
    durations: dict = field(default_factory=dict)  # nodeid -> seconds, all phases
    collect_errors: tuple = ()

    @property
    def failed(self) -> set:
        return {t for t, o in self.outcomes.items() if o == "failed"}


def read_json(path: str | Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path: str | Path, doc: dict) -> None:
    Path(path).write_text(json.dumps(doc, indent=1), encoding="utf-8")


def read_log(path: Path) -> tuple[dict, dict, tuple]:
    phases: dict = {}
    durations: dict = {}
    errors = []
    if not path.exists():
        return {}, durations, ()
    for line in path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row["when"] == "collect":
            errors.append(row["id"])
            continue
        tid = row["id"]
        durations[tid] = durations.get(tid, 0.0) + row["s"]
        phases.setdefault(tid, {})[row["when"]] = row["outcome"]
    outcomes = {tid: "failed" if "failed" in p.values() else p.get("call", p.get("setup", "passed"))
                for tid, p in phases.items()}
    return outcomes, durations, tuple(errors)


def run_pytest(python: str, repo: Path, args: list[str], *, timeout: float | None = None,
               stop_first: bool = False, coverage_file: Path | None = None) -> Run:
    """Run pytest in repo with the plugin loaded; node ids go through an @argfile."""
    with tempfile.TemporaryDirectory(prefix="prune-") as tmp:
        log = Path(tmp) / "log.jsonl"
        argfile = Path(tmp) / "args.txt"
        argfile.write_text("\n".join(args), encoding="utf-8")
        env = {**_env(repo), "PRUNE_LOG": str(log),
               "PYTHONPATH": os.pathsep.join(filter(None, [str(SCRIPTS), os.environ.get("PYTHONPATH")]))}
        head = [python, "-m"]
        if coverage_file:
            head += ["coverage", "run", f"--data-file={coverage_file}", "--source=.",
                     f"--omit={OMIT}", "-m"]
        cmd = head + ["pytest", "-q", "-p", "no:cacheprovider", "-p", "prune_plugin",
                      *(["-x"] if stop_first else []), *([f"@{argfile}"] if args else [])]
        start = time.monotonic()
        proc = subprocess.Popen(cmd, cwd=repo, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                start_new_session=os.name != "nt")
        rc, timed_out = _wait(proc, timeout)
        outcomes, durations, errors = read_log(log)
        return Run(rc, time.monotonic() - start, timed_out, outcomes, durations, errors)


def _wait(proc: subprocess.Popen, timeout: float | None, cap: float = MEM_CAP) -> tuple[int, bool]:
    """Wait for the run; past the timeout or with one process past the memory cap, kill it and say so."""
    end = time.monotonic() + timeout if timeout else None
    while True:
        try:
            return proc.wait(timeout=1), False
        except subprocess.TimeoutExpired:
            pass
        if (end and time.monotonic() > end) or _biggest_rss(proc) > cap:
            _kill_tree(proc)
            return -1, True


def _biggest_rss(proc: subprocess.Popen) -> int:
    if psutil is None:
        return 0
    try:
        root = psutil.Process(proc.pid)
        return max(p.memory_info().rss for p in [root, *root.children(recursive=True)])
    except (psutil.Error, OSError):  # the run ended, or the box is out of page file (WinError 1455): read next poll
        return 0


def _kill_tree(proc: subprocess.Popen) -> None:
    """A venv python.exe on Windows is a launcher; killing it alone can leave the real run going."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
    else:
        os.killpg(proc.pid, signal.SIGKILL)
    proc.wait()


def _env(repo: Path | None = None) -> dict:
    # "{worker}" in a value becomes a per-worktree tag, so parallel workers never share a test database
    tag = hashlib.sha1(str(Path(repo).resolve()).encode()).hexdigest()[:8] if repo else "main"
    env = {k: v.replace("{worker}", tag) for k, v in os.environ.items()}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.pop("VIRTUAL_ENV", None)
    return env


def collect_ids(python: str, repo: Path, args: list[str] = ()) -> list[str]:
    out = subprocess.run([python, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", *args],
                         cwd=repo, env=_env(repo), capture_output=True, text=True, encoding="utf-8", errors="replace")
    return [line.strip() for line in out.stdout.splitlines() if "::" in line]


def git(repo: Path, *args: str, check: bool = True) -> str:
    out = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                         encoding="utf-8", errors="replace")
    if check and out.returncode:
        raise RuntimeError(f"git {' '.join(args)} failed: {out.stderr.strip()}")
    return out.stdout


def require_scratch_worktree(repo: Path) -> None:
    """Mutation and replay rewrite files; refuse anything but a linked worktree."""
    common = Path(git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir").strip())
    own = Path(git(repo, "rev-parse", "--path-format=absolute", "--git-dir").strip())
    if common == own:
        raise SystemExit(f"{repo} is a main checkout; run on a `git worktree add` copy.")
    if git(repo, "status", "--porcelain", "--untracked-files=no").strip():
        raise SystemExit(f"{repo} has uncommitted changes to tracked files.")


def is_test_file(path: str) -> bool:
    p = Path(path)
    return (p.name.startswith("test_") or p.name.endswith("_test.py") or p.name == "conftest.py"
            or bool({"tests", "test"} & set(p.parts[:-1])))
