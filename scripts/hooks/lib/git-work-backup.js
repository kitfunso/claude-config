// Saves unsaved work to a patch file before a git command that can throw it away.
// SHORTCUT: reads the command text only; add script files or PowerShell if one of them ever loses work.

const { execFileSync } = require('child_process');
const crypto = require('crypto');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { dropsWork, ESCAPE } = require('./devrl-episode-guard');
const { toolCalls } = require('../../../skills/coord/lib/parse.mjs');

const KEEP_DAYS = 30;
const MAX_BYTES = 50 * 1024 * 1024;
// For all git calls together: settings.json kills this hook at 15 s, and then the command runs with nothing saved.
const LIMIT_MS = 10000;
const DIFF = ['diff', '--binary', '--no-ext-diff', '--no-textconv', '--no-color', '--src-prefix=a/', '--dst-prefix=b/'];

// Wider than the episode guard: a save costs nothing, so `git checkout <file>` counts too.
function canDrop([sub, ...args]) {
  const has = (...flags) => args.some((a) => flags.includes(a));
  const forced = args.some((a) => a === '--force' || /^-[a-zA-Z]*f/.test(a));
  switch (sub) {
    case undefined: return false;
    case 'stash': return ['drop', 'clear'].includes(args[0]);
    case 'checkout': return forced || !has('-b', '-B', '--orphan');
    case 'switch': return forced || has('--discard-changes', '-C', '--force-create');
    case 'reset': return has('--hard', '--merge', '--keep');
    case 'worktree': return args[0] === 'remove' && forced;
    case 'rm': case 'checkout-index': return forced;
    case 'submodule': return forced && has('update', 'deinit');
    case 'read-tree': return has('-u', '--reset');
    case 'merge': case 'rebase': case 'cherry-pick': case 'revert': case 'am': return has('--abort', '--skip');
    default: return dropsWork(['git', sub, ...args]);
  }
}

// toolCalls knows no variables, subshells or loop bodies, so rewrite those into what it reads.
function flatten(command) {
  const vars = { HOME: os.homedir() };
  const fill = (s) => s.replace(/\$(?:(\w+)|\{(\w+)\})/g, (raw, a, b) => vars[a || b] ?? raw);
  return command
    .replace(/(^|[\s;&(])(\w+)=("[^"]*"|'[^']*'|[^\s;&|)]*)|\$(?:\w+|\{\w+\})/g, (raw, before, name, value) => {
      if (!name) return fill(raw);
      vars[name] = fill(value.replace(/^(["'])(.*)\1$/, '$2'));
      return raw;
    })
    .replace(/[()]|\b(?:do|then|else)\s/g, '\n');
}

const BEFORE_GIT = /(^|[\n;&|])[ \t]*(?:\w+=\S*[ \t]+)*(?:env|command|exec|builtin|nohup|nice|time|timeout|stdbuf|sudo|xargs|if|elif|while|until|!|\{)(?=[ \t])[^\n;&|]*?[ \t](?=(?:[^\s"']*[\\/])?git(?:\.exe)?[ \t])/g;
const SHELL_TEXT = /\b(?:ba|da|z)?sh(?:\.exe)?["']?[ \t]+(?:-[\w-]+[ \t]+)*-\w*c[ \t]+("(?:\\[^]|[^"\\])*"|'[^']*')/g;

// Every reading of the command counts, the plain one always, so a new reading can only add a save.
function readings(text) {
  const inner = [...text.matchAll(SHELL_TEXT)].flatMap((m) => {
    const body = m[1].slice(1, -1);
    // The text before it stays, because a `cd` there moves this shell too.
    return readings(`${text.slice(0, m.index)}\n${flatten(m[1][0] === '"' ? body.replace(/\\(["\\$`])/g, '$1') : body)}`);
  });
  return [text, text.replace(/`/g, '\n').replace(BEFORE_GIT, '$1'), ...inner];
}

function targets(command, cwd) {
  const found = new Map();
  for (const call of readings(flatten(command)).flatMap((text) => toolCalls(text, os.homedir()))) {
    const args = call.args.slice(call.args.findIndex((a) => !a.startsWith('-')));
    if (call.tool !== 'git' || !canDrop(args)) continue;
    const [sub, verb, ...rest] = args;
    let dir = path.resolve(cwd, call.cwd || '.');
    if (sub === 'worktree') dir = path.resolve(dir, rest.find((a) => !a.startsWith('-')) || '.');
    const stash = sub === 'stash' && (verb === 'clear' ? 'all' : rest.find((a) => !a.startsWith('-')) || '0');
    const key = `${dir}\n${stash}`;
    const old = found.get(key) || {};
    found.set(key, {
      dir, stash, untracked: old.untracked || ['clean', 'worktree'].includes(sub), submodules: old.submodules || sub === 'submodule',
    });
  }
  return [...found.values()];
}

function unsavedPatch({ dir, untracked, stash, submodules }) {
  const git = (args, env) => execFileSync('git', ['-C', dir, ...args], {
    env: { ...process.env, GIT_OPTIONAL_LOCKS: '0', ...env },
    maxBuffer: MAX_BYTES,
    stdio: ['ignore', 'pipe', 'ignore'],
    timeout: Math.max(1, Math.ceil(LIMIT_MS - process.uptime() * 1000)),
    windowsHide: true,
  });
  if (stash) {
    const one = ['-1', /^\d+$/.test(stash) ? `stash@{${stash}}` : stash];
    const kept = String(git(['log', '-g', '--format=%H %P', ...(stash === 'all' ? ['refs/stash'] : one), '--'])).trim();
    // The third parent holds the untracked files. A stash is a merge, so it is compared with its first parent only.
    const commits = kept.split('\n').flatMap((line) => line.split(' ').filter((_, i) => i === 0 || i === 3));
    return kept ? git(['show', ...DIFF.slice(1), '--first-parent', '-m', '--format=%nThe whole stash comes back with: git stash store %H%n%s', ...commits, '--']) : Buffer.alloc(0);
  }
  if (!untracked) return git([...DIFF, ...(submodules ? ['--submodule=diff'] : []), 'HEAD']);
  const index = path.join(os.tmpdir(), `git-work-backup-${process.pid}.index`);
  try {
    fs.copyFileSync(path.resolve(dir, String(git(['rev-parse', '--git-path', 'index'])).trim()), index);
    git(['add', '-A'], { GIT_INDEX_FILE: index });
    return git([...DIFF, '--cached', 'HEAD'], { GIT_INDEX_FILE: index });
  } finally {
    fs.rmSync(index, { force: true });
  }
}

function writePatch(dir, patch) {
  const folder = process.env.GIT_WORK_BACKUP_DIR || path.join(os.homedir(), '.claude', 'backups', 'git-work');
  fs.mkdirSync(folder, { recursive: true });
  const oldest = Date.now() - KEEP_DAYS * 86400e3;
  for (const name of fs.readdirSync(folder)) {
    const old = path.join(folder, name);
    if (fs.statSync(old).mtimeMs < oldest) fs.rmSync(old, { force: true });
  }
  const hash = crypto.createHash('sha1').update(dir).update(patch).digest('hex').slice(0, 10);
  const file = path.join(folder, `${path.basename(dir)}-${hash}.patch`);
  fs.writeFileSync(file, Buffer.concat([Buffer.from(`Unsaved work in ${dir}, ${new Date().toISOString()}\n\n`), patch]));
  return file.replace(/\\/g, '/');
}

/** @returns {{ notice?: string, denial?: string }} */
function backUpUnsavedWork(command, cwd) {
  if (!/\bgit\b[^]*\b(checkout|restore|reset|clean|switch|worktree|rm|stash|merge|rebase|cherry-pick|revert|am|read-tree|submodule)\b/.test(command)) return {};
  const notices = [];
  for (const target of targets(command, cwd || process.cwd())) {
    const { dir } = target;
    if (!fs.existsSync(dir)) continue;
    try {
      const patch = unsavedPatch(target);
      if (!patch.length) continue;
      const count = (patch.toString('latin1').match(/^diff --git /gm) || []).length;
      notices.push(`Unsaved work in ${count} file(s) of ${dir.replace(/\\/g, '/')} was saved to ${writePatch(dir, patch)} before this command. `
        + 'To get one file back: git apply --3way --include=<file> <that patch>.');
    } catch (e) {
      // An exit status is git's own answer (no repo, no commit yet), so there is nothing to save.
      if (typeof e.status === 'number' || command.includes(ESCAPE)) continue;
      return {
        denial: `This git command can throw away unsaved work in ${dir}, and saving it first failed (${e.code || e.message}). `
          + `Run it again, or save it yourself and prefix the command with ${ESCAPE}.`,
      };
    }
  }
  return { notice: notices.join('\n') };
}

module.exports = { targets, backUpUnsavedWork };
