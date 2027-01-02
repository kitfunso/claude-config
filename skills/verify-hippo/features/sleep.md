# Sleep

Sleep runs the consolidation pass: it replays memories, removes decayed ones, merges episodic memories into semantic ones, and shares high-value memories to the global store. A dry run reports the same pass and writes nothing.

## Sub-features

- `sleep-run` consolidates and prints a Results block and a `Memory state:` line.
- `sleep-dry` previews with `--dry-run` and writes nothing.
- `sleep-share` copies high-value memories to the global store (`$HIPPO_HOME`). `--no-share` skips it.
- `sleep-learn` first imports git commits and coding agents' own memories. `--no-learn` skips it.
- `sleep-guard` refuses to run without an initialised store.
- `sleep-hook` runs at session end through `hippo session-end`, which starts a detached worker.

## How to get to it (user POV)

- Run `hippo sleep [--dry-run] [--no-share] [--no-learn]`.
- Claude Code's SessionEnd hook runs `hippo session-end`, which spawns a detached sleep and capture (`src/cli/session-hooks.ts`). The next SessionStart prints the log through `hippo last-sleep`.
- The machine-level daily runner (`hippo daily-runner`) sleeps every registered workspace. It is out of scope: the rules ban it.

## Driving it with hippo-iso.sh

Preconditions:

- An initialised run dir holding the error memory and the pinned memory from remember.md.

- **Before.** Run `iso status`. Note `Total memories:` and `Episodic:`.
- **Dry run.** Run `iso sleep --dry-run`. Exit 0. stdout starts `Dry run: skipped learning from git commits and coding agents' own memories`, then `Running consolidation (dry run)...`, and ends `(dry run  - nothing written)`. `iso status` is unchanged and `<run-dir>/home/hippo.db` does not exist.
- **Run.** Run `iso sleep`. Exit 0. stdout has `Running consolidation...`, a `Results:` block (`Active memories:  2`, `Removed (decayed): 0`, `Merged episodic:   0`, `New semantic:      0`), `replayed 2 memories: ...` and `Auto-shared 2 high-value memories to global store.`
- **Side effect.** `<run-dir>/home/hippo.db` and `<run-dir>/home/episodic/g_<hex>.md` files now exist. `doctor.sh` prints `INFO global-store writes landed in <run-dir>/home`.
- **No share.** In a second fresh run dir with the same memories, run `iso sleep --no-share`. stdout has no `Auto-shared` line.
- **Guard.** In a fresh run dir with no `init`, run `iso sleep`. Exit 1, stderr starts `No hippo store at`.
- **Hook path.** Only when the diff touches `session-end`: run `echo '{}' | iso session-end --log-file <run-dir>/last-sleep.log`. It exits 0 at once with no stdout. The detached worker writes the sleep output to the log, then `[hippo] sleep complete`, then `skip capture: no transcript for this session` (the payload has none). Read the log with the Read tool after your next step; do not poll in a sleep loop.

## Gotchas

- Without a temp `HIPPO_HOME`, auto-share writes the real `~/.hippo`. This is the leak the helper exists to stop. Always drive through `iso`.
- With `ANTHROPIC_API_KEY` set, sleep sends memory text to Anthropic for fact extraction. The helper never passes the key.
- Learning reads agent memories from HOME and git history from the cwd. Under the helper both are empty, so learning adds nothing. To test learning, seed `<run-dir>/user` or `git init` in `<run-dir>/cwd`.
- `(dry run  - nothing written)` has two spaces before the dash.
- `session-end` runs a capture after the sleep even with `--dry-run`, and its worker outlives the helper call. Record that you started it, and wait for the log line before Cleanup.
