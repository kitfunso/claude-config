"""Fail any same-style mockup pair that reads as one site. Usage: python distinct.py <manifest.json> [--baseline "<glob>"] [--colour-only]

Prints one JSON line per pair and a summary line; exit 1 when a pair fails. Writes <root>/qa/distinct.json for gallery.py.
A pair passes when it differs on MIN_AXES declared axes AND its first screens differ in layout AND in colour or brightness.
--colour-only is for colourways of one page, which share layout by design: only the colour-or-brightness test applies.
"""
import argparse
import glob
import itertools
import json
import pathlib
import sys

import numpy as np
from PIL import Image, ImageFilter

AXES = ("tone", "palette", "type", "layout", "input", "tech", "motion", "density")
MIN_AXES = 5          # of the 8 declared axes
MAX_STRUCTURE = 0.5   # blurred edge-map correlation; above it the two first screens share a layout
MAX_PALETTE = 0.5     # colour-histogram overlap, 0 to 1; above it they share a palette...
MIN_LUMA_GAP = 40     # ...unless mean brightness differs by this much on 0 to 255


def shot(root: pathlib.Path, slug: str, kind: str) -> Image.Image | None:
    p = root / slug / f"hero-{kind}.png"
    return Image.open(p).convert("RGB") if p.exists() else None


def edge_map(im: Image.Image, size: tuple[int, int]) -> np.ndarray:
    g = im.convert("L").resize(size, Image.LANCZOS).filter(ImageFilter.FIND_EDGES).filter(ImageFilter.GaussianBlur(2))
    return np.asarray(g, dtype=float).ravel()


def structure(a: Image.Image, b: Image.Image) -> float:
    size = (96, 60) if a.width > a.height else (40, 86)
    ea, eb = edge_map(a, size), edge_map(b, size)
    if ea.std() == 0 or eb.std() == 0:
        return 0.0
    return float(np.corrcoef(ea, eb)[0, 1])


def hist(im: Image.Image) -> np.ndarray:
    q = (np.asarray(im.resize((160, 100)), dtype=np.int32) // 32).reshape(-1, 3)
    h = np.bincount(q[:, 0] * 64 + q[:, 1] * 8 + q[:, 2], minlength=512).astype(float)
    return h / h.sum()


def palette(a: Image.Image, b: Image.Image) -> float:
    return float(np.minimum(hist(a), hist(b)).sum())


def luma(im: Image.Image) -> float:
    return float(np.asarray(im.convert("L"), dtype=float).mean())


def measure(a: Image.Image, b: Image.Image) -> dict:
    return {"structure": round(structure(a, b), 3), "palette": round(palette(a, b), 3), "luma_gap": round(abs(luma(a) - luma(b)), 1)}


def compare(root: pathlib.Path, style: str, x: dict, y: dict, axes_only: bool = False, colour_only: bool = False) -> dict:
    shared = [k for k in AXES if str(x.get("axes", {}).get(k, "")).lower() == str(y.get("axes", {}).get(k, "")).lower()]
    row = {"style": style, "a": x["slug"], "b": y["slug"], "axes_diff": len(AXES) - len(shared), "shared_axes": shared}
    if colour_only:
        row["mode"] = "colour"
    worst = {"structure": -1.0, "palette": -1.0, "luma_gap": 999.0}
    missing = []
    for kind in ("desktop", "mobile") if not axes_only else ():
        a, b = shot(root, x["slug"], kind), shot(root, y["slug"], kind)
        if a is None or b is None:
            missing.append(kind)
            continue
        m = measure(a, b)
        row[kind] = m
        worst = {"structure": max(worst["structure"], m["structure"]), "palette": max(worst["palette"], m["palette"]), "luma_gap": min(worst["luma_gap"], m["luma_gap"])}
    why = []
    if row["axes_diff"] < MIN_AXES and not colour_only:
        why.append(f"differs on {row['axes_diff']} of {len(AXES)} axes, needs {MIN_AXES}; shared: {', '.join(shared)}")
    if axes_only:
        pass
    elif missing:
        why.append(f"no hero-{'/'.join(missing)}.png for one of the pair; run the shot tool first")
    else:
        if worst["structure"] > MAX_STRUCTURE and not colour_only:
            why.append(f"same layout: edge correlation {worst['structure']} over {MAX_STRUCTURE}")
        if worst["palette"] > MAX_PALETTE and worst["luma_gap"] < MIN_LUMA_GAP:
            why.append(f"same colours: overlap {worst['palette']} over {MAX_PALETTE} with a brightness gap of only {worst['luma_gap']}")
    row.update(worst=worst, ok=not why, why=why)
    return row


def nearest_baseline(root: pathlib.Path, slug: str, baseline: list[str]) -> dict | None:
    a = shot(root, slug, "desktop")
    if a is None or not baseline:
        return None
    best = None
    for f in baseline:
        m = measure(a, Image.open(f).convert("RGB"))
        score = m["structure"] + m["palette"]
        if best is None or score > best["score"]:
            best = {"page": pathlib.Path(f).parent.name, "score": round(score, 3), **m}
    return best


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("manifest")
    ap.add_argument("--baseline", default="", help="glob of hero-desktop.png from an earlier round; reports each mockup's closest earlier page")
    ap.add_argument("--axes-only", action="store_true", help="check the declared axes before any page exists")
    ap.add_argument("--colour-only", action="store_true", help="colourways of one page: skip the axes and layout tests")
    args = ap.parse_args()
    mpath = pathlib.Path(args.manifest).resolve()
    man = json.loads(mpath.read_text(encoding="utf-8"))
    root = (mpath.parent / man.get("root", ".")).resolve()
    baseline = sorted(glob.glob(args.baseline)) if args.baseline else []
    rows, near = [], {}
    for st in man["styles"]:
        for x, y in itertools.combinations(st["mockups"], 2):
            r = compare(root, st["key"], x, y, args.axes_only, args.colour_only)
            rows.append(r)
            print(json.dumps(r))
        for m in st["mockups"]:
            nb = nearest_baseline(root, m["slug"], baseline)
            if nb:
                near[m["slug"]] = nb
                print(json.dumps({"slug": m["slug"], "closest_earlier": nb}))
    bad = [f"{r['a']} vs {r['b']}" for r in rows if not r["ok"]]
    if args.axes_only:
        print(json.dumps({"pairs": len(rows), "failed": bad, "ok": not bad, "mode": "axes only"}))
        return 1 if bad else 0
    (root / "qa").mkdir(exist_ok=True)
    (root / "qa" / "distinct.json").write_text(json.dumps({"pairs": rows, "closest_earlier": near,
        "rule": {"mode": "colour" if args.colour_only else "full", "min_axes": MIN_AXES, "max_structure": MAX_STRUCTURE, "max_palette": MAX_PALETTE, "min_luma_gap": MIN_LUMA_GAP}}, indent=1), encoding="utf-8")
    print(json.dumps({"pairs": len(rows), "failed": bad, "ok": not bad}))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
