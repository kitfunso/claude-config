<verification>
Claim: The revised plan still contains a CI failure and profiles work the prompt hook skips.
Source: Grep of `AGENTS.md:27`, `scripts/lib/export-purity.mjs:249` and `src/api/context/context.ts:83–87` at `43b8f694f`.
Quoted: `No production export for a test` and `? { items, ambientState: undefined }`.
</verification>

**Round 2 findings**

1. **1.1 · high · R2 #5 partly fixed.** An editor key authenticated against the server’s store could access another project with the same tenant. Authorize the resolved root explicitly, restrict this facility to an opted-in local server, preserve the authenticated actor and bind each store to the request deadline. `plan-v4.html:36–40`, `auth.ts:298–319,414–438`, `boot.ts:455–478`. Define busy-write behaviour and test the actual ledger rows alongside the response.

2. **1.1 · high · R2 #6 partly fixed.** The proposed parity test has incompatible baselines. Python strips snapshots, caches pins and omits recent rows, while the package command requests five recent rows. Specify separate rendering profiles, scope handling and the parsed HTTP response. Test replacement of both owned handler types across settings scopes. `hippo_context_cached.py:19–20,54–65,238–259`, `shared.ts:22`, `prompt-hook.ts:446–464`, `hook-handlers.ts:28–44`. [Claude HTTP response rules](https://code.claude.com/docs/en/hooks#http-response-handling)

3. **1 · high · R2 #1 partly fixed.** The 100× promise still applies only to opt-in HTTP. The package default targets roughly 32×, and the supplied timing script runs Node directly. Publish matched installed-hook measurements and state which other product paths remain below the original ask. `plan-v4.html:23–30,48`, `timeit.py:7–24`.

4. **2 · high · R2 #2 partly fixed.** The deletion arithmetic works, but the proposed cuts remain spending targets without identified code that can safely go. The pilot should produce a named deletion inventory and measured net savings before committing to half. Correct the conflicting target at `plan-v4.html:133`. The tracked count reproduces using `git ls-files -z` over TS, TSX, JS, MJS, CJS, Python, Astro, shell and PowerShell.

5. **3 · high · R2 #3 partly fixed.** The changelog count reproduces, but `noprop` still closes an unfulfilled property and the schema cannot represent the intermediate states in its own machine. Require a source-to-defect reconciliation, retain uncovered defects as open, and require the named property to fail on a rebuilt plant. Rename replay is fixed. `plan-v4.html:148–203`, `git show -s --format=%B 51b62d618`.

6. **4 · high · R2 #4 partly fixed.** Triggers and cross-layer rules are included, but proof fields remain optional and the smallest lost-update example cannot establish the full store-lock or ledger contract. Require model, bound, justification and implementation correspondence for every proved row. Keep unresolved domains open. `plan-v4.html:208–243`, `src/db/migrations/v14.ts:15–33`.

7. **5.2 · high · R2 #8 partly fixed.** Worker protection and merged coverage floors are addressed. The nightly replay still lacks a separate budget, and a test with no recorded mutant kills can disappear despite owning unique behaviour. Protect contract owners and measure one complete mutation and replay pilot before pruning. `plan-v4.html:202,330`, `AGENTS.md:26`, `vitest.config.ts:145–153`.

8. **5 · med · R2 #9 partly fixed.** Separate PR budgets are present, but retrieval PRs already exceed the three-minute headline, and the exhibit omits `open-core` and `server-json`. Publish complete job totals, queue time and measured critical paths from the same revision. `plan-v4.html:267–278`, `.github/workflows/ci.yml:194–224`.

9. **5.1 · med · R2 #14 fixed, R2 #9 release concern partly fixed.** Retrieval changes now trigger micro-eval, and the displayed suite condition preserves tag pushes. Add the actual caller input and filters for node-floor, Windows Hermes and the replacement Windows lane, retaining its temp and symlink settings. `plan-v4.html:284–307`, `npm-publish.yml:30–44`, `ci.yml:292–344,380–389`. [GitHub reusable workflow context](https://docs.github.com/en/actions/reference/workflows-and-actions/reusing-workflow-configurations#github-context)

10. **1.1 · med · R2 #13 partly fixed.** Transcript receipt checking addresses dropped replies, but a previously received block can survive in transcript history after compaction. Match the session’s current block after its latest compaction boundary and preserve periodic reinjection. `tests/_helpers/host-transcript.ts:178–219`, `tests/store/prompt-hook-context.process.test.ts:345–355`.

11. **5.2 · med · R2 #15 partly fixed.** `disableBail` is correct, but the plan still needs a two-killer control mutant and a repeat run proving that the retained tests kill the original mutants and plants. Pin compatible versions in the lockfile. `plan-v4.html:330,341–346`. [Stryker configuration](https://stryker-mutator.io/docs/stryker-js/configuration/#disablebail)

12. **1.2 and 2.1 · low · R2 #7 and #10 fixed in principle.** The revised SQL preserves admission, ties and live time terms. The snapshot captures flag kinds, regexes and signatures. Keep the differential tests and consumer fixtures, subject to the implementation issues below. `plan-v4.html:69–80,109–122`.

13. **1.1 and order · low · R2 #12 and #11 fixed.** `/v1/context/prompt` clears the commercial identifier check. [#1347](https://github.com/kitfunso/hippo-memory/pull/1347) has merged as `e2547e267`, outside the reviewed worktree. Refresh that baseline, then coordinate the affected changes with [#1317](https://github.com/kitfunso/hippo-memory/pull/1317) and its stacked [#1319](https://github.com/kitfunso/hippo-memory/pull/1319). `scripts/checks/check-open-core.mjs:12–13`, `plan-v4.html:364–365`.

**New findings**

14. **1.2 · high.** The proposed ambient cache optimizes work the pinned prompt path never performs. `src/api/context/context.ts:83–92,258–281` explicitly skips ambient tallies for pinned-only requests. Profile the actual hook with its payload, recorder and authentication enabled. Defer the cache unless a separate recall measurement justifies it.

15. **2.1 · high.** Exporting `GLOBAL_FLAGS` solely for the snapshot violates a repository rule and would fail CI. Exercise `help` and `version` through the existing parser and CLI owners instead. `plan-v4.html:122`, `src/surface/cli/flags.ts:19,53–66`, `AGENTS.md:27`, `scripts/lib/export-purity.mjs:249`, `ci.yml:86–87`.

**Overall verdict — Revise before implementation. 79/100.**