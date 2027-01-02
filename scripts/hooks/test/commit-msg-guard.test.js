'use strict';
const { test, after } = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { runHook, isDeny } = require('./helpers');

const HOOK = path.join(__dirname, '..', 'commit-msg-guard.js');
const run = (command, tool_name = 'Bash', extra = {}) =>
  runHook(HOOK, { tool_name, tool_input: { command }, ...extra });

const FIX = fs.mkdtempSync(path.join(os.tmpdir(), 'commit-msg-guard-'));
after(() => fs.rmSync(FIX, { recursive: true, force: true }));
const slash = (p) => p.replace(/\\/g, '/');
let seq = 0;

const humanRow = (text, over = {}) => ({
  type: 'user',
  isSidechain: false,
  origin: { kind: 'human' },
  message: { role: 'user', content: text },
  ...over,
});
const assistantRow = { type: 'assistant', isSidechain: false, message: { role: 'assistant', content: [{ type: 'text', text: 'ok' }] } };
const toolResultRow = {
  type: 'user',
  isSidechain: false,
  message: { role: 'user', content: [{ type: 'tool_result', tool_use_id: 't1', content: 'done' }] },
};

const transcript = (rows) => {
  const file = path.join(FIX, `t${seq++}.jsonl`);
  fs.writeFileSync(file, rows.map((r) => JSON.stringify(r)).join('\n') + '\n');
  return file;
};
const prompted = (text) => ({
  transcript_path: transcript([humanRow('earlier ask'), assistantRow, humanRow(text), assistantRow, toolResultRow]),
});

const msgFile = (name, text) => {
  const file = path.join(FIX, name);
  fs.writeFileSync(file, text);
  return file;
};
const notice = (out) => (out && out.hookSpecificOutput && out.hookSpecificOutput.additionalContext) || null;
const reason = (out) => out.hookSpecificOutput.permissionDecisionReason;

test('an em dash in an inline commit message is denied', () => {
  assert.ok(isDeny(run('git commit -m "fix: a \u2014 b"')));
});

test('git options before the subcommand do not hide the commit', () => {
  assert.ok(isDeny(run('git -C "C:/work tree/repo" commit -m "fix: a \u2014 b"')));
  assert.ok(isDeny(run('git -c user.name=x --no-pager commit -m "fix: a \u2014 b"')));
  assert.ok(isDeny(run("git --git-dir='C:/r/.git' -C C:/r commit -m 'fix: a \u2014 b'")));
});

test('a clean commit and a non-commit command pass in silence', () => {
  assert.strictEqual(run('git -C C:/repo commit -F C:/tmp/msg.txt'), null);
  assert.strictEqual(run('git -C C:/repo status; echo "commit \u2014 x"'), null);
  assert.strictEqual(run('echo "a \u2014 b"'), null);
});

test('a PowerShell pipe into git commit is denied, with or without git options', () => {
  assert.ok(isDeny(run('"msg" | git commit -F -', 'PowerShell')));
  assert.ok(isDeny(run('"msg" | git -C C:/repo commit -F -', 'PowerShell')));
  assert.strictEqual(run('"msg" | git -C C:/repo commit -F -', 'Bash'), null);
});

test('an em dash inside the -F message file is denied, whatever the flag spelling', () => {
  const file = slash(msgFile('dash.txt', 'fix: a \u2014 b\n'));
  for (const flags of [`-F ${file}`, `-F${file}`, `--file ${file}`, `--file=${file}`, `-aF ${file}`, `-F "${file}"`]) {
    const out = run(`git commit ${flags}`);
    assert.ok(isDeny(out), flags);
    assert.match(reason(out), /dash\.txt/);
    assert.match(reason(out), /hyphen, colon, or comma/);
  }
});

test('a relative -F path resolves against git -C, else against cwd', () => {
  const repo = fs.mkdtempSync(path.join(FIX, 'repo-'));
  const other = fs.mkdtempSync(path.join(FIX, 'other-'));
  fs.writeFileSync(path.join(repo, 'rel.txt'), 'fix: a \u2014 b\n');
  assert.ok(isDeny(run('git commit -F rel.txt', 'Bash', { cwd: repo })));
  assert.ok(isDeny(run(`git -C ${slash(repo)} commit -F rel.txt`, 'Bash', { cwd: other })));
  assert.strictEqual(run('git commit -F rel.txt', 'Bash', { cwd: other }), null);
});

test('a clean, unreadable or stdin -F message passes', () => {
  const clean = slash(msgFile('clean.txt', 'feat: add the thing\n\nBody text.\n'));
  assert.strictEqual(run(`git commit -F ${clean}`), null);
  assert.strictEqual(run(`git commit -F ${slash(FIX)}/missing.txt`), null);
  assert.strictEqual(run('git commit -F -'), null);
  assert.strictEqual(run('git commit -F $msgFile', 'PowerShell'), null);
});

test('a title that breaks the global format gets a notice and never a deny', () => {
  const bad = slash(msgFile('bad.txt', 'Update stuff\n\nbody\n'));
  const kit = slash(msgFile('kit.txt', 'Kit: add the thing\n'));
  for (const cmd of [`git commit -F ${bad}`, 'git commit -m "Update stuff"', `git commit -F ${kit}`, 'git commit -m "Kit: x"', 'git commit --message=Fixed']) {
    const out = run(cmd);
    assert.ok(!isDeny(out), cmd);
    assert.ok(out.hookSpecificOutput.permissionDecision === undefined, cmd);
    assert.match(notice(out), /<type>: <description>/);
    assert.match(notice(out), /under 70/);
    assert.match(notice(out), /AGENTS\.md or CLAUDE\.md/);
    assert.match(notice(out), /Kit: /);
  }
});

test('a title of 70 characters or more gets a notice, 69 does not', () => {
  assert.ok(notice(run(`git commit -m "feat: ${'x'.repeat(64)}"`)));
  assert.strictEqual(run(`git commit -m "feat: ${'x'.repeat(63)}"`), null);
});

test('well-formed, merge, revert, empty and shell-built titles get no notice', () => {
  for (const cmd of [
    'git commit -m "feat: add x"',
    'git commit -m "fix(parser)!: drop the old flag" -m "body"',
    'git commit -am "chore: bump"',
    'git commit -m "Merge branch x into y"',
    'git commit -m \'Revert "feat: x"\'',
    'git commit',
    'git commit -m ""',
    'git commit -m "$(cat <<\'EOF\'\nfeat: add x\nEOF\n)"',
    'git commit -m $msg',
  ]) {
    assert.strictEqual(run(cmd), null, cmd);
  }
});

test('--no-verify, -n and clustered -n are denied unless the latest prompt names no-verify', () => {
  for (const cmd of [
    'git commit --no-verify -m "fix: x"',
    'git commit -n -m "fix: x"',
    'git commit -an -m "fix: x"',
    'git -C C:/repo commit -m "fix: x" --no-verify',
    'git push --no-verify origin feat/x',
    'git merge --no-verify feat/x',
  ]) {
    assert.ok(isDeny(run(cmd, 'Bash', prompted('please ship the fix'))), cmd);
    assert.ok(isDeny(run(cmd, 'PowerShell')), cmd);
    assert.strictEqual(run(cmd, 'Bash', prompted('commit with --no-verify')), null, cmd);
    assert.strictEqual(run(cmd, 'Bash', prompted('skip the hook, use No Verify')), null, cmd);
  }
  const out = run('git commit --no-verify -m "fix: x"', 'Bash', prompted('ship it'));
  assert.match(reason(out), /CLAUDE\.md, Git Operations/);
  assert.match(reason(out), /Keith must ask/);
});

test('-n on push is a dry run and a --no-verify inside a message is only text', () => {
  assert.strictEqual(run('git push -n origin feat/x', 'Bash', prompted('push it')), null);
  assert.strictEqual(run('git commit -m "fix: say --no-verify in docs"', 'Bash', prompted('commit')), null);
  assert.strictEqual(run('echo git commit --no-verify', 'Bash', prompted('commit')), null);
  assert.strictEqual(run('git status; echo -n', 'Bash', prompted('commit')), null);
});

test('--amend is denied unless the latest prompt names amend', () => {
  const cmd = 'git commit --amend --no-edit';
  assert.ok(isDeny(run(cmd, 'Bash', prompted('fix the typo'))));
  assert.match(reason(run(cmd, 'Bash', prompted('fix the typo'))), /Keith must ask/);
  assert.strictEqual(run(cmd, 'Bash', prompted('amend the last commit')), null);
  assert.strictEqual(run('git commit --amend -m "fix: x"', 'Bash', prompted('Amend it')), null);
});

test('a force push naming main or master is denied unless the latest prompt names force', () => {
  for (const cmd of [
    'git push --force origin main',
    'git push -f origin master',
    'git push origin main --force-with-lease',
    'git push origin +main',
    'git push -uf origin HEAD:main',
  ]) {
    assert.ok(isDeny(run(cmd, 'PowerShell', prompted('push my work'))), cmd);
    assert.ok(isDeny(run(cmd, 'Bash', prompted('push my work'))), cmd);
    assert.ok(isDeny(run(cmd, 'PowerShell')), cmd);
    assert.strictEqual(run(cmd, 'Bash', prompted('force push main, I accept it')), null, cmd);
  }
});

test('a force push to a feature branch and a plain push to main pass', () => {
  assert.strictEqual(run('git push --force origin feat/x', 'Bash', prompted('push')), null);
  assert.strictEqual(run('git push -f origin feat/x', 'PowerShell', prompted('push')), null);
  assert.strictEqual(run('git push origin +feat/x', 'Bash', prompted('push')), null);
  assert.strictEqual(run('git push origin main', 'Bash', prompted('push')), null);
  assert.strictEqual(run('git push --force origin feat/x; git log main', 'Bash', prompted('push')), null);
});

test('the latest human prompt decides: older prompts, sidechain rows and missing transcripts do not', () => {
  const cmd = 'git commit --no-verify -m "fix: x"';
  const older = transcript([humanRow('use --no-verify'), assistantRow, humanRow('now commit it'), assistantRow, toolResultRow]);
  assert.ok(isDeny(run(cmd, 'Bash', { transcript_path: older })));
  const sidechain = transcript([humanRow('commit it'), assistantRow, humanRow('use --no-verify', { isSidechain: true }), toolResultRow]);
  assert.ok(isDeny(run(cmd, 'Bash', { transcript_path: sidechain })));
  const blocks = transcript([humanRow([{ type: 'text', text: 'commit with no verify' }]), assistantRow, toolResultRow]);
  assert.strictEqual(run(cmd, 'Bash', { transcript_path: blocks }), null);
  assert.ok(isDeny(run(cmd, 'Bash', { transcript_path: path.join(FIX, 'absent.jsonl') })));
  assert.ok(isDeny(run(cmd, 'Bash')));
});
