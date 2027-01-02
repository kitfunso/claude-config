"""Build <research>/viral-site-study.html from template.html: counts from cap/*.json, inline thumbnails, a gallery from notes.py GROUPS.

Usage: python -I build_report.py <research folder> [--exclude slug,slug]
Template tokens: {{N}} {{THREE}} {{THREE_LO}} {{THREE_HI}} {{CANVAS}} {{NEXT}} {{INTER}} {{WORDS_MED}} {{WORDS_N}} {{LENIS}} {{GSAP}} {{WP}} {{FRAMER}} {{ASTRO}} {{VIDEO}},
[[hero:slug]] [[big:slug]] [[phone:slug]] [[strip:slug]] [[sheet:file.jpg|alt]] [[GALLERY]]. Fails if any token is left.
"""
import argparse
import base64
import glob
import io
import json
import os
import re
import statistics
import sys

from PIL import Image

INTER = re.compile(r"_*Inter(_[0-9a-f]+| ?var| ?Variable| ?Display.*)?( Fallback)?")


def data_uri(path: str, width: int, crop_h: int | None = None, q: int = 66) -> str:
    if not os.path.exists(path):
        return ""
    im = Image.open(path).convert("RGB")
    im = im.resize((width, max(1, int(im.height * width / im.width))))
    if crop_h:
        im = im.crop((0, 0, width, min(crop_h, im.height)))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=q)
    return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()


def img(cap: str, kind: str, slug: str) -> str:
    spec = {
        "hero": (f"{slug}-hero-d.jpg", 520, 325, f"{slug} first screen at 1440 by 900"),
        "big": (f"{slug}-hero-d.jpg", 960, 600, f"{slug} first screen at 1440 by 900"),
        "phone": (f"{slug}-hero-m.jpg", 200, 433, f"{slug} first screen on a phone"),
        "strip": (f"{slug}-strip.jpg", 1200, None, f"{slug}: five frames from a 12 second clip"),
    }[kind]
    src = data_uri(os.path.join(cap, spec[0]), spec[1], spec[2])
    if not src:
        return f'<div class="noimg">no {kind} capture for {slug}</div>'
    return f'<img class="{kind}" src="{src}" alt="{spec[3]}" loading="lazy">'


def counts(cap: str, exclude: set[str]) -> dict:
    rows = []
    for f in sorted(glob.glob(os.path.join(cap, "*.json"))):
        r = json.load(open(f, encoding="utf-8"))
        if r.get("slug") in exclude or (r.get("error") and not r.get("fonts") and not r.get("h1Font")):
            continue
        rows.append(r)
    three = sorted(int(r["three"]) for r in rows if str(r.get("three", "")).isdigit()) or [0]
    words = [r["words"] for r in rows if "words" in r] or [0]
    gen = [r.get("generator", "") for r in rows]
    return {
        "N": len(rows), "THREE": sum(1 for r in rows if r.get("three")), "THREE_LO": three[0], "THREE_HI": three[-1],
        "CANVAS": sum(1 for r in rows if r.get("canvases")), "NEXT": sum(1 for r in rows if r.get("next")),
        "INTER": sum(1 for r in rows if any(INTER.fullmatch(f) for f in (r.get("fonts") or []))),
        "WORDS_MED": int(statistics.median(words)), "WORDS_N": len(words),
        "LENIS": sum(1 for r in rows if r.get("lenis")), "GSAP": sum(1 for r in rows if r.get("gsap")),
        "WP": sum(1 for g in gen if g.startswith("WordPress")), "FRAMER": sum(1 for g in gen if g.startswith("Framer")),
        "ASTRO": sum(1 for g in gen if g.startswith("Astro")), "VIDEO": sum(1 for r in rows if r.get("videos")),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("research")
    ap.add_argument("--exclude", default="")
    a = ap.parse_args()
    r = os.path.abspath(a.research)
    cap = os.path.join(r, "cap")
    sys.path.insert(0, r)
    from notes import GROUPS  # noqa: E402
    html = open(os.path.join(r, "template.html"), encoding="utf-8").read()
    c = counts(cap, {s for s in a.exclude.split(",") if s})
    html = re.sub(r"\{\{([A-Z_]+)\}\}", lambda m: str(c[m.group(1)]) if m.group(1) in c else m.group(0), html)
    gal = []
    for key, title, sites in GROUPS:
        gal.append(f'<h3 class="grp" id="g-{key}">{title} <span>{len(sites)}</span></h3><div class="grid">')
        gal += [f"<figure>{img(cap, 'hero', s)}<figcaption><b>{s}</b> {note}</figcaption></figure>" for s, note in sites]
        gal.append("</div>")
    html = html.replace("[[GALLERY]]", "\n".join(gal))
    html = re.sub(r"\[\[(hero|big|phone|strip):([a-z0-9-]+)\]\]", lambda m: img(cap, m.group(1), m.group(2)), html)
    html = re.sub(r"\[\[sheet:([a-z0-9-]+\.jpg)\|([^\]]+)\]\]",
                  lambda m: f'<img class="sheet" src="{data_uri(os.path.join(r, "sheets", m.group(1)), 1100, q=70)}" alt="{m.group(2)}" loading="lazy">', html)
    left = re.findall(r"\{\{[A-Z_]+\}\}|\[\[[^\]]+\]\]", html)
    if left:
        sys.exit(f"Tokens left in the template, fix their names or the data: {left[:10]}")
    out = os.path.join(r, "viral-site-study.html")
    open(out, "w", encoding="utf-8").write(html)
    print(json.dumps({"out": out, "kb": os.path.getsize(out) // 1024, **c}))


if __name__ == "__main__":
    main()
