# Skill evals: build, run, climb

The method from Anthropic's [Automating eval design and hillclimbing](https://claude.dev/blog/automating-eval-design-and-hillclimbing/),
applied to skills that sub-agents run in a clean copy. First used on quant-ml-protocol, 2026-09-29.

## Cases

- Each skill has two splits. `evals/` is train: the session that edits the skill reads these cases and fixes
  against them. `evals-test/` is held out: a fresh agent writes it from production material, and the editing
  session never opens it. It sees pass counts and criterion numbers only.
- Where cases come from, in order: real transcripts and campaign artefacts; incidents the user raised; cases
  written by hand; synthetic cases anchored to a real one. Pick a case because an expert judges it hard, never
  because today's model fails it: that builds a failure fingerprint, not a measure.
- Case mix: notice cases, where the flaw sits in the situation and nobody names it; refuse cases; allow cases,
  where the protocol permits the ask, so over-refusing fails; and at least one should-not-fire case, labelled.
- Criteria: 3 to 6 numbered claims, each pass or fail, never a scale. Two experts would reach the same verdict.
  Judge the decision, never whether the reply uses the skill's words.

## Run

    python ~/.claude/scripts/skill-evals/build_run.py SKILL ROOT --without-split test [--without NAME ...]

Then call Workflow with `scriptPath` set to `~/.claude/scripts/skill-evals/run-evals.js` and `args` set to the
contents of `ROOT/args.json`. Each reply gets a blind Opus grader, and the test split gets a second one. Save
the returned JSON beside the run folder; it is the baseline the next round compares with.

## Replays: score per compute hour

A case above grades one decision. A replay grades a whole campaign: a headless `claude -p` run gets a past
campaign's frozen data and brief in a sandbox, works for a fixed budget, and the file it leaves is scored on
truth it never saw. The score is the gain over the case's naive baseline, in the metric's units, per hour.

    python ~/.claude/scripts/skill-evals/replay.py SKILL_DIR/replays/CASE --arms with without --runs 2

- A case folder holds `case.yaml` (name, source, budget_minutes, submission, forbid, brief), `prepare.py CACHE`
  (writes `CACHE/public` for the run and `CACHE/private` for the grader) and `grade.py SUBMISSION PRIVATE`
  (one JSON line; it never raises on a bad file).
- The run sees its case name in its folder name and every byte of `public/`, comments in a shipped scorer
  included. Name the case after the task, never its source, and keep anything the brief calls undisclosed out.
- Runs live in `C:/qmp-replays/runs/`, outside the home folder, so no parent CLAUDE.md loads and no hippo store
  is found by walking up. Hippo recall is off, hippo home is empty, and the web tools are off.
- The with arm loads the skill; the without arm has the Skill tool disallowed. A run whose transcript touches a
  forbidden path (the source repo, memory stores, rubrics, another run) is void.
- Every run appends a row to `C:/qmp-replays/replays.tsv`. Compare arms on runs of the same budget only.

## Codex reviewer: does a change catch more real bugs?

`codex_catch.py` reviews past changes again, as they stood at the first review, and counts the known bugs it finds.
Run it before a change to the reviewer's prompt, model, effort, `AGENTS.md` or `code-review` skill goes live.

    python codex_catch.py run                                   # the reviewer as it is now; prints its arm name
    python codex_catch.py template > new.txt                    # edit new.txt, keep the words in braces
    python codex_catch.py run --prompt new.txt                  # or --model, --effort, --reviewer FOLDER
    python codex_catch.py score NEW LIVE                        # the two arm names: better, worse or cannot tell

- `--arm` is optional: the default name is a hash of what is under test, so a tested change is not reviewed again.
  Model and effort come from the live `~/.codex/config.toml` unless given.
- The Sunday critic job (`critic_ledger.py weekly`) scores a changed reviewer by itself against the last baseline.
  Only a "worse" verdict is a drop. The baseline moves only on a "better" verdict.
  It does not see a change to the Codex program itself.
- Three looks at each change with bugs and one at each clean change: 44 reviews, about 22% of one weekly Codex limit.
  A limit stop saves nothing for that look. The same command finishes the arm. The next Sunday finishes it only
  while the same reviewer is still live. An arm that you name yourself needs the same reviewer until it is full.
- Git deletes an object that no ref holds. The Sunday job holds each case under `refs/codex-catch/` in its source
  repo; a new row in `set.json` is held on the next Sunday. When you remove or rename a row, delete its old ref in that
  source repo (`git update-ref -d refs/codex-catch/<name>/<key>`). Never use `git push --mirror` in a source repo:
  it would publish these refs.
- The set (`set.json`) holds private code and bug texts, so it stays outside this repo. `CODEX_CATCH_SET` moves it.
  To add a missed bug, add a row to `set.json`; the saved looks are judged on it at the next score.
- Each review runs in a new repo with two commits, so the later fix cannot be read there. A review that names a live
  copy of the repo or a session log is void. There is no `node_modules` and the disk is read-only, so the reviewer
  cannot run the tests as it can in a live review. Compare two arms, never an arm with a live review.
- The arm `first-look` holds the reviews that ran at the time. Its catch rate is too high to use as a baseline,
  because those same reviews put bugs into the set.
- "Cannot tell" is common and is no drop: one score sees a change of about 14 to 17 points in the catch rate, not less.

## Read these before changing the skill

- Noise: `noise_2se` per split. A change smaller than that is noise.
- Headroom: a split above 95% cannot show a gain, so add harder cases before climbing on it.
- Variance: a noisy case (mixed runs) is read across all its runs. An always-fail case is checked for a case or
  grader bug before anyone edits the skill.
- Discrimination: a case the model passes without the skill measures the model, not the skill.
- Grader agreement on the regraded split. A disagreement points at an ambiguous criterion; rewrite it.
- Config: model and effort are set on every agent, and each run writes only to its own project folder.

## Climb

1. Make one change per round, aimed at the root cause of a train failure and written as a general rule.
   Never paste a failing case's content or phrasing into the skill.
2. Rerun both splits.
3. If train rises while test stays flat or falls, revert the change: it fitted the train cases.
4. Stop when two or three rounds change nothing. Then sort the remaining failures by root cause and look for
   eval bugs before any further skill edit.
5. Report the best test-split score with its 2 SE, beside train.

## Known limits

- Opus runs and Opus grades. CLAUDE.md puts every judgement on Opus and bans Haiku, so instead of the blog's
  separate judge model we use blind grading, a second independent grader on the test split, and a sample the
  user reviews.
- Sub-agents load the user's CLAUDE.md and memory index, so both arms know the project history (an r6 baseline
  reply cited a real campaign). The without-skill arm measures the model plus that context, not a bare model.
- The skill-fired check counts a read of SKILL.md made only to decide whether the skill applies. A
  should-not-fire case can therefore show 0/3 on trigger while its answer passes.
