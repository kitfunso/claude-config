'use strict';
const { test } = require('node:test');
const assert = require('node:assert');
const { execFileSync } = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { runHook, isDeny } = require('./helpers');

const HOOK = path.join(__dirname, '..', 'pre-bash-guard.js');

function setup(t, autocrlf = 'false') {
  const base = fs.mkdtempSync(path.join(os.tmpdir(), 'git-work-backup-')).replace(/\\/g, '/');
  t.after(() => fs.rmSync(base, { recursive: true, force: true }));
  const repo = `${base}/repo`;
  const saves = path.join(base, 'saves');
  fs.mkdirSync(repo);
  const git = (...args) => execFileSync('git', ['-C', repo, ...args], { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] });
  git('init', '-q', '-b', 'main');
  git('config', 'user.name', 't');
  git('config', 'user.email', 't@example.com');
  git('config', 'core.autocrlf', autocrlf);
  const eol = autocrlf === 'true' ? '\r\n' : '\n';
  const file = path.join(repo, 'ROADMAP.md');
  fs.writeFileSync(file, `one${eol}two${eol}three${eol}`);
  git('add', '.');
  git('commit', '-qm', 'first');
  const run = (command, cwd = repo) => runHook(HOOK, { tool_name: 'Bash', cwd, tool_input: { command } }, { GIT_WORK_BACKUP_DIR: saves });
  const patches = () => (fs.existsSync(saves) ? fs.readdirSync(saves).map((n) => path.join(saves, n)) : []);
  return { base, repo, saves, git, file, eol, run, patches };
}

for (const autocrlf of ['false', 'true']) {
  test(`the 19 Aug loss can be undone (autocrlf ${autocrlf})`, (t) => {
    const { repo, git, file, eol, run, patches } = setup(t, autocrlf);
    git('branch', 'old');
    fs.appendFileSync(file, `committed${eol}`);
    git('commit', '-qam', 'second');
    fs.writeFileSync(path.join(repo, 'other.md'), 'x\n');
    git('add', 'other.md');
    git('commit', '-qm', 'third');
    fs.writeFileSync(path.join(repo, 'other.md'), 'still unsaved\n');
    const before = fs.readFileSync(file, 'utf8') + `unsaved line${eol}`.repeat(150);
    fs.writeFileSync(file, before);

    const out = run('git checkout old -- ROADMAP.md');
    assert.match(out.hookSpecificOutput.additionalContext, /2 file\(s\).*was saved to/);
    git('checkout', 'old', '--', 'ROADMAP.md');
    assert.ok(!fs.readFileSync(file, 'utf8').includes('unsaved'));

    git('checkout', 'HEAD', '--', 'ROADMAP.md');
    git('apply', '--3way', '--include=ROADMAP.md', patches()[0]);
    assert.strictEqual(fs.readFileSync(file, 'utf8'), before);
  });
}

test('every form that drops work saves it, however the folder is named', (t) => {
  const { base, repo, saves, file, run, patches } = setup(t);
  fs.appendFileSync(file, 'unsaved\n');
  const forms = [
    ['git reset -q --hard HEAD'], ['git restore .'], ['git checkout -- .'], ['git checkout ROADMAP.md'], ['git switch -f main'],
    [`git -C ${repo} reset --hard`, base], [`cd ${repo} && git checkout -- .`, base], [`W=${repo}; git -C "$W" restore .`, base],
    [`export B=${base}\nR="$B/repo"\n(cd "\${R}" && git checkout -- ROADMAP.md)`, base],
    [`if true; then git -C ${repo} checkout -- .; fi`, base],
  ];
  for (const [command, cwd] of forms) {
    fs.rmSync(saves, { recursive: true, force: true });
    const out = run(command, cwd);
    assert.ok(out && !isDeny(out), command);
    assert.strictEqual(patches().length, 1, command);
    assert.match(fs.readFileSync(patches()[0], 'utf8'), /^\+unsaved$/m, command);
  }
});

test('git clean saves untracked files and leaves the index alone', (t) => {
  const { repo, git, run, patches } = setup(t);
  fs.writeFileSync(path.join(repo, 'new.txt'), 'never added\n');
  run('git clean -xfd');
  assert.match(fs.readFileSync(patches()[0], 'utf8'), /^\+never added$/m);
  assert.strictEqual(git('status', '--porcelain'), '?? new.txt\n');
});

test('nothing unsaved, no repo, or a harmless command means no save and no message', (t) => {
  const { base, file, run, patches } = setup(t);
  assert.strictEqual(run('git checkout -- .'), null);
  assert.strictEqual(run('git checkout -- .', base), null);
  fs.appendFileSync(file, 'unsaved\n');
  for (const c of ['git status', 'git checkout -b next', 'git restore --staged ROADMAP.md', 'git stash', 'git reset HEAD~0', 'git clean -n']) {
    assert.strictEqual(run(c), null, c);
  }
  assert.deepStrictEqual(patches(), []);
});

test('a save that fails stops the command until the escape word is there', (t) => {
  const { file, saves, run } = setup(t);
  fs.appendFileSync(file, 'unsaved\n');
  fs.writeFileSync(saves, 'a file where the folder should be');
  assert.ok(isDeny(run('git checkout -- .')));
  assert.strictEqual(run('DEVRL_ALLOW_DESTRUCTIVE=1 git checkout -- .'), null);
});

test('a slow git still saves, and slow folders together stop before the 15 s hook limit', (t) => {
  const slow = [setup(t), setup(t)];
  for (const { repo, git, file } of slow) {
    fs.appendFileSync(file, 'unsaved\n');
    fs.writeFileSync(path.join(repo, 'slow.sh'), "#!/bin/sh\nsleep 6\nprintf '/'\n");
    git('config', 'core.fsmonitor', `${repo}/slow.sh`);
  }
  const start = Date.now();
  const out = slow[0].run(slow.map(({ repo }) => `git -C ${repo} checkout -- .`).join('; '));
  assert.ok(Date.now() - start < 14000);
  assert.strictEqual(slow[0].patches().length, 1);
  assert.ok(isDeny(out));
});

test('saves older than 30 days are removed', (t) => {
  const { file, saves, run, patches } = setup(t);
  fs.mkdirSync(saves);
  const old = path.join(saves, 'old.patch');
  fs.writeFileSync(old, 'x');
  fs.utimesSync(old, new Date(Date.now() - 31 * 86400e3), new Date(Date.now() - 31 * 86400e3));
  fs.appendFileSync(file, 'unsaved\n');
  run('git checkout -- .');
  assert.ok(!fs.existsSync(old));
  assert.strictEqual(patches().length, 1);
});
