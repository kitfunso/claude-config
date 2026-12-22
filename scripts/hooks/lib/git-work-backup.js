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
  if (!sub || sub === 'stash') return false;
  if (sub === 'checkout') return !has('-b', '-B', '--orphan');
  if (sub === 'switch') return has('-f', '--force', '--discard-changes');
  return dropsWork(['git', sub, ...args]);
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

function targets(command, cwd) {
  const found = new Map();
  for (const call of toolCalls(flatten(command), os.homedir())) {
    if (call.tool !== 'git' || !canDrop(call.args)) continue;
    const dir = path.resolve(cwd, call.cwd || '.');
    found.set(dir, found.get(dir) || call.args[0] === 'clean');
  }
  return [...found].map(([dir, untracked]) => ({ dir, untracked }));
}

function unsavedPatch(dir, untracked) {
  const git = (args, env) => execFileSync('git', ['-C', dir, ...args], {
    env: { ...process.env, GIT_OPTIONAL_LOCKS: '0', ...env },
    maxBuffer: MAX_BYTES,
    stdio: ['ignore', 'pipe', 'ignore'],
    timeout: Math.max(1, Math.ceil(LIMIT_MS - process.uptime() * 1000)),
    windowsHide: true,
  });
  if (!untracked) return git([...DIFF, 'HEAD']);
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
  if (!/\bgit\b[^]*\b(checkout|restore|reset|clean|switch)\b/.test(command)) return {};
  const notices = [];
  for (const { dir, untracked } of targets(command, cwd || process.cwd())) {
    if (!fs.existsSync(dir)) continue;
    try {
      const patch = unsavedPatch(dir, untracked);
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
