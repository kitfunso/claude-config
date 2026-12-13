<verification>
Claim: The proposed speed work targets queries the prompt hook skips, and the flag snapshot would fail CI.
Source: Read and Grep of `src/api/context/context.ts:83–92`, `scripts/checks/check-test-only-exports.mjs:51–67` and `scripts/lib/export-purity.mjs:246–254`.
Quoted: `? { items, ambientState: undefined }` and `if (!d || !isCallable(d)) return { exempt: false, why: 'not a function or class' };`
</verification>

### Round 2 findings

1. **1.1 · high · R2 #5 partly fixed.** An editor key validated against store A gains no authority over store B merely because both use the same tenant. Verify an explicit grant for each permitted root, preserve request-bound store and ledger handles, and prohibit arbitrary filesystem roots. `plan-v4.html:36–40`, `src/surface/server/auth.ts:298–319,414–446`, `src/surface/server/api-key.ts:96–116`.  
   **1.1 · high · R2 #6 partly fixed.** The installer tests improve, but machine-wide HTTP mode cannot switch to command mode when a folder has another tenant, and the two existing renderers disagree on recent rows, snapshots and continuity. Define separate compatibility profiles, choose the mode before dispatch and return parsed `stdout` or an empty success response. `plan-v4.html:34–57,366`, `hippo_context_cached.py:19–20,54–65,238–259`, `src/api/prompt-hook.ts:446–464`, [Claude hook responses](https://code.claude.com/docs/en/hooks#http-response-handling).

2. **1 · high · R2 #1 partly fixed.** The 100× promise now explicitly covers opt-in HTTP alone, and the available installed-hook samples use Hippo 3.19.0 against the reviewed 3.21.0 tree. Repeat matched end-to-end measurements on the reviewed build and identify which other workloads remain below the owner's target. `plan-v4.html:23–30`, `h100/speed_baseline.py:26–59`, `h100/speed-baseline-seq.jsonl:1`, `package.json:3`.

3. **2 · high · R2 #2 partly fixed.** The area budgets add up, but they remain unsupported estimates, omit CSS and workflow code, and the pilot still uses the obsolete 225,444 target. Publish the counting script, reconcile the denominator and require measured net savings from named cuts before extrapolating. `plan-v4.html:96–105,126–141`, `git ls-files -- '*.css' '*.yml' '*.yaml' '*.mts'`.

4. **3 · high · R2 #3 partly fixed.** Discovery is promised and replay now covers both sides of moves, but `noprop` still closes a defect without a property and the ledger cannot represent its own intermediate states. Require source-to-defect reconciliation, keep uncovered defects open and require affected plants to pass replay in the cut PR. `plan-v4.html:147–172,179–202`, `git show -s --format=%B 51b62d618`.

5. **4 · high · R2 #4 partly fixed.** Trigger and cross-layer inventories are present, but optional proof fields still allow a four-step model to certify a lock whose implementation includes creation, acquisition, identity checks, retries and release. Require a justified bound, implementation correspondence and executable evidence for every proved row. `plan-v4.html:208–244`, `src/host/file-lock.ts:111–128,153–198`.

6. **5.2 · high · R2 #8 partly fixed.** Worker-backed tests, coverage floors and mutation ceilings are now protected, but the nightly rebuild-and-replay job has no measured budget and the pruning algorithm can discard an owner whose contract has no mutant. Protect contract owners, measure a pilot and budget nightly replay separately. `plan-v4.html:202,311–330`, `AGENTS.md:24–27`, `vitest.config.ts:145–153`.  
   **5.2 · med · R2 #15 partly fixed.** `disableBail` addresses first-failure reporting, but versions remain unpinned and the retained tests never have to reproduce the original kills. Pin the tools, validate a two-killer fixture and rerun the retained set before deletion. `plan-v4.html:330,341–351`, [Stryker Vitest runner](https://stryker-mutator.io/docs/stryker-js/vitest-runner/).

7. **5 · med · R2 #9 partly fixed.** Separate retrieval budgets and the release input are specified, but the headline excludes the slower retrieval path and the diff changes only `suite`. Show the Node-floor and Hermes filters, the Windows environment, the actual caller input and a no-publish tag check. `plan-v4.html:267–307`, `.github/workflows/ci.yml:292–344,380–410`, `.github/workflows/npm-publish.yml:30–44`.  
   **5.1 · low · R2 #14 fixed.** The retrieval filter now covers FTS, store, scoring and fixture changes. Keep explicit embedding and reranker paths in the executable filter. `plan-v4.html:307`, `.github/workflows/ci.yml:262–285`.

8. **1.2 · med · R2 #7 mostly fixed.** Live time terms remove the previous approximation, but `data_version` must remain tied to the same connection. Follow the existing vector index's connection-aware invalidation and test writes through both the CLI and server. `plan-v4.html:69–79`, `src/db/vector-graph-index.ts:46–67`, [SQLite documentation](https://www.sqlite.org/pragma.html#pragma_data_version).

9. **1.1 · med · R2 #13 partly fixed.** Transcript receipts can support deduplication, but a matching attachment before compaction must never suppress fresh pins. Match the current session and latest compaction boundary, resend on uncertainty and include transcript reading in the timing gate. `plan-v4.html:39,52,366`, `scripts/z10/transcript.mjs:54–57,91–103`, `tests/_helpers/host-transcript.ts:205–220`.

10. **2.1 · med · R2 #10 mostly fixed.** Flag kinds, route metadata and consumer type fixtures improve coverage, but a snapshot cannot catch handler behaviour changing behind identical signatures. Retain behaviour fixtures at the existing public boundaries. `plan-v4.html:108–122`, `scripts/checks/check-dts-diff.mjs:2–34`.

11. **1.1 · low · R2 #12 fixed for the path.** `/v1/context/prompt` clears the literal open-core check. Restrict the feature to local stores so it also respects the commercial boundary. `scripts/checks/check-open-core.mjs:12–24`, `CONTRIBUTING.md:13`.

12. **Order · low · R2 #11 fixed.** The pilot and dependency order are sound. Refresh the baseline after [#1317](https://github.com/kitfunso/hippo-memory/pull/1317) and its dependent [#1319](https://github.com/kitfunso/hippo-memory/pull/1319) merge. [#1347](https://github.com/kitfunso/hippo-memory/pull/1347) has already merged, so include its changes now. `plan-v4.html:364–365`.

### New findings

13. **1.2 · high.** The speed profile attributes 125 ms to ambient calculations that the real pinned-only prompt path skips entirely. Profile the actual hook through `promptRecallEntries` and its rare-term selection before building an ambient cache. `plan-v4.html:63–79`, `src/api/context/context.ts:83–92,258–282`, `src/store/sqlite/recall/candidates.ts:307–320`.

14. **2.1 · high.** Exporting `GLOBAL_FLAGS` solely for the snapshot violates the repository rule and fails its CI check because the constant is not callable. Test global flag behaviour through `flagKind`, `isKnownFlag` and `undeclaredFlags`, keeping the constant private. `plan-v4.html:113,122`, `src/surface/cli/flags.ts:19,53–66`, `scripts/lib/export-purity.mjs:246–254`, `.github/workflows/ci.yml:86–87`.

15. **1.1 · high.** The new editor route breaks existing exhaustive route inventories and lacks a defined policy for stores supplied through the published store interface. Declare its `hippoDbOnly` requirement and update the route, bearer, member-write and direct-open owners in the same PR. `src/surface/server/route-table.ts:341–350`, `tests/server/member-write-inventory.test.ts:49–61`, `tests/server/server-bearer-lockdown.server.test.ts:204–214`, `tests/server/server-no-direct-open.server.test.ts:232–245`, `tests/server/route-shapes-status.server.test.ts:101–103`.

**Overall verdict — Revise before implementation. 76/100, below the 90-point pass bar.**