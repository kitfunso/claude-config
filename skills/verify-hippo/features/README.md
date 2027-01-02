# hippo verification map

This directory is the maintained source for verifying hippo's user-facing behaviour. Read this index before a drive, then use the matching feature file as the recipe. Expected output is literal from hippo 1.72.0 (`origin/master` `ceeea98a`, 2026-10-11). When a checkout prints something else, check the diff before you call it a regression.

## Baseline preconditions

- The checkout is built (SKILL.md Launch), and `doctor.sh <checkout> <run-dir>` shows no FAIL.
- Each checkout gets one fresh run dir under the temp root, such as `$VH/run-head`. Never share a run dir between base and head.
- The first call in a run dir is `init --no-hooks --no-schedule --no-learn`.
- `EVIDENCE_DIR` is exported as an absolute path, so every call lands in `$EVIDENCE_DIR/evidence.md`.
- A marker from `doctor.sh`, such as `vh-1a2b3c4d`, starts every text you store.

## Driving conventions

- `iso` below means `bash ~/.claude/skills/verify-hippo/scripts/hippo-iso.sh <checkout> <run-dir>`. Write the full command each time.
- `mcp` below means `node ~/.claude/skills/verify-hippo/scripts/mcp-session.mjs <checkout> <run-dir>`, followed by one quoted `'<tool> <json-args>'` per call.
- Treat every command as literal. Keep quoted text and flags unchanged.
- Hook entry points are CLI commands with a JSON payload on stdin. Pipe the payload into `iso`.
- Read a write back through a second verb. A success line alone is not proof.

## Proof and skip reporting

- CLI proof is the helper's block: command, checkout sha, run dir, stdout, stderr, exit code.
- MCP proof is the `mcp-session` block: each request and its reply, then the server's exit code.
- Mutation proof includes a read-only second view: `inspect <id>`, `recall`, `status` or `context`.
- Record which entry point each block exercised. Do not report an entry point as verified through a different one.
- When an entry point cannot run (for example `hippo serve` is out of scope), write the attempted command and the unmet precondition.

## Feature entry contract

Each feature file starts with an H1 title and one paragraph on the user-visible behaviour. It then has four H2 sections in this order: `Sub-features` (short IDs, one line each), `How to get to it (user POV)` (every entry point), `Driving it with hippo-iso.sh` (starts with `Preconditions:`, then labelled bullets pairing an action with a command and the observable result), and `Gotchas`.

## Features

- [Remember](./remember.md) covers storing a memory from the CLI and MCP: tags, error, pin, global, the length guard, and read-back.
- [Recall](./recall.md) covers search from the CLI, JSON, match reasons, no-match, retrieval counting, and MCP.
- [Context](./context.md) covers the injected memory block: plain, pinned-only, the UserPromptSubmit hook payload, JSON, and MCP.
- [Outcome](./outcome.md) covers good and bad feedback on the last recall, by id, the flag guard, and the MCP session rule.
- [Sleep](./sleep.md) covers consolidation, dry run, auto-share to the global store, `--no-share`, and the session-end hook.
