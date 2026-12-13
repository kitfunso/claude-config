# Verdict, pair 2: Codex reviews X and Y of plan v4

**Result.** Review X finds more of the real problems in v4.

- **Scale:** the same 49 later issues as in verdict.md. These are the r4 to r10 issues that are already present in v4.
- **X caught 41 of the 49:** 38 clear matches and 3 weak matches.
- **Y caught 25 of the 49:** 21 clear matches and 4 weak matches.
- **Overlap:** both reviews catch 24. Only X catches 17. Only Y catches 1 (#41, a weak match). Neither catches 7.
- **Wrong items:** X has 0 and Y has 0.
- **Size:** X has 56 items (19 follow-ups and 37 new). Y has 15 items (12 follow-ups and 3 new).

## Method

- The row numbers and issue text are the same as in the "Issues present in v4" table of verdict.md. The v4 quotes for each row are in that file.
- "Same flaw" means the same defect.
- "Weak" means the review names the same defect with different framing, or names only part of it. The headline count includes weak matches. The clear count excludes them.
- I scored X and Y with the same rules as A and B. A review item counts as wrong only when the v4 text clearly shows that the claim is false.

## Per-issue table

| # | Issue | X | Y |
|---|---|---|---|
| 1 | The route authenticates against the daemon store, not the resolved root. There is no authorized-root set and no loopback-only gate | yes #5, #17, #12 | yes #1 |
| 2 | The authenticated actor does not reach the renderer | yes #22 "builds fresh actor ... Rebuild the context ... and caller state for each request" | no |
| 3 | The credential can reach every editor route. It needs a hook-only audience | no (#17 binds the credential to roots, not routes) | no |
| 4 | With one mode per machine, a per-folder command fallback is not possible | yes #18 | yes #1 (second part) |
| 5 | The installer needs ownership rules for HTTP and Python handlers, and install, upgrade, restart and uninstall tests | yes #6 | no (#1 says "installer tests improve") |
| 6 | Nothing probes the Windows launcher or the env allowlist for the key and every control | yes #6 "Test actual Windows launcher inheritance"; #35 "verify both allowed header variables and URL policy" | no |
| 7 | HTTP loses settings from the launching process (recall-off, active scope, ownHandoffOnly, dedupe-off) | yes #19 "aliases, active scope ... become a PromptHookRequest" (cites cli/context.ts:272-307) | no |
| 8 | HIPPO_READ_ONLY is not carried over HTTP | no | no |
| 9 | Project identity falls back to the daemon's cwd. The renderer needs the request cwd | yes #19 "project identity", #22 | no |
| 10 | The one-store sketch drops reads that combine project and global stores | no | no |
| 11 | A busy CLI writer can delay or drop the reply. v4 has no lock-wait or ledger policy | yes #24, #5 (second part) | no |
| 12 | The route returns the helper's internal object, not Claude's HTTP hook response | yes #6 (second part) "return the parsed hook response object" | yes #1 (second part) "return parsed stdout or an empty success response" |
| 13 | The helper has no delivery observer, so recording is off | weak #5 (second part) "omits recorder creation, flushing" | no |
| 14 | Byte parity between the Python hook and the package renderer is not possible | yes #6 (second part) | yes #1 (second part) |
| 15 | One renderer call keeps part of the pin budget for recall, so static pins drop | yes #20 | no |
| 16 | The transcript receipt finds pins from before compaction | weak #13 (says the receipt does not exist at all), #54 | yes #9 |
| 17 | The receipt misses a combined pins-and-recall attachment | no | no |
| 18 | The 100x promise covers only opt-in HTTP, and the owner's scope is not recorded | yes #1 | yes #2 |
| 19 | The speed evidence does not come from matched end-to-end runs of the installed hook | yes #1, #16, #32 | yes #2, #13 |
| 20 | The ambient cache speeds up work that the pinned hook skips | yes #16 | yes #13 |
| 21 | A one-file bundle moves module-relative assets and worker paths | yes #37 | no |
| 22 | The cut budgets name no cuts. Pilot net cuts and a remaining-cut list must come before scaling | yes #2 | yes #3 |
| 23 | The GLOBAL_FLAGS export breaks the test-only export rule | yes #10, #29 | yes #14 |
| 24 | The snapshot omits CLI aliases | no (the "aliases" in #19 are project aliases) | no |
| 25 | The snapshot checks only shapes, so it cannot prove that a cut keeps behaviour | yes #40 | yes #10 |
| 26 | Discovery misses the Security sections and the changelog.d fragments | yes #31 | no |
| 27 | Sources are not reconciled by behaviour, and there is no disposition for each candidate | yes #3, #31 | yes #4 |
| 28 | Fixes that land after the 30 Nov freeze have no intake | no (#11 is about baselines) | no (#12 is about baselines) |
| 29 | A noprop row can close with no owner test | yes #3, #41 "including an owner test for noprop" | yes #4 |
| 30 | After a move, a plant can stop matching the defect. Pin the assertion and counterexample | yes #42 "Preserve the seed and minimized input, and fail the same PR when a selected plant stops reproducing its defect" | no |
| 31 | Replay runs only when a plant-named file moves | yes #42 "File moves are only one way plants become stale" | weak #4 "require affected plants to pass replay in the cut PR" |
| 32 | Nightly replay has no budget | yes #8 | yes #6 |
| 33 | Proved rows do not require model, bound or a link to the implementation | yes #4 | yes #5 |
| 34 | The inventory may be incomplete: listers miss implicit rules | yes #43 | no |
| 35 | Bounded checks carry the label "proved" | yes #44 "cannot establish the delivery ledger's transaction behavior ... Report precisely what each bound establishes" | yes #5 "a four-step model to certify a lock" |
| 36 | The 3-minute headline conflicts with the budgets | yes #56, #45 | yes #7 |
| 37 | The PR budget omits the Token eval workflow | yes #26 | no |
| 38 | The test-case baseline is older than the reviewed-head run | yes #9 | no |
| 39 | The Windows lane misses the failing summaries-batch-children test | yes #52 | no |
| 40 | The Windows lane does not run the separate token-eval config | no | no |
| 41 | The micro-eval path filter can miss inputs | no (#14 calls it fixed) | weak #7 (second part) "Keep explicit embedding and reranker paths in the executable filter" |
| 42 | v4 shows only the suite job filter | yes #9 (second part), #46 | yes #7 |
| 43 | There is no safe way to rehearse a tag without publishing | weak #46 "Test the tag graph without invoking the publish job" | weak #7 "a no-publish tag check" |
| 44 | Set cover can prune the only owner of a contract | yes #27 | yes #6 |
| 45 | No two-killer control, and no rerun of the same mutants and plants on the kept suite | yes #15 | yes #6 (second part) |
| 46 | Tests excluded from the Vitest selection cannot appear as killers | yes #48 "tests omitted from selection cannot appear as killers" | no |
| 47 | The mutation and replay budgets have no measured throughput and no stop rule | yes #47 | weak #6 "measure a pilot" (it also calls the mutation ceilings protected) |
| 48 | v4 adds fast-check instead of using the existing property helper | yes #53 | no |
| 49 | #1347 has already merged. Rebaseline after #1317 and #1319 | yes #11 | yes #12 |

**Totals**

| Review | Clear | Weak | Total |
|---|---|---|---|
| X | 38 | 3 (#13, #16, #43) | 41 |
| Y | 21 | 4 (#31, #41, #43, #47) | 25 |

Neither review catches #3, #8, #10, #17, #24, #28 or #40.

## Wrong items

**Review X: 0 wrong.** I checked all 56 items against v4. Some claims could look false, but v4 does not refute them:

- **#16 (125 ms):** this matches v4:65-66, where countAmbient is 73 and countTags is 52.
- **#19 (helpers do not exist):** v4:36-39 marks rootForCwd, contextForRoot and receiptCheck with "+" as new lines, so the claim agrees with v4.
- **#23 (fallback duplicates accounting):** v4:46 says command mode "uses the CLI when no server runs". v4 does not define a fallback after a lost reply, so the claim is not refuted.
- **#45 (1,026 runner-seconds):** this comes from v4:268-276 with the test shards counted three times.
- **#47 (20 jobs x 30 min = 600 runner-min):** the arithmetic is correct.
- **#55 (two plant paths):** v4:150 and v4:166 do use different paths.

**Review Y: 0 wrong.** I checked all 15 items against v4. Its statements of fact match the v4 text:

- **#3:** the 225,444 target is at v4:133.
- **#5:** the "four-step model" is the "2 writers x 2 steps" check at v4:211.
- **#7:** in the diff, only the suite job gets an `if:` (v4:297).

## Notes

- X's lead comes from items that Y does not raise at all: the HTTP adapter (actor, project identity, active scope and pin budget), the installer and Windows launcher, the bundle, the defect sources and plant fidelity, inventory completeness, Token eval, the Windows lane test, indirect killers and the existing property helper.
- Y is short. It has 15 items, and most of them are follow-ups of round 2 items.
- With the earlier pair, the order of the four reviews by issues caught (out of 49) is X 41, B 37, Y 25, A 24.
