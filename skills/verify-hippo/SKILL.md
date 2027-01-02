---
name: verify-hippo
description: Verify a hippo-memory change on the real hippo CLI built from any checkout (branch head or origin/master base), against throwaway stores. Builds the checkout, runs a doctor that writes only under the run dir, drives remember, recall, context, outcome and sleep the way a user does (CLI, MCP stdio, hook commands), runs the acceptance check on base and head, and writes verbatim evidence. Use when proving a hippo branch or PR works on the CLI, such as the verify-critic stage of /dev-framework-rl. Never for the live install.
---

# verify-hippo

hippo is a memory CLI for coding agents (npm `hippo-memory`). `bin/hippo.js` loads `dist/cli.js`. It keeps SQLite stores: a project store, the nearest `.hippo/` found by walking up from the cwd, and a global store at `$HIPPO_HOME`. The primary surface is the CLI. MCP (`hippo mcp`, stdio) and the Claude Code hooks call the same code. `hippo serve` and `hippo dashboard` are long-running and out of scope unless the change is in them.

## Rules
- Never run `hippo` from PATH: that is the user's live install. Every call goes through `scripts/hippo-iso.sh`.
- Never run `setup`, `hook`, `init --scan`, `daily-runner`, `codex-run`, `serve` or `dashboard`, and never run `init` without `--no-hooks --no-schedule --no-learn`. Never run `refine` or `remember --extract`: they send text to a paid API.
- The main checkout `C:/Users/skf_s/hippo` has local edits and a stale `package.json` (1.52.6 on 2026-10-11). Only `fetch` and `worktree add/remove` may touch it. Read source from the checkout under test.
- Each Bash call is a new shell. Start each one with your variables (`SK=...; VH=...; export EVIDENCE_DIR=...`). Use absolute paths.

## Layout
- `SK=~/.claude/skills/verify-hippo/scripts`
- `VH`: a new dir under the temp root, such as `$(cygpath -m "$TEMP")/vh-<id>` or your session scratchpad. The helpers refuse paths outside the temp root.
- Base checkout `$VH/base`. Head checkout: the worktree path in your brief.
- Run dirs `$VH/run-base` and `$VH/run-head`, one fresh dir per checkout. The dir name labels the evidence.
- `EVIDENCE_DIR`: the absolute path in your brief, else `$(cygpath -m "$TEMP")/verify-hippo-evidence/<id>`. Keep it outside `$VH`.

## Launch
Build any checkout. Pass `timeout: 600000` on both commands:
```
HIPPO_SKIP_POSTINSTALL=1 npm --prefix <checkout> ci --no-audit --no-fund
npm --prefix <checkout> run build
```
On this box `npm ci` takes about 5 s and the build about 20 s. If `node_modules` is a junction (orchestrator worktrees), do not run `npm ci` and do not delete the junction. First check that `node -p "require('<checkout>/node_modules/vitest/package.json').version"` matches the vitest version in `package-lock.json`.
The checkout is ready when `doctor.sh` prints `PASS build ...` and `PASS version ...`. There is no server. Each call is a short process, so teardown is the Cleanup section.

## Doctor
```
bash $SK/doctor.sh <checkout> <run-dir> [marker]
```
This check writes only under the run dir and `EVIDENCE_DIR`, and exits 1 on any FAIL. It prints the checkout's HEAD, which must equal `git -C C:/Users/skf_s/hippo rev-parse <ref>` for the ref you meant (`origin/master` for the base, the episode branch for the head). It checks that the build is newer than `src/` and that `hippo --version` equals `package.json`. It runs `hippo doctor --json` from the run dir and checks that the store resolves inside the run dir. With a marker, it checks that the real global store and the main repo store do not contain that marker. Run it before the first drive, after the drive with your marker, and whenever output looks wrong. Lines from a passing run:
```
PASS build is newer than every file in src/
PASS version 1.72.0 matches package.json
PASS no store visible from the run cwd: the real stores are hidden      (before init)
PASS store under run dir: C:\...\run-head\cwd\.hippo                    (after init)
PASS marker 'vh-1a2b3c4d' absent from C:\Users\skf_s\.hippo
```
Without a marker it prints `INFO suggested marker: vh-<8 hex>`. Put that marker in every `remember` text. Keep it out of commands you expect to fail, because the live capture-error hook records failed tool calls.

## Drive
```
bash $SK/hippo-iso.sh <checkout> <run-dir> [NAME=VALUE ...] <hippo args...>
```
The helper runs `node <checkout>/bin/hippo.js` from `<run-dir>/cwd`. It starts from an empty environment, so no API key, tenant or session variable reaches the CLI. It sets HOME, USERPROFILE and APPDATA under `<run-dir>/user`, `HIPPO_HOME=<run-dir>/home`, and `HIPPO_SKIP_AUTO_INTEGRATIONS=1 HIPPO_SKIP_SCHEDULE=1 HIPPO_SKIP_POSTINSTALL=1`. PATH holds only node, git and `/usr/bin`. Leading `NAME=VALUE` words add variables, such as `HIPPO_LOG=debug`. They cannot override the variables above, and a name ending in KEY, TOKEN, SECRET or PASSWORD is refused (exit 64). It prints `[run-head @ <sha>] $ hippo ...`, stdout, stderr and `[exit N]`. It appends the same block to `$EVIDENCE_DIR/evidence.md` and exits with hippo's code.

Never run hippo, or a script that runs it (another critic's probe included), outside this helper or `mcp-session.mjs`. From any cwd under `C:/Users/skf_s` the nearest-`.hippo` walk-up reaches the live `~/.hippo`, and HIPPO_HOME, HOME and APPDATA do not stop it. To reuse a probe, rewrite each hippo call in it through the helper. Set 2026-10-27 (probation): p-sec verify r2 wrote made-up rows into `~/.hippo` this way.

For MCP, run `node $SK/mcp-session.mjs <checkout> <run-dir> '<tool> <json-args>' ...`, for example `'hippo_recall {"query":"FRED cache"}' 'hippo_outcome {"good":true}'`. It starts `hippo mcp` through `hippo-iso.sh` and sends one call at a time, waiting for each reply, because the server answers piped requests concurrently. It logs each request and reply to the evidence file.

Smoke loop on a fresh run dir. Each step shows the literal output from 1.72.0:
1. `init --no-hooks --no-schedule --no-learn` prints `Initialized Hippo at <run-dir>\cwd\.hippo`.
2. `remember "<marker>: the FRED cache silently drops weekly series after a schema change" --tag error` prints `Remembered [mem_<12 hex>]` and `Layer: episodic | Strength: 1.00 | Half-life: 730d | Confidence: verified`.
3. `recall "FRED cache weekly series"` prints `Found 1 memories (<n> tokens) for: "FRED cache weekly series"`, then the text.
4. `outcome --good` prints `Applied positive outcome to 1 memory`. Then `inspect <id>` shows `Outcomes:         +1 / -0 (reward factor: 1.25)`.
5. `context --budget 800` prints `## Project Memory (1 entries, <n> tokens)`.
6. `sleep` prints `Running consolidation...` and `Auto-shared <n> high-value memories to global store.`. Doctor then prints `INFO global-store writes landed in <run-dir>/home`.

For a changed flow, drive the verb the diff touches, through every entry point the feature map lists. Read flags from the verb's row in `src/cli/verbs/*.ts` and the handler in `src/cli/<verb>.ts`. The recipes are in `features/README.md`.

## Evidence
- Where: `$EVIDENCE_DIR/evidence.md`. Before the first call, create it with the Write tool, holding a `## Summary` section that lists each criterion. The helpers append below it. At the end, Edit the summary to add the base result, the head result and the verdict.
- What: every hippo call through the helper, the doctor runs, and the acceptance-check output for base and head with exit codes. Leave stderr in, including the SQLite ExperimentalWarning.
- Use the real user path: CLI verbs, `hippo mcp` through `mcp-session.mjs`, and hook commands with a JSON payload on stdin. Never use internal APIs or test-only switches.
- Capture the action and the resulting state. After a write, read it back with a second verb (`recall`, `inspect`, `status`, `context`). Check side effects on disk: `<run-dir>/cwd/.hippo/` and `<run-dir>/home/`.
- No mocks are needed: these drives make no network calls. Do not trust a dry run by its name. Read `status` or `inspect` before and after `sleep --dry-run` and show nothing changed.

## Base vs head
1. Create the base: `git -C C:/Users/skf_s/hippo fetch origin`, then `git -C C:/Users/skf_s/hippo worktree add --detach $VH/base origin/master` (or the base ref in your brief). Build it and the head (Launch). Run Doctor on each.
2. Test check, run on each checkout (`timeout: 600000`). Do not pipe it, or `$?` reports the pipe:
   `(cd <checkout> && npx vitest run <test-file>) > $EVIDENCE_DIR/<base|head>-test.txt 2>&1; echo "[exit $?]" >> $EVIDENCE_DIR/<base|head>-test.txt`
   `vitest.config.ts` isolates its own HIPPO_HOME, HOME, APPDATA and API keys. If the test file is new on the head, copy the head's file into `$VH/base` at the same path and run it there.
3. CLI check: run the same helper commands with `$VH/run-base` and `$VH/run-head`. Compare the outputs after `sed -E 's/mem_[0-9a-f]{12}/mem_ID/g; s/path:[^, ]+/path:X/g'`.
4. Expect fail-then-pass for a behaviour change (a new verb fails on base with `Unknown command: <verb>`). Expect identical normalised output for a refactor. A check that passes on base proves nothing for a behaviour change.

## Cleanup
```
EVIDENCE_DIR=<same path> bash $SK/cleanup.sh $VH/base $VH/run-base $VH/run-head
```
It removes linked worktrees (dropping a `node_modules` link first, then `git worktree remove --force`) and run dirs under the temp root. It refuses any other path and any path that holds `EVIDENCE_DIR`. Pass only what you created: never the head worktree, never the main checkout. Kill only PIDs you started and wrote down, never by name. Afterwards, `ls $EVIDENCE_DIR/evidence.md` must succeed, and `git -C C:/Users/skf_s/hippo worktree list` must no longer list `$VH/base`. Run Cleanup after a failed attempt too.

## Helpers
All four live in `scripts/`. Run them as shown above from the Bash tool (Git Bash) or Linux, never PowerShell: there, `bash` can resolve to WSL.
- `hippo-iso.sh`: exits with hippo's code; 64 usage, 65 checkout not built, 66 codex launcher on PATH, 67 run dir outside the temp root or a stray `.hippo` above it.
- `mcp-session.mjs`: exits with the server's code; 64 usage, 1 when the server closed or gave no reply in 60 s.
- `doctor.sh`: exits 0 when it found no FAIL, else 1.
- `cleanup.sh`: exits 0 when it removed every path, else 1. It skips refused paths with a reason, including any worktree on a branch: only a detached base worktree is its to remove.

## Gotchas
- Node 22 and 24 print `ExperimentalWarning: SQLite is an experimental feature` on stderr for every call. It is noise and the same on base and head.
- `path:` tags come from the cwd, so they differ per run dir. Never assert on them.
- `remember` text under 3 characters exits 1 with `Memory content too short (minimum 3 characters).`. Low-information text can print `Skipped (salience: ...)`. Use a full sentence.
- `status`, `dedup` and `conflicts` read the store in the cwd only. The helper's cwd is the run dir, which is correct.
- If `<store>/server.pid` names a live `hippo serve`, `remember` goes over HTTP and prints `(via <url>)`. A fresh run dir has no pidfile.
- `--help` after a verb prints usage and runs nothing from 1.52.5. Older checkouts run the verb, so read `src/cli/verbs/*.ts` instead.
- On Windows, `git worktree remove --force` follows a `node_modules` junction and empties its target. `cleanup.sh` removes the link first. Never junction into the base worktree; run `npm ci` there.
