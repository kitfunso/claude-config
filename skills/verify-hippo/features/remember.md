# Remember

Remember stores one memory in the project store, or in the global store with `--global`, and prints its id, layer, strength, half-life and confidence. The memory is then findable by recall and context.

## Sub-features

- `remember-basic` stores text in the project store and prints `Remembered [mem_<12 hex>]`.
- `remember-tags` adds `--tag` values (repeatable). `--error` or `--tag error` marks an error memory with a longer half-life.
- `remember-pin` pins the memory, so it never decays and is injected by `context --pinned-only`.
- `remember-global` stores in `$HIPPO_HOME` and prefixes the output with `[global]`.
- `remember-guard` refuses text under 3 characters. Low-salience text can be skipped.
- `remember-mcp` stores through the MCP tool `hippo_remember`.

## How to get to it (user POV)

- Run `hippo remember "<text>" [--tag <t>] [--error] [--pin] [--global]` in a terminal.
- An agent calls the MCP tool `hippo_remember` with `{"text": ..., "tag": ..., "error": ..., "pin": ...}`.
- With a `hippo serve` running for the same store, the CLI sends the write over HTTP (out of scope here; see Gotchas).

## Driving it with hippo-iso.sh

Preconditions:

- A fresh run dir, initialised with `iso init --no-hooks --no-schedule --no-learn`.
- `EVIDENCE_DIR` exported. A marker from `doctor.sh`.

- **Store an error memory.** Run `iso remember "<marker>: the FRED cache silently drops weekly series after a schema change" --tag error`. Exit 0. stdout is `Remembered [mem_<12 hex>]`, then `   Layer: episodic | Strength: 1.00 | Half-life: 730d | Confidence: verified`, then `   Tags: error, path:...`.
- **Store a pinned memory.** Run `iso remember "<marker>: run npm ci, never junction node_modules into a scratch worktree" --pin`. Exit 0. stdout ends with `   Pinned (no decay)`.
- **Read back.** Run `iso inspect <id from step 1>`. It shows `Retrieval count:  0` and `Outcomes:         none`. Run `iso recall "FRED cache weekly series"`. It prints `Found 1 memories` and the stored text.
- **Store globally.** Run `iso remember "<marker>: the staging host rotates its TLS cert every Monday" --global`. stdout starts with `[global] Remembered [mem_<12 hex>]`. `<run-dir>/home/hippo.db` now exists.
- **Length guard.** Run `iso remember "ok"`. Exit 1. stderr is `Memory content too short (minimum 3 characters).`. Keep the marker out of this call (the live capture-error hook records failed tool calls).
- **MCP entry.** Run `mcp 'hippo_remember {"text":"<marker>: the nightly export job needs 8 GB of RAM","tag":"ops"}'`. The reply text is `Remembered [mem_<12 hex>] (half-life: 365d, tags: ops)`. Read it back with `iso recall "nightly export RAM"`.
- **Real stores untouched.** Run `bash ~/.claude/skills/verify-hippo/scripts/doctor.sh <checkout> <run-dir> <marker>`. Both marker lines say `PASS ... absent`.

## Gotchas

- CLI memories get `path:` tags from the cwd, and MCP memories get none. Never assert on `path:` tags.
- Half-life depends on the text as well as tags and entry point. The error memory above gave 730d twice. Plain memories gave 182.5d or 365d with different texts. Assert half-life only when the change is about it, and then on the same text for base and head.
- Low-information text prints `Skipped (salience: <reason>, score <n>)` and stores nothing. Use a full sentence, or pass `--force` when the skip is not under test.
- A secret-shaped text prints `Warning: ...` on stderr and still stores. Never paste a real key to test this.
- `remember --extract` sends text to Anthropic when a key is set. The helper never passes one, and the rules ban the flag.
- The HTTP route prints `Remembered [<id>] (via <url>)`. It runs only when `<store>/server.pid` names a live server, which never exists in a fresh run dir.
