# Config roadmap

Planned changes to this setup (hooks, settings, sub-agent rules). Each item names its
evidence, its test and the result that would make us keep it. Items in hippo's own code
go in hippo's `ROADMAP.md`, not here.

## From the 6 Dec 2026 review of four posts

Source: `docs/x-posts-2026-12-06/report.html`, section 5. The timing data are in
`docs/x-posts-2026-12-06/data/`, written by `scripts/hook_latency.py`. The hippo side is
Part XXVIII of hippo's `ROADMAP.md` (PR #1411, merged as a3f629d66; corrections in
PR #1414, open until the review ends).

### H1. Upgrade this box's hippo, then use the server prompt hook [open]

- **Why.** This box runs hippo 3.19.0 (`hippo --version`). Importing its `dist/cli.js`
  took 792 ms in the fastest run, against 89 ms for bare Node, so about 0.7 s is the
  import (`data/hippo-run2.jsonl`). The medians (914 ms against 761 ms) come from a busy
  box and are mostly load. hippo 3.22.0 loads CLI modules per command (#1356).
  #1366 answers the prompt hook from a running `hippo serve`; it is merged but not
  released. On the h100 bench of 1 Dec, before the merge, that hook took 47 ms a prompt
  with recall on, against 2,240 ms for the CLI hook of the same build, and 1,624 ms on
  the first turn after a server start. The h100 plan counts that bench as diagnosis
  only. This box's prompt hook (`hippo_context_cached.py`) takes 1,246 ms at the median.
- **Owner.** The h100 work owns #1366 and the installer slice that puts it in place
  (`Documents/hippo-h100/HANDOFF.md`). This item is only the upgrade on this box and
  the switch when that slice ships.
- **Before the upgrade.** Check with the h100 session first. Its acceptance runs against
  an arm frozen at hippo 3.19.0 (`HANDOFF.md:64`), and its baseline tool reads the
  global install (`evidence/speed_baseline.py:20`, `shutil.which('hippo')`). Pin a
  3.19.0 copy for that arm before the global install moves.
- **Test.** `python scripts/hook_latency.py hippo` before and after the upgrade. Compare
  the import row and the `context --pinned-only` row (1,217 ms median on 3.19.0). That
  probe runs the CLI only, so check the server hook, when it ships, on the
  `UserPromptSubmit` row of `python scripts/hook_latency.py hooks`, before and after.
  Time the pinned 3.19.0 copy and the new install in alternating order in one session,
  with the `node -e 0` row beside them: box load moved bare Node's median to 761 ms in
  one run (`data/hippo-run2.jsonl`). First give the `hippo` and `hooks` subcommands an
  option that names the hippo entry to time and a row for each run: today they time
  only the hippo on PATH and write only medians and spreads
  (`scripts/hook_latency.py:137-141`, `:189`).
- **Keep if.** The 95% interval of new minus old is below 0 for those rows. Name the
  hippo build in every timing note.

### H2. Make the session start cheaper [open]

- **Why.** The 4 SessionStart hooks run together and took 4,051 ms at the median
  (n = 30, p90 7,719 ms), twice the slowest hook alone (2,032 ms) (`data/hooks.jsonl`).
  The event waits for the slowest of three hooks that take 1.5 to 2 s at the median with
  long tails, so this need not mean that they slow each other; that was not tested. `sync-new-skills.js` runs `git fetch` on every start
  (1,522 ms median). The two hippo start hooks go through Git Bash and npm's launcher;
  hippo's XP1 fixes that in its installer.
- **Change.** Run the `git fetch` in `sync-new-skills.js` in the background, or at most
  once in some hours, with a stamp file. No new guard or block list.
- **Test.** The SessionStart row of `python scripts/hook_latency.py hooks`, before and
  after H2, H1 and hippo's XP1, together. Where the old and new forms can sit side by
  side, alternate them in one session, and report bare Node's row beside them, because
  box load moves every row. To judge H2 alone, alternate the bundle with and without
  H2: the bundle's gain can come from XP1 alone.
- **Keep if.** The 95% interval of new minus old SessionStart time is below 0, and new
  skills still sync within a day.

### H3. Find why plain commands sometimes take over 1 second [open; do before H4]

- **Why.** With 0 or 1 hook, 34 of 241 plain `echo` calls took over 1 s from command
  start to result; with the live hooks, 0 of 54 did. All 39 sessions ran with
  `--debug-file`, which also turns on debug mode (`claude --help`;
  `hook_latency.py:368`). If the slow calls come from debug mode, real use does not have
  them, and the live hooks' real cost is nearer the 404 ms before the command starts than
  the 81 ms whole call. The answer decides how H4 is timed.
- **Test.** Run three no-hook sessions without `--debug-file`, on a named token that no
  live run needs (`hook_latency.py` defaults to `Z0_SUB_TOKEN_2`), and time each whole
  call from the transcript. First give `e2e-read` a transcript-only path: today it finds
  the calls in the debug log (`hook_latency.py:419-427`). The 39 saved debug logs and
  their transcripts are in `C:/Users/skf_s/Documents/hook-latency-2026-12-06/root`
  (`hook_latency.py --root <that folder> e2e-read` rebuilds `data/e2e.jsonl` exactly).
- **Done when.** The three sessions show whether the slow calls need debug mode.

### H4. Measure the live hooks before any hook rewrite [open; after H3]

- **Why.** Live hooks against hooks off add +81 ms to a whole call, but the paired
  interval runs from -174 to +335 ms, so it is not resolved (`data/e2e.jsonl`,
  `call_gap_paired`). Before the command starts they add 404 ms (paired interval 117 to 692).
- **Payoff.** A merged one-process hook replaces only the six Bash hooks. At 81 ms a call
  it could save at most about 30 minutes of agent wait a week over 22,373 Bash calls. If
  H3 finds that the slow calls need debug mode, the cost is nearer 404 ms, and it could
  save about 2.5 hours a week (`docs/x-posts-2026-12-06/ceiling_check.py`).
- **Next.** Write the merge test's design after H3, as a plan, and review it before any
  run. Gate the merge on the upper bound of the paired whole-call interval, merged minus
  live, below 0, timed as H3 decides.
- **Traps the design must handle** (found by the 6 and 7 Dec review):
  - The script's twin arms turn plugins off and drop the other hook events
    (`hook_latency.py:300-313`), and live hooks and hooks off share one folder
    (`:348-350`). A twin-folder difference of unknown cause moved the wait before the
    command by 132 ms (`data/e2e.jsonl:65`). So build every arm as a copy of the live
    config, made the same way.
  - Only hooks off gets the `--settings` flag today (`hook_latency.py:356-357`). Give
    every arm the flag, so arms differ only in its value.
  - Under a long root, `resource_tripwire.py` skips its transcript read (report section 1).
    Use a short root such as `C:/hl`.
  - `e2e` takes one `--token-var`, defaults to `Z0_SUB_TOKEN_2` and has no resume
    (`hook_latency.py:353-355`, `:473`). A long run needs a token schedule and a resume.
  - The guard tests load the original scripts, `git_guard.py` only adds notes
    (`git_guard.py:146-152`), and `resource_tripwire.py` records each deny (`:383-385`).
    So the merged hook must give the same full output as the six hooks (decision,
    reasons, notes and deny records) on Bash hook inputs that reach each deny and each
    note, with a Bash deny for a moved session (`handoff.test.mjs:87` uses an Edit call).

### H5. A short rules file for mechanical sub-agents [open]

- **Why.** `omitClaudeMd` drops the rules files from an agent's context; Explore and Plan
  already set it. On 8 Oct it saved about 10.7k tokens a call, and we left it alone
  because it drops the rules (`docs/incidents.md:168`). `CLAUDE.md` was 21 KB then and
  is 62 KB now.
- **Test.** First, one spawn of a custom agent such as `worker` with `omitClaudeMd`, to
  confirm it drops the files and to measure the gain today (`usage_counts.py`, first-call
  context). Then give worker-type agents a short rules file. Write replay cases first
  (`scripts/claude-md-evals/cases/`), so the change is judged by the mistakes it moves.
- **Keep if.** First-call context falls and the replay cases still pass the house rules.

### Found on the way [open]

On every memory write, hippo refuses to import `memory/project_hippo.md` because it is
over 256 KB, and it skips 8 agent memories "for a secret"
(`~/.hippo/logs/note-written.log`; the log does not name them). So hippo holds none of
those memories' current text. Split `project_hippo.md` under 256 KB. Find the 8 skipped
memories and the pattern that fired for each before anything moves; move a value out
only if it is a real secret.
