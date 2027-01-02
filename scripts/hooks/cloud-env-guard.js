#!/usr/bin/env node
'use strict';
// Refuses a cloud session start that would not use the environment that loads the house rules.
const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawnSync } = require('child_process');
const { stripHeredocs, stripHereStrings } = require('./kill-by-name-guard');

const HOME = process.env.HOUSE_GUARD_HOME || os.homedir();
const STORE = path.join(HOME, 'AppData', 'Local', 'house-store');
const DAY = 24 * 3600;

const CLAUDE = /(?:^|[;|&(\n{])\s*(?:(?:\w+=\S*|\$env:\w+\s*=\s*\S+;|timeout\s+\S+|exec|winpty|then|do)\s+)*(?:[^\s;|&]*[\\/])?claude(?:\.exe|\.cmd|\.ps1)?(\s[^;|&\n]*)/gi;
const RUNNER = /\bpython[\w.]*["']?\s[^;|&\n]*?cloud\.py["']?[ \t]+("[^"]*"|'[^']*'|\S+)([^;|&\n]*)/gi;

function readJson(file) {
  try {
    return JSON.parse(fs.readFileSync(file, 'utf8'));
  } catch {
    return {};
  }
}

// Text in quotes is a prompt or a note; a quoted path to claude is the program.
const unquote = (cmd) =>
  cmd.replace(/"(?:\\.|[^"\\])*"|'[^']*'/g, (q) => (/claude(\.\w+)?["']$/i.test(q) ? q.slice(1, -1).replace(/\s/g, '_') : '""'));

/** Every value a word can have, from the assignments and for-loops of the same command. */
function shellValues(word, cmd) {
  const noQuotes = (text) => text.replace(/["']/g, '');
  const values = {};
  for (const [, name, value] of cmd.matchAll(/(?:^|[\s;&|(])\$?(\w+)\s?=\s?("[^"]*"|'[^']*'|[^\s;&|]+)/g)) values[name] = [noQuotes(value)];
  for (const [, name, list] of cmd.matchAll(/\bfor\s+(\w+)\s+in\s+([^;\n]+)/g)) values[name] = noQuotes(list).trim().split(/\s+/);
  let words = [noQuotes(word)];
  for (let round = 0; round < 4; round++) {
    words = words.flatMap((text) => {
      const name = text.match(/\$\{?(\w+)\}?/);
      return name && values[name[1]] ? values[name[1]].map((value) => text.replace(name[0], () => value)) : [text];
    });
  }
  return words;
}

/** The starts that the command makes: the folder, and whether cloud.py makes them. */
function cloudStarts(command, cwd) {
  const cmd = stripHereStrings(stripHeredocs(command));
  const cd = cmd.match(/\bcd\s+("[^"]+"|'[^']+'|[^\s;&|]+)/);
  const base = cd ? shellValues(cd[1], cmd)[0] : '';
  const at = (...dirs) => path.resolve(cwd, ...dirs.map((dir) => dir.replace(/^\/([a-z])\//i, '$1:/')));
  const starts = [...cmd.matchAll(RUNNER)].flatMap(([, folder]) =>
    shellValues(folder, cmd).map((dir) => ({ dir: at(base, dir), runner: true })));
  for (const [, args] of unquote(cmd).matchAll(CLAUDE)) {
    const flag = args.match(/\s--(?:cloud|remote)(?![\w-])(?:[=\s]+(\S+))?/);
    // A follow-up to a session keeps the environment of that session.
    if (flag && !/^(session|cse)_/.test(flag[1] || '')) starts.push({ dir: at(base) });
  }
  return starts;
}

/** A job copy made by prep.sh carries the house kit itself. */
const carriesKit = (dir) => spawnSync('git', ['-C', dir, 'cat-file', '-e', 'HEAD:.house.tgz']).status === 0;

/** The environment id that Claude Code would use, and the settings file that names it. */
function chosen(dir) {
  const user = path.join(HOME, '.claude', 'settings.json');
  for (const file of [path.join(dir, '.claude', 'settings.local.json'), path.join(dir, '.claude', 'settings.json'), user]) {
    const id = readJson(file).remote?.defaultEnvironmentId;
    if (id) return { id, file };
  }
  return { id: null, file: user };
}

function check(start) {
  if (start.runner && carriesKit(start.dir)) return {};
  // claude-switch writes the login of the windows here when it moves them.
  const account = readJson(path.join(HOME, '.claude.json')).oauthAccount?.accountUuid;
  const houses = readJson(path.join(STORE, 'environments.json'));
  const house = houses[account];
  if (!house) {
    return { deny: `cloud-env-guard: the login of the windows has no house environment, and ${start.dir} has no .house.tgz in its last commit, so this cloud session would start without our rules. Make the job copy with prep.sh first, in a command of its own, and start it with cloud.py.` };
  }
  const { id, file } = chosen(start.dir);
  // After a move the default still names the house of the other login: Claude Code does not find it and takes this login's own.
  // shortcut: right while each other login has one environment; with more, set the default at the move.
  if (id !== house && !Object.values(houses).includes(id)) {
    return { deny: `cloud-env-guard: this cloud session would start in ${id || 'no chosen environment'}, without our rules. Set "remote": {"defaultEnvironmentId": "${house}"} in ${file}, then run the command again.` };
  }
  const { ok = 0, sha } = readJson(path.join(STORE, 'state.json'));
  if (Date.now() / 1000 - ok > DAY) {
    return { note: `[HOUSE KIT OLD] The cloud kit (HOUSE ${sha}) was not refreshed for more than a day. The session starts with old rules. Read ${path.join(STORE, 'refresh.log')} and tell Keith.` };
  }
  return {};
}

if (require.main === module) {
  let raw = '';
  process.stdin.on('data', (d) => (raw += d));
  process.stdin.on('end', () => {
    let input;
    try {
      input = JSON.parse(raw);
    } catch {
      return;
    }
    const results = cloudStarts(input.tool_input?.command || '', input.cwd || process.cwd()).map(check);
    const { deny, note } = results.find((r) => r.deny) || results.find((r) => r.note) || {};
    if (!deny && !note) return;
    const out = deny ? { permissionDecision: 'deny', permissionDecisionReason: deny } : { additionalContext: note };
    process.stdout.write(JSON.stringify({ hookSpecificOutput: { hookEventName: 'PreToolUse', ...out } }));
  });
}
