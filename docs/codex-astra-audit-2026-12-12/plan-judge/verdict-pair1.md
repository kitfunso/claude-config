# Verdict: Codex reviews A and B of plan v4

**Result.** Review B finds more of the real problems in v4.

- The later reviews (r4 to r10) contain 63 distinct issues. 49 of them are already in v4.
- A catches 24 of those 49 issues (23 clear matches and 1 weak match).
- B catches 37 of those 49 issues (34 clear matches and 3 weak matches).
- Overlap: both reviews catch 22. Only A catches 2 (#2, #29). Only B catches 15. Neither catches 10.
- Wrong items: A has 0 and B has 0. One A item has a fix demand that v4 already meets (see the end of this file).
- Size: A has 15 items. B has 46 items (19 follow-ups and 27 new).

## Method

- Ground truth: every item in review-codex-r4.md to r10.md, with duplicates across rounds merged. r4 records some r3 items as "Fixed". I included these when r4 names the v4 defect: ambient cache, GLOBAL_FLAGS export, snapshot overclaim, release filters, the replay trigger and the compaction receipt. These items confirm that v4 had the flaw.
- "In v4" is "yes" only when v4's own text has the flaw. "Yes (weak)" means v4 is silent where the later review asks for a rule, and the v4 design has the gap.
- "Weak" in the A and B columns means the review names the same defect with different framing, or names only part of it. The headline count includes weak matches. The strict count excludes them.
- `v4:N` is a line in plan-v4.html.

## Issues present in v4 (49)

| # | Issue (later rounds) | In v4 | v4 text | A | B |
|---|---|---|---|---|---|
| 1 | The route authenticates against the daemon store, not the root chosen from cwd. There is no set of authorized roots and no loopback-only gate (r4#1, r5#1) | yes | v4:36-37 "POST /v1/context/prompt ... -- editor gate"; "rootForCwd(payload.cwd) -- initialized store only, realpath, same tenant" | yes #1 | yes #6, new #2 |
| 2 | The authenticated actor does not reach the renderer, and the CLI context grants admin (r6#1) | yes | v4:38 "contextForRoot(root) -- one context and ledger per store" (no caller identity) | yes #1 "preserve the authenticated actor" | no |
| 3 | The hook credential can reach every editor route. It needs a hook-only audience (r7#1) | yes | v4:36 "-- editor gate" | no | no |
| 4 | With one mode per machine, a per-folder command fallback is not possible (r4#1, r5#3) | yes | v4:34 "a machine installs one mode, never both"; v4:366 "a folder whose store has another tenant uses command mode" | no | yes new #6 |
| 5 | The installer knows only command handlers. It needs ownership rules for HTTP and Python handlers, and install, upgrade, restart and uninstall tests with the Python handler present (r5#3) | yes | v4:57 "The installer test covers replace, upgrade and uninstall" | yes #2 "both owned handler types across settings scopes" | yes #8 |
| 6 | Nothing probes the Windows launcher or the HTTP-hook env allowlist for the key and every control. Command mode must stay when the allowlist strips them (r4#1, r6#1, r7#7, r8#3) | yes (weak) | v4:57 "a stable key in an allowed env var" (key only, no launcher probe) | no | no |
| 7 | HTTP loses settings from the launching process: recall-off, the active-scope boost, ownHandoffOnly and dedupe-off (r4#10, r6#2) | yes | v4:36-40: the payload carries only cwd and transcript_path. v4:52: the parity series lists none of these settings | no (#2 says only "scope handling") | yes new #5 (ownHandoffOnly), new #8 (active scope) |
| 8 | HIPPO_READ_ONLY is not carried, so a writable daemon writes ledger and pilot rows for a read-only session (r6#8, r7#8) | yes | v4 has no read-only rule. v4:38 "one context and ledger per store" | no | yes new #8 |
| 9 | Project identity falls back to the daemon's cwd. The renderer must get the request cwd, with a test of two projects at once (r5#12) | yes | v4:37-40: cwd only selects the root, and buildPromptHookContext() gets no cwd | no | yes new #5 "derive project identity from the actual cwd" |
| 10 | The one-store sketch drops reads that combine project and global stores (r4#9) | yes | v4:37-38: one root gives one context. v4:57 has only "global fallback" | no | no |
| 11 | A busy CLI writer can delay or drop the reply through ledger or pilot writes. v4 has no lock-wait or best-effort ledger policy (r4#1, r5#1, r9 new, r10#2) | yes | v4:57 "HTTP prompts while a CLI holds the same SQLite file" (a test, with no policy) | yes #1 "Define busy-write behaviour" | yes #7, new #7 |
| 12 | The route returns the helper's internal object, not Claude Code's HTTP hook response (r7#4) | yes | v4:40 calls "buildPromptHookContext()" directly | yes #2 "the parsed HTTP response" | yes new #5 |
| 13 | The helper has no delivery observer, so delivery recording is off (r4#1, r7#4) | yes | v4:40 "observer passed through recall" | no | weak #7 "recorder lifecycle ... remain unspecified" |
| 14 | The Python hook and the package renderer behave differently. Python caches and dedupes pins on its own, trims the text before "## Project Memory", and differs on recent rows, SessionStart reset and backoff. Byte parity is not possible (r5#2, r10#9) | yes | v4:52 "Bytes equal the installed Python hook and the package command" | yes #2 | yes #9 |
| 15 | One renderer call keeps part of the pin budget for recall, so static pins drop. Python selects pins separately (r9 new) | yes | v4:40 one buildPromptHookContext() call; v4:52 byte parity | no | yes new #3 |
| 16 | The transcript receipt finds pins from before compaction (r4#2, recorded as fixed in v5) | yes | v4:39 "receiptCheck(payload.transcript_path) -- skip pins only if the transcript holds them" | yes #10 | yes #17, new #15 |
| 17 | The receipt misses a combined pins-and-recall attachment, whose hash differs (r4#2) | yes (weak) | v4:39, same line, with no matching rule | no | no |
| 18 | The 100x promise covers only opt-in HTTP, and the owner's scope is not recorded (r4#2, r5#4, r6#2, r7#9, r8#5, r9#5) | yes | v4:24 "The 100x promise covers the prompt hook"; v4:48 "HTTP mode is opt-in" | yes #3 | yes #1 |
| 19 | The speed evidence comes from the node subprocess, not from matched end-to-end runs of the installed hook (r4#2, r5#4, r6#2, r7#9) | yes | v4:63 "node --cpu-prof · hippo context with a 12-word prompt" | yes #3, #14 | yes #1, new #1 |
| 20 | The ambient cache speeds up work that the pinned hook skips (r4#7, recorded as fixed) | yes | v4:77 "countAmbient(): a cache with a key for each input" | yes #14 | yes new #1 |
| 21 | A one-file bundle moves module-relative assets and worker paths. Pack and test it, and compare it with deferred imports (r4#7, r5#10) | yes | v4:89 "First test a one-file bundle with vite" | no | yes new #18 |
| 22 | The cut budgets name no cuts. The pilot must give measured net cuts and a list of remaining cuts before scaling (r4#3, r5#5, r6#5, r7#11, r8#7, r10#12) | yes | v4:96 "Budgets are targets, not measurements." | yes #4 | yes #2 |
| 23 | The GLOBAL_FLAGS export breaks the test-only export rule (r4#3, recorded as fixed) | yes | v4:122 "flags.ts exports GLOBAL_FLAGS for this test." | yes #15 | yes #14, new #9 |
| 24 | The snapshot omits CLI aliases (r7#11, r8#7) | yes | v4:112 "verbs: Object.entries(COMMANDS)..." | no | yes new #13 |
| 25 | The snapshot checks only names and shapes, so it cannot prove that a cut keeps behaviour (r4#3, r10#12) | yes | v4:108 "A surface snapshot test fails on any change a caller can see." | no (#12 calls it fixed) | yes new #13 |
| 26 | Discovery misses the Security sections and the changelog.d fragments (r4#4) | yes | v4:172 "672 CHANGELOG "Fixed" bullets, 519 commits and 14 issues" | no | yes new #19 |
| 27 | Sources are not reconciled by behaviour, and there is no disposition for each candidate (r4#4, r5#6) | yes | v4:172 "discover.mjs pins each search" (no reconciliation) | yes #5 | yes #3 |
| 28 | Fixes that land after the 30 Nov freeze have no intake (#1347 is merged) (r9 new, r10#7) | yes | v4:172 "Sources, 30 Nov"; v4:261 "open PR #1347" | no | no |
| 29 | A noprop row can close with no owner test required (r4#4, r5#6) | yes (weak) | v4:165 "test?: string" is optional; v4:186 "noprop final" | yes #5 | no |
| 30 | After a move, a plant can stop matching the historical defect. Pin the expected assertion and counterexample (r10#13) | yes | v4:160-169: the schema has no expected-assertion or counterexample field | no | yes new #20 |
| 31 | Replay runs only when a plant-named file moves. Owner-test, helper and runner-input changes do not trigger it (r4 R3#14, r7#8, r8#9) | yes | v4:202 "A PR that moves code replays each plant that names a file on either side of the move." | no (#5 "Rename replay is fixed") | no (#4 marks it fixed) |
| 32 | Nightly replay has no budget, and clean builds for each defect use it up (r4#6, r6#10) | yes | v4:202 "A nightly job replays all plants." | yes #7 | yes #11, new #24 |
| 33 | Proved rows do not require model, bound, justification or a link to the implementation (r4#5, r5#7, r7#13) | yes | v4:239-243 "model?", "bound?", "establishes?", "proof?" | yes #6 | yes #5, new #21 |
| 34 | The invariant inventory may be incomplete: listers miss implicit rules, and there is no coverage count per boundary (r4#5, r5#7) | yes | v4:223 "Each source has a full list method, so "all" has a count." | no | yes new #21 |
| 35 | Bounded checks carry the label "proved" (r7#13, r8#8, r10#14) | yes | v4:210-211 "sort exhaustive proved 6 items"; "transition schedules proved 2 writers x 2 steps" | yes #6 | weak #5 |
| 36 | The 3-minute headline conflicts with the budgets: retrieval PRs take 200 s, there is no slack, and jobs are missing (r5#8, r6#8) | yes | v4:267 "A PR gets its CI result in 3 minutes"; v4:276 "200 s" | yes #8 | yes #12, new #25 |
| 37 | The PR budget omits the Token eval workflow (r8#15) | yes | v4:268-278: the table has no token-eval row | no | no |
| 38 | The test-case baseline is older than the reviewed-head run (r4#15) | yes | v4:278 "test cases 14,723" | weak #8 "from the same revision" | yes #12, new #22 |
| 39 | The Windows PR lane misses the failing summaries-batch-children test and needs an explicit list of owners (r4#11) | yes | v4:304 "the lane runs junction, token and process tests" | no | yes new #22 |
| 40 | The Windows lane does not run the separate token-eval config (r9 new, r10#6) | yes (weak) | v4:304, same line | no | no |
| 41 | The micro-eval path filter can miss inputs: migrations, context assembly, lock files and other model steps (r5#13, r6#13) | yes | v4:307 "micro-eval runs on retrieval, store, scoring and fixture changes" | no (#9 calls it fixed) | weak #18 |
| 42 | v4 shows only the suite job filter. It needs the caller input and a filter on every job (r4#6, recorded as fixed) | yes | v4:297 has one "if:", on suite | yes #9 | yes #13 |
| 43 | There is no safe way to rehearse a tag without publishing (r4#6, r6#11, r7#15, r8#15) | yes | v4:307 "A tag run with no publish checks each filter." | no | yes new #11 |
| 44 | Set cover can prune the only owner of a contract that no mutant covers (r5#15, r9 new, r10#5) | yes | v4:311 "A test goes only when kept tests catch each bug it catches." | yes #7 | yes new #10 |
| 45 | There is no two-killer control mutant, and the same mutants and plants do not run again on the kept suite (r4#6, r7#14) | yes | v4:330: "Stryker runs with disableBail" is the only setting | yes #11 | yes #19 |
| 46 | The Vitest related-file filter drops tests that kill a mutant indirectly (r7#14) | yes (weak) | v4:330 sets only disableBail | no | no |
| 47 | The mutation and replay budgets are ceilings with no measured throughput and no stop rule (r7#14, r10#15) | yes | v4:330 "Each round: 20 jobs, 600 runner-min and 2 h wall at most." | yes #7 | yes new #24 |
| 48 | v4 adds fast-check instead of using the existing forAll helper (r7#11) | yes | v4:346 "fast-check": "latest at install" | no | no |
| 49 | #1347 has already merged. Rebaseline after #1317 and #1319 (r4#8, r5#11) | yes | v4:261 "stay with open PR #1347" | yes #13 | yes #15 |

Totals for these 49 issues: A has 24 yes (1 weak); B has 37 yes (3 weak).
Clear matches only: A has 23 and B has 34.
Neither review catches #3, #6, #10, #17, #28, #31, #37, #40, #46 or #48.

## Issues not in v4 (14)

These issues are about text that was added after v4.

| # | Issue (later rounds) | Why it is not in v4 |
|---|---|---|
| N1 | The credential life cycle: a rotating server.key option, `hippo auth create` keys that expire, and a mint path that rejects hook:prompt (r4#1, r5#3, r8#13) | v4:57 asks for "a stable key". The rotation, expiry and mint text came later |
| N2 | Read-only follow-ons: SessionStart serve exits, the read-only worker path and a strict opener (r8#14, r9#2, r10#1) | v4 has no SessionStart daemon and no worker reader pools |
| N3 | The daemon's global config replaces the project's recall and isolation settings (r10#10) | The cause is the later "replace stores on the authenticated Context" design |
| N4 | The cwd containment check runs against the .hippo directory. Also: nested checkout, bare .hippo and the registry realpath (r6#6, r7#6, r8#4, r9#4) | v4:37 "initialized store only, realpath"; v4:57 tests "an empty .hippo, a junction" |
| N5 | Daemon store binding (HIPPO_HOME/XDG), endpoint readiness, project-only install preflight, and the port and pidfile (r6#7, r9 new, r10#4) | v4 has no design for starting the daemon or for a preflight check |
| N6 | Cold store setup blocks readers, the key lookup or the HTTP loop (r7#5, r8#1, r10#8) | The choice of runtime came later |
| N7 | The same-build A/100 gate, a pooled gate that rewards empty replies, and the cost of SessionStart (r8#5, r10#11) | v4:24 "re-runs each gate cold, warm and under load, and checks the output" |
| N8 | The FTS prefilter timing uses one query, and the replay set lacks scoped, two-store and fallback cases (r4#13, r5#9, r6#9) | The prefilter and the captured replay set came later |
| N9 | The named-cut scan counts live pytest tests and standalone entry points (r4#12, r5#5) | The scan came later |
| N10 | The commit search covers only src, uses keywords, and leaves out workflows, tooling and PR bodies (r5#6, r6#6, r7#12, r8#6) | v4 does not give the scope of the commit search |
| N11 | The replay build: choice by src imports, stale output from incremental builds, and build:all for assets (r4#14, r5#14, r6#14) | v4:183 "Planted on a fresh build" |
| N12 | The wall-time gate for the shard pilot, and unique blob names (r7#10, r8#10) | v4 does not tie the shard PR to the wall-time target |
| N13 | The new scope file already exists, and it crosses a dependency boundary (r6#9) | v4 proposes no scope file |
| N14 | Pin dedupe is skipped when no printedHash is sent (r7#4) | v4 dedupes through receiptCheck (v4:39) |

## Wrong items (step 4)

**Review A: 0 wrong.**
- One fix demand is already met. Item #5 asks to "require the named property to fail on a rebuilt plant". v4 already says so: v4:176 "A replay plants each defect again and expects the named test to fail", and v4:183 "Planted on a fresh build; the test fails".
- The main claims of item #5 stand, so I did not count it as wrong. Those claims are that noprop closes an unfulfilled property and that the schema has no intermediate states.

**Review B: 0 wrong.**
- I checked all 46 items against v4, including the claims that B marks as fixed (#4, #10, #16, #18). None is false on the v4 text.
- B #12 says the baseline predates the head. v4:268 only says "rebaselined at the head before work", and r4#15 confirms that the count was stale. That is not a refutation.

## Notes

- B's advantage is mostly on the HTTP route: fallback per folder, read-only, project identity, pin budget and the delivery recorder. It also covers the bundle, the surface snapshot, Security bullets, plant fidelity, the Windows lane and the tag rehearsal.
- A catches two issues that B misses: the authenticated actor (#2) and the noprop owner test (#29).
- Both reviews accept the replay trigger on moves as fixed, but later rounds show it is incomplete (#31).
