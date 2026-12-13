<verification>
Claim: Plan v4 still has blocking issues on normal execution paths.
Source: Read of `../plan-v4.html:32–80,108–122`, `src/api/context/context.ts:83–92`, `src/api/prompt-hook.ts:399–464` and `scripts/lib/export-purity.mjs:245–254` at `43b8f694f`.
Quoted: “Scope detection and delivery-ledger events are CLI-only.”
</verification>

**Revise before implementation.** The biggest discovery is that the proposed ambient-cache optimization targets work the prompt hook already skips.

I completed the plan, previous-review, source, CI and PR checks. I used existing CI results for runtime evidence. No files were changed or tests run.

## Round-two findings

The numbers below follow the numbered items in `review-codex-r2.md`. Where an item covered two earlier findings, I have separated them.

1. **Claim 1 · high · Partly fixed.** The speed gates now cover several paths, but only opt-in HTTP promises 100×. Record matching end-to-end baselines and explicitly agree that narrower target. `plan-v4.html:23–30`, `timeit.py:7–24`.

2. **Claim 2 · high · Partly fixed.** The expanded denominator reproduces, but the deletion budgets remain guesses without a named pilot demonstrating achievable savings. Require measured net cuts before accepting the projection. `plan-v4.html:95–105,125–141`.

3. **Claim 3.1 · high · Partly fixed.** The draft promises pinned searches and separate exception counts but still gives no reconciliation procedure for the source lists. Publish the queries and require a disposition for every candidate. `plan-v4.html:157–172`.

4. **Claim 3.2 · high · Fixed.** The clean, planted and restored builds distinguish assertion failures from infrastructure failures, and both sides of moves trigger replay. Retain those gates. `plan-v4.html:147–154,202`.

5. **Claim 4 · high · Partly fixed.** Triggers and cross-layer rules are included, but proof metadata remains optional and the schedule bound only demonstrates one possible failure. Require justified bounds and implementation correspondence for every proved row. `plan-v4.html:208–244`.

6. **Claim 1.1 · high · Partly fixed.** Per-store contexts address the previous routing objection, but the editor gate authenticates against the original store before the new root is selected. Bind authorization to permitted roots explicitly. `src/surface/server/auth.ts:298–320,414–438`.

7. **Claim 1.1 · high · Partly fixed.** Observer propagation and concurrent CLI tests are promised, but the recorder lifecycle, contention policy and expected database rows remain unspecified. Reuse the CLI lifecycle and define those assertions. `plan-v4.html:36–40,57`, `src/api/ledger-db.ts:99–125,152–164`.

8. **Claim 1.1 · high · Partly fixed.** One mode and a stable environment key are improvements, but the installer still needs ownership rules for HTTP handlers, Python wrappers and settings scopes. `plan-v4.html:34–57`, `src/surface/hooks-install/rules/hook-handlers.ts:28–48`.

9. **Claim 1.1 · high · Unfixed.** The parity test promises identical bytes from two existing implementations with different behavior. Specify separate compatibility profiles and the HTTP response adapter. `plan-v4.html:52`, `hippo_context_cached.py:19–20,54–65,238–259`, `src/api/prompt-hook.ts:446–464`.

10. **Claim 1.2 · high · Fixed for correctness.** The draft retains admission and tie ordering, leaves time-dependent terms live and rejects an inexact cache. Keep the differential gate. `plan-v4.html:69–79`, `src/store/sqlite/recall/search-rows.ts:224–244`.

11. **Claim 5.2 · high · Partly fixed.** Worker protection, merged coverage floors and a round budget are explicit, but nightly replay has no separate capacity estimate. Measure both workloads during the pilot. `plan-v4.html:202,330`.

12. **Claim 5 · high · Partly fixed.** Ordinary and retrieval budgets are separate, but the displayed baseline still predates this head and omits jobs. Replace it with the [actual reviewed-head run](https://github.com/kitfunso/hippo-memory/actions/runs/46383591215).

13. **Claim 5.1 · med · Partly fixed.** The explicit release input and separate notifier are sound, but only the `suite` condition is shown. Supply every job filter, both callers and the Windows environment. `plan-v4.html:280–307`, `.github/workflows/ci.yml:290–344,380–389`.

14. **Claim 2.1 · med · Partly fixed.** Flag kinds and consumer types are addressed, but the proposed global-flag export violates the repository rules and the regex check targets the wrong table. `plan-v4.html:109–122`, `AGENTS.md:27`.

15. **Order · med · Fixed.** The area pilot and merge dependencies are explicit. Refresh the dependency list because [#1347](https://github.com/kitfunso/hippo-memory/pull/1347) has merged, while [#1317](https://github.com/kitfunso/hippo-memory/pull/1317) and [#1319](https://github.com/kitfunso/hippo-memory/pull/1319) remain open and stacked.

16. **Claim 1.1 · high · Fixed.** The revised `/v1/context/prompt` URL avoids the `v1/hooks` check. Keep the feature explicitly local to installations holding their own stores. `scripts/checks/check-open-core.mjs:12–14`, `CONTRIBUTING.md:13`.

17. **Claim 1.1 · high · Partly fixed.** Resending after a dropped reply is specified, but transcript contents alone do not establish whether pins remain in the active context. Define the receipt and compaction rules. `plan-v4.html:39,366`, [Claude Code hook inputs](https://code.claude.com/docs/en/hooks#common-input-fields).

18. **Claim 5.1 · high · Fixed.** The broader micro-eval trigger covers retrieval, scoring, store and fixture changes. Preserve the existing embedding and reranker paths when translating that into filters. `plan-v4.html:307`, `.github/workflows/ci.yml:246–288`.

19. **Claim 5.2 · med · Partly fixed.** `disableBail` addresses early exit, but the draft still lacks the two-killer calibration and retained-suite replay. Add both before deleting tests. `plan-v4.html:330–351`, [Stryker configuration](https://stryker-mutator.io/docs/stryker-js/configuration/#disablebail).

## New findings

### Blocking issues

1. **Claim 1.2 · high — The performance profile measures a different operation from the one being optimized.**

   `assembleContext` explicitly skips `recordRetrieval` for pinned-only requests. `readAmbientState`, which calls `ambientTallies`, sits inside that skipped branch. The installed hook always passes `--pinned-only`.

   **Evidence:** `src/api/context/context.ts:83–92,258–283`, `hippo_context_cached.py:19–20`, `plan-v4.html:62–79`.

   **Fix:** Profile the exact prompt request through `buildPromptHookContext`, including authentication, project resolution, ledger writes and serialization. Remove ambient caching from the hook workstream unless that trace independently demonstrates a cost. Benchmark ordinary context retrieval separately.

2. **Claim 1.1 · high — One authenticated server can inadvertently widen access across project stores.**

   Stable API keys are looked up in `opts.store`. The editor gate confirms a writable role there. It establishes no entitlement to a second database selected from `payload.cwd`. Matching tenant strings do not establish that entitlement either.

   **Evidence:** `src/surface/server/auth.ts:298–320`, `src/surface/server/api-key.ts:96–116`, `src/surface/server/route-table.ts:298–324`.

   **Fix:** Make multi-store service an explicit local configuration with an authorized set of resolved roots and tenants. Reject unregistered roots before opening them. Keep ordinary API-key and resolver callers confined to their authorized stores. Include a test with two unrelated stores sharing the default tenant.

3. **Claim 1.1 · high — The proposed parity contract fails on ordinary prompts containing enough pinned memories.**

   Python obtains static pins without a prompt, then extracts live recall from a second call. The package command assembles both together, reserving part of its budget for recall. Consequently, even identical stores and prompts can produce different pinned selections.

   **Evidence:** `hippo_context_cached.py:79–84,105–130,238–257`, `src/api/context/context-select.ts:98–118`, `src/api/context/context-plan.ts:180–194`.

   **Fix:** Preserve the installed Python behavior as one profile and package behavior as another. Test a store whose pins exceed the reserved share, a snapshot, an updated pin and a prompt with no matches.

4. **Claim 1.1 · high — Python holdout behavior conflicts with the product’s documented holdout guarantee.**

   Python selects cached static content before live recall checks the current session's pilot arm. An existing cached block can therefore reach a holdout session even when live recall returns nothing.

   **Evidence:** `hippo_context_cached.py:238–259`, `src/api/prompt-hook.ts:419–424`, `README.md:906–914`.

   **Fix:** Evaluate holdout before selecting any cached content. Record this specific departure from Python parity as a defect correction and test a warm cache followed by a holdout session.

5. **Claim 1.1 · high — The new route lacks an executable input and output contract.**

   The helper expects a separate session ID and caller project, and returns an object containing `stdout`, `arm` and `staticHash`. Returning that object directly does not supply Claude Code's expected hook response. The existing parity owner also explicitly supplies continuity and handoff options.

   **Evidence:** `src/api/prompt-hook.ts:359–375,406–443`, `tests/store/prompt-hook-context.process.test.ts:148–183`, [Claude Code HTTP response handling](https://code.claude.com/docs/en/hooks#http-response-handling).

   **Fix:** Validate the event and bounded identifiers, derive project identity from the actual cwd, pass `continuity: 'pointer'` and `ownHandoffOnly: true` for package parity, then send the parsed `stdout` object or an empty successful response. Compare the actual HTTP response body.

6. **Claim 1.1 · high — A machine-wide HTTP installation cannot implement the declared per-folder command fallback.**

   The draft selects one mode per machine, then assigns other-tenant folders to command mode. A native HTTP failure does not launch a command, and the shipped Claude plugin already registers its own prompt handler.

   **Evidence:** `plan-v4.html:34–48,366`, `extensions/claude-code-plugin/hooks/hooks.json:45–61`, [Claude Code hook execution and failure handling](https://code.claude.com/docs/en/hooks).

   **Fix:** Use one dispatcher on installations requiring per-folder fallback. Offer direct HTTP only where every eligible folder is supported, or demonstrate mutually exclusive installation scopes including the plugin. Test that exactly one handler delivers each prompt.

7. **Claim 1.1 · high — The server and CLI have different SQLite contention behavior.**

   The hook preset waits up to one second and skips subsequent busy writes. The server preset waits 250 ms without that same fail-fast setting. A CLI writer can therefore change which ledger operations succeed under the proposed transport.

   **Evidence:** `src/db/open.ts:14–20`, `src/store/sqlite/runtime/request-scope.ts:16–24,42–54`, `src/store/sqlite/ledger/ledger.ts:178–191`, `src/store/sqlite/runtime/executor.ts:325–350`.

   **Fix:** Specify the hook's lock-wait policy inside the server, preserve best-effort ledger behavior and prohibit blind retries after an unknown commit result. Assert prompt output, pilot arm, token rows, delivery event and candidates while an independent CLI writer holds the database.

8. **Claim 1.1 · high — Reusing the server’s environment can violate a caller’s read-only setting.**

   A daemon already running with writes enabled does not receive the invoking shell's `HIPPO_READ_ONLY` setting through the standard Claude prompt payload. The command client can consequently turn a read-only invocation into a ledger write.

   **Evidence:** `README.md:1125`, `src/surface/cli/serve.ts:110–113`, `src/api/ledger-db.ts:53–73,99–108`, [Claude Code UserPromptSubmit input](https://code.claude.com/docs/en/hooks#userpromptsubmit-input).

   **Fix:** Keep read-only calls on the existing CLI path or propagate an authenticated restriction that can only reduce privileges. State how native HTTP installations handle read-only sessions and active scope overrides.

9. **Claim 2.1 · high — The proposed `GLOBAL_FLAGS` export fails the existing CI policy.**

   `GLOBAL_FLAGS` is a private constant. The test-only export checker exempts qualifying functions and classes, excluding constants of this shape.

   **Evidence:** `src/surface/cli/flags.ts:18–29`, `AGENTS.md:27`, `scripts/checks/check-test-only-exports.mjs:51–67,118–125`, `scripts/lib/export-purity.mjs:245–254`, `.github/workflows/ci.yml:86–87`.

   **Fix:** Exercise global flags through `isKnownFlag`, `flagKind`, `undeclaredFlags` and the existing CLI owner. Keep the constant private.

10. **Claim 5.2 · high — Set cover can delete the sole test for an unmutated behavior.**

    A test with no attributed mutant or historical plant contributes nothing to the proposed matrix. It can disappear even when it protects a distinct external guarantee. Aggregate coverage floors do not prevent that loss.

    **Evidence:** `plan-v4.html:311–330`, `AGENTS.md:25–27`, `vitest.config.ts:145–153`. The [Stryker Vitest runner](https://stryker-mutator.io/docs/stryker-js/vitest-runner/) always uses per-test coverage.

    **Fix:** Require preserved contract ownership as a separate constraint. Treat missing mutation attribution as insufficient evidence for deletion. Re-run the retained suite against the same mutant population and defect plants, comparing results per area.

11. **Claim 5.1 · high — The proposed no-publish tag rehearsal has no safe execution path in the existing workflow.**

    The current matching tag trigger proceeds to a real publication whenever its prerequisites pass. The proposed `full_matrix` input affects CI selection alone.

    **Evidence:** `.github/workflows/npm-publish.yml:16–19,30–49,73–86`, `plan-v4.html:300–307`.

    **Fix:** Create a nonpublishing rehearsal caller or explicitly guard publication and downstream release jobs before a matching tag is used. Exercise the full reusable workflow with the release caller's permissions.

### Other material issues

12. **Claim 2 · med — The pilot reports against an obsolete size target.**

    The frozen count is 451,317 lines, making the maximum remaining count 225,658. The pilot instead cites 225,444. The proposed budget leaves 225,617, only 41 lines below the correct ceiling.

    **Evidence:** `plan-v4.html:96–105,133`. I reproduced the denominator by counting nonblank lines from `git ls-files -z` for `.ts`, `.tsx`, `.js`, `.mjs`, `.cjs`, `.py`, `.astro`, `.sh` and `.ps1`.

    **Fix:** Generate both exhibits from one frozen manifest and explicitly classify the remaining `.mts`, CSS, SQL and workflow files. Include new patches, fixtures and generated source in the accounting policy.

13. **Claim 2.1 · med — The snapshot omits real caller-visible surfaces while checking regexes in a table that cannot contain them.**

    CLI aliases are added when building `COMMAND_INDEX`. V1 routes use literal paths or patterns, while dashboard routes actually use regexes. The sketch also ignores destructive, dry-run and read-only behavior.

    **Evidence:** `src/cli.ts:168–173`, `src/surface/cli/verb-row.ts:26–45`, `src/surface/cli/verbs/objects.ts:129–135,153–156`, `src/surface/server/types.ts:275–285,293–322`, `src/surface/server/dashboard-routes.ts:36–54`.

    **Fix:** Preserve the existing alias and behavior owners, snapshot relevant verb metadata, and inspect `DASHBOARD_ROUTES` and `HOST_ROUTES` separately. Restrict the claim to the guarantees actually exercised.

14. **Claim 1.1 · med — A generic editor route also becomes available against stores for which local filesystem routing makes no sense.**

    The server binds routes without `hippoDbOnly` or a required group to arbitrary supplied stores. CI explicitly exercises a port-only store.

    **Evidence:** `src/surface/server/route-table.ts:341–350`, `.github/workflows/ci.yml:227–244`, `src/api/context/context-plan.ts:90–108`.

    **Fix:** Declare the local route's store requirement, refuse unsupported stores through the existing gate and extend `tests/server/route-shapes-status.server.test.ts:101–104` and `server-route-auth-gate.server.test.ts:151–167`.

15. **Claim 1.1 · med — Checking an entire transcript per prompt opposes the latency target and can find obsolete pins.**

    Hippo already handles transcripts exceeding 100 MB, ignores sidechains and recognizes compaction boundaries. Claude documents that the transcript is written asynchronously.

    **Evidence:** `src/infra/transcript-calls.ts:13–34`, `src/surface/cli/hook-runtime.ts:132–156`, [Claude Code common input fields](https://code.claude.com/docs/en/hooks#common-input-fields).

    **Fix:** Demonstrate a real receipt fixture from the supported Claude version. Restrict checks to the active session after its last reset, retain a bounded cursor, and resend when evidence is inconclusive. Include a long-session performance gate.

16. **Claim 1.1 · med — Keeping every project's server runtime warm has an unbudgeted resource cost.**

    Each SQLite executor has one writer and two readers. Repeating that design across all 20 stores permits up to 60 worker threads, before any separately opened global stores.

    **Evidence:** `plan-v4.html:48`, `src/store/sqlite/runtime/executor.ts:164–168,495–502`, `src/store/sqlite/runtime/server-runtime.ts:78–119`.

    **Fix:** Open stores lazily, share the global runtime, bound idle runtimes and close them after outstanding requests settle. Measure memory, connections and cold project switching alongside warm latency.

17. **Claim 1.2 · med — The proposed cache invalidation can defeat the cache during ordinary operation.**

    Ledger and token writes commit to the same database as memory rows. A database-wide change counter therefore invalidates unrelated ambient results, and a server-wide cache cannot compare `data_version` values across reader connections.

    **Evidence:** `src/api/prompt-hook.ts:286–302,328–335`, `src/store/sqlite/runtime/executor.ts:164–168`, [SQLite data_version](https://sqlite.org/pragma.html#pragma_data_version).

    **Fix:** First remove this optimization from prompt work. For ordinary context, measure cache hit rates under actual ledger traffic and keep any cache connection-local unless a narrower invalidation mechanism is justified.

18. **Claim 1.3 · med — A one-file CLI bundle can relocate module-relative assets and worker paths.**

    The package root walks three directories upward from `import.meta.url`. The SQLite executor also resolves a worker entry relative to its module. Flattening those modules changes their reference points unless the build compensates.

    **Evidence:** `src/base/config/package-root.ts:4–13`, `src/store/sqlite/runtime/executor.ts:30`, `bin/hippo.js:6–8`.

    **Fix:** Test a small standalone version/help entry first. If bundling wins, test the installed tarball's version, assets, server startup, workers and optional imports before accepting the speed result.

19. **Claim 3.1 · med — The defect inventory omits an important release-note category.**

    I reproduced the 672 `Fixed` bullets, but found another 148 bullets under `Security` headings. The reviewed head itself has a behavioral security fix in an unfolded fragment.

    **Evidence:** `changelog.d/fix-shared-store-no-global-target.md:1–3`, `CHANGELOG.md:23,59,89`, `git show -s --format=%B 51b62d618`. For the counts, match `^### Fixed[^\n]*` and `^### Security[^\n]*` separately and count top-level `- ` bullets until the next heading.

    **Fix:** Include security sections and pending fragments in discovery. Reconcile overlaps by behavior and retain unresolved rows until every source candidate is accounted for.

20. **Claim 3.2 · med — A successfully applied patch can cease to represent the original defect.**

    A named assertion failing proves sensitivity to that planted change. It does not establish that a rewritten plant recreates the historical faulty behavior after a refactor.

    **Evidence:** `plan-v4.html:148–169,175–202`, `git show -s --format=%B 51b62d618`, which describes separate decay and quality-audit failures.

    **Fix:** Store the original observable failure and a reproducible counterexample alongside each plant. Require a moved or rewritten plant to reproduce that failure, including the same relevant assertion, before retaining `proved`.

21. **Claim 4 · med — The invariant catalogue can close without demonstrating completeness.**

    Its source union lists categories but contains no extraction procedure, coverage denominator or rejection rule for newly introduced uncatalogued transitions. Even `model`, `bound`, `establishes` and `proof` remain optional for a proved row.

    **Evidence:** `plan-v4.html:222–246`, `src/db/migrations/v14.ts:15–35`, `src/store/sqlite/runtime/rule-sql.ts:91–110`.

    **Fix:** Generate candidate inventories from the migrated schema and source, track explicit dispositions, and make proof fields mandatory by status. For concurrency, enumerate the actual read, decision, write and commit boundaries and check the model against real executions.

22. **Claim 5 · med — The reviewed-head CI results change the baseline and expose an existing Windows failure outside the proposed lane.**

    The [merged coverage job](https://github.com/kitfunso/hippo-memory/actions/runs/46383591215/job/141730872966) reports 14,736 cases including skips, with function coverage of 96.62% against a 95% floor. The [Windows job](https://github.com/kitfunso/hippo-memory/actions/runs/46383591215/job/141728323630) timed out in a unit test.

    **Evidence:** `tests/store/summaries-batch-children.test.ts:16–43`, `vitest.config.ts:67–79,145–153`.

    **Fix:** Use this run as the historical comparison, establish a green baseline before removing lanes, and keep Windows-sensitive store tests in the targeted lane. Do not count the existing timeout as a regression caused by this plan.

23. **Claim 5.2 · med — Protecting compiled execution considerably increases the required cut elsewhere.**

    The merged job contains 2,542 process cases and 2,660 server cases. If the pilot conservatively protects both projects, only 2,158 cases remain available under the proposed 7,360 ceiling for everything else, including new properties.

    **Evidence:** [Merged coverage log](https://github.com/kitfunso/hippo-memory/actions/runs/46383591215/job/141730872966), grouping each file's reported test count by Vitest project, and `plan-v4.html:278,330`.

    **Fix:** Classify compiled execution at the contract level and publish the achievable reduction after protecting those owners. Separate the cost of additional generated property examples from the number of named tests.

24. **Claim 5.2 · med — The mutation and replay budgets are ceilings without throughput evidence.**

    The reviewed Linux jobs spent 14–16 seconds each building. Rebuilding every planted and restored variant independently consumes a substantial part of the proposed budget before any mutation tests run.

    **Evidence:** [Reviewed-head CI jobs](https://github.com/kitfunso/hippo-memory/actions/runs/46383591215), `package.json:41`, `plan-v4.html:148–154,202,330`.

    **Fix:** Measure builds, plant applications, test execution and mutation throughput on one representative area. Pin compatible dependency versions, specify the maximum mutations per round and record remaining work when the budget expires.

25. **Claim 5.1 · med — The three-minute promise is already exceeded by the retrieval budget.**

    The retrieval exhibit explicitly allows 200 seconds. The ordinary path allocates its entire 180 seconds to the test shards and dependent coverage job, leaving no scheduling margin. `open-core` and `server-json` also consume runner time.

    **Evidence:** `plan-v4.html:267–278`, `.github/workflows/ci.yml:166–184,194–225`.

    **Fix:** State separate ordinary and retrieval objectives, include queue time and all jobs, and measure the resulting distribution across representative PRs.

26. **Claim 5.1 · low — The release condition is safer than the draft implies.**

    A reusable workflow retains its caller's GitHub context, so the shown `github.event_name != 'pull_request'` condition already admits the npm tag push. The explicit boolean is useful for clarity and future callers.

    **Evidence:** `.github/workflows/npm-publish.yml:16–35`, [GitHub reusable workflow context](https://docs.github.com/en/actions/reference/workflows-and-actions/reusing-workflow-configurations#github-context).

    **Fix:** Retain the explicit input consistently across the filters. Give the scheduled workflow a distinct name and keep issue-writing permission confined to its notification job.

27. **Order · low — The remaining work should start with a smaller experiment.**

    The draft starts the speed programme alongside shard balancing while its main performance attribution is still wrong and the retrieval PRs remain open.

    **Evidence:** `plan-v4.html:364–365`, [#1317](https://github.com/kitfunso/hippo-memory/pull/1317), [#1319](https://github.com/kitfunso/hippo-memory/pull/1319).

    **Fix:** Start shard balancing, exact hook profiling and CLI startup measurement immediately. Follow with one area covering defect discovery, proof, cuts, replay and retained coverage. Expand the machinery only after that area establishes its cost and savings.

I treated unusual timing, external tampering and range extremes as limits. The blocking findings above concern ordinary project switching, prompt delivery, installed configurations, test deletion and CI execution.

**Overall verdict: Revise before implementation — 75/100.**