<verification>
Claim: Plan v4 still has normal-use blockers in prompt delivery, store authorization and CI.
Source: Read and Grep of `plan-v4.html:23–367`, `src/api/context/context.ts:83–93`, `src/surface/server/auth.ts:394–446`, `.github/workflows/token-eval.yml:9–59`, and GitHub Actions logs for commit `43b8f694f`.
Quoted: `const recorded = plan.pinnedOnly ? { items, ambientState: undefined } : await recordRetrieval(...)`
</verification>

**Revise before implementation.** The draft has improved, particularly on replay, coverage and sequencing. The biggest remaining problem is that the speed plan optimizes work the prompt hook never performs.

## Round 2 findings

1. **Claim 1 · high · Partly fixed.** The 100× target still covers only opt-in HTTP, while the default command target is about 32×. The available installed-hook measurements use Hippo 3.19.0, against 3.21.0 here. Rebaseline both modes on the reviewed commit and explicitly record the narrower promise. `plan-v4.html:23–30,48`, `h100/speed_baseline.py:13–35`, `h100/speed-baseline.jsonl`, `package.json:3`.

2. **Claim 2 · high · Partly fixed.** The 451,317-line denominator and cut arithmetic reproduce, but the area budgets describe desired savings without identifying enough removable code. Require a named inventory of cuts and measured pilot savings before committing to half. `plan-v4.html:95–105,125–141`, `git ls-files -z`.

3. **Claim 3 · high · Partly fixed.** The defect ledger separates exceptions, but `noprop` still closes a defect without a property and discovery lacks a reconciliation check. Require every source candidate to map to a defect or an evidenced exclusion. `plan-v4.html:156–199`, `git show -s --format=%B 51b62d618`.

   **Claim 3.2 · high · Fixed.** Clean, planted and restored builds are distinguished, and both sides of a move select affected plants. Preserve this requirement. `plan-v4.html:148–154,202`.

4. **Claim 4 · high · Partly fixed.** Trigger and cross-layer discovery are now included, but the model, bound, implementation relationship and proof remain optional even for a proved row. Make those fields mandatory for that state. `plan-v4.html:208–244`, `src/db/migrations/v14.ts:15–46`.

5. **Claim 1.1 · high · Partly fixed.** The editor gate authenticates against the served store before `contextForRoot` changes stores. Require explicit authorization for every permitted destination root and tenant. `plan-v4.html:36–38`, `src/surface/server/auth.ts:298–320,394–446`.

   **Claim 1.1 · high · Partly fixed.** Passing the observer improves coverage, but the plan still omits recorder creation, flushing, partial-write handling and retry decisions. Specify the complete lifecycle and assert the resulting rows under contention. `src/api/prompt-hook.ts:421–437`, `src/api/ledger-db.ts:99–125,155–164`.

6. **Claim 1.1 · high · Partly fixed.** One installed mode and stable credentials are specified, but the installer still needs ownership rules for HTTP handlers, the Python handler and settings across scopes. Test actual Windows launcher inheritance and uninstall. `plan-v4.html:34–57`, `src/surface/hooks-install/rules/hook-handlers.ts:28–49`.

   **Claim 1.1 · high · Unfixed.** The draft still promises identical bytes from two existing hooks with different behavior. Define separate compatibility profiles and return the parsed hook response object, or an empty successful response. `hippo_context_cached.py:19–20,54–65,123–130`, `src/api/prompt-hook.ts:340–344,446–464`.

7. **Claim 1.2 · high · Partly fixed.** Admission, ties and time-sensitive calculations are protected, but cache invalidation must also distinguish database connections and every admission filter. Keep caching out of the first optimization. `plan-v4.html:69–79`, `src/store/sqlite/recall/candidates.ts:336–355`, [SQLite data_version](https://sqlite.org/pragma.html#pragma_data_version).

8. **Claim 5.2 · high · Partly fixed.** Worker and compiled tests, coverage floors and a mutation budget are covered. Nightly plant replay still has no separate compute budget. Measure both before scaling. `plan-v4.html:202,330`, `vitest.config.ts:145–153`.

9. **Claim 5 · high · Partly fixed.** Ordinary and retrieval budgets are separate, but the frozen test count still comes from the older run. The reviewed commit reports 14,736 cases. Regenerate the baseline from the [merged coverage job](https://github.com/kitfunso/hippo-memory/actions/runs/46383591215/job/141730872966). `plan-v4.html:267–278`.

   **Claim 5.1 · med · Partly fixed.** The nightly notifier and release input are described, but the diff still omits the caller change, remaining filters and Windows replacement job. Include the complete job graph and preserve its environment. `plan-v4.html:284–307`, `.github/workflows/ci.yml:292–344,380–389`, `.github/workflows/npm-publish.yml:30–44`.

10. **Claim 2.1 · med · Partly fixed.** Flag kinds and consumer type fixtures are covered, but the proposed global flag export violates the test-only export rule, and the regex branch never sees dashboard routes. Use the existing CLI parser and dashboard owners. `plan-v4.html:111–122`, `AGENTS.md:27`, `src/surface/server/types.ts:277–285`.

11. **Order · med · Fixed, with a status update.** The pilot and dependency ordering are sensible. [#1347 has merged](https://github.com/kitfunso/hippo-memory/pull/1347), while [#1317](https://github.com/kitfunso/hippo-memory/pull/1317) remains open and [#1319](https://github.com/kitfunso/hippo-memory/pull/1319) remains stacked on it. Refresh the affected baselines accordingly. `plan-v4.html:364–365`.

12. **Claim 1.1 · high · Partly fixed.** `/v1/context/prompt` clears the literal open-core check, but the route still needs an enforceable local-only boundary. Keep remote hook serving in the add-on. `scripts/checks/check-open-core.mjs:12–24`, `CONTRIBUTING.md:13`, `src/surface/server/route-checks.ts:20–42`.

13. **Claim 1.1 · high · Unfixed.** `receiptCheck(transcript_path)` assumes an undocumented delivery receipt. Claude documents that injected context produces no visible transcript entry. Retain client-side acknowledgement where deduplication matters and define HTTP resend behavior independently. `plan-v4.html:39,366`, [Claude Code prompt output](https://code.claude.com/docs/en/hooks#userpromptsubmit-decision-control).

14. **Claim 5.1 · high · Fixed in intent.** Retrieval, store, scoring and fixture changes now retain micro-eval. Encode those filters and test representative paths. `plan-v4.html:307`, `.github/workflows/ci.yml:246–288`.

15. **Claim 5.2 · med · Partly fixed.** `disableBail` is correct, but compatible versions, the two-killer validation and retained-suite rerun remain absent. Add those checks before any deletion. `plan-v4.html:330,341–351`, [Stryker configuration](https://stryker-mutator.io/docs/stryker-js/configuration/#disablebail).

## New findings

### High severity

16. **Claim 1.2 · high.** The profile attributes 125 ms of prompt latency to two scans that pinned prompts skip entirely. `src/api/context/context.ts:83–93,219–283` calls `readAmbientState` only through non-pinned retrieval. The hook sets `pinnedOnly: true` at `src/api/prompt-hook.ts:452–455`. Profile the exact installed prompt invocation and remove ambient caching from its critical path.

17. **Claim 1.1 · high.** An ordinary editor credential for one store could gain access to other stores carrying the same tenant name. `src/surface/server/api-key.ts:96–116` verifies the key against one store, while `src/surface/server/route-table.ts:298–325` checks its role. A matching tenant string establishes no additional store grant. Bind a dedicated local credential to an explicit set of initialized roots and reject other destinations before opening them.

18. **Claim 1.1 · high.** The draft contradicts itself by installing one mode per machine while promising command mode for individual folders with different tenants. `plan-v4.html:34,45–48,366`. A failed native HTTP request cannot invoke the command client. Use one command dispatcher on mixed-tenant machines, or configure mutually exclusive handlers by project and verify the merged settings. [Claude Code HTTP handling](https://code.claude.com/docs/en/hooks#http-response-handling).

19. **Claim 1.1 · high.** The proposed server helpers do not exist at the cited locations. `src/host/project-identity.ts:187` exports `getHippoRoot`, `src/surface/server/prompt-hook-context.ts:15` exports `promptHookContext`, and `src/api/prompt-hook.ts:406` exports `buildPromptHookContext`. Specify the new adapters, including how raw `session_id`, project identity, aliases, active scope and host event become a `PromptHookRequest`. Use `src/host/project-identity.ts:74–115` and `src/surface/cli/context.ts:272–307` as the reference.

20. **Claim 1.1 · high.** The Python cache and a single server render can select different pins even with identical flags. Python fetches pins without the prompt, then attaches live recall. The server reserves part of the pin budget when a prompt is present. `hippo_context_cached.py:238–257`, `src/api/context/context-select.ts:98–118`. Add a nearly full pin-budget fixture and explicitly choose which behavior each mode preserves.

21. **Claim 1.1 · high.** The Python hook can print cached static content independently of a live holdout decision. `hippo_context_cached.py:238–259` merges cached pins with live recall, while `src/api/prompt-hook.ts:421–422` returns nothing for a holdout. Define holdout as an intentional compatibility exception and test that neither mode emits cached content for it.

22. **Claim 1.1 · high.** One cached context per store would retain request-specific identity, cancellation and deadline state. The server deliberately creates store views per request at `src/surface/server/boot.ts:455–479`, and builds fresh actor and reach information at `auth.ts:414–446`. Cache only the store runtime. Rebuild the context, configuration, reach, ledger and caller state for each request.

23. **Claim 1.1 · high.** The command client's fallback can duplicate accounting if the server committed before the response was lost. Delivery duplicate detection still inserts an event, and token writes are attempted separately. `src/store/sqlite/ledger/delivery-ledger.ts:294–318`, `ledger.ts:131–190`, `runtime/executor.ts:325–350`. Allow automatic fallback before dispatch or after a confirmed non-write. Define the outcome of an uncertain write and test it.

24. **Claim 1.1 · high.** HTTP and CLI hooks have different SQLite contention policies. The hook waits once and then skips later blocked writes, while the server uses its own preset. `src/store/sqlite/runtime/request-scope.ts:18–24,42–55`, `src/db/open.ts:14–20`, `src/db/request-stores.ts:103–110`. Set an end-to-end hook deadline and specify which ledger failures may be dropped without losing the response. Check pilot, token, event and candidate rows from a simultaneous CLI writer.

25. **Claim 1.1 · high.** The new filesystem-dependent route can run on a port-only or shared server unless explicitly gated. `src/surface/server/route-table.ts:341–350` already supports `hippoDbOnly`. Use that gate, refuse shared hosting for the local endpoint, and add a 501 test proving that no operator database or transcript is opened. `tests/server/server-other-store-fails-closed.server.test.ts:123–149`.

26. **Claim 5 · high.** The three-minute PR promise excludes a separate workflow that runs on ordinary source changes. `.github/workflows/token-eval.yml:9–32,42–59` launches fourteen jobs. A [Windows Codex job on the reviewed commit](https://github.com/kitfunso/hippo-memory/actions/runs/46383591140/job/141728323039) alone occupied over five minutes. Include token-eval and security checks in the PR budget, measuring elapsed time from submission to the final required result.

27. **Claim 5.2 · high.** A test that catches no selected mutant or historical plant remains eligible for deletion even when it is the sole owner of a public behavior. `plan-v4.html:310–330`, `AGENTS.md:25–27`. Make contract owners mandatory inputs to the retained set. Require evidence of replacement for each removed owner, including tests whose mutation row is empty.

28. **Claims 3.2 and 5.2 · high.** A replay running one named assertion cannot establish which other tests catch that defect, yet the pruning algorithm assumes it has that information. `plan-v4.html:148–154,176,312–327`. Separate the named regression check from a full affected-owner run that records every failing assertion. Replay the retained owners before deleting anything.

29. **Claim 2.1 · high.** Exporting `GLOBAL_FLAGS` solely for the snapshot will fail the repository's existing CI check. It is a private object at `src/surface/cli/flags.ts:19`, and the purity exemption requires a callable at `scripts/lib/export-purity.mjs:242–249`. Exercise `flagKind`, `undeclaredFlags` and `parseArgs` through the existing owners. `.github/workflows/ci.yml:86–87`.

30. **Claim 1.1 · high.** Registering the route without updating the existing inventories makes CI fail immediately. The affected checks include `tests/server/member-write-inventory.test.ts:49–61`, `route-shapes-status.server.test.ts:101–114`, `server-route-auth-gate.server.test.ts:151–153` and `server-no-direct-open.server.test.ts:232–245`. Update these owners in the route PR, including the local-file inventory if the route is restricted correctly.

31. **Claim 3 · high.** The discovery method misses fixes published outside `### Fixed`. The reviewed head itself has an unreleased store-isolation fix under `changelog.d/fix-shared-store-no-global-target.md:1–3`, and `CHANGELOG.md:23–25` contains another security fix. Include security sections and pending fragments, reconcile them with commits and issues, and fail on unclassified candidates.

### Medium severity

32. **Claim 1 · med.** The server recall baseline conflates different operations. `h100/serve.log:10–17` measures `/v1/context`, while `/v1/memories` calls `retrieve` at `src/surface/server/routes/recall.ts:36–49`. Benchmark prompt recall, ordinary HTTP recall and MCP recall separately, with matching payloads and result checks.

33. **Claim 1.2 · med.** A server-wide `data_version` cache would compare values from different SQLite connections. The executor routes reads between two workers at `src/store/sqlite/runtime/executor.ts:235–240,495–501`. Keep any future cache on the owning database connection, discard it on replacement, and test invalidation after both CLI and server commits. [SQLite documentation](https://sqlite.org/pragma.html#pragma_data_version).

34. **Claim 1.1 · med.** Serving multiple project stores introduces worker and connection lifetimes absent from the sketch. Each executor has a writer and two readers, and the runtime owns shutdown and detached work. `src/store/sqlite/runtime/server-runtime.ts:80–121`, `executor.ts:495–501`. Reuse the lazy store pattern in `worker-store.ts:215–250`, bound idle residency and test shutdown after switching projects.

35. **Claim 1.1 · med.** The stable API key changes the timing path. Its first verification performs scrypt, and every subsequent request still checks the key record. `src/surface/server/api-key.ts:96–141`. Include first authenticated use, restart, expiry and revocation in the benchmark. Keep raw credentials out of Claude settings and verify both allowed header variables and URL policy. [Claude Code HTTP fields](https://code.claude.com/docs/en/hooks#http-hook-fields).

36. **Claim 1.1 · med.** The command-mode target does not distinguish a running server from CLI fallback. The existing server discovery reads the root's pidfile and probes `/health`. `src/surface/server/server-detect.ts:200–233`, `src/surface/cli/server-nearest.ts:17–39`. Reuse that discovery pattern, check version compatibility, and publish separate connected and standalone timings.

37. **Claim 1.3 · med.** A one-file bundle can move the meaning of `import.meta.url` and break package assets or worker entry paths. `src/base/config/package-root.ts:4–13`, `src/store/sqlite/runtime/executor.ts:27–31`, `src/surface/server/sleep-offload.ts:32`, `dashboard-reader.ts:82`. Test a packed installation outside the repository, including CLI, MCP, server workers and dashboard files. Keep the regular module build available to existing consumers.

38. **Claim 1.3 · med.** The loaded-module count becomes misleading once a bundle contains the whole dependency graph in one file. `plan-v4.html:85–89`, `src/surface/cli/verbs/health.ts:3–14`. Gate startup latency, executed bytes and initialization work alongside module count. Disable compile caching for coverage collection, as [Node recommends](https://nodejs.org/api/module.html#module-compile-cache).

39. **Claim 2 · med.** The denominator omits tracked styling, CI configuration and TypeScript declaration files while counting shell scripts and Astro. `git ls-files -- '*.css' '*.yml' '*.yaml' '*.mts' '*.sql'`. Publish the inclusion rule and separately account for executable content in HTML. Freeze the same rule for the before and after counts.

40. **Claim 2.1 · med.** The snapshot cannot detect all caller-visible changes. Flags alone miss removed-flag behavior, read-only rules and dry-run restrictions. The HTTP list also excludes host and dashboard routes. `src/surface/cli/verb-row.ts:19–45`, `src/surface/server/route-table.ts:485–490`, `dashboard-routes.ts:36–55`. Extend the existing behavior owners and retain the existing runtime export snapshot at `tests/api/public-entry-exports.process.test.ts:199–211`.

41. **Claim 3 · med.** The ledger schema cannot persist its own unfinished states, and a `proved` row can omit both test and plant. Compare `plan-v4.html:160–169` with `179–199`. Use a discriminated union with required evidence for each state, including an owner test for `noprop`.

42. **Claim 3.2 · med.** File moves are only one way plants become stale. A rewritten function, renamed test or changed fixture can invalidate evidence without a rename. `plan-v4.html:202`. Select plants from edited production files, owner tests and shared fixtures. Preserve the seed and minimized input, and fail the same PR when a selected plant stops reproducing its defect.

43. **Claim 4 · med.** The catalogue lists categories without specifying how to enumerate their members. Searching for assertions and documentation keywords misses rules implemented by ordinary branches, such as the alignment between automatic memory deletion and object backing. `AGENTS.md:36`, `src/base/memory/keep-rules.ts:19–31`, `src/store/sqlite/runtime/rule-sql.ts:93–106`. Add source-specific discovery commands, owner review and an unclassified count.

44. **Claim 4 · med.** Two writers taking two steps can demonstrate a lost update, but cannot establish the delivery ledger's transaction behavior. Its real sequence includes duplicate lookup, sequence assignment, event insertion, candidate insertion and commit. `src/store/sqlite/ledger/delivery-ledger.ts:284–318`. Model these transitions and validate representative schedules against two real SQLite connections. Report precisely what each bound establishes.

45. **Claim 5 · med.** The displayed runner budget is already short before omitted jobs. The ordinary-PR rows total 1,026 runner-seconds if the grouped entries are aggregate figures. Adding micro-eval gives 1,225 seconds, leaving little room for open-core, server-json, setup or queueing. `plan-v4.html:268–278`, `.github/workflows/ci.yml:194–225`. Publish per-job durations and concurrency assumptions, then sum actual runner time separately from elapsed time.

46. **Claim 5.1 · med.** The release caller is safe under the one condition shown because reusable workflows inherit the caller's event. The unshown filters remain the risk. `.github/workflows/npm-publish.yml:16–44`, [GitHub reusable workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/reusing-workflow-configurations#github-context). Apply the full-matrix override consistently to node-floor, Windows Hermes, micro-eval and platform suites. Test the tag graph without invoking the publish job.

47. **Claim 5.2 · med.** The mutation ceiling has no measured throughput or stopping rule. Twenty concurrent jobs can exhaust 600 runner-minutes in thirty minutes. `plan-v4.html:330`. Pilot one representative area, measure mutants and plants per runner-minute, and retain all unassessed tests when the budget expires.

48. **Claim 5.2 · med.** The plan treats `disableBail` as proof that the kill matrix is complete. The [Vitest runner](https://stryker-mutator.io/docs/stryker-js/vitest-runner/) uses per-test coverage, so tests omitted from selection cannot appear as killers. Validate known overlapping kills, test isolation and stable case identifiers across Vitest projects. Treat missing evidence as unknown.

49. **Claim 5.2 · med.** The dependency sketch's `"latest at install"` entries are invalid package version specifications. `plan-v4.html:339–351`, `package.json:102–115`. Select compatible versions against the locked Vitest installation and Node floor, commit the lockfile, and prove installation and execution with `npm ci` in the pilot.

50. **Order · med.** The plan starts speed work before settling the measurement and compatibility contracts. `plan-v4.html:364–365`. Start independent profiling and shard balancing immediately. Freeze the hook fixtures and affected baselines after the relevant PRs merge, then implement the smallest measured speed improvement before expanding the server architecture.

### Low severity and limits

51. **Claim 2.2 · low.** The area ledger still cites the obsolete target of 225,444 lines. The exhibit's denominator gives 225,658 as the maximum integer count remaining. `plan-v4.html:105,133`. Derive both displays from the same frozen count.

52. **Claim 5.1 · low.** The proposed Windows subset would miss the failure observed on this commit, a unit-test timeout in `tests/store/summaries-batch-children.test.ts:16`. [Windows job log](https://github.com/kitfunso/hippo-memory/actions/runs/46383591215/job/141728323630). Record this as a baseline limitation and track failures that escape the reduced lane. One timeout alone does not establish a product regression.

53. **Shared tooling · low.** The repository already has seeded generators, shrinking and asynchronous property checks. `tests/_helpers/property.ts:1–24,124–179`. Use those for the first pilot and add fast-check when a specific generator or state-machine requirement justifies it.

54. **Claim 1.1 · low.** Reading an entire growing transcript on every prompt could erase the intended latency gain, even if a usable receipt format were established. `plan-v4.html:39`. Prefer explicit client acknowledgements. If transcript inspection survives the design review, bound it and measure long sessions.

55. **Claim 3.2 · low.** The replay sketch uses two plant paths, `plants/D-0142.patch` and `tests/property/plants/<id>.patch`. `plan-v4.html:150,166`. Use one repository-relative convention and validate it when loading the ledger.

56. **Claim 5 · low.** The three-minute headline conflicts with the retrieval budget of 200 seconds. `plan-v4.html:267,276`. State separate targets and include queue time in both.

The plan and exhibits, previous reviews, implementation paths, workflow definitions, live PR status and available CI evidence were checked. Runtime experiments were intentionally skipped under the read-only instruction. No files or Git state were changed.

**Overall verdict — Revise before implementation. 74/100.**