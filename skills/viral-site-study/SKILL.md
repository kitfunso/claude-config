---
name: viral-site-study
description: "Live study of which personal or product sites are going viral (X posts, most-liked replies, captures, art styles) as a local HTML report, then N mockups per style for a subject, each pair gated as visibly different. Use for 'what sites are going viral', 'research viral websites', or 'mockups in each viral style'."
---

# viral-site-study

Research what is spreading **now**, sort it into art styles, then build mockups that cross each style with the subject's own interests and proof. Two outputs, two human gates: the report, then the gallery.

W = the subject's site folder (for kitfunso.com: `C:/Users/skf_s/kitfunso-site`). Research lives in `W/research/`, each mockup round in `W/mockups/rN/`. S = this skill's folder. Scripts are in `S/scripts/`; on the home box they find Playwright and Chrome without env vars (`PW`, `CHROME` override).

## Step 0: inputs

Write `W/research/inputs.md`, one line each, every line read from its source this turn:
- **Subject**: who or what the site is for, and its readers.
- **Facts**: the file that holds every allowed fact with its source (kitfunso: `W/mockups/FACTS.md`). Missing: build it before any page.
- **Words**: approved copy, if any (kitfunso: `W/mockups/copy/COPY.md`).
- **Interests**: the subject's own interests, quoted from a CV or profile with file and line. Each mockup leans on one.
- **Seeds**: the posts and links the user gave.
- **Round size**: mockups per style (default 2) and whether the user wants the report only or mockups too.

Done when all six lines carry a source.

## Step 1: collect live

Sources in this order: the user's seed posts; the most-liked replies under each (sorted by likes); X searches for the last 3 months; one designer-curated list the crowd trusts. Older studies and memory are a starting map only. The browser recipe, extraction script and X gotchas: [`references/x-scrape.md`](references/x-scrape.md).

Write `W/research/sites*.json` (`[[slug, url], ...]`) and `W/research/x-sources.json` (every post and reply number with URL and date).

Done when at least 40 live sites are listed with where each came from, and every number the report will print sits in `x-sources.json`.

## Step 2: capture

```bash
OUT=W/research/cap SITES=W/research/sites.json node S/scripts/capture.cjs   # hero-d, hero-m, early-d, full, <slug>.json probe
OUT=W/research/cap SITES=W/research/sites.json node S/scripts/video.cjs     # 12 s clip per site
python -I S/scripts/frames.py W/research/cap W/research/sites.json [more lists]   # film strips + contact sheets
```

One browser per site, 3 at a time; a dead site loses only its own capture. Done when every site has a probe JSON and hero shots, or an error line that the report's limits section names.

## Step 3: sort into styles

Start from the seven styles in [`references/styles.md`](references/styles.md). Each site gets one style and a caption of what its capture and clip show, paraphrased. Add a style only when 3 or more sites fit none. Write `W/research/notes.py` (`GROUPS`).

Done when every captured site sits in exactly one group.

## Step 4: report

Write `W/research/template.html` by the section list and rules in [`references/report.md`](references/report.md), then `python -I S/scripts/build_report.py W/research`. It computes every count from the captures and fails on a placeholder left over. Screenshot at 1280 and 390: 0 overflow, 0 console errors. Open it in the browser and hand it over by path; when the user is away, send it with SendUserFile.

Report only? STOP here for the user's read.

## Step 5: mockup matrix

For each style, N mockups. Each one leans on one subject interest and puts the subject's proof inside the idea (the viral-toy lesson: the replies mock a toy with nothing behind it). Write `W/mockups/rN/manifest.json` (shape: `S/references/mockup-brief.md`) and `BRIEF.md` from the same reference.

The **pair rule**: mockups in one style differ on at least 5 of 8 axes (tone, palette, type, layout, input, tech, motion, density). Make one of each pair dark and one light unless the style forbids it.

Done when `python -I S/scripts/distinct.py W/mockups/rN/manifest.json --axes-only` exits 0.

## Step 6: build

State the scale in one line first (builders x about 90k Sonnet tokens each, measured 18 Nov 2026). Then dispatch one Sonnet builder per mockup in ONE message, with the prompt in `S/references/mockup-brief.md`. Builders build; you judge.

Done when every builder reports slopcheck OK, 0 console errors and 0 overflow at both widths.

## Step 7: gate

```bash
python -I S/scripts/distinct.py W/mockups/rN/manifest.json --baseline "W/mockups/<earlier round>/*/hero-desktop.png"
```

A failing pair: resume the weaker page's builder with the shared axes, the measured overlap and the brief line it missed, and rebuild until the pair passes. The script measures layout and colour, never the idea, so read every pair yourself: `python -I S/scripts/pairsheet.py W/mockups/rN/manifest.json` puts all pairs in one image (`qa/pairs.jpg`). Two pages with one idea in two coats fail you even when the script passes them. The `closest_earlier` lines show whether a page is an earlier round reskinned.

Colourways of one picked page share layout by design: gate them with `--colour-only`, which keeps only the colour-or-brightness test across every pair in the style.

The first kitfunso run (18 Nov 2026) caught one real failure: two light painted pages opened on the same cream paper with text left and art right, and one had dropped its brief's core idea.

Done when distinct.py exits 0 and you have looked at every pair.

## Step 8: gallery and hand-over

```bash
python -I S/scripts/gallery.py W/mockups/rN/manifest.json --slop W/mockups/tools/slopcheck.py
```

Open `gallery.html`, send it with SendUserFile when the user is away, and reply with one line per style naming its two ideas, plus the question: which to keep, or which to merge. STOP for the pick. The next stage is DESIGN.md and the real build (`/frontend-build`).
