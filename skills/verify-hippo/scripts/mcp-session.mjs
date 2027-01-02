#!/usr/bin/env node
// Drives `hippo mcp` through hippo-iso.sh one request at a time: the server answers piped requests concurrently.
import { spawn } from 'node:child_process';
import { appendFileSync, mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { createInterface } from 'node:readline';
import { fileURLToPath } from 'node:url';

const REPLY_TIMEOUT_MS = 60_000;
const [checkout, run, ...specs] = process.argv.slice(2);
if (!checkout || !run || specs.length === 0) {
  console.error("usage: node mcp-session.mjs <checkout> <run-dir> '<tool> <json-args>' ...");
  process.exit(64);
}
const calls = specs.map((spec) => {
  const cut = spec.indexOf(' ');
  return cut < 0 ? { name: spec, arguments: {} } : { name: spec.slice(0, cut), arguments: JSON.parse(spec.slice(cut + 1)) };
});

const evidence = process.env.EVIDENCE_DIR ? join(process.env.EVIDENCE_DIR, 'evidence.md') : null;
if (evidence) mkdirSync(process.env.EVIDENCE_DIR, { recursive: true });
const record = (text) => {
  console.log(text);
  if (evidence) appendFileSync(evidence, `${text}\n`);
};

const iso = join(dirname(fileURLToPath(import.meta.url)), 'hippo-iso.sh');
const child = spawn('bash', [iso, checkout, run, 'mcp'], { stdio: ['pipe', 'pipe', 'inherit'] });
const waiting = new Map();
createInterface({ input: child.stdout }).on('line', (line) => {
  let msg = null;
  try {
    msg = JSON.parse(line);
  } catch {
    // Not JSON: a log line from the server or the wrapper, printed below.
  }
  if (msg?.jsonrpc === '2.0' && waiting.has(msg.id)) {
    waiting.get(msg.id)(msg);
    waiting.delete(msg.id);
  } else {
    console.log(line);
  }
});
child.on('close', (code) => {
  if (waiting.size > 0) console.error(`mcp-session: hippo mcp closed before replying to id ${[...waiting.keys()].join(', ')}`);
  process.exit(waiting.size > 0 ? 1 : code ?? 1);
});

function send(msg) {
  return new Promise((resolve) => {
    // A wedged server may never close on stdin end, so the timeout kills it and exits.
    const timer = setTimeout(() => {
      console.error(`mcp-session: no reply to id ${msg.id} in ${REPLY_TIMEOUT_MS} ms; stopping the server`);
      child.kill();
      process.exit(1);
    }, REPLY_TIMEOUT_MS);
    waiting.set(msg.id, (reply) => {
      clearTimeout(timer);
      resolve(reply);
    });
    child.stdin.write(`${JSON.stringify(msg)}\n`);
  });
}

await send({
  jsonrpc: '2.0', id: 1, method: 'initialize',
  params: { protocolVersion: '2024-11-05', capabilities: {}, clientInfo: { name: 'verify-hippo', version: '1' } },
});
child.stdin.write(`${JSON.stringify({ jsonrpc: '2.0', method: 'notifications/initialized' })}\n`);
record(`### ${run.split(/[\\/]/).pop()}: mcp-session ${calls.map((c) => c.name).join(', ')}\n\n\`\`\`text`);
let id = 2;
for (const params of calls) {
  const request = { jsonrpc: '2.0', id: id++, method: 'tools/call', params };
  const reply = await send(request);
  record(`-> ${JSON.stringify(request)}\n<- ${JSON.stringify(reply)}`);
}
record('```\n');
child.stdin.end();
