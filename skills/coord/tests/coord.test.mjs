import assert from 'node:assert/strict'
import { execFileSync, spawn, spawnSync } from 'node:child_process'
import { once } from 'node:events'
import { mkdtempSync, readdirSync, readFileSync, utimesSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { test } from 'node:test'
import { fileURLToPath, pathToFileURL } from 'node:url'

import { actions } from '../lib/parse.mjs'

const CLI = join(dirname(fileURLToPath(import.meta.url)), '..', 'bin', 'coord.mjs')
const home = mkdtempSync(join(tmpdir(), 'coord-home-'))
// Forward slashes, as Git Bash commands spell paths; an unquoted backslash is an escape there.
const repo = mkdtempSync(join(tmpdir(), 'coord-repo-')).replace(/\\/g, '/')
execFileSync('git', ['init', '-q', '-b', 'master', repo])
execFileSync('git', ['-C', repo, 'remote', 'add', 'origin', 'https://github.com/Kitfunso/Hippo.git'])

function coord(sid, ...args) {
  const r = spawnSync(process.execPath, [CLI, ...args], {
    cwd: repo,
    encoding: 'utf8',
    env: { ...process.env, COORD_HOME: home, CLAUDE_CODE_SESSION_ID: sid },
  })
  return { code: r.status, out: r.stdout + r.stderr }
}
const guard = (sid, command) => coord(sid, 'guard', '--cwd', repo, '--', command)

test('a live claim refuses another session and names the owner', () => {
  assert.equal(coord('sess-aaaa1111', 'claim', 'Z0', '--note', 'token eval').code, 0)
  const other = coord('sess-bbbb2222', 'claim', 'Z0')
  assert.equal(other.code, 2)
  assert.match(other.out, /held by another live session.*sess-aaa.*token eval/s)
  assert.equal(coord('sess-aaaa1111', 'claim', 'Z0').code, 0)
  assert.match(coord('sess-bbbb2222', 'list').out, /kitfunso\/hippo.*Z0: session sess-aaa/s)
})

test('release needs the owner or --force', () => {
  assert.equal(coord('sess-bbbb2222', 'release', 'Z0').code, 2)
  assert.equal(coord('sess-bbbb2222', 'release', 'Z0', '--force').code, 0)
  assert.equal(coord('sess-bbbb2222', 'claim', 'Z0').code, 0)
})

test('guard claims a new branch and refuses another session pushing it', () => {
  const made = guard('sess-aaaa1111', `git -C ${repo} checkout -b feat/x`)
  assert.equal(made.code, 0)
  assert.match(made.out, /holds branch:feat\/x in kitfunso\/hippo/)
  const push = guard('sess-cccc3333', `cd ${repo} && git push -u origin feat/x`)
  assert.equal(push.code, 3)
  assert.match(push.out, /branch:feat\/x/)
  assert.equal(guard('sess-cccc3333', 'git push origin master').code, 0)
  assert.equal(guard('sess-aaaa1111', 'git push origin feat/x').code, 0)
})

test('one release at a time across tag, npm and release branches', () => {
  assert.equal(guard('sess-aaaa1111', 'git tag -a v1.62.0 -m "release"').code, 0)
  assert.equal(guard('sess-cccc3333', 'npm publish').code, 3)
  assert.equal(guard('sess-cccc3333', 'git checkout -b chore/release-1.63.0').code, 3)
  assert.equal(guard('sess-cccc3333', 'npm publish --dry-run').code, 0)
})

test('a silent session goes stale and its claim can be taken', () => {
  const file = join(home, 'claims', 'kitfunso_hippo', 'stale-item.json')
  assert.equal(coord('sess-dddd4444', 'claim', 'stale-item').code, 0)
  const old = Date.now() - 4 * 3600_000
  writeFileSync(file, JSON.stringify({ ...JSON.parse(readFileSync(file, 'utf8')), at: old }))
  writeFileSync(join(home, 'sessions', 'sess-dddd4444.json'), JSON.stringify({ sid: 'sess-dddd4444', seen: old }))
  assert.match(coord('sess-eeee5555', 'list').out, /stale-item.*stale/)
  assert.equal(coord('sess-eeee5555', 'claim', 'stale-item').code, 0)
})

test('a fresh transcript keeps a session live with no hook touch', () => {
  const transcript = join(home, 'sess-ffff6666.jsonl')
  const file = join(home, 'claims', 'kitfunso_hippo', 'busy-item.json')
  writeFileSync(transcript, '{}\n')
  assert.equal(coord('sess-ffff6666', 'claim', 'busy-item').code, 0)
  const old = Date.now() - 4 * 3600_000
  writeFileSync(file, JSON.stringify({ ...JSON.parse(readFileSync(file, 'utf8')), at: old }))
  writeFileSync(join(home, 'sessions', 'sess-ffff6666.json'), JSON.stringify({ sid: 'sess-ffff6666', transcript, seen: old }))
  assert.equal(coord('sess-gggg7777', 'claim', 'busy-item').code, 2)
  utimesSync(transcript, old / 1000, old / 1000)
  assert.equal(coord('sess-gggg7777', 'claim', 'busy-item').code, 0)
})

test('end drops every claim of the session', () => {
  assert.equal(coord('sess-aaaa1111', 'end').code, 0)
  assert.equal(coord('sess-cccc3333', 'claim', 'Z0').code, 2)
  assert.equal(guard('sess-cccc3333', 'git push origin feat/x').code, 0)
  assert.doesNotMatch(coord('sess-cccc3333', 'list').out, /sess-aaa/)
})

test('eight sessions racing for one item: exactly one wins', async () => {
  const race = Array.from({ length: 8 }, (_, i) => new Promise(resolve => {
    const child = spawn(process.execPath, [CLI, 'claim', 'raced'], {
      cwd: repo,
      env: { ...process.env, COORD_HOME: home, CLAUDE_CODE_SESSION_ID: `racer-${i}` },
    })
    child.on('exit', resolve)
  }))
  const codes = await Promise.all(race)
  assert.deepEqual(codes.sort(), [0, 2, 2, 2, 2, 2, 2, 2])
})

const HOOK = join(dirname(CLI), 'hook.mjs')
function hook(event, sid, extra = {}) {
  const input = JSON.stringify({ hook_event_name: event, session_id: sid, cwd: repo, ...extra })
  const r = spawnSync(process.execPath, [HOOK], { input, encoding: 'utf8', env: { ...process.env, COORD_HOME: home } })
  assert.equal(r.status, 0, r.stderr)
  return r.stdout === '' ? undefined : JSON.parse(r.stdout).hookSpecificOutput
}
const bashHook = (sid, command) => hook('PreToolUse', sid, { tool_name: 'Bash', tool_input: { command } })

test('classic hooks: board at start, deny on a held branch, claims gone at end', () => {
  const started = hook('SessionStart', 'hook-a', { transcript_path: join(home, 'hook-a.jsonl') })
  assert.match(started.additionalContext, /kitfunso\/hippo[\s\S]*coord\.mjs claim <item>/)
  assert.equal(JSON.parse(readFileSync(join(home, 'sessions', 'hook-a.json'), 'utf8')).transcript, join(home, 'hook-a.jsonl'))
  assert.equal(bashHook('hook-a', 'git switch -c feat/hooked'), undefined)
  const denied = bashHook('hook-b', 'git push origin feat/hooked')
  assert.equal(denied.permissionDecision, 'deny')
  assert.match(denied.permissionDecisionReason, /branch:feat\/hooked.*session hook-a/s)
  assert.equal(bashHook('hook-b', 'ls && npm test'), undefined)
  assert.equal(hook('PreToolUse', 'hook-b', { tool_name: 'Read', tool_input: { file_path: 'x' } }), undefined)
  assert.equal(hook('SessionEnd', 'hook-a'), undefined)
  assert.equal(bashHook('hook-b', 'git push origin feat/hooked'), undefined)
})

test('parser reads cwd, flags and what each command takes', () => {
  const pick = cmd => actions(cmd, 'C:/Users/me').map(({ cwd, repo: r, ...a }) => ({ ...a, cwd, ...(r ? { repo: r } : {}) }))
  assert.deepEqual(pick('cd /c/w && git -C sub push -u origin +HEAD:refs/heads/feat/y'), [{ mode: 'claim', branch: 'feat/y', cwd: 'c:/w/sub' }])
  assert.deepEqual(pick('gh pr merge 471 --squash -R kitfunso/hippo'), [{ mode: 'check', pr: '471', cwd: undefined, repo: 'kitfunso/hippo' }])
  assert.deepEqual(pick('git push --delete origin old'), [{ mode: 'check', branch: 'old', cwd: undefined }])
  assert.deepEqual(pick('npm --prefix ~/hippo version patch'), [{ mode: 'claim', release: true, cwd: 'C:/Users/me/hippo' }])
  assert.deepEqual(pick('git branch -D x; git tag -l; echo "git push"'), [])
  assert.deepEqual(pick('git push'), [{ mode: 'claim', current: true, cwd: undefined }])
  assert.deepEqual(pick('git push origin feat 2>&1 | tail -1'), [{ mode: 'claim', branch: 'feat', cwd: undefined }])
  assert.deepEqual(pick('git push origin feat >out.log 2> /dev/null'), [{ mode: 'claim', branch: 'feat', cwd: undefined }])
})

test('touch survives another process holding the session file open', async () => {
  const h = mkdtempSync(join(tmpdir(), 'coord-lock-'))
  const store = pathToFileURL(join(dirname(CLI), '..', 'lib', 'store.mjs')).href
  const env = { ...process.env, COORD_HOME: h }
  const writes = n => `const { touch } = await import(${JSON.stringify(store)}); for (let i = 0; i < ${n}; i++) touch('lock-sid', 'C:/x')`
  spawnSync(process.execPath, ['--input-type=module', '-e', writes(1)], { env })
  const file = join(h, 'sessions', 'lock-sid.json')
  // Readers that lose to a rename mid-swap retry; only the writer's errors count.
  const reader = spawn(process.execPath, ['-e', `const fs = require('fs'); let said = false
    const end = Date.now() + 5000
    while (Date.now() < end) { try { fs.readFileSync(${JSON.stringify(file)}) } catch (e) { if (e.code !== 'ENOENT' && e.code !== 'EPERM') throw e }
      if (!said) { said = true; process.stdout.write('ready') } }`])
  await once(reader.stdout, 'data')
  const r = spawnSync(process.execPath, ['--input-type=module', '-e', writes(10)], { env, encoding: 'utf8' })
  reader.kill()
  assert.equal(r.status, 0, r.stderr)
  assert.deepEqual(readdirSync(join(h, 'sessions')), ['lock-sid.json'])
})

test('the hook before each git, gh and npm command starts node with no shell, and still refuses', () => {
  const root = join(dirname(CLI), '..')
  const { hooks } = JSON.parse(readFileSync(join(root, 'hooks', 'hooks.json'), 'utf8'))
  assert.equal(coord('sess-node1111', 'claim', 'branch:direct').code, 0)
  const entries = hooks.PreToolUse.flatMap((group) => group.hooks)
  assert.deepEqual(entries.map((entry) => entry.if), ['Bash(git *)', 'Bash(gh *)', 'Bash(npm *)'])
  for (const { command, args = [] } of entries) {
    const r = spawnSync(command, args.map((arg) => arg.replace('${CLAUDE_PLUGIN_ROOT}', root)), {
      encoding: 'utf8',
      env: { ...process.env, COORD_HOME: home },
      input: JSON.stringify({ session_id: 'sess-node2222', cwd: repo, hook_event_name: 'PreToolUse', tool_name: 'Bash', tool_input: { command: 'git push origin direct' } }),
    })
    assert.equal(r.status, 0, r.stderr || String(r.error))
    assert.match(r.stdout, /"permissionDecision":"deny"/)
  }
})
