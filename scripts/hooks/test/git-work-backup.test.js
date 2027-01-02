'use strict';
const { test } = require('node:test');
const assert = require('node:assert');
const { execFileSync } = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { runHook, isDeny } = require('./helpers');
const { targets } = require('../lib/git-work-backup');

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

// Each form: what makes the work, then the command. The work is one line, "unsaved <n>", in ROADMAP.md of the repo or of the folder `at`.
const conflict = (g, r) => {
  g('checkout', '-qb', 'side');
  fs.writeFileSync(`${r}/ROADMAP.md`, 'side\n');
  g('commit', '-qam', 'side');
  g('checkout', '-q', 'main');
  fs.writeFileSync(`${r}/ROADMAP.md`, 'main\n');
  g('commit', '-qam', 'main');
};
const tryGit = (g, ...args) => { try { g(...args); } catch { /* a conflict ends with an error */ } };
const FORMS = [
  { command: 'git reset --merge', before: (g, r, work) => { work(r); g('add', '.'); } },
  { command: 'git rm -f ROADMAP.md', before: (g, r, work) => work(r) },
  { command: 'git checkout-index -f -a', before: (g, r, work) => work(r) },
  { command: 'git read-tree -u --reset HEAD', before: (g, r, work) => work(r) },
  { command: 'git checkout -f -b other', before: (g, r, work) => work(r) },
  { command: 'git switch -qf main', before: (g, r, work) => work(r) },
  { command: 'git worktree remove --force ../wt', at: '../wt', before: (g, r, work) => { g('worktree', 'add', '-q', '../wt'); work(`${r}/../wt`); } },
  { command: 'git stash drop', before: (g, r, work) => { work(r); g('stash', '-u'); } },
  { command: 'git stash drop 1', before: (g, r, work) => { work(r); g('stash', '-u'); fs.appendFileSync(`${r}/ROADMAP.md`, 'x\n'); g('stash'); } },
  { command: 'git stash clear', before: (g, r, work) => { work(r); g('stash', '-u'); fs.appendFileSync(`${r}/ROADMAP.md`, 'x\n'); g('stash'); } },
  { command: 'git merge --abort', before: (g, r, work) => { conflict(g, r); tryGit(g, 'merge', '-q', 'side'); work(r); } },
  { command: 'git rebase --abort', before: (g, r, work) => { conflict(g, r); tryGit(g, 'rebase', '-q', 'side'); work(r); } },
  { command: 'git submodule update --force', at: 'sub', before: (g, r, work) => {
    fs.cpSync(r, `${r}/../lib`, { recursive: true });
    g('-c', 'protocol.file.allow=always', 'submodule', '--quiet', 'add', `${r}/../lib`, 'sub');
    g('commit', '-qm', 'sub');
    work(`${r}/sub`);
  } },
];

for (const [n, { command, before, at = '.' }] of FORMS.entries()) {
  test(`${command}: the work is in a save before the command takes it away`, (t) => {
    const { repo, git, run, patches } = setup(t);
    const line = `unsaved ${n}`;
    before(git, repo, (dir) => fs.appendFileSync(`${dir}/ROADMAP.md`, `${line}\n`));
    const said = run(command);
    assert.ok(patches().some((p) => new RegExp(`^[+ ]+${line}$`, 'm').test(fs.readFileSync(p, 'utf8'))), `no save; the hook said ${JSON.stringify(said)}`);
    execFileSync('git', command.split(' ').slice(1), { cwd: repo, stdio: 'ignore' });
    const file = path.join(repo, at, 'ROADMAP.md');
    assert.ok(!fs.existsSync(file) || !fs.readFileSync(file, 'utf8').includes(line), 'the form takes nothing away');
    if (command.startsWith('git stash')) {
      // Two stashes can hold the same file, and then the patch does not apply twice; git still has the stash itself.
      if (command.endsWith('clear')) {
        const all = [...fs.readFileSync(patches()[0], 'utf8').matchAll(/git stash store (\w+)/g)].map((m) => m[1]);
        git('stash', 'apply', all.find((id) => git('show', `${id}:ROADMAP.md`).includes(line)));
      } else git('apply', '--include=ROADMAP.md', patches()[0]);
      assert.match(fs.readFileSync(file, 'utf8'), new RegExp(line));
    }
  });
}

test('for all: each form is seen behind each wrapper, and a harmless command behind none', () => {
  let seed = 7;
  const pick = (list) => list[(seed = (seed * 48271) % 2147483647) % list.length];
  const forms = [...FORMS.map((f) => f.command), 'git reset --keep HEAD~1', 'git switch -C main', 'git checkout -- .', 'git restore .', 'git clean -fd'];
  const harmless = ['git status', 'git stash', 'git stash list', 'git log --oneline', 'git worktree remove ../wt', 'git rm a.txt', 'git merge main',
    'git checkout -b next', 'git switch main', 'git submodule update'];
  const wraps = [(c) => c, (c) => `env A=1 ${c}`, (c) => `A=1 command ${c}`, (c) => `timeout -k 5 20 ${c}`, (c) => `nohup nice -n 5 ${c}`,
    (c) => `bash -c "${c}"`, (c) => `timeout 20 bash -lc '${c}'`, (c) => `sh -c "cd . && ${c}"`, (c) => `echo a.txt | xargs -n 1 ${c}`,
    (c) => `{ ${c}; }`, (c) => `if ${c}; then echo ok; fi`, (c) => `x=\`${c}\``, (c) => `(${c})`, (c) => c.replace(/^git/, 'git.exe'),
    (c) => c.replace(/^git/, '/usr/bin/git --no-pager'), (c) => c.replace(/^git/, 'git -c core.x=1')];
  const around = [(c) => c, (c) => `echo start; ${c}`, (c) => `git fetch && ${c} || true`, (c) => `npm test\n${c}\necho end`];
  const wrong = new Set();
  for (let i = 0; i < 4000; i++) {
    const drops = pick([true, true, false]);
    const command = pick(around)(pick(wraps)(pick(drops ? forms : harmless)));
    if (targets(command, 'C:/x').length > 0 !== drops) wrong.add(command);
  }
  assert.deepStrictEqual([...wrong], []);
});
