#!/usr/bin/env node
/**
 * PreToolUse hook for Bash commands.
 * - Blocks `npm run dev` / `npm start` outside tmux (hangs the session)
 * - Warns before `git push --force` to main/master
 * - Warns before destructive commands (rm -rf, git reset --hard)
 * - Saves unsaved git work to a patch before a command that can drop it
 */
const fs = require('fs');
let record = () => {};
try { ({ record } = require('./lib/record-component')); } catch (e) { /* recorder missing: keep denying */ }
let devrlDenial = () => null;
try { ({ devrlDenial } = require('./lib/devrl-episode-guard')); } catch (e) { process.stderr.write(`devrl episode guard off: ${e.message}\n`); }
let codexReviewDenial = () => null;
try { ({ codexReviewDenial } = require('./lib/codex-review-marker')); } catch (e) { process.stderr.write(`codex review guard off: ${e.message}\n`); }
let reviewRuleNotice = () => null;
try { ({ reviewRuleNotice } = require('./lib/review-rule-notice')); } catch (e) { process.stderr.write(`review rule notice off: ${e.message}\n`); }
let backUpUnsavedWork = () => ({});
try { ({ backUpUnsavedWork } = require('./lib/git-work-backup')); } catch (e) { process.stderr.write(`git work backup off: ${e.message}\n`); }

// A sleep poll with no deadline outlives the job it waits on; 17 of them starved every hook on 2026-10-11.
function unboundedPoll(cmd) {
  if (!/\b(until|while)\s+(?!(IFS=\S*\s+)?read\b)[^]*?\bdo\b[^]*?\bsleep\b/.test(cmd)) return false;
  return !/\btimeout\s+(-\S+\s+)*\d|\bSECONDS\b|\bdeadline\b|\s-(lt|le|gt|ge)\s/.test(cmd);
}

function main() {
  let input = '';
  process.stdin.setEncoding('utf8');
  process.stdin.on('data', chunk => { input += chunk; });
  process.stdin.on('end', () => {
    // Modern PreToolUse output shape (same as commit-msg-guard.js):
    // silent exit 0 = allow; hookSpecificOutput.permissionDecision for deny/ask.
    // The old {decision:"allow"} shape fails hook schema validation on every call.
    let payload = {};
    const emit = (permissionDecision, reason) => {
      if (permissionDecision === 'deny') {
        record({
          kind: 'hook',
          name: 'pre-bash-guard.js',
          sessionId: payload.session_id,
          cwd: payload.cwd,
          blocked: 1,
          notes: reason,
        });
      }
      process.stdout.write(JSON.stringify({
        hookSpecificOutput: {
          hookEventName: 'PreToolUse',
          permissionDecision,
          permissionDecisionReason: reason,
        },
      }));
      process.exit(0);
    };
    try {
      const data = JSON.parse(input);
      payload = data;
      const cmd = (data.tool_input?.command || '').trim();

      // Block dev servers outside tmux (they hang the session)
      if (/\b(npm run dev|npm start|yarn dev|pnpm dev|next dev|uvicorn .* --reload)\b/.test(cmd)) {
        const backgrounded = data.tool_input && data.tool_input.run_in_background === true;
        if (!process.env.TMUX && !backgrounded) {
          emit('deny', 'Dev servers hang the session. Use `run_in_background: true` or run in a separate terminal/tmux.');
        }
      }

      if (unboundedPoll(cmd)) {
        emit('deny', 'This until/while loop sleeps with no deadline, so it runs forever if the job it waits on dies. '
          + "Bound it: `timeout 3600 bash -c 'until ...; do sleep 5; done'`, or add `[ $SECONDS -lt 3600 ]` to the condition.");
      }

      // Warn on force push to main/master
      if (/git push.*--force.*\b(main|master)\b/.test(cmd) || /git push.*\b(main|master)\b.*--force/.test(cmd)) {
        emit('deny', 'Force pushing to main/master is dangerous. Use a feature branch instead.');
      }

      try {
        const reason = devrlDenial(cmd, data.session_id);
        if (reason) emit('deny', reason);
      } catch (e) {
        process.stderr.write(`devrl episode guard skipped: ${e.message}\n`);
      }

      try {
        const reason = codexReviewDenial(cmd);
        if (reason) emit('deny', reason);
      } catch (e) {
        process.stderr.write(`codex review guard skipped: ${e.message}\n`);
      }

      let saved = {};
      try {
        saved = backUpUnsavedWork(cmd, data.cwd);
      } catch (e) {
        process.stderr.write(`git work backup skipped: ${e.message}\n`);
      }
      if (saved.denial) emit('deny', saved.denial);

      // Warn on destructive commands
      if (/\brm\s+-rf\s+[\/~]/.test(cmd) || /git reset --hard/.test(cmd) || /git clean -fd/.test(cmd)) {
        emit('ask', `Destructive command detected: "${cmd.substring(0, 80)}". Confirm before proceeding. ${saved.notice || ''}`.trim());
      }

      let notice = null;
      try {
        notice = reviewRuleNotice(cmd, data.session_id);
      } catch (e) {
        process.stderr.write(`review rule notice skipped: ${e.message}\n`);
      }
      notice = [saved.notice, notice].filter(Boolean).join('\n');
      if (notice) {
        process.stdout.write(JSON.stringify({
          suppressOutput: true,
          hookSpecificOutput: { hookEventName: 'PreToolUse', additionalContext: notice },
        }));
      }
      process.exit(0);
    } catch (e) {
      // On error, don't block
      process.exit(0);
    }
  });
}

main();
