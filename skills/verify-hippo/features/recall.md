# Recall

Recall searches the project and global stores for a query and prints the best memories within a token budget, with ids, scores and strength. Each recall counts as a retrieval, and it is the target of the next `outcome`.

## Sub-features

- `recall-basic` prints `Found <n> memories (<t> tokens) for: "<query>"` and one block per memory.
- `recall-none` prints `No memories found for: <query>` and exits 0.
- `recall-json` prints one JSON object with `query`, `budget`, `results` and `total`.
- `recall-why` adds the source, layer, confidence and match reason to each block.
- `recall-count` raises the memory's retrieval count on every recall.
- `recall-merge` merges local and global results; a global copy can be cut by rank or budget.
- `recall-mcp` searches through the MCP tool `hippo_recall`.

## How to get to it (user POV)

- Run `hippo recall "<query>" [--budget <n>] [--json] [--why] [--limit <n>]` in a terminal.
- An agent calls the MCP tool `hippo_recall` with `{"query": ..., "budget": ...}`.
- The UserPromptSubmit hook runs prompt recall inside `context` (see context.md).

## Driving it with hippo-iso.sh

Preconditions:

- An initialised run dir holding the error memory from remember.md (`<marker>: the FRED cache silently drops weekly series after a schema change`).

- **Basic search.** Run `iso recall "FRED cache weekly series" --budget 500`. Exit 0. stdout is `Found 1 memories (<t> tokens) for: "FRED cache weekly series"`, then `--- mem_<id> [episodic] [verified] score=<s> strength=1.00`, a tags line ending `| retrieved: 0x`, and the text.
- **Retrieval counted.** Run `iso inspect <id>`. `Retrieval count:` is one higher than before the recall.
- **Match reasons.** Run `iso recall "FRED cache weekly series" --why`. Each block adds `source: [local] | layer: [episodic] | confidence: [verified]` and `reason: BM25: matched terms [fred, cache, weekly, series]`.
- **JSON.** Run `iso recall "FRED cache weekly series" --json`. stdout is one line starting `{"query":"FRED cache weekly series","budget":4000,"results":[{"id":"mem_`, with `"total":1`.
- **No match.** Run `iso recall "zebra quantum lighthouse"`. Exit 0, stdout `No memories found for: zebra quantum lighthouse`.
- **After sleep.** Run `iso sleep`, then `iso recall "FRED cache weekly series" --why`. stdout starts `Cutoff: showing 1 of 2 candidates; 1 not shown (rank, budget or limit).`, because sleep shared a global copy.
- **MCP entry.** Run `mcp 'hippo_recall {"query":"FRED cache weekly"}'`. The reply text starts `Found 1 memories:` and holds the stored text.

## Gotchas

- The `retrieved: <n>x` shown is the count before this recall. Read the new count with `inspect`.
- Scores and token counts move when ranking code changes. Assert on ids, order and text, and compare scores only when the change is about scoring.
- `--reranker jev`, `clef` or `clef-flash` call paid or remote APIs. The helper strips their keys, so they fall back. Do not use them in a drive.
- The default budget is 4000 tokens (`DEFAULT_RECALL_BUDGET`, `src/core/search-types.ts`). Pass `--budget` when the budget matters.
