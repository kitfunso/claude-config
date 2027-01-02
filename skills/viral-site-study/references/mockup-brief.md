# Mockup round: manifest, brief and builder prompt

The 18 Nov 2026 kitfunso round is the worked example: `C:/Users/skf_s/kitfunso-site/mockups/r2/BRIEF.md` and `manifest.json`.

## manifest.json

```json
{"title": "...", "root": ".", "styles": [
  {"key": "toy", "title": "1. The toy: ...", "mockups": [
    {"slug": "toy-free-throw", "label": "Free throw", "interest": "basketball",
     "axes": {"tone": "dark", "palette": "...", "type": "...", "layout": "...", "input": "drag", "tech": "canvas2d physics", "motion": "constant", "density": "sparse"}}
  ]}
]}
```

The eight axes are what `distinct.py` compares by exact text, so name each value plainly and reuse a value only when the two pages truly share it.

## BRIEF.md sections
1. **Paths**: the round folder, the research captures (`cap/<slug>-hero-d.jpg`, `-hero-m.jpg`, `-strip.jpg`), and the one folder each builder writes.
2. **Why this round exists**: the study's lesson in two lines, the interest lean, and the pair rule in bold.
3. **Content**: the subject's items every page carries, the facts file and the words file, and that a toy shows a visible way past it.
4. **Round facts**: every new fact with its source and date, data files in a `data/` folder with provenance, live sources checked for browser access this turn, each with a baked fallback. Pages open from `file://`, so data goes inline.
5. **Words**: the user's own writing rules, verbatim, and the word cap with its check command.
6. **Stack and bar**: allowed CDNs with pinned URLs, banned faces and effects, WebGL rules, 1440 and 390 with 0 overflow and 0 console errors, contrast, touch targets, links real, original frames only.
7. **Process**: read facts, words, variant and references; write `notes.md` first (the idea in one sentence, content mapping, axes held, references used); build; word check; `node S/scripts/shot.mjs index.html` and read the four PNGs (`filmshot.mjs` too for scroll films); report in 10 lines.
8. **Variants**: per mockup, its slug, interest, pair-mate, the idea in one paragraph with where each piece of proof lives, a Look line (palette and named typefaces), a "Holds against" line listing the axes it keeps apart from its pair-mate, and 2 or 3 reference slugs with what to take from each.

## Builder prompt (one per mockup, all in one message, Sonnet, run in background)

```
Build one <subject> home-page mockup: `<slug>`.

Read `<round>/BRIEF.md` in full. Your variant is the section headed **<id> `<slug>`**; read your pair-mate's section too so you hold every axis you must differ on, but never open the pair-mate's folder. Work only inside `<round>/<slug>/` (create it) and write only `index.html` and `notes.md` there, plus the screenshots the shot tool writes.

Follow the brief's Process steps in order. The check that closes the job: the word check prints OK under the cap, and shot.mjs reports 0 console errors and 0 horizontal overflow at both widths, with the PNGs read and the first screen looking finished. Give every Bash call that runs node or a browser `timeout: 600000`.

Report in 10 lines or fewer, plain English: the idea in one line, word count and check line, errors and overflow at both widths, anything still open.
```

Measured 18 Nov 2026: 14 builders, 80k to 113k tokens and 2 to 5 minutes each.
