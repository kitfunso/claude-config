"""Pack a mockup round into one offline viewer: each style's mockups side by side with the distinct.py verdict, then a tab per page.

Usage: python gallery.py <manifest.json> [--slop <slopcheck.py>]
Reads <root>/<slug>/index.html and hero-desktop.png / hero-mobile.png, and <root>/qa/distinct.json when present. Writes <root>/gallery.html.
"""
import argparse
import base64
import html
import io
import json
import pathlib
import re
import subprocess
import sys

from PIL import Image

SRC = re.compile(r'(src|href)="([^"#:]+\.(?:png|jpe?g|webp|svg))"', re.I)
JS = re.compile(r'<script src="([^"#:]+\.js)"></script>', re.I)


def jpeg_uri(f: pathlib.Path, size: int) -> str:
    im = Image.open(f).convert("RGB")
    im.thumbnail((size, size))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=78)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def inline(page: pathlib.Path, text: str) -> str:
    # srcdoc frames have no folder, so local images ride along as data URIs and local scripts inline.
    def js(m: re.Match) -> str:
        f = (page.parent / m.group(1)).resolve()
        return f"<script>{f.read_text(encoding='utf-8')}</script>" if f.exists() else m.group(0)

    def sub(m: re.Match) -> str:
        f = (page.parent / m.group(2)).resolve()
        if not f.exists():
            return m.group(0)
        if f.suffix.lower() == ".svg":
            return f'{m.group(1)}="data:image/svg+xml;base64,{base64.b64encode(f.read_bytes()).decode()}"'
        return f'{m.group(1)}="{jpeg_uri(f, 1600)}"'
    return SRC.sub(sub, JS.sub(js, text))


def slop(check: str, page: pathlib.Path) -> str:
    if not check:
        return ""
    out = subprocess.run([sys.executable, "-I", check, str(page)], capture_output=True, text=True).stdout.strip()
    return out.splitlines()[-1] if out else "no output"


def verdict(pairs: list[dict], a: str, b: str) -> str:
    for r in pairs:
        if {r["a"], r["b"]} == {a, b}:
            w = r.get("worst", {})
            head = "Distinct" if r["ok"] else "TOO CLOSE"
            detail = f"differs on {r['axes_diff']} of 8 axes, layout match {w.get('structure')}, colour overlap {w.get('palette')}, brightness gap {w.get('luma_gap')}"
            if r.get("mode") == "colour":
                detail = f"{a} vs {b}: colour overlap {w.get('palette')}, brightness gap {w.get('luma_gap')}"
            return f'<p class="v {"ok" if r["ok"] else "bad"}"><b>{head}</b> {html.escape(detail)}{"<br>" + html.escape("; ".join(r["why"])) if r["why"] else ""}</p>'
    return '<p class="v">No pair check yet. Run distinct.py.</p>'


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("manifest")
    ap.add_argument("--slop", default="")
    args = ap.parse_args()
    mpath = pathlib.Path(args.manifest).resolve()
    man = json.loads(mpath.read_text(encoding="utf-8"))
    root = (mpath.parent / man.get("root", ".")).resolve()
    dj = root / "qa" / "distinct.json"
    pairs = json.loads(dj.read_text(encoding="utf-8"))["pairs"] if dj.exists() else []
    tabs = ['<button role="tab" aria-selected="true" data-i="o">Overview</button>']
    groups, frames, i = [], [], 0
    for st in man["styles"]:
        cards = []
        for m in st["mockups"]:
            page = root / m["slug"] / "index.html"
            if not page.exists():
                cards.append(f'<div class="card miss"><span>{html.escape(m["label"])}: not built</span></div>')
                continue
            line = slop(args.slop, page)
            src = html.escape(inline(page, page.read_text(encoding="utf-8")), quote=True)
            tabs.append(f'<button role="tab" aria-selected="false" data-i="{i}">{html.escape(m["label"])}</button>')
            frames.append(f'<section data-i="{i}" data-src="{src}" hidden><p class="meta">{html.escape(st["title"])} &middot; {html.escape(m["label"])} &middot; '
                          f'{html.escape(m.get("interest", ""))} &middot; {html.escape(line)}</p><iframe title="{html.escape(m["label"])}"></iframe></section>')
            d, ph = page.parent / "hero-desktop.png", page.parent / "hero-mobile.png"
            imgs = (f'<img class="d" alt="" src="{jpeg_uri(d, 900)}">' if d.exists() else '<div class="noimg">no desktop shot</div>') + \
                   (f'<img class="m" alt="" src="{jpeg_uri(ph, 420)}">' if ph.exists() else "")
            chips = "".join(f"<i>{html.escape(k)}: {html.escape(str(v))}</i>" for k, v in m.get("axes", {}).items())
            cards.append(f'<button class="card" data-go="{i}"><div class="pics">{imgs}</div><span><b>{html.escape(m["label"])}</b> '
                         f'leans on {html.escape(m.get("interest", ""))}</span><div class="chips">{chips}</div></button>')
            i += 1
        slugs = [m["slug"] for m in st["mockups"]]
        checks = "".join(verdict(pairs, a, b) for k, a in enumerate(slugs) for b in slugs[k + 1:])
        groups.append(f'<h2>{html.escape(st["title"])}</h2>{checks}<div class="pair">{"".join(cards)}</div>')
    title = html.escape(man.get("title", "Mockups"))
    doc = f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;font:14px/1.45 ui-monospace,Consolas,monospace;background:#141416;color:#eee}}
nav{{display:flex;gap:4px;overflow-x:auto;padding:8px;background:#0b0b0c;position:sticky;top:0;z-index:2}}
nav button{{flex:none;border:1px solid #333;background:#1d1d20;color:#ccc;border-radius:8px;padding:8px 12px;font:inherit;cursor:pointer;min-height:44px}}
nav button[aria-selected=true]{{background:#eee;color:#111;border-color:#eee}}
.bar{{display:flex;gap:8px;align-items:center;padding:6px 10px;background:#0b0b0c;border-top:1px solid #222}}
.bar button{{border:1px solid #444;background:#1d1d20;color:#ddd;border-radius:6px;padding:4px 10px;font:inherit;min-height:36px;cursor:pointer}}
#o{{padding:6px 14px 40px;max-width:1500px;margin:0 auto}}h1{{font-size:18px;margin:14px 0 4px}}h2{{font-size:16px;margin:28px 0 6px;color:#fff}}
.v{{margin:0 0 8px;color:#aaa;font-size:12px}}.v.ok b{{color:#7fdc8f}}.v.bad b{{color:#ff7b72}}
.pair{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,460px),1fr));gap:14px}}
.card{{all:unset;cursor:pointer;display:grid;gap:6px;border-radius:10px;overflow:hidden;background:#1d1d20;outline:1px solid #2a2a2e;padding-bottom:10px}}
.card:hover,.card:focus-visible{{outline:2px solid #eee}}.card.miss{{padding:20px;color:#888}}
.pics{{display:grid;grid-template-columns:1fr 22%;gap:4px;background:#0b0b0c}}
.pics img{{width:100%;display:block;object-fit:cover;object-position:top}}.pics .d{{aspect-ratio:16/10}}.pics .m{{aspect-ratio:390/844}}
.card span{{padding:2px 10px}}.chips{{display:flex;flex-wrap:wrap;gap:4px;padding:0 10px}}
.chips i{{font-style:normal;font-size:11px;color:#bbb;border:1px solid #333;border-radius:20px;padding:1px 7px}}
.meta{{margin:0;padding:6px 10px;color:#999;font-size:12px}}.noimg{{aspect-ratio:16/10;display:grid;place-items:center;color:#777}}
iframe{{display:block;margin:0 auto;border:0;background:#fff;width:100%;height:calc(100dvh - 130px)}}body.phone iframe{{width:390px;max-width:100%}}
</style>
<nav role="tablist">{''.join(tabs)}</nav>
<div class="bar"><span>{i} mockups, {len(man['styles'])} styles</span><button id="w">Phone width</button></div>
<section id="o" data-i="o"><h1>{title}</h1>{''.join(groups)}</section>
{''.join(frames)}
<script>
// A srcdoc page inherits the gallery's URL, so without this base a "#form" link reloads the gallery inside the frame.
const based=h=>h.replace(/<head[^>]*>|<meta[^>]*>/i,'$&<base href="about:srcdoc">');
const tabs=[...document.querySelectorAll('[role=tab]')],secs=[...document.querySelectorAll('section')];
const show=i=>{{tabs.forEach(x=>x.setAttribute('aria-selected',x.dataset.i===i));secs.forEach(s=>{{const on=s.dataset.i===i;s.hidden=!on;const f=s.querySelector('iframe');if(!f)return;if(on){{f.srcdoc=based(s.dataset.src);}}else{{f.removeAttribute('srcdoc');f.src='about:blank';}}}});scrollTo(0,0);}};
tabs.forEach(t=>t.onclick=()=>show(t.dataset.i));document.querySelectorAll('.card[data-go]').forEach(c=>c.onclick=()=>show(c.dataset.go));show('o');
document.getElementById('w').onclick=e=>{{document.body.classList.toggle('phone');e.target.textContent=document.body.classList.contains('phone')?'Full width':'Phone width';}};
</script></html>"""
    out = root / "gallery.html"
    out.write_text(doc, encoding="utf-8")
    print(json.dumps({"out": str(out), "kb": out.stat().st_size // 1024, "pages": i}))


if __name__ == "__main__":
    main()
