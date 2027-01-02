# The report (viral-site-study.html)

One self-contained HTML page in `W/research/`, readable on a phone, built by `scripts/build_report.py` from a `template.html` you write. The 18 Nov 2026 kitfunso template is the worked example: `C:/Users/skf_s/kitfunso-site/research/template.html`.

## Sections, in order
1. **Short answer**: 5 points a reader could act on, the first being what is spreading now.
2. **Leaderboard**: the seed posts and the biggest finds, by reach (views, likes, like rate, date), from `x-sources.json`.
3. **Deep dives**: 4 to 6 sites, each with its film strip, phone shot and five lines: what happens, how it's built (from the probe), why it spread (from the replies), take, leave.
4. **On a phone**: one contact sheet of the viral sites at 390 px.
5. **The styles**: each with 4 thumbnails, seen on, built with, why it spreads, risk, and a fit rating for this subject.
6. **What the replies say**: the crowds that answer, with like counts, paraphrased.
7. **Numbers across N sites**: the computed counts and what each says.
8. **For the subject**: 3 to 5 directions in words, each crossing a viral mechanic with the subject's own proof, with your pick and why. No mockups in the report.
9. **What not to copy**.
10. **All first screens, by style**: `[[GALLERY]]`.
11. **Method and limits**: sources, what was recorded, sites that failed to load and why, and a reproduce block with the commands.

## Rules
- Every count comes from `{{TOKENS}}` computed from captures; every X number from `x-sources.json`. A number typed by hand is a fabrication.
- A caption says only what the capture or clip shows. "Uses Vite", "follows the cursor" or a font name needs the probe or the clip as its source.
- Paraphrase replies and site text; at most one quote in the page, under 15 words, attributed.
- QA: screenshot at 1280 and 390, 0 horizontal overflow, 0 console errors, then read the shots. Lazy-loaded images count as broken in a naive check; scroll before you judge.
