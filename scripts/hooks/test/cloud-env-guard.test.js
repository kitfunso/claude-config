'use strict';
const { test } = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { execFileSync } = require('node:child_process');
const { runHook, isDeny } = require('./helpers');

const HOOK = path.join(__dirname, '..', 'cloud-env-guard.js');
const HOUSE = 'env_house';

/** A made-up home: the user's default, the signed-in account, and a repo with its own settings. */
function home({ user = HOUSE, repo, account = 'acc-alt', ageHours = 0 } = {}) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'cloud-env-guard-'));
  const put = (rel, data) => {
    fs.mkdirSync(path.dirname(path.join(root, rel)), { recursive: true });
    fs.writeFileSync(path.join(root, rel), JSON.stringify(data));
  };
  const remote = (id) => (id ? { remote: { defaultEnvironmentId: id } } : {});
  put('.claude/settings.json', remote(user));
  put('.claude.json', { oauthAccount: { accountUuid: account } });
  put('AppData/Local/house-store/environments.json', { 'acc-alt': HOUSE, 'acc-two': 'env_house2' });
  put('AppData/Local/house-store/state.json', { sha: 'abc', ok: Date.now() / 1000 - ageHours * 3600 });
  put('repo/.claude/settings.json', remote(repo));
  return root;
}

function run(command, options, tool_name = 'Bash') {
  const root = home(options);
  try {
    const cwd = path.join(root, 'repo');
    return runHook(HOOK, { tool_name, cwd, tool_input: { command } }, { HOUSE_GUARD_HOME: root });
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
}

const STARTS = [
  'claude --cloud "fix the bug"',
  'claude --model opus --cloud',
  'claude --remote "fix the bug"',
  '"C:/Program Files/claude/claude.exe" --cloud "x"',
  'git status && FOO=1 claude --cloud "x"',
  'python -X utf8 "C:/s/cloud.py" . prompt.txt alt 60',
  'CLOUD_MODEL=claude-opus-5-6 python C:/s/cloud.py . prompt.txt alt',
];

const OTHER = [
  'claude -p "say hi to --cloud"',
  'claude -p "next step" --cloud session_01ABC',
  'claude --remote-control',
  'hippo remember "claude --cloud needs an environment"',
  'grep -n "x" C:/s/cloud.py',
  'git ls-remote origin',
  "cat > note.md <<'EOF'\nclaude --cloud\nEOF",
];

test('a cloud start with no default, or with another one, is refused with the fix', () => {
  for (const command of STARTS) {
    for (const user of [null, 'env_other']) {
      const out = run(command, { user });
      assert.ok(isDeny(out), `${command} with ${user}`);
      assert.match(out.hookSpecificOutput.permissionDecisionReason, /Set "remote": \{"defaultEnvironmentId": "env_house"\}/);
    }
  }
});

test('the same start passes in silence with the house default', () => {
  for (const command of STARTS) assert.strictEqual(run(command), null, command);
});

test('a repo that names another environment is refused, and the message names its file', () => {
  const out = run('claude --cloud "x"', { repo: 'env_other' });
  assert.ok(isDeny(out));
  assert.match(out.hookSpecificOutput.permissionDecisionReason, /repo[\\/]\.claude[\\/]settings\.json/);
});

test('after a move to a login without a house environment, a start is refused', () => {
  assert.ok(isDeny(run('claude --cloud "x"', { account: 'acc-other' })));
  assert.ok(isDeny(run('python C:/s/cloud.py . prompt.txt alt', { account: 'acc-other' })));
});

test('after a move to a login with its own house environment, the default of the other login is fine', () => {
  assert.strictEqual(run('claude --cloud "x"', { account: 'acc-two' }), null);
  assert.ok(isDeny(run('claude --cloud "x"', { account: 'acc-two', user: 'env_other' })));
});

test('the account word of cloud.py changes nothing', () => {
  assert.strictEqual(run('python C:/s/cloud.py . prompt.txt ltd'), null);
});

test('a job copy that carries the kit may start on any account; a copy without it may not', () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'cloud-env-guard-copy-'));
  const git = (dir, ...args) => execFileSync('git', ['-C', dir, '-c', 'user.name=t', '-c', 'user.email=t@localhost', ...args]);
  try {
    for (const [name, file] of [['cloud-kit', '.house.tgz'], ['cloud-kit2', '.house.tgz'], ['cloud-bare', 'a.txt']]) {
      const dir = path.join(root, name);
      fs.mkdirSync(dir);
      fs.writeFileSync(path.join(dir, file), 'x');
      git(dir, 'init', '-q');
      git(dir, 'add', '-A');
      git(dir, 'commit', '-qm', 'chore: copy');
    }
    // In the folder but not in the last commit: the upload would not hold it.
    fs.writeFileSync(path.join(root, 'cloud-bare', '.house.tgz'), 'x');
    const S = root.replace(/\\/g, '/');
    const pass = [
      `python C:/s/cloud.py ${S}/cloud-kit p.txt ltd 60`,
      `S=${S}; timeout 110 python $S/cloud.py "$S/cloud-kit" $S/p.txt ltd 60 bundle; date -u`,
      `S=${S}; for n in kit kit2; do python -X utf8 $S/cloud.py "$S/cloud-$n" "$S/$n.txt" ltd; done`,
      `cd ${S} && python cloud.py cloud-kit p.txt ltd`,
    ];
    const refuse = [
      `python C:/s/cloud.py ${S}/cloud-bare p.txt ltd 60`,
      `S=${S}; for n in kit bare; do python $S/cloud.py "$S/cloud-$n" "$S/$n.txt" ltd; done`,
      `S=${S}; python $S/cloud.py "$S/cloud-kit" p.txt ltd; python $S/cloud.py "$S/cloud-bare" p.txt ltd`,
      `python C:/s/cloud.py "${S}/cloud-$unknown" p.txt ltd`,
    ];
    for (const command of pass) assert.strictEqual(run(command, { account: 'acc-other' }), null, command);
    for (const command of refuse) assert.ok(isDeny(run(command, { account: 'acc-other' })), command);
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test('PowerShell starts are checked too', () => {
  assert.ok(isDeny(run("& 'C:\\x y\\claude.exe' --cloud 'x'", { user: null }, 'PowerShell')));
});

test('other commands pass, even with no default', () => {
  for (const command of OTHER) assert.strictEqual(run(command, { user: null }), null, command);
});

test('a kit older than a day gives a notice, not a refusal', () => {
  const out = run('claude --cloud "x"', { ageHours: 25 });
  assert.ok(!isDeny(out));
  assert.match(out.hookSpecificOutput.additionalContext, /HOUSE KIT OLD/);
});
