const crypto = require('crypto');
const fs = require('fs');
const os = require('os');
const path = require('path');

const RULEBOOK = path.join(os.homedir(), '.claude', 'CLAUDE.md');
const RULE_LINE = /^- \*\*What blocks, and when a review ends\*\*.*$/m;
const REVIEW_RUN = /codex-review-pinned|\bcodex(?:\.exe)?\s+(?:review|exec)\b|neon[\\/](?:spawn|review)\.mjs|review_ledger\.py/;
const SEEN_DIR = path.join(os.tmpdir(), 'claude-review-rule');

function reviewRuleNotice(cmd, sessionId) {
  if (!REVIEW_RUN.test(cmd)) return null;
  const rule = RULE_LINE.exec(fs.readFileSync(RULEBOOK, 'utf8'));
  if (!rule) throw new Error(`no "What blocks, and when a review ends" line in ${RULEBOOK}`);
  const digest = crypto.createHash('sha256').update(rule[0]).digest('hex').slice(0, 12);
  const seen = path.join(SEEN_DIR, `${sessionId || 'no-session'}-${digest}`);
  if (fs.existsSync(seen)) return null;
  fs.mkdirSync(SEEN_DIR, { recursive: true });
  fs.writeFileSync(seen, new Date().toISOString());
  return '[REVIEW RULE, live from ~/.claude/CLAUDE.md; it may be newer than the copy this session loaded] '
    + rule[0].replace(/^- /, '')
    + ' Apply it to the review loop this command is part of. With the Codex ledger, the gate decides: exit 6 means merge. Without it, stop only when the last two rounds had no blocker, each blocker was fixed or rebutted before them, and the last round read the whole branch at the current tip.';
}

module.exports = { reviewRuleNotice };
