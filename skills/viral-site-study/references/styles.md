# The seven styles (from the 18 Nov 2026 study of 73 sites)

Source study: `C:/Users/skf_s/kitfunso-site/research/viral-site-study.html`, groups in `research/notes.py`. Re-check against the new captures each run; the list is a start, and a style earns its place by 3 or more current sites.

Each style lists what it is, live examples, how it's built, why it spreads, its risk, and **pair splits**: ways two mockups in the style stay different sites.

## 1. The toy: the bio becomes a plaything
- Examples: iansilber.com (keep the bio ring in the air, 15 s timer, score), rameerez.com (stretch his face, a normal page under it), ethankinnan (watercolour golf), natochi (a tree whose branches hold the nav), brunosimon (drive a car).
- Built with: one canvas, a 2D physics loop or a warped photo, sometimes three.js. Almost no words (iansilber shows 3).
- Spreads: learned in 3 seconds, played in 15, posted as a clip. The top like-rate among posts over 500K views was a toy.
- Risk: the most-liked replies under iansilber mocked a toy with no work behind it. The toy must hold the proof, and a visible skip must reach it.
- Pair splits: physics vs logic puzzle; dark night scene vs daylight paper; drag vs keyboard; canvas vs DOM grid.

## 2. The film: the scroll tells a story
- Examples: human-md.ai (a manifesto scrubbed over a very long scroll), annacheng (skydive, altitude readout), antwi.dev (typed bio, Skip and Fast-forward), ped.ro (lines un-blur).
- Built with: Lenis smooth scroll, scroll-scrubbed WebGL or images, typed or blurred reveals, an intro gate.
- Spreads: every frame is a poster and the screen recording is the post.
- Risk: slow; the top antwi reply asked for a faster reveal. Give Skip.
- Pair splits: a map or journey moving sideways vs one object building vertically; cool night vs bright daylight; d3/canvas vs SVG/DOM.

## 3. The painted world: hand-made art, places, photos
- Examples: calissa (painted shophouses at night), jinhyuk (manuscript paper), albinanikiforova (engraving on cream), willllliam (wildflower meadow), cynthwang (trail map), jrands (one documentary photo).
- Built with: big images or procedural drawing, serif or hand type, little code.
- Spreads: warmth and a sense of place in a feed of templates.
- Risk: art cost, and it decorates rather than proves. Make the art carry a real number (a brush stroke that is a forecast curve).
- Pair splits: monochrome brush vs two-colour print; calm single column vs loud poster grid; serif vs chunky display.

## 4. The replica: an OS, app, game or terminal you already know
- Examples: alanagoyal (macOS Notes and iMessage, 2,981 words), marencka (a Sims 2 screen, 3,791 likes), elliothu (desktop of collectibles), terminals at peterdedene, davor, natamai; mittalparth (a cutting mat with objects).
- Built with: HTML and CSS that copy a known interface's habits; some add three.js.
- Spreads: recognition in one second, nostalgia.
- Risk: the joke wears off, and a real brand's look is not ours. Original frames only, no logos.
- Pair splits: a flat web app vs one physical object; light dense panels vs a single dark object; chart vs table.

## 5. The diorama: a 3D world to explore
- Examples: nikunjk (floating rooms), brunosimon (drive), souravbera (sci-fi base), maximeheckel (glass logo on a blueprint).
- Built with: three.js (13 of 73 sites, r137 to r187), loading screens.
- Spreads: wonder and exploring.
- Risk: loader time, phones, build cost.
- Pair splits: first person moving forward vs fixed isometric camera; night vs daylight; scroll vs click.

## 6. Quiet text: the designers' own taste
- Examples: benji.org (one column, local time, a hand-drawn circle), rauno, paco, rsms, rauchg, tonsky, michaelvillar (complete in six lines), nathanrun (mono).
- Built with: one column, small type, a dated list, one small detail.
- Spreads: among designers, as a stance.
- Risk: no hook for a stranger. Strong as the base layer under another style.
- Pair splits: light serif prose vs dark mono numbers; one drawing vs one grid; scroll drift vs hover.

## 7. Live data: the page reads like a dashboard of the person
- Examples: anandchowdhary (age to seven decimals, steps, sleep, music, GitHub), ryo.lu (the city he is in now), nirajbhusal (a year-progress bar); local time on benji, calissa, jrands.
- Built with: small CORS-friendly API calls, or a static page a scheduled job refreshes. Always a baked fallback.
- Spreads: less on its own; it earns trust and return visits.
- Risk: a live number can show a bad day. Prefer rolling figures.
- Pair splits: a dark LED board of many rows vs one light sentence with live blanks; numbers first vs words first.
