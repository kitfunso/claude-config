# Outcome

Outcome records whether the memories from the last recall helped. A good outcome slows their decay and a bad one speeds it up. The result shows up in `inspect` as an outcome count and a reward factor.

## Sub-features

- `outcome-good` applies a positive outcome to every memory from the last recall in this store.
- `outcome-bad` applies a negative outcome.
- `outcome-id` targets one memory with `--id <id>`.
- `outcome-guard` refuses a call with neither `--good` nor `--bad`.
- `outcome-mcp` applies feedback through the MCP tool `hippo_outcome`, scoped to the MCP session's own last recall.

## How to get to it (user POV)

- Run `hippo outcome --good` or `hippo outcome --bad [--id <id>]` after a recall.
- An agent calls the MCP tool `hippo_outcome` with `{"good": true|false}` in the same MCP session as its recall.

## Driving it with hippo-iso.sh

Preconditions:

- An initialised run dir holding the error memory from remember.md. Note its id.

- **Recall first.** Run `iso recall "FRED cache weekly series"`. It prints `Found 1 memories`.
- **Good outcome.** Run `iso outcome --good`. Exit 0, stdout `Applied positive outcome to 1 memory`.
- **Read back.** Run `iso inspect <id>`. It shows `Outcomes:         +1 / -0 (reward factor: 1.25)`, where it showed `Outcomes:         none` before.
- **Bad outcome by id.** Run `iso outcome --bad --id <id>`. Exit 0, stdout `Applied negative outcome to 1 memory`. `inspect <id>` now shows `-1` in the outcome count.
- **Flag guard.** Run `iso outcome`. Exit 1, stdout `Specify --good or --bad`.
- **MCP entry.** Run `mcp 'hippo_recall {"query":"FRED cache weekly"}' 'hippo_outcome {"good":true}'`. The second reply is `Applied positive outcome to 1 memories`. `iso inspect <id>` shows the count one higher.

## Gotchas

- The CLI's last recall is kept in the store, so `outcome` works in a later process. MCP keeps it in the server process (`lastRecalledIds`, `src/mcp/session-state.ts`). A fresh MCP session replies `No recent recalls to apply outcome to.`
- Never pipe several MCP requests into `hippo mcp` at once: it answers them concurrently, so outcome can run before the recall finishes. `mcp-session.mjs` waits for each reply.
- Outcome applies to every memory the last recall printed. Recall a query that returns only the memory under test.
- A bad outcome lowers strength: on 1.72.0 a pinned memory showed `(50%)` in `context` afterwards. Assert the exact change only when the change is about scoring.
