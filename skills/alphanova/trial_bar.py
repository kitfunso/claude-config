"""Trial-adjusted upload bar (bookmark proof Q3, 13 Dec 2026): a local read must beat the best of N tries, not one try.
x read: python -I trial_bar.py --since 2026-12-01 --x 0.0206 [--se 0.0082] [--n 76]
search: python -I trial_bar.py --since 2026-12-01 --spa research/s2/logs/s2c2_183_spa_novel.json
Exit 0 = PASS, 1 = FAIL. A package fit with only an in-sample read has no honest statistic and is outside this bar."""
import argparse
import datetime as dt
import glob
import json
import os
import re
import statistics
import sys
from statistics import NormalDist

UTC = dt.timezone.utc


def trials(root: str, since: dt.datetime) -> int:
    paths = glob.glob(f"{root}/research/s2/families*/**/*.py", recursive=True) + glob.glob(f"{root}/submissions/s2c2_*.py")
    return sum(dt.datetime.fromtimestamp(os.stat(p).st_birthtime, UTC) >= since for p in paths)


def median_se(root: str) -> float:
    board = open(f"{root}/research/SCOREBOARD.md", encoding="utf-8").read()
    return statistics.median(float(m[1]) for m in re.finditer(r"x [+-]?0\.\d+ \(se (0\.\d+)", board))


def x_verdict(x: float, se: float, n: int) -> tuple[bool, str]:
    t, t_star = x / se, NormalDist().inv_cdf(1 - 0.05 / max(n, 1))
    return t >= t_star, f"x {x:+.4f} se {se:.4f} t {t:.2f} vs Bonferroni t* {t_star:.2f} over N={n} tries"


def spa_verdict(spa: dict) -> tuple[bool, str]:
    p = spa["spa"]["consistent"]
    return p <= 0.05, f"search SPA p {p} over {spa.get('n_models', '?')} books (bar 0.05)"


def self_test() -> None:
    assert not x_verdict(0.0206, 0.0082, 76)[0]  # g53blend, S2C2: server +0.0017
    assert x_verdict(0.0300, 0.0082, 76)[0]
    assert not spa_verdict({"spa": {"consistent": 0.0915}, "n_models": 133})[0]  # fundcrowd search: server -0.0143
    assert spa_verdict({"spa": {"consistent": 0.04}})[0]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default="C:/Users/skf_s/alphanova")
    ap.add_argument("--since", help="cycle start, YYYY-MM-DD (UTC); candidate files born since then count as tries")
    ap.add_argument("--x", type=float, help="the upload's local selection read")
    ap.add_argument("--se", type=float, help="its standard error; default the median se logged on SCOREBOARD")
    ap.add_argument("--n", type=int, help="tries, when the file count is not the right ledger")
    ap.add_argument("--spa", help="Hansen SPA json of the declared search that picked the file")
    ap.add_argument("--self-check", action="store_true")
    a = ap.parse_args()
    self_test()
    if a.self_check:
        print("self-check ok")
        return 0
    if a.spa:
        ok, how = spa_verdict(json.load(open(os.path.join(a.root, a.spa), encoding="utf-8")))
    elif a.x is not None and (a.since or a.n):
        n = a.n or trials(a.root, dt.datetime.fromisoformat(a.since).replace(tzinfo=UTC))
        ok, how = x_verdict(a.x, a.se or median_se(a.root), n)
    else:
        ap.error("give --spa, or --x with --since or --n")
    print(f"trial bar: {'PASS' if ok else 'FAIL'}: {how}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
