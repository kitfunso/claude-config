# Claude adversarial review, round 10: reasoning and recommendations (read-only)

Checked and holding: `dolphin.jsonl` gives test agent costs $3.23 to $8.05, 13,539 ingestion messages in every official row and $0.00 Hatchery ingestion; the essay caption says "$0 ingest" (`sources/hatchery-essay-2026-12-06.txt:103`). The 8 new E2Mem pairs match Tables 1, 3 and 6 (A-Mem +13.5 to +21.6 in 5 of 6, +5.6 p = 0.25; Mem-alpha 71.6 +11.0/+11.2). `segcheck.jsonl` gives the left-out cells (61 to 93 segments) and 74% to 93% over the rest. Action 6 and XP2 now follow both CRITICAL benchmark rules. XP3 matches action 7; config H1 to H5 match the page. PR #1414 is OPEN at 41cafb40f, as the config roadmap says. Memory files are not tracked in the public config repo, so "Found on the way" needs no rotation.

1. P1, normal reading hits it (blocker) [summary :24 "the tests that isolate a consolidation step leaned against it" and "a curated layer on top ... not tested there"; section 3 :149 "proposed, not tested", :150 "that test isolates the merge"; section 2 :139-140]
Issue: the isolating-test list reads one way. It leaves out Hatchery's CL-Bench arm, the one test that adds a consolidation layer (a dreamed wiki with an index injected into context, essay :80) over the same raw log, with 5 runs a model: +0.227 Sonnet 5.5, +0.134 Haiku 5.5, +0.118 GPT-6 Luna, and -0.011 to +0.039 on the three strongest (essay :114-115). It also counts hippo's sleep test as isolating a step, but that test compares a whole slept store with a never-slept one (README :378, :840), and hippo's RR2 exists to find which sleep step did it ("merge, dedupe and each other step", ROADMAP.md:3685 at e03e4dd4e). This is the same whole-system problem the page uses to discount E2Mem's rows.
Fix: write "the one test of a layer over the same raw log (Hatchery's CL-Bench wiki) helped the three weaker models and did nothing on the three strongest; hippo's whole-sleep test lost 3.6 points on one scorer; Raw-RAG's Mem0 gap is untested". Drop "isolates the merge". Change row 1 and "not tested there" to "tested only on CL-Bench, not on DolphinBench".

2. P2, normal use hits it (blocker) [action 6 :198 "Only the search tool changes ... What it adds over TE11's BM25-only arm is search that the agent drives"; section 2 :141; hippo XP2 "Arm", ROADMAP.md:3730 at 41cafb40f]
Issue: the hippo arm already has agent-driven search over the same raw rows. Recall's live filter includes `kind = 'raw'` (`src/db/sql-predicates.ts:29`). The TE11 spec gives the hippo arm hippo's MCP tools or the skill with Bash, and Bash can read the SQLite file (`hippo-bench/dolphinbench-official-setup.md:178-182`). `hippo_recall` has no raw-only filter (`src/surface/mcp/tools.ts:75-150`). So the arm as written either repeats the hippo arm or needs a tool that nobody has named. Hatchery's "read a window" also has no counterpart: `hippo_assemble` rebuilds one session, and each ingestion message is its own session.
Fix: name the change from the hippo arm. For example: hook injection off, recall limited to `kind = 'raw'`, and a date-ordered neighbour read. Or drop XP2 and read the question from the hippo arm's recall logs.

3. P2, edge [section 2 :131 "Under a shortcut ingestion like this, hippo's own keyword control once beat every published Claude Code row ..., so a skipped ingestion step can raise accuracy"]
Issue: the memory rule's "the shortcut inflated our setup" is an inference. The old run also differed in about 20 other rows: native auto-memory off, a shim store with embeddings off and a shifted clock, and a 600 s timeout (`dolphinbench-official-setup.md:126-152`). So that run does not isolate ingestion. Its result (a verbatim store plus keyword search beat every published row) also fits Hatchery's thesis. Action 6 itself says capture stores the same verbatim messages under official ingestion.
Fix: "inferred, not measured; that run had many other deviations; XP2 with official ingestion tests it".

4. P2, edge [summary :23 "Most of the cost gap is ingestion, which Hatchery skipped"; Mem0 row :106; XP2 "Why"]
Issue: only the agent turns are a protocol cost that any row pays: $53.43 to $58.31 (Honcho $91.62), computed as agent_usd minus test_agent_usd in `dolphin.jsonl`. Memory processing ($26.66 to $281.79) is a design cost that a raw log avoids. Inferred: under the official setup, a raw-log row would land near Built-In's $61.48, below every outside memory row.
Fix: split the gap in one sentence and label the estimate as inferred.

5. P2, edge [summary :24, section 3 :150 and section 4 :172 "beat both in Table 3"]
Issue: Table 3 (p. 8) holds only Mem-alpha, E2Mem w/ Format and E2Mem, with no raw baselines. The +11.0/+11.2 compares across tables. The setups differ: Table 3's Mem-alpha CR is 55.21%, but Table 1's is 40.2k/116.7k = 34.4%.
Fix: "Table 3's 71.6 is 11 points above Table 1's raw baselines (a cross-table comparison)".

6. P2, edge [section 1 :97 "this test cannot narrow it"; action 4 :196; config H4]
Issue: the same test's paired row narrows the whole-call interval to -174 to +335 ms (`e2e.jsonl:60`), and H4 leads with that row. So the page gives one number two intervals. No action changes, because both intervals include zero.
Fix: name both intervals in section 1, or drop "cannot narrow it".

Follow-up items judged: round 5 R8 and round 3 R10 stay edges. Normal reading hits no other item on the follow-up list.
blockers: 2
