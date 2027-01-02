# Incident & measurement archive

Stories evicted from the always-loaded rules. This file is never injected; rules
point here with one-liners. Append new entries at the top; do not rewrite history.

## 2026-10-19: a wrong turn stayed hidden until the work ended

Keith first asked for a question on every doubt: "if you have doubts or questions about
something, you should always ask me to clarify". Then he refined it: "i just wnat you do
continue to work without disruption sometimes, but sometimes you go down the wrong hole
and i have no way of knowing until you finish the work". The 2026-09-19 entry below took
the stops off judgement calls; that change was about permission stops with finished work
in hand, not about questions on what he wants.

Changed, all targeted Edits in CLAUDE.md Decisiveness: "Show your reading before the
work" with three probation bullets (a reading line before real work, one question only
when a wrong guess is costly, one line per stage), plus an exception in "Judgement calls
are NOT on this list" and in the "Ambiguity" sentence. Both Stop hooks read only the
final message, so mid-task lines never count as a long reply and never trip keep-going.

Watch: a "yes" or "ok" answer to a costly-guess question matches `time_ledger.py`'s
APPROVAL pattern, so it counts on the scorecard's approvals row. No hook checks the three
habits yet. Verifier: at the 30-day probation review, read the turns that edited files
for a reading line before the first edit.

## 2026-10-09: two of every three hook launches were Git Bash; hooks now start directly

After Keith's third "fix all i said". The entry below left "merging the five prompt hooks
into fewer processes" alone and counted six launches per prompt. Both were wrong.

What did not work, first. One Node dispatcher per event, starting each hook as a child, was
slower on every event than the wiring it replaced (medians, 20 rounds per arm, back to
back: prompt 2424 to 2843 ms, Bash 1132 to 1616, Edit 1307 to 1428, Write 2001 to 2522). A
child of the dispatcher starts one launch later, and hook time follows the depth of the
launch chain. The same dispatcher with only the `.js` hooks as worker threads was a wash,
through the shell and again on top of the fix (group minus plain, per round: prompt -134 ms,
Bash +2, PowerShell +241, Edit +146, Write -16). It was built with 20 tests, reviewed,
measured and dropped. It is not in the repo.

The count was wrong too. A hook written as one command string is three launches on this
box: `claude.exe` starts `Git\bin\bash.exe`, which starts `Git\usr\bin\bash.exe`, which
starts the program. Five prompt hooks were 15 launches, 16 with hippo's node.

The fix was in the hooks reference all along: "A command hook runs as exec form when `args`
is set, and shell form when `args` is omitted." With `args`, Claude Code starts the program
itself. All 21 `node` and `python` entries in the home `settings.json` now read
`"command": "node", "args": ["<script>"]`. The five `hippo ...` entries stay as they were:
exec form needs a real `.exe` and `hippo` is a `.cmd` shim. Launches per event: prompt 15
to 5, a Bash or PowerShell call 9 to 3, Edit 12 to 4, Write 15 to 5, Stop 6 to 2.

Old against new, medians over 20 rounds back to back, wall ms for the whole event: prompt
2289 to 1232, Bash 1315 to 508, PowerShell 1311 to 492, Edit 1641 to 610, Write 1442 to
688, Stop 2352 to 1127. Exec form was the faster arm in 13 to 16 of 20 rounds on each, and
the hooks said the same thing in both forms. The live figures are thin. Claude Code records
each Stop hook's `durationMs` under `hookInfos` in the transcript, and the first two turns
after the change (616 and 2009 ms for `keep_going.py`) sit inside the spread of the turns
before it (118 to 3636 ms). Medians moved by a factor of two between runs an hour apart, so
only back-to-back rounds count.

Checks. The same hook set fires for 28 event and tool cases under the old and new wiring.
A process watcher saw 53 hook processes from six live sessions in 45 s, each a direct child
of `claude.exe`, with no `bash.exe` in any chain. Exec form ran headless on 2.1.288 and on a
copy of the 2.1.284 binary before the live file changed. `test/settings-wiring.test.js`
fails on a `node` or `python` hook wired through the shell and on a wired script that is
missing.

Found on the way: `commit-msg-guard.js` needed `commit` straight after `git`, so
`git -C <repo> commit -m` passed an em dash. It now uses the match `git_guard.py` already
had, and has its first test file.

Not tried: `CLAUDE_CODE_GIT_BASH_PATH` (it would change the Bash tool for every session),
one long-lived hook daemon, porting the Python hooks to JS. Still open and Keith's: why a
bare launch takes 0.4 to 1 s on this box at all (the Defender recording needs an admin
shell). Exec form removes two launches in three; each one left still pays that price.

## 2026-10-08: the hippo prompt hook was four launches; process launch itself went slow

Later the same evening, after Keith's second "fix all i said". The entry below left
"about 1 s per prompt" standing.

hippo's own work is 0.19 s (module load 0.15 s, recall 0.04 s; timed inside node, 14 runs,
hippo 1.69.0). The rest of `hippo_context_cached.py`'s 0.6 to 1.1 s was four process
launches in a row: python, a detached refresh, `hippo.CMD` (cmd.exe), node. Changed: the
hook runs node on hippo's entry script (the npm shim is the fallback), and `spawn_refresh`
skips while the cache is under `CACHE_TTL` (300 s) old. Two launches per prompt. The cost:
a new pin reaches a session up to 5 minutes later than before. The output is unchanged:
pinned block and recall section were identical over four alternating old and new runs on a
real prompt. A Node compile cache (`NODE_COMPILE_CACHE`) was measured and dropped: module
load 150 ms without it, 145 ms with it.

Old against new in alternating runs (14 each, a cache folder per arm): the hook alone,
median 3.1 s then 2.6 s; all five prompt hooks together, 5.3 s then 4.2 s. That is 8
launches and 6 launches at about 0.7 s each, so prompt latency is the number of launches
on the path times the cost of one launch.

The 0.7 s is the second finding. A bare `cmd /c exit` took 41 ms (median) early in the
evening, 455 ms later and 1,005 ms at the end, for every executable, always inside
`CreateProcess`. The box was not starved: about 9 of 24 cores busy, 18 GB of RAM free, the
NVMe answering in 0.1 ms. It was starting at least 12.7 processes a second, mostly vitest
loops in hippo worktrees and shell polling loops from other sessions. Defender real-time
protection is on (MsMpEng took 0.7 of a core in a 6 s sample, and 46.6 CPU-hours in 15.1
days of uptime), and Norton's services run beside it though Windows lists Norton's
antivirus as off. Not proven: that the scan is what queues the launches. The proof needs
an admin shell: `New-MpPerformanceRecording -RecordTo $env:TEMP\defender.etl -Seconds 60`,
then `Get-MpPerformanceReport -Path $env:TEMP\defender.etl -TopProcesses 10 -TopScans 10`.
Time `cmd /c exit` before blaming a hook: 40 ms is healthy.

Also fixed: `jev-trigger.js` dropped its own file name from a prompt but not from edited
text, so a script that listed the hooks raised the notice. One helper now serves both.
Left alone: merging the five prompt hooks into fewer processes, which only pays while
launches are slow.

## 2026-10-08: the spawn guard's deny became a rewrite; five prompt hooks timed out at once

The evening of the entry below. Keith pasted five `UserPromptSubmit hook ... timed out
after 15s` lines and a red `PreToolUse:Agent hook error` from the spawn guard on a
`typescript-pro` build spawn, and asked why the hooks were so slow.

The timeouts were a starved box. Another session (hippo, worktree `hippo-wt-flake2`) ran
48 `node -e "for(;;){}"` loops on 24 cores to stress one vitest file for 30 runs. Process
start went from 70 ms (Python) and 75 ms (Node) to 0.8 to 1.7 s and 1.4 to 2.3 s, and
`hippo --version` took 5.3 s, so all five prompt hooks hit the 15 s cap together. The run's
own `kill $pids` left 46 loops alive for about 11 minutes after it ended. On the idle box
the five prompt hooks take about 1 s together (median 1.1 s, 0.5 to 4.1 s over 18 runs):
`hippo_context_cached.py` sets it at 0.6 to 1.1 s alone, the other four take about 0.1 s each. Five hooks timing out together points
at the box; one timing out points at that hook.

The guard error was the deny itself: it shows the user a hook error and makes the caller
send the whole brief a second time. On Claude Code 2.1.288 a PreToolUse hook can return
`updatedInput`, which replaces the whole tool input, with no `permissionDecision`. The
guard now returns the input with `model: "sonnet"` and its notice in `additionalContext`.
Live, in fresh `claude -p --model sonnet --output-format json` sessions: a build brief
named `opus` ran with Sonnet as the only `modelUsage` key and the caller quoted the notice;
the same brief with `Opus because:` on a line of its own showed an Opus key and no notice.
The same words in mid-sentence were moved to Sonnet, because the reason counted at the start
of a line only. On Keith's go the phrase now counts anywhere in the brief (the notice's own
`<...>` template and a bare backticked mention do not), and the mid-sentence brief then ran
on Opus. Where the entry below says "denies" and "denied", read "moves to Sonnet".

Also fixed: `jev-trigger.js` fired on any prompt or edit that named its own files. Left
alone: the 15 s timeouts (a lower cap helps only on a starved box, and on a busy one it
drops the hippo context block).

## 2026-10-08: Opus build agents were a quarter of the burn

Keith asked where the tokens go, then said "okay go" on the report. Fourteen days of
home-box transcripts (60,494 API calls, 995 sub-agents; weights from the price ratios in
Model Routing): sub-agents 66% of burn, Opus 89%. By role: Opus agents that build or
research 30.6%, Opus critics 13.8%, Opus orchestrator sub-agents 7.2%, every Sonnet
sub-agent together 8.2%. The Agent call named `opus` for all but 0.2 points of the Opus
builder burn, so the `model:` line in the agent files played no part. devrl section 4b
already sent executors to Sonnet; the orchestrators named Opus anyway. A rule with no
verifier.

Changed: one Sub-agents bullet in CLAUDE.md (a code build from a complete brief runs on
Sonnet; +133 tokens a prompt); `scripts/hooks/subagent_contract.py`, which denies an Opus
build spawn that has no `Opus because:` line and gives every sub-agent a three-line
contract at start; `disallowedTools: Skill, PowerShell` on five agent types (starting
context 35k to 37k down to 21k to 23k); a four-line note in devrl section 4b. Backtest of
the guard on the same 14 days: 122 of 1,038 spawns denied, 24.6% of all burn, no review
and no Sonnet spawn among them. The first, narrower rule (a plan file plus a test command)
caught 5.7%; most builders get the plan inside the brief.

Measured and left alone: `autoCompactWindow` (a replay of the measured context growth puts
a 150k window at +4.7% of all burn on the main thread; 200k models at -5.4% in total with
two thirds more main-thread compactions, untried); a call cap on sub-agents (ceiling 3 to
5%, and a cut mid-task costs a handoff); critics on Opus (13.8%; the 2026-09-23 rule is
Keith's to change); `omitClaudeMd` for mechanical agents (10.7k a call, but it drops the
rules).

Method for the one-off numbers: idle rewrites are sub-agent calls after a 5 to 60 minute
gap whose cache read is under half their context, labelled by the last tool call in the
gap; starting context is the first-call usage of agents defined with `claude -p --agents`.
Report: `docs/token-burn-2026-10-08.html`. Verifier: a week on, `scripts/subagent_roles.py 7`
and `scripts/spawn_model.py 7`; the Opus builder share should fall from 30.6%. If burn per
merged PR rises instead, Sonnet builders are costing fix rounds and the guard goes.

## 2026-10-03: prompt audit against Opus 5.5

`/claude-api prompt-audit` over CLAUDE.md, rules, the prompt-injecting hooks, Keith's own
skills and agents; Keith said "fix all". Report: the session scratchpad
`prompt-audit-2026-10-03.html`. Changed: `human_voice.py` now injects only after a reply
that reply_check flagged, and `do_it_properly.py` only on a bare go (both had re-injected
the full rule on every prompt; the monthly audit was due to judge them anyway);
`triage-prompt.js` and `detect-missing-artifacts.js` now accept inline citations, in line
with Sourcing; the Stop hook's `<cost-calculus>` check went with the rule it enforced; the
Human Voice line and number caps became an outcome, with reply_check's counter kept as the
measure; the effort default moved off `xhigh`; incident stories came off the probation tags.
Stories moved here from the rules they sat in:
- Human Voice (2026-09-22): set after two numbers-heavy reports in one session.
- human-blockers sweep (2026-09-07): the keyword list alone saw 6 of 23 open BLOCKERS.md
  rows, because it never encoded the checkbox and the words "closed" and "live" in row prose
  vetoed three more; a reconcile on it would have dropped 17 live gates. Fix: a `- [ ]` box
  makes a line a candidate on its own.
- build-release Play rollout (2026-09-08): an earlier skill note said a `status: completed`
  upload could un-publish the live release by omission; it cannot, and the note cost Keith
  a hand step he never needed.
Verifier: the reply_check.jsonl flag rate and `time_ledger.py --stops` two weeks on; a rise
means a per-prompt hook was doing work, so revert that one.

## 2026-09-24: 77 approval-only stops in a week

Keith asked why tasks take so long. `scripts/time_ledger.py` over 17 to 24 September:
77 of 492 prompts were only a go, continue or apply, and 30 of those came after he had
already approved the work; silent thinking at xhigh was 31% of the 86.6 h of working
time and waits on sub-agents and jobs 25%. Hooks cost about 140 ms a call and are not
the cause. Report: `dev/claude-speed-audit-2026-09-24.html`. Applied the same day: "a
go covers the whole plan" and "scope is the goal" in Decisiveness; reviewed plans apply
their fixes and build (CLAUDE.md and claude-md-extended.md); speed directives skip the
plan review, never the tests; "Time is not the constraint" reworded in CLAUDE.md and
`do_it_properly.py`; "caution over speed" out of karpathy-guidelines.md; the `worker`
agent (Sonnet, effort medium); the three ponytail hooks out of the work box's
settings.json; the voice and hippo lines scoped to what exists. Declined: spelling out
what "prod deploy" covers (VM ships still need a go) and the paid effort A/B. Verifier:
re-run `time_ledger.py --stops` a week on and compare with 77.

## 2026-09-23: reports published as claude.ai Artifacts

The Artifact tool's description says to publish finished work by default, and that pull
beat the HTML-first rule: the Arb Economics audit and the Agbami gap page both went to
claude.ai instead of staying as files in the repo. The user's words: "stop giving me
fucking artifacts, i want them in html report. make sure you do this for all project,
change the global claude.md if you need to". Fix, same day: the "Reports are local HTML
files" bullet in the global CLAUDE.md, `Artifact` and `mcp__claude_ai_Claude_Docs` in
`permissions.deny` in settings.json, one line in `docs/html-first.md`, and the memory
`no-claude-artifacts-html-reports`. Probation.

## 2026-09-22: td3c wide screen called complete with a table family unread

On the TD3C forecast the session ran a "try everything" screen of the lake (60 base
series, 600 cells), reported it as covering every fleet table, and proposed to "ship
the basis as the live model". The pull had no `silver.tonnage__vlcc_*` table: the
daily AG tonnage list (per ship: open area, days to ETA, status) and the ready-tonnage
count were the closest thing in the lake to the reference notebooks' route boxes, and
one of eight reference notebooks had been read before the recipe was summarised. The
user's words: "why are you rushing so much? ... don't be lazy and skip corners, i will
catch you and we are going to end up spending more time when you say you have done
enough", then "this again needs to stick hard and not just in the memory md". Fix, same
day: the Do It Properly (CRITICAL) section in the global CLAUDE.md, the
`do_it_properly.py` UserPromptSubmit hook (same shape as `human_voice.py`), and the
memory `td3c-do-it-properly`. Probation; the monthly audit judges whether the hook
earned its place.

## 2026-09-19: the approval gates came off judgement calls

Keith, mid brain-gym release: "can you just kind of like continuously do what's best
for us for every single decision like I don't want to keep asking". He had said the
same thing on 2026-08-04 ("Stop asking me for permissions, just go with whatever is
best for us"). That time it was saved as a memory only, and it did not hold: a
feedback memory cannot outrank a CRITICAL rule in the core, so Outside Voice kept
winning with "present them, and wait for 'apply consolidated'", and ASK-FIRST items 5
(a genuine fork) and 6 (taste calls) kept handing judgement calls back to him. In the
brain-gym session that cost two stops with finished analysis in hand.

Changed, all targeted Edits: the core's Outside Voice, ASK-FIRST (six items to four)
and the hard-stops bullet; the same two sections of `claude-md-extended.md`; and the
"answer and wait" rule in `skills/all-done/SKILL.md`. The first pass (Opus) missed the
hard-stops bullet, the long form and the skill, which left the file saying stop and
do-not-stop at once; a Fable re-check the same day closed them.

Kept on purpose: destructive, live-schema and money stops; the downstream
`<diagnosis>` stop when the root fix is out of scope; the hand-maintained full-rewrite
gate; and the outside-voice review itself, which is a quality gate. The harness's own
browser and credential rules sit outside this file and still stop.

Verifier: `Grep 'Wait for "apply consolidated"|Present it to the user'` over
`CLAUDE.md`, `docs/claude-md-extended.md` and `skills/` returns nothing.

## 2026-09-14: the work box cut the same file a day later, then merged

The work box audited its copy on 14 September without knowing the home
box had cut it on the 13th, and rewrote CLAUDE.md to about 3,400 tokens (chars / 3.8)
with a `docs/rulebook.md` for the maintainer material. Merged on the 14th with the
home box core as the base: it carries the Haiku ban, the Fable exec budget, the
harness-override section, tests and this log, none of which the work box had. Kept
from the work box: Outside Voice narrowed to contracts, migrations, new architecture
or an explicit review ask (the ">3 steps" trigger fired on routine work); the
reply-shape lines (like I'm 5, 2 options max); a conditional GPU line, since the two
boxes differ; the think-before-coding bullet that karpathy-guidelines.md now points
to; a Python port of the PS stderr guard; and a `git_guard.py` fix so `git -C /c/...`,
`$VAR` paths and `cd X && git` no longer report "not a git repository".
`measure_context.py` now derives the home and project paths instead of hardcoding
a username. `rulebook.md` is dropped as a duplicate of the hooks table, precedence and
rulebook discipline already in the core. Work-box hooks registered as of this date:
capability existence, git guard, backup, PS stderr, comment budget (all `.py`). The
tripwire and Fable budget are not registered there yet.

## 2026-09-13: the per-prompt tax cut to a core

Keith asked whether the .md files and the harness were limiting the models. Measured
with tiktoken cl100k_base on the injected text: 27,164 tokens of Keith-controlled
context on every prompt (skill listing 8,987; global CLAUDE.md 7,779; MEMORY.md
5,301; agent listing 1,779; hippo 1,474; rules 1,171; ~/CLAUDE.md 673). Five weeks
of transcripts: 174 cache-read tokens per output token; 25 of 160 skills used in
September; Bash 64% of main-thread tool calls against 5.5% for Read, Grep and Glob;
the diagnosis block on 6.3% of prompts. Report:
https://claude.ai/code/artifact/392d6fa1-d9ea-4471-8165-615fd821f575.

Applied the same day on "go" then "apply": 72 skill dirs to `skills-archive/` and 20
agents to `agents-archive/`, each with a MANIFEST.md restore command; the global
CLAUDE.md cut from 313 lines to a 145-line core, the pre-cut text frozen verbatim in
`docs/claude-md-extended.md`; MEMORY.md back to a pointer index; hippo pin hygiene;
the 2chain key out of settings into an env var; sentry and suggest-compact
deregistered. Cut sheet:
https://claude.ai/code/artifact/36ac0822-189c-4a5d-9c13-70dcdf0996e1.

Corrected later the same day. Archiving by transcript usage count broke live skills:
32 of the 72 dirs were dependencies of kept skills and were restored in two closure
passes. All 9 hyperframes dirs are routed to from general-video, product-launch-video,
frontend-mix and media-use, which also read `../hyperframes-core/references/...`; 23
gstack command dirs are reached through a shared router menu duplicated across about
15 kept SKILL.md files, clearest copy at `skills/_gstack-command/SKILL.md:275-593`,
plus design-html and design-shotgun from `skills/frontend-build/SKILL.md:26,46` and
`skills/frontend-mix/SKILL.md:72`. Thirty-nine dirs stay archived: 31 seo, plus
ios-clean, ios-design-review, ios-fix, ios-qa, ios-sync, landing-report, scrape and
skillify. The lesson is its own memory, `archive-skills-by-dependency-closure`: grep
every kept skill for `/name`, `../name`, `skills/name` and `name/SKILL.md` before
moving a dir, and repeat until a pass finds nothing.

The same defect was then found in an older archive. A 2026-09-12 prune had parked 54
zero-use skill dirs in `skills-parked/` by the same transcript count, and nobody had
closure-checked it. Fourteen were dependencies and are restored: gstack-upgrade,
browse, careful, guard, learn, make-pdf, open-gstack-browser and devex-review from the
router menu in `skills/_gstack-command/SKILL.md`; benchmark-models and eval-driven-dev
from `skills/dev-framework/overlays/ai-agent.md:13,29`; search-first and commit from
`skills/dev-framework/scripts/status.ps1:14,20`; test-driven-development from
`skills/dev-framework/PIPELINE.md:65`; and git-commit-helper from
`docs/agent-routing.md:42`. Those had been broken since 12 September. A fifteenth,
thermo-nuclear-code-quality-review, went back later the same day: the check had
rejected `skills/improve-docs-architecture/SKILL.md:10` as design lineage rather than
a route, which reads correctly, but the line still prints a slash command that would
not resolve and the skill carries `disable-model-invocation: true`, so restoring it
costs nothing in the listing. Where the hit is arguable and the token cost is zero,
restore. Thirty-nine stay parked. Of 129 candidate lines, 91 were rejected, most of them paths into
`skills/gstack/`, which is a separate checkout carrying its own copies of the same
names.

That restore then broke the first archive's closure, which had been certified while
the parked check was still running. `make-pdf` came back from `skills-parked/` and its
line 655 routes to `/diagram`, still sitting in `skills-archive/`, so `diagram` is
restored too and the archive drops to 39. A re-run over all 79 names still held in the
two archives leaves two hits, both rejected: a sheetjs CDN URL in
`skills/skill-creator/eval-viewer/viewer.html:10`, and `skills/diagram/SKILL.md:857`
warning that a browser tab may belong to "a live /qa or /scrape session sharing the
daemon", which names `scrape` as a concurrent user of the daemon and not a route to
it. Second lesson: two closure checks running at once each certify a set the other is
about to widen. Run them in sequence, or re-run the earlier one after the later lands.

Post-restore measurement, all figures from `scripts/measure_context.py` on this date:
17,428 tokens a prompt (skill listing 4,646 for 111 model-invocable skills; global
CLAUDE.md 3,757; MEMORY.md 3,693; agent listing 784 for 8 agents; hippo memory block
1,991 plus a 713-token Active Task Snapshot left by another session; rules 1,171;
~/CLAUDE.md 673). Against a 13 September baseline of 26,050 that is a 33 percent cut,
not the 41 percent first reported. Only 14,724 of that total is config text and holds
still; the two hippo lines float by a hundred tokens either way from one prompt to the
next, because the hook fills a fixed budget and the snapshot tracks the live session,
so a re-run lands near 17,430 rather than on it. The archive is worth 2,633 tokens a prompt across
39 skill dirs and 854 across 20 agents, against the roughly 6,000 the cut list
projected for skills alone; the parked set still holds 1,204 tokens across the 34
model-invocable of its 39 dirs. The script that produced the 27,164 and 15,930 figures
above died with the session scratchpad and counted the skill listing about a third
higher, so treat the two pairs as non-comparable at the level; trust deltas taken
within one script. Three counts that look inconsistent and are not: `skills/` holds
136 directories, 125 of them with a top-level SKILL.md, and 111 of those reach the
model, because the rest carry `disable-model-invocation: true` and the script counts
only what is injected. Hippo self-reports 1,500 for what costs 1,991
in cl100k.

Hippo pass, same day, after Keith asked what it costs. It was 2,663 of 17,387, a
sixth of the whole prompt, and the block was serving the wrong 17 entries. Two causes.
First, the snapshot: `hippo context` prepends the Active Task Snapshot, so the
UserPromptSubmit hook reprinted 821 tokens of the last pre-compact summary on every
prompt, while SessionStart already runs `hippo compact-resume`, which delivers the same
snapshot once, at the only moment a discarded transcript makes it worth anything.
`scripts/hooks/hippo_context_cached.py` now cuts everything before `## Project Memory`
before it writes the cache; the fix belongs in the wrapper, not in hippo, because
compact-resume needs the snapshot. Second, the pins: 23 pinned memories held 3,355
tokens against a 1,500 budget, so hippo dropped six by a ranking that kept a March 2026
roadmap for work already shipped and dropped an item marked OPEN on 10 September. Four
were forgotten for being wrong, not merely old: two stale hippo roadmaps that describe
the SQLite and DAG backbone as future work, a `NEVER use --no-verify` pin that
contradicts the Git Operations rule allowing it on an explicit ask, and one of two
same-day entries that disagreed on whether 3 or 8 mattpocock skills were vendored.
Eight more were unpinned rather than forgotten, so they stay recallable: the two
largest were `bitfall` at 371 and `suiren` at 604, project state that MEMORY.md already
points at through a file that is the source of truth and does not rot in place. The
pinned pool is 11 entries and fits under the budget, so nothing is silently dropped;
the injection is 13 entries and 1,651 tokens here, and the total is 16,375. Rule for a
pin: it earns its place only if it changes behaviour on an arbitrary prompt in an
arbitrary project. `hippo.db.bak-20260913-pre-pin-prune` holds the state before all of
it.

Quote the total as a level with a stated spread, not a constant. 14,724 of it is config
text and does not move. The hippo line does: `--include-recent 5` takes the last five
writes, so it differs by working directory and after every `hippo remember`. Two live
caches an hour apart read 1,651 and 1,758. A figure of 16,428 went into this file, the
audit memory and the cut sheet before that spread was measured; the level is 16,375
here and lands between roughly 16,375 and 16,500 elsewhere.

The deadlock behind it, now fixed. Two concurrent `hippo context` processes deadlock on
the SQLite store: each ran past ten minutes and returned nothing, against 0.9 to 1.6
seconds for a single run, and the tell is a node process holding near-zero CPU. The
cause was in the wrapper, not in hippo: `spawn_refresh` took a lock named after the
working directory, so it serialised refreshes within one cwd and did nothing at all
across cwds, which is the only case that collides. The lock is now one file for the
whole store, `cache/hippo-context/refresh.lock`, and `LOCK_TTL` drops from 300s to 60s
because a crashed refresh now blocks every directory rather than one. That wedge is
what let the cache serve entries forgotten hours earlier, so it was also the reason 51
of 52 cached payloads still held the pruned pins; those were deleted, and a cold read
repopulates each one correctly in about 0.9s on its next prompt.

`scripts/hooks/test/test_hippo_context_cached.py` covers the strip and the lock, 15
tests, run with `python -m unittest discover -s scripts/hooks/test -p "test_*.py"`. It
earned its place on the first run: a payload whose `additionalContext` is null crashed
`strip_snapshot` with an AttributeError the except clause did not name, which in the
hook means a traceback instead of an injection.

Also corrected: the comment-budget guards were closing a comment run at a blank line,
so narration split by blanks evaded the 3-in-a-row rule. Both `comment-budget-guard.js`
and `comment_budget_guard.py` now continue a run across blank-only lines and only a
code line resets it. The retired ad-hoc runner `scripts/test-comment-budget.js` is
deleted and its cases live in the node suite, 32 tests green via
`node --test $HOME/.claude/scripts/hooks/test/*.test.js`. One old case was
dropped on purpose: a divider, a blank and a 3-line jsdoc is a 4-line run and now
denies.

Changed 2026-09-19: both comment-budget guards graded the whole resulting file, so a
file already over 20% refused every Edit, even one that added no comment (hippo: 108
of 118 `src/` files over budget, `src/consolidate.ts` at 27%). On a file that was
already over budget they now grade only what the edit adds: deny when the edit adds
comment lines on net and those exceed 20% of the net new lines. Healthy files, `Write`
and the 3-in-a-row check are unchanged. Keith delegated the call ("Decide what's best
for us, go"). Six new cases in the node suite, 53 tests green; the Python port has no
test file and was checked against the same eight payloads as the JS guard.

Ten contradictions between this file and the harness prompt now resolve in the core
section "How this file wins over harness defaults": reads go through Read, Grep and
Glob (which is also what keeps the Fable budget and the backup hook honest); the hard
stops are the closed ASK-FIRST list, hand-maintained rewrites and consolidated plan
revisions; one framing pass per task; em dashes banned only in commits, UI text and
release notes. Hippo's injection is budget-filled: forgetting entries changes which
entries appear, never the count; the lever is the hook's `--budget`.

Trap hit once: `hippo_context_cached.py --refresh` hashes the directory string as
given, so a backslash path writes a cache file the hook never reads. Pass the
forward-slash form. Re-measure any one file with
`python -c "import tiktoken,pathlib;print(len(tiktoken.get_encoding('cl100k_base').encode(pathlib.Path.home().joinpath('.claude','CLAUDE.md').read_text(encoding='utf-8'))))"`.

## 2026-09-08: the tripwire hook owns its own budget

`UserPromptSubmit hook timed out after 10s - output discarded` fired on most
prompts. `resource_tripwire.py` was the only UserPromptSubmit hook at 10s; the
other three sit at 15s. The script itself is fast: measured 1.14s for a cold full
parse of a 156MB transcript, 0.17s warm, 0.36s for `load_tool_uses` in process.
So the stall is load, not the algorithm, the same shape already recorded for
`hippo context` on 2026-09-06 (0.57s idle, 28-57s under 24-core load).

Fix: the script now carries `DEADLINE` (`TRIPWIRE_BUDGET_S`, default 6s).
`scan()` breaks on the deadline every 5000 lines and returns the bytes it
actually consumed, so the cached offset only ever advances over scanned lines and
the next call resumes. A busy box costs a partial scan, never a killed hook. The
harness timeout moved 10 to 15 to match its siblings, as headroom for interpreter
start, not as the fix. Check: `python scripts/hooks/test_resource_tripwire.py`.

Measurement trap hit twice while diagnosing this: a `cat > f <<'EOF'` heredoc
collapsed the `\\` in a Windows path, so the hook got invalid JSON, returned
silently, and looked like a 115ms run that had done the work. Build hook payloads
with `json.dump` or forward slashes. See `feedback_bash_heredoc_backslash_collapse`.

## Rule edit history

Stamps stripped from rule headings on 2026-09-04, so the changelog stops riding in
every turn's context. As they stood:

- Delegating to sub-agents: "tightened for Opus 5" (section folded into Sub-agents).
- Speed: "Opus 5 and Fable 5 sessions, user directive 2026-08-14" (section deleted;
  its one live clause folded into Sub-agents).
- Lazy-Smart mandatory output artifact: "tightened 2026-06-10" (section merged into
  Root Cause Over Patches, one `<diagnosis>` block).
- Verification mandatory output artifact: "provenance-scoped 2026-07-03"; "What this
  rule does NOT authorise": "scoped 2026-07-26" (both merged into Sourcing).
- Rulebook Discipline: "added 2026-07-04, restored 2026-08-14".
- Banned AI-isms: "user directive 2026-07-17" on the "canonical" ban.
- STE-100 Response Style: "user directive 2026-07-29"; its short-responses addendum:
  "user directive 2026-08-14" (both merged into Output prose).
- Subagent model routing: "added 2026-07-02, re-based on roles 2026-07-26".
- Shell Discipline: "measured via Mirror, 2026-07-18".
- Comments (rules/coding-standards.md): "Keith 2026-08-30, all projects".
- Dependencies & Compatibility (rules/coding-standards.md): "probation, added
  2026-07-31, no incident yet".

## No Fabrication (global CLAUDE.md, now the Sourcing section)

Incident 2026-06-24 (quanthack): asserted "the 30-strat book = the 29-strat book plus
one sleeve" from inference instead of reading `final_universe.json.bak-prefinal`, then
computed and presented a full performance-metrics table on that fabricated book as if
real. The actual 30-book differed by 5 sleeves; hours of comparison were built on a
membership never read from disk. Root cause: stated a set's contents from memory
instead of reading the file. The rule exists because that broke user trust.

## Shell discipline measurements (Mirror, 2026-07-18)

`cd X; cmd` compounds were 61% of measured PowerShell errors, and `cd` was the number
one shell command at 6,349 calls. Detail: memory files
`feedback_shell_absolute_paths_over_cd.md` and
`feedback_ps51_no_native_stderr_redirect.md`; refresh the data with
`python ~/.claude/mirror/mirror.py` where Mirror is installed.

## Banned AI-isms provenance

The core of the list (delve, underscore, showcase, pivotal, intricate, meticulous,
realm, boast, enhance, notably, surpass, garner, strategically) is corpus-backed:
post-ChatGPT "excess vocabulary" studies of PubMed abstracts (Science Advances 2025,
adt3813) and an FSU follow-up finding spillover into spoken language. The rest
("canonical", leverage, seamless, tapestry, and the others) is house style.

## Rule provenance

- rules/karpathy-guidelines.md is adapted from
  https://github.com/forrestchang/andrej-karpathy-skills.
- The Simplicity First ladder and the `SHORTCUT:` comment convention come from
  github.com/dietrichgebert/ponytail, adopted 2026-09-01, with ladder rung 3
  rewritten to defer to project law.
- Rulebook Discipline came from ARC Prize harness notes (cheap generator, hard
  verifier, measurement-fed refinement): `clawd/memory/arc-harness-notes.md` on the
  home box. The ARChitects scored 72.5% on ARC-AGI-1 and 2.5% on ARC-AGI-2, the
  single-benchmark risk the probation tag guards against.
- Root Cause Over Patches and its `<diagnosis>` block come from the 2026-05-05
  2chain incident: five first-party scrapers, a reddit proxy and a promote script
  were all written as patches, when the root cause was one upstream defect, the
  mcp-bridge importer never registered spawn config, so 3,000 catalog entries were
  dead. Recorded here 2026-09-13 from the pinned hippo entry, because the core
  CLAUDE.md cites the incident.

## 2026-09-01 — rulebook restructure (this file created)

The global CLAUDE.md's numbered "Priority Order" families and the per-hook
biography paragraphs were collapsed into the Precedence block and the Hooks table
(via /improve-docs-architecture). History that lived in the deleted block:

- The families ran 1–8: CRITICAL/user overrides, Root Cause Over Patches,
  Lazy-Smart, Verification, Karpathy framing, Decisiveness, Token Discipline,
  Stop Slop.
- "Done means done" was folded into Honest Reporting; "Act. Don't ask" and
  "A question is a question" into Decisiveness; "Speed" into Token Discipline;
  "Short responses" into the STE-100 section (added 2026-08-14, folded
  2026-09-01).
- The project CLAUDE.md at the user root carried second, drifting copies of
  Decisiveness / Token Discipline / Stop Slop until 2026-09-01; its two
  ASK-FIRST lists had diverged. The dedupe merge fixed that.
- Hook prose named the home box's `.js` files while this box runs Python ports —
  a machine fact asserted in a shared doc. The Hooks table now binds by rule
  name, with `settings.json` as the per-box registry.

## Comment budget (rules/coding-standards.md)

Incident: aura `src/decide.js` — 53 comment lines out of 106; a one-line change
carried a 12-line comment block. Led to the comment-budget hook.

## PS 5.1 stderr redirect (Shell Discipline)

21 measured incidents of `2>&1` on native exes (git/gh/node) wrapping stderr in
NativeCommandError and faking failure (Mirror data, 2026-07-18). Led to the
PS-stderr hook.

## Capability existence (global CLAUDE.md)

Incident 2026-06-16: claimed `/project-scaffold` didn't exist — it did — then
substituted a self-authored plan. Two failures stacked: asserted absence without
checking, plus silent pivot. (The story was trimmed from the rule section on
2026-09-04; the one-line rule stays there and this file holds the story.)

## hippo prompt recall never reached this box (2026-10-04)

Keith corrected the same mistake twice in one session: LongMemEval used as the
measure of hippo's success. Hippo already held the lesson (`g_927f5afb34a9`,
recalled once ever) but never delivered it. `hippo_context_cached.py` ran
`hippo context --pinned-only` from a cache with no hook payload on stdin, so
hippo's prompt recall (on by default since 1.55.0) never saw a prompt. The cache
existed for the 28s load stall below.

Fixed at the wrapper: the cached pinned block still goes once per session, and
one live call per prompt pipes the payload to hippo and appends its
"Prompt-Relevant Memory" section. Measured 1-4s idle and 4.7-7.2s at 96% CPU
(bare `hippo --version` 1.7s there), so the call stops at 4s and a timeout pauses
recall for 5 minutes. `CLAUDE_HIPPO_RECALL=off` turns it off. The lesson was also
pinned (`mem_5cc8214b2ff0`). Limit that remains: recall matches the user's
prompt, and this prompt ("brainstorm with fable, close the 6 gaps") never named
a benchmark. Acting on the agent's own plan is hippo ROADMAP Z4.

## UserPromptSubmit hooks timing out (2026-09-06)

Reported as three simultaneous failures: 5s, 10s and 15s hooks all discarded on
one prompt. The advice in the error ("raise the timeout") had already been tried
and did not hold.

Measured, not guessed. Idle, the five UserPromptSubmit hooks run in 3s wall
clock in parallel. With all 24 cores saturated the same five took 6s
(check-skill-references), 8s (triage-prompt), 11s (ponytail-mode-tracker), 12s
(resource_tripwire) and 28s (hippo context) — reproducing the reported triple
failure exactly. The hooks are not slow; the box stalls and every hook starves
together.

Two contributors:

1. `resource_tripwire.py` re-parsed the whole transcript on every prompt AND
   every Bash/PowerShell PreToolUse call. Transcripts here reach 208MB. Fixed
   by caching a slimmed block list keyed on a byte offset and parsing only
   appended bytes; the cache lives in `~/.claude/cache/tripwire/`. Verified
   identical counts against the old full parse, across an append and a
   half-written trailing line. 208MB transcript, 856KB cache.
2. Leaked processes. At the time of the report: 86 node, 52 bash, 41 cmd, 67
   conhost, 22 tail, 21 grep — 68 of the node processes older than two hours,
   including `astro preview` dev servers from 2026-09-02 still watching
   `boring-maths`. File-watching dev servers left running for days are the
   background load that makes the hook batch starve. Cleared the same day: 18
   astro preview processes and 41 tail/grep orphans older than six hours.

Follow-up, same day. Tests: `dev-framework/tests/test_transcript_cache.py`, seven
cases pinning the incremental reader against a full parse (cold read, append,
half-written last line, shrunken transcript, cached shell commands, TTL prune,
missing file). Four mutations each fail exactly one case. The cache prunes
entries past seven days on write, so the directory stops growing one file per
session forever.

One claim in the first pass was wrong and is corrected here: the hook was NOT
polluting the real cache during tests. `test_the_tripwire_denies_and_records`
passes `transcript_path: ""`, which returns before any cache write. Measured by
diffing the cache directory across a test run, not reasoned about.

Third contributor, and the last one fixed: the memory-injection hook ran
`hippo context` synchronously on the prompt's critical path. Under 24 CPU
burners it measured 56.75s then 28.36s against a 15s budget, so the injection
was discarded on every busy prompt.

That run also kills a claim made earlier in this file, which said process-spawn
latency ate most of the budget for the trivial hooks. It does not. Measured
under the same 24-core saturation: node spawn 0.08s, python spawn 1.49s, and
the tripwire hook 0.11s on the 217MB transcript. Spawning is free; the cost was
all inside `hippo context`, which slows 50-100x under contention against 0.57s
idle. Its read path is clean, so this is scheduling, not a hippo defect: a
traced run shows `--pinned-only` never reads or writes `embeddings.json`, whose
only writer is `saveEmbeddingIndex` (hippo `src/embeddings.ts:413`), reachable
from remember/capture/embed/sleep and not from `getContext`.

Fixed at root by taking the variable-cost work off the deadline path.
`scripts/hooks/hippo_context_cached.py` prints the last computed context from
`~/.claude/cache/hippo-context/<cwd hash>.json` and spawns a detached refresh,
with a 300s lock so a crashed refresh cannot wedge the cache and no pile-up
under load. Cold start runs hippo inline once. A missing or failing hippo
prints nothing and still exits 0, because injecting nothing is survivable and
failing every prompt is not. Same saturation, after: 1.42s then 0.92s, full
7553-byte payload, 10x inside budget. Six tests in
`dev-framework/tests/test_hippo_context_cache.py`; five mutations each fail at
least one.

Raising the timeout was the error message's own advice and was rejected: it
leaves work of unbounded cost under a fixed deadline, so the next load spike
drops the injection again.

## episode_store `_now()` ties on a coarse clock (2026-09-06)

Found while clearing the suite for the hook fix above, and unrelated to it.
`test_learn_effect.py::test_recurred_when_same_failure_comes_back` failed once
in a 779-test run and passed 15/15 alone.

`failure_mode_effect` (`dev-framework/scripts/episode_store.py`) counts
post-fix activity with a strict string `>` on the stamp `_now()` writes. The
events it orders are close together: measured over 120 runs, `applied_at` to
the next episode's `started_at` is 4.05ms at minimum and 6.53ms median, and to
the next step 10.48ms. Windows timer resolution is a global, time-varying
setting. The box ticked at 0.5ms during the investigation, which is why the
test passed alone; at the 15.625ms Windows default those events land in one
tick, `exposure` reads 0, the verdict flips to `untested` and `recurred` reads
0.

The raw clock ties in ordinary use too: 2000 back-to-back `datetime.now()`
calls returned 5 distinct values, and 5000 `_now()` calls returned duplicates.

Fixed at the producer: `_now()` is now strictly increasing, so the ordering its
18 call sites already assume is guaranteed. Falsified before fixing, with the
clock quantized to 15.625ms: the assertion failed 34/60 runs on the old code
and 0/60 on the new. Three tests pin it (`test_now_is_strictly_increasing`,
`test_now_still_increases_on_a_coarse_clock`,
`test_recurred_survives_a_coarse_clock`); all three fail when the guard is
removed. The guard is process-local, so two processes writing inside one tick
can still tie; that needs ordering on step id.
