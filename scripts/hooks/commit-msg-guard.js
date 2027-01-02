#!/usr/bin/env node
const fs = require('fs');
const path = require('path');
const { lastPrompt } = require('./lib/last-prompt');

let record = () => {};
try { ({ record } = require('./lib/record-component')); } catch (e) { /* recorder missing: keep denying */ }

// Same match as git_guard.py: git's own options may sit before the subcommand (`git -C <repo> commit`).
const GIT_COMMIT = /\bgit\b[^|&;]*\bcommit\b/;
const GIT_PUSH_MERGE = /\bgit\b[^|&;]*\b(?:push|merge)\b/;
const PIPED_COMMIT = /\|\s*git\b[^|&;]*\bcommit\b/;

const TITLE_FORMAT = /^(feat|fix|refactor|docs|test|chore|perf|ci)(\([^)]+\))?!?: \S/;
const TITLE_SKIP = /^(Merge|Revert) |^[$`]/;
const MAX_TITLE = 70;
const NO_VERIFY = /no[- ]?verify/i;
const AMEND = /\bamend/i;
const FORCE = /\bforce/i;
const PROTECTED_BRANCH = /\b(main|master)\b/;

const GIT_BIN = /(^|[\\/])git(\.exe)?$/i;
const ENV_ASSIGN = /^\w+=/;
const WRAPPERS = new Set(['sudo', 'env', 'command', 'exec', 'time', 'nohup']);
const GLOBAL_ARG = new Set(['-c', '--git-dir', '--work-tree', '--namespace', '--super-prefix', '--config-env']);
const MSYS_DRIVE = /^\/([a-zA-Z])(?=\/|$)/;

const MESSAGE_LONG = new Set(['--message', '--file']);
const SCAN = {
  commit: { shortValue: 'mFCct', shortStop: 'Su', longValue: MESSAGE_LONG },
  merge: { shortValue: 'mF', shortStop: '', longValue: MESSAGE_LONG },
  push: { shortValue: 'o', shortStop: '', longValue: new Set() },
};

const native = (p) => (process.platform === 'win32' ? p.replace(MSYS_DRIVE, '$1:') : p);

function shellSegments(cmd) {
  const segments = [];
  let tokens = [];
  let cur = '';
  let started = false;
  let quote = '';
  const endToken = () => {
    if (started) tokens.push(cur);
    cur = '';
    started = false;
  };
  const endSegment = () => {
    endToken();
    if (tokens.length) segments.push(tokens);
    tokens = [];
  };
  for (let i = 0; i < cmd.length; i++) {
    const c = cmd[i];
    if (quote) {
      if (c === quote) quote = '';
      else if (c === '\\' && quote === '"' && cmd[i + 1] === '"') cur += cmd[++i];
      else cur += c;
      continue;
    }
    const continuation = /^[\\`]\r?\n/.exec(cmd.slice(i, i + 3));
    if (continuation) {
      endToken();
      i += continuation[0].length - 1;
    } else if (c === '"' || c === "'") {
      quote = c;
      started = true;
    } else if (c === '\n' || c === '|' || c === '&' || c === ';') {
      endSegment();
    } else if (/\s/.test(c)) {
      endToken();
    } else {
      cur += c;
      started = true;
    }
  }
  endSegment();
  return segments;
}

function gitCall(tokens) {
  let i = 0;
  while (i < tokens.length && (ENV_ASSIGN.test(tokens[i]) || WRAPPERS.has(tokens[i]))) i++;
  if (!GIT_BIN.test(tokens[i] || '')) return null;
  const dirs = [];
  for (i++; i < tokens.length; i++) {
    const t = tokens[i];
    if (!t.startsWith('-')) return { sub: t, dirs, args: tokens.slice(i + 1), text: tokens.join(' ') };
    if (t === '-C') dirs.push(tokens[++i] || '');
    else if (GLOBAL_ARG.has(t)) i++;
  }
  return null;
}

function scanArgs(args, spec) {
  const flags = new Set();
  const values = [];
  for (let i = 0; i < args.length; i++) {
    const a = args[i];
    if (a === '--') break;
    if (a.startsWith('--')) {
      const eq = a.indexOf('=');
      const name = eq < 0 ? a : a.slice(0, eq);
      if (spec.longValue.has(name)) values.push([name, eq < 0 ? args[++i] : a.slice(eq + 1)]);
      else flags.add(name);
    } else if (/^-[A-Za-z]/.test(a)) {
      for (let j = 1; j < a.length; j++) {
        if (spec.shortStop.includes(a[j])) break;
        if (spec.shortValue.includes(a[j])) {
          values.push(['-' + a[j], a.slice(j + 1) || args[++i]]);
          break;
        }
        flags.add('-' + a[j]);
      }
    }
  }
  return { flags, values };
}

function messageSources(call, cwd) {
  const base = path.resolve(native(cwd || process.cwd()), ...call.dirs.map(native));
  return scanArgs(call.args, SCAN.commit).values.flatMap(([name, value]) => {
    if (value === undefined || value === '-') return [];
    if (name === '-m' || name === '--message') return [{ kind: 'message', text: value }];
    if (name !== '-F' && name !== '--file') return [];
    const file = path.resolve(base, native(value));
    try {
      return [{ kind: 'file', file, text: fs.readFileSync(file, 'utf8') }];
    } catch {
      return [{ kind: 'file', file, text: null }];
    }
  });
}

function emDashFileReason(sources) {
  const hit = sources.find((s) => s.kind === 'file' && s.text !== null && s.text.includes('—'));
  return hit
    ? `commit-msg-guard: the commit message file ${hit.file} contains an em dash (U+2014), banned in commit messages per Stop Slop. Replace the em dash with a hyphen, colon, or comma and retry.`
    : null;
}

function titleNotice(sources) {
  const first = sources[0];
  if (!first || first.text === null) return null;
  const title = first.text.split(/\r?\n/)[0];
  if (!title || TITLE_SKIP.test(title)) return null;
  if (TITLE_FORMAT.test(title) && title.length < MAX_TITLE) return null;
  return `commit-msg-guard notice: the commit title "${title.slice(0, 80)}" does not fit the global format \`<type>: <description>\` (type is feat, fix, refactor, docs, test, chore, perf or ci; title under ${MAX_TITLE} characters). A repo whose AGENTS.md or CLAUDE.md sets its own format (for example \`Kit: <desc>\`) wins over the global format. If this repo does, ignore this notice.`;
}

function askFirstFlags(call) {
  const { flags } = scanArgs(call.args, SCAN[call.sub] || SCAN.push);
  const found = [];
  if (call.sub === 'commit') {
    if (flags.has('--no-verify') || flags.has('-n')) found.push(['git commit --no-verify', NO_VERIFY]);
    if (flags.has('--amend')) found.push(['git commit --amend', AMEND]);
  } else if (call.sub === 'push' || call.sub === 'merge') {
    if (flags.has('--no-verify')) found.push([`git ${call.sub} --no-verify`, NO_VERIFY]);
  }
  if (call.sub === 'push') {
    const forces =
      ['-f', '--force', '--force-with-lease'].some((f) => flags.has(f)) || call.args.some((a) => a.startsWith('+'));
    if (forces && PROTECTED_BRANCH.test(call.args.join(' '))) found.push(['a force push to main or master', FORCE]);
  }
  return found;
}

function askFirstReason(calls, transcriptPath) {
  let prompt;
  for (const call of calls) {
    for (const [label, allowed] of askFirstFlags(call)) {
      if (prompt === undefined) prompt = lastPrompt(transcriptPath);
      if (!allowed.test(prompt)) {
        return `commit-msg-guard: ${label} is an ask-first action under global CLAUDE.md, Git Operations. Keith must ask for it in his own message, and his latest message does not. Do not retry until he does.`;
      }
    }
  }
  return null;
}

let raw = '';
process.stdin.on('data', (d) => (raw += d));
process.stdin.on('end', () => {
  let input;
  try {
    input = JSON.parse(raw);
  } catch {
    process.exit(0);
  }
  const cmd = (input.tool_input && input.tool_input.command) || '';
  const tool = input.tool_name || '';
  const isCommit = GIT_COMMIT.test(cmd);
  if (!isCommit && !GIT_PUSH_MERGE.test(cmd)) process.exit(0);

  const deny = (reason) => {
    record({
      kind: 'hook',
      name: 'commit-msg-guard.js',
      sessionId: input.session_id,
      cwd: input.cwd,
      blocked: 1,
      notes: reason,
    });
    process.stdout.write(
      JSON.stringify({
        hookSpecificOutput: {
          hookEventName: 'PreToolUse',
          permissionDecision: 'deny',
          permissionDecisionReason: reason,
        },
      }),
    );
    process.exit(0);
  };

  if (isCommit && cmd.includes('—')) {
    deny(
      'commit-msg-guard: command contains an em dash (U+2014), banned in commit messages per Stop Slop. Replace it with a hyphen, colon, or comma and retry.',
    );
    return;
  }

  if (isCommit && tool === 'PowerShell' && PIPED_COMMIT.test(cmd)) {
    deny(
      'commit-msg-guard: piping into git commit from PowerShell prepends a UTF-8 BOM to the message subject. Write the message to a file with the Write tool and use: git commit -F <file>.',
    );
    return;
  }

  const calls = shellSegments(cmd)
    .map(gitCall)
    .filter((call) => call && ['commit', 'push', 'merge'].includes(call.sub));
  const commits = calls
    .filter((call) => call.sub === 'commit')
    .map((call) => messageSources(call, input.cwd));

  const fileReason = commits.map(emDashFileReason).find(Boolean);
  if (fileReason) {
    deny(fileReason);
    return;
  }

  const askReason = askFirstReason(calls, input.transcript_path);
  if (askReason) {
    deny(askReason);
    return;
  }

  const notice = commits.map(titleNotice).find(Boolean);
  if (notice) {
    process.stdout.write(
      JSON.stringify({ hookSpecificOutput: { hookEventName: 'PreToolUse', additionalContext: notice } }),
    );
  }
  process.exit(0);
});
