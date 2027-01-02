"""Turn each site's 12 s clip into a 5-frame film strip and build labelled contact sheets.

Usage: python -I frames.py <cap folder> <sites.json> [more site lists]. Needs ffmpeg on PATH. Sheets go to <cap>/../sheets/.
"""
import json
import pathlib
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

TIMES = [1.0, 3.5, 6.0, 8.5, 11.5]


def font() -> ImageFont.ImageFont:
    for f in ("C:/Windows/Fonts/segoeuib.ttf", "/System/Library/Fonts/Helvetica.ttc", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        if pathlib.Path(f).exists():
            return ImageFont.truetype(f, 22)
    return ImageFont.load_default()


def strip(cap: pathlib.Path, slug: str) -> bool:
    vids = sorted((cap / f"vid-{slug}").glob("*.webm"))
    if not vids:
        return False
    frames = []
    for i, t in enumerate(TIMES):
        out = cap / f"_f{i}.jpg"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(t), "-i", str(vids[-1]), "-frames:v", "1", "-vf", "scale=384:240", str(out)], check=False)
        if out.exists():
            frames.append(Image.open(out).convert("RGB"))
            out.unlink()
    if not frames:
        return False
    s = Image.new("RGB", (384 * len(frames) + 4 * (len(frames) - 1), 240), (20, 20, 22))
    for i, f in enumerate(frames):
        s.paste(f, (i * 388, 0))
    s.save(cap / f"{slug}-strip.jpg", quality=72)
    return True


def sheet(cap: pathlib.Path, slugs: list[str], kind: str, name: str, cols: int, w: int, h: int) -> None:
    pad, lab, fnt = 10, 30, font()
    rows = (len(slugs) + cols - 1) // cols
    im = Image.new("RGB", (cols * (w + pad) + pad, rows * (h + lab + pad) + pad), (21, 21, 23))
    d = ImageDraw.Draw(im)
    for i, s in enumerate(slugs):
        x, y = pad + (i % cols) * (w + pad), pad + (i // cols) * (h + lab + pad)
        d.text((x, y), s, fill=(235, 235, 235), font=fnt)
        p = cap / f"{s}-{kind}.jpg"
        if p.exists():
            t = Image.open(p).convert("RGB")
            t = t.resize((w, int(t.height * w / t.width)))
            im.paste(t.crop((0, 0, w, h)), (x, y + lab))
    im.save(cap.parent / "sheets" / name, quality=78)


if __name__ == "__main__":
    cap = pathlib.Path(sys.argv[1]).resolve()
    slugs = [s for f in sys.argv[2:] for s, _ in json.load(open(f, encoding="utf-8"))]
    (cap.parent / "sheets").mkdir(exist_ok=True)
    made = [s for s in slugs if strip(cap, s)]
    print(json.dumps({"strips": len(made), "of": len(slugs), "missing": [s for s in slugs if s not in made]}))
    for k in range(0, len(slugs), 12):
        part = slugs[k:k + 12]
        sheet(cap, part, "hero-d", f"desk-{k // 12 + 1:02d}.jpg", 3, 480, 300)
        sheet(cap, part, "hero-m", f"phone-{k // 12 + 1:02d}.jpg", 6, 195, 422)
