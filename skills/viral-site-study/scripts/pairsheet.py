"""One image per round with a row per style: each mockup's desktop and phone first screens side by side, for the by-eye pair check.

Usage: python -I pairsheet.py <manifest.json> -> <root>/qa/pairs.jpg
"""
import json
import pathlib
import sys

from PIL import Image, ImageDraw, ImageFont

DW, DH, MW, MH, LAB, PAD = 560, 350, 162, 350, 26, 10


def font() -> ImageFont.ImageFont:
    for f in ("C:/Windows/Fonts/segoeuib.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        if pathlib.Path(f).exists():
            return ImageFont.truetype(f, 18)
    return ImageFont.load_default()


def paste(im: Image.Image, p: pathlib.Path, box: tuple[int, int, int, int]) -> None:
    x, y, w, h = box
    if not p.exists():
        return
    t = Image.open(p).convert("RGB")
    t = t.resize((w, int(t.height * w / t.width)))
    im.paste(t.crop((0, 0, w, h)), (x, y))


def main() -> None:
    mpath = pathlib.Path(sys.argv[1]).resolve()
    man = json.loads(mpath.read_text(encoding="utf-8"))
    root = (mpath.parent / man.get("root", ".")).resolve()
    per = max(len(s["mockups"]) for s in man["styles"])
    cell = DW + MW + PAD
    im = Image.new("RGB", (PAD + per * (cell + PAD), PAD + len(man["styles"]) * (DH + LAB + PAD)), (24, 24, 27))
    d, f = ImageDraw.Draw(im), font()
    for r, st in enumerate(man["styles"]):
        y = PAD + r * (DH + LAB + PAD)
        for c, m in enumerate(st["mockups"]):
            x = PAD + c * (cell + PAD)
            d.text((x, y), f"{st['key']}: {m['label']} ({m.get('interest', '')})", fill=(235, 235, 235), font=f)
            paste(im, root / m["slug"] / "hero-desktop.png", (x, y + LAB, DW, DH))
            paste(im, root / m["slug"] / "hero-mobile.png", (x + DW + PAD, y + LAB, MW, MH))
    (root / "qa").mkdir(exist_ok=True)
    out = root / "qa" / "pairs.jpg"
    im.save(out, quality=80)
    print(json.dumps({"out": str(out), "size": im.size}))


if __name__ == "__main__":
    main()
