'use strict';
const { test } = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { codexReviewDenial, MARKER } = require('../lib/codex-review-marker');

function repoWithWorktree() {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'codex-marker-'));
  const main = path.join(root, 'main');
  const wt = path.join(root, 'wt');
  const wtGit = path.join(main, '.git', 'worktrees', 'wt');
  fs.mkdirSync(wtGit, { recursive: true });
  fs.mkdirSync(path.join(wt, 'src'), { recursive: true });
  fs.writeFileSync(path.join(wt, '.git'), `gitdir: ${wtGit}\n`);
  return { root, main, wt, wtGit };
}

test('a build in a worktree under review is denied', () => {
  const { wt, wtGit } = repoWithWorktree();
  fs.writeFileSync(path.join(wtGit, MARKER), '');
  const fwd = wt.replace(/\\/g, '/');
  assert.match(codexReviewDenial(`cd ${fwd} && npx playwright test -c playwright.config.ts`), /codex review is running/);
  assert.match(codexReviewDenial(`npm --prefix ${fwd} run build:web`), /codex review is running/);
  assert.match(codexReviewDenial(`cd ${fwd}/src && npm run build`), /codex review is running/);
});

test('a git-bash /c/ path resolves to the same tree', { skip: process.platform !== 'win32' }, () => {
  const { wt, wtGit } = repoWithWorktree();
  fs.writeFileSync(path.join(wtGit, MARKER), '');
  const gitBash = wt.replace(/\\/g, '/').replace(/^([A-Za-z]):/, (_, d) => `/${d.toLowerCase()}`);
  assert.match(codexReviewDenial(`cd ${gitBash} && npx playwright test`), /codex review is running/);
});

test('no marker, a stale marker, or a non-build command is allowed', () => {
  const { main, wt, wtGit } = repoWithWorktree();
  const fwd = wt.replace(/\\/g, '/');
  assert.strictEqual(codexReviewDenial(`cd ${fwd} && npx playwright test`), null);
  fs.writeFileSync(path.join(wtGit, MARKER), '');
  assert.strictEqual(codexReviewDenial(`cd ${fwd} && git status`), null);
  assert.strictEqual(codexReviewDenial(`cd ${fwd} && npx playwright test`, Date.now() + 3 * 60 * 60 * 1000), null);
  assert.strictEqual(codexReviewDenial(`cd ${main.replace(/\\/g, '/')} && npm run build`), null);
});
