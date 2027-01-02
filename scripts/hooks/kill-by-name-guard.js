#!/usr/bin/env node
'use strict';

const DATA_WORDS = new Set(['grep', 'egrep', 'fgrep', 'rg', 'findstr', 'select-string', 'sls', 'echo', 'printf', 'write-output', 'write-host', 'cat', 'type']);
const EXEC = /child_process|exec(sync|file|filesync)?\s*\(|spawn(sync)?\s*\(|os\.system|subprocess|popen|start-process|invoke-expression|\biex\b/i;
const TEXT_WORDS = new Set(['hippo', 'git', 'gh', 'openclaw', 'codex', 'claude', 'agy', 'curl', 'jq']);
const CONTROL_WORDS = new Set(['do', 'then', 'else', 'if', 'while', 'until', 'time', '!', '{', '(']);
const RECURSE_WORDS = new Set(['bash', 'sh', 'cmd', 'cmd.exe', 'powershell', 'powershell.exe', 'pwsh', 'wsl', 'wsl.exe']);
const SHELL_WORDS = new Set(['bash', 'sh', 'cmd', 'cmd.exe', 'powershell', 'powershell.exe', 'pwsh', 'iex', 'invoke-expression', 'wsl', 'wsl.exe', 'python', 'python3', 'node']);

const REASON =
  'kill-by-name-guard: this command kills processes by name or pattern (taskkill /IM or /FI, Stop-Process -Name, kill by Get-Process name, pkill, killall, xargs kill, a WMI or CIM Terminate by name). ' +
  'On 1 Dec 2026 one such kill (taskkill /IM node.exe) stopped a multi-day Z0 run that belonged to another session. ' +
  'Kill by PID only: find the PID (Get-CimInstance Win32_Process, check that its CommandLine is yours), then taskkill /PID <pid> /T /F. ' +
  'If this is text and not a kill (a note or a search pattern), write it with the Write tool, or spell the command as tas[k]kill.';

function stripHeredocs(cmd) {
  const lines = cmd.split('\n');
  const out = [];
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    out.push(line);
    const m = line.match(/<<(-?)\s*(['"]?)([A-Za-z_][\w-]*)\2/);
    if (!m) continue;
    const lower = line.toLowerCase();
    const shell = /(?<![\w.-])(bash|sh|powershell|pwsh|cmd|eval|iex|invoke-expression)(?![\w-])/.test(lower);
    const script = />\s*\S+\.(sh|bash|ps1|psm1|bat|cmd)(?![\w.])/.test(lower);
    const codeFile = />\s*\S+\.(py|js|mjs|cjs)(?![\w.])/.test(lower);
    let j = i + 1;
    while (j < lines.length && (m[1] ? lines[j].trim() : lines[j]) !== m[3]) j++;
    const body = lines.slice(i + 1, j).join('\n');
    const interp = codeFile || /\b(python3?|node)\b/.test(lower);
    const dataOnly = !shell && !script && (interp ? !EXEC.test(body) : /\b(cat|tee)\b/.test(lower.slice(0, m.index)));
    if (dataOnly) {
      if (j < lines.length) out.push(lines[j]);
      i = j;
    }
  }
  return out.join('\n');
}

function stripHereStrings(cmd) {
  if (/\b(iex|invoke-expression)\b/i.test(cmd)) return cmd;
  return cmd.replace(/@'\r?\n[\s\S]*?\r?\n'@/g, "@''@").replace(/@"\r?\n[\s\S]*?\r?\n"@/g, '@""@');
}

function splitPipelines(cmd, tool) {
  const pipelines = [];
  let stages = [];
  let cur = '';
  const stack = [];
  const esc = tool === 'PowerShell' ? '`' : '\\';
  const flushStage = () => {
    stages.push(cur);
    cur = '';
  };
  const flushPipeline = () => {
    flushStage();
    pipelines.push(stages);
    stages = [];
  };
  for (let i = 0; i < cmd.length; i++) {
    const c = cmd[i];
    const top = stack[stack.length - 1];
    if (top === "'") {
      cur += c;
      if (c === "'") stack.pop();
      continue;
    }
    if (c === esc && i + 1 < cmd.length) {
      cur += c + cmd[++i];
      continue;
    }
    if (c === '$' && cmd[i + 1] === '(') {
      stack.push('$(');
      cur += ' ';
      flushStage();
      i++;
      continue;
    }
    if (top === '"') {
      cur += c;
      if (c === '"') stack.pop();
      continue;
    }
    if (c === "'" || c === '"' || c === '(') {
      stack.push(c);
      cur += c;
    } else if (c === ')' && (top === '(' || top === '$(')) {
      stack.pop();
      if (top === '$(') flushStage();
      else cur += c;
    } else if (c === '`') {
      cur += ' ';
      flushStage();
    } else if (c === '|' && cmd[i + 1] === '|') {
      flushPipeline();
      i++;
    } else if (c === '|') {
      flushStage();
    } else if (c === ';' || c === '\n' || c === '&') {
      flushPipeline();
      if (c === '&' && cmd[i + 1] === '&') i++;
    } else {
      cur += c;
    }
  }
  flushPipeline();
  return pipelines.map((p) => p.filter((s) => s.trim()));
}

function firstWord(stage) {
  const words = stage
    .trim()
    .replace(/^[\s"'({$!]+/, '')
    .split(/\s+/)
    .filter((w) => !/^\w+=/.test(w));
  while (words.length && CONTROL_WORDS.has(words[0].toLowerCase())) words.shift();
  return (words[0] || '').toLowerCase().replace(/^.*[\\/]/, '');
}

function isData(stage) {
  const s = stage.trim();
  if (/^\$?\w+\s*=\s*(["'])[\s\S]*\1$/.test(s)) return true;
  const w = firstWord(s);
  if (DATA_WORDS.has(w)) return true;
  return /^(python3?|node)$/.test(w) && !EXEC.test(s);
}

function taskkillArgsByName(a) {
  if (/(^|\s)(\/\/?|-)im(?=[\s:="']|$)/.test(a)) return true;
  const filters = [...a.matchAll(/(^|\s)(\/\/?|-)fi(?=\s)\s+(\\?"([^"\\]*)\\?"|'([^']*)'|(\S+))/g)];
  if (/(^|\s)(\/\/?|-)fi(?=\s|$)/.test(a) && filters.length === 0) return true;
  return filters.some((f) => !/^\s*pid\s/.test(f[4] ?? f[5] ?? f[6] ?? ''));
}

function taskkillByName(t) {
  return [...t.matchAll(/\btaskkill(\.exe)?\b([^;&|\n]*)/g)].some((m) => taskkillArgsByName(m[2]));
}

function maskQuotes(stage, depth) {
  const w = firstWord(stage);
  const mask = TEXT_WORDS.has(w) || (depth < 3 && RECURSE_WORDS.has(w));
  return mask ? stage.replace(/"(?:\\.|[^"\\])*"|'[^']*'/g, '""') : stage;
}

function segmentHit(t, tool) {
  if (taskkillByName(t)) return true;
  if (/\b(stop-process|spps)\b/.test(t) && /\s-(n|na|nam|name|processname)\b/.test(t)) return true;
  if (/(^|[\s;(|{])kill\b[^|;]*\s-(na|nam|name|processname)\b/.test(t)) return true;
  if (tool === 'PowerShell' && /(^|[\s;(|{])kill\s+-n\b/.test(t)) return true;
  if (/(^|[\s;(|{`'"])(pkill|killall)\b/.test(t)) return true;
  if (/\bxargs\b[^|;&]*\b(kill|taskkill|stop-process)\b/.test(t)) return true;
  return false;
}

const KILLS = /\b(stop-process|spps)\b|\.kill\s*\(|(^|[\s|;({])kill\b/;

function byName(t, tool) {
  return (
    /\b(get-process|gps)\b(?!\s*(-id\b|-inputobject\b|[|;)}]|$))/.test(t) ||
    /\b(get-process|gps)\b\s*\|\s*(where-object|where|\?)[^|;]*\bname\b/.test(t) ||
    /getprocessesbyname\s*\(/.test(t) ||
    (tool === 'PowerShell' && /(^|[\s(;])ps\s+(?!-id\b)[\w*'"]/.test(t))
  );
}

function pipelineHit(p, tool) {
  if (KILLS.test(p) && byName(p, tool)) return true;
  const wmi = /win32_process|\bwmic\b[^|;&]*\bprocess\b/.test(p);
  const term = /(?<![\w-])(terminate|delete)(?![\w-])|remove-ciminstance|remove-wmiobject/.test(p);
  return wmi && term && /\b(name|commandline|executablepath)\b/.test(p);
}

function wholeHit(pipelines, tool) {
  if (pipelines.some((p) => pipelineHit(p, tool))) return true;
  const t = pipelines.join(' ; ');
  for (const m of t.matchAll(/\$(\w+)\s*=\s*[(@\s]*(get-process|gps)\b(?!\s*(-id\b|-inputobject\b))/g)) {
    const v = m[1];
    const use = new RegExp(`\\$${v}\\b[^;]*?(\\.kill\\s*\\(|\\b(stop-process|spps)\\b|\\|\\s*kill\\b)|\\b(stop-process|spps|kill)\\b[^;|]*\\$${v}\\b`);
    if (use.test(t)) return true;
  }
  return false;
}

function pgrepKill(text, tool) {
  if (tool === 'PowerShell') return false;
  const t = text.replace(/'[^']*'/g, "''");
  if (/\bkill\b[^;|&\n]*(\$\(|`)\s*pgrep\b/.test(t)) return true;
  if (/\bfor\s+(\w+)\s+in\s+\\?(\$\(|`)\s*pgrep\b[\s\S]*?\bkill\b[^;|&\n]*\\?\$\{?\1\b/.test(t)) return true;
  return /\b(\w+)=\\?(\$\(|`)\s*pgrep\b[\s\S]*?\bkill\b[^;|&\n]*\\?\$\{?\1\b/.test(t);
}

function quotedArgs(stage) {
  return [...stage.matchAll(/"((?:\\.|[^"\\])*)"|'([^']*)'/g)].map((m) => (m[1] !== undefined ? m[1].replace(/\\(.)/g, '$1') : m[2]));
}

function innerHit(raw, depth) {
  const w = firstWord(raw);
  if (depth >= 3 || !RECURSE_WORDS.has(w)) return false;
  const inner = /^(powershell|pwsh)/.test(w) ? 'PowerShell' : 'Bash';
  return quotedArgs(raw).some((q) => killsByName(q, inner, depth + 1));
}

function killsByName(cmd, tool, depth = 0) {
  const text = stripHereStrings(stripHeredocs(cmd)).toLowerCase();
  if (pgrepKill(text, tool)) return true;
  const kept = [];
  const strict =
    /(?<![\w/.\\-])(eval|iex|invoke-expression)(?![\w/.\\-])/.test(text) ||
    /(?<![\w.-])(bash|sh|cmd|powershell|pwsh|wsl)(\.exe)?\b[^|;&]*\s["']?\$\w/.test(text);
  for (const stages of splitPipelines(text, tool)) {
    const feedsShell = stages.slice(1).some((s) => SHELL_WORDS.has(firstWord(s)) && s.trim().split(/\s+/).length <= 3);
    const keptStages = [];
    for (const raw of stages) {
      if (!strict && !feedsShell && isData(raw)) continue;
      if (innerHit(raw, depth)) return true;
      const s = maskQuotes(raw, depth);
      if (segmentHit(s, tool)) return true;
      keptStages.push(s);
    }
    if (keptStages.length) kept.push(keptStages.join(' | '));
  }
  return wholeHit(kept, tool);
}

module.exports = { killsByName, stripHeredocs, stripHereStrings };

if (require.main === module) {
  let record = () => {};
  try {
    ({ record } = require('./lib/record-component'));
  } catch (e) {
    record = () => {};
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
    if (input.tool_name !== 'Bash' && input.tool_name !== 'PowerShell') process.exit(0);
    const cmd = (input.tool_input && input.tool_input.command) || '';
    if (!killsByName(cmd, input.tool_name)) process.exit(0);
    record({ kind: 'hook', name: 'kill-by-name-guard.js', sessionId: input.session_id, cwd: input.cwd, blocked: 1, notes: REASON });
    process.stdout.write(
      JSON.stringify({ hookSpecificOutput: { hookEventName: 'PreToolUse', permissionDecision: 'deny', permissionDecisionReason: REASON } }),
    );
    process.exit(0);
  });
}
