'use strict';
const fs = require('fs');

const TRANSCRIPT_TAIL = 4 << 20;

function readTail(file, size) {
  const fd = fs.openSync(file, 'r');
  try {
    const end = fs.fstatSync(fd).size;
    const start = Math.max(0, end - size);
    const buf = Buffer.alloc(end - start);
    let got = 0;
    while (got < buf.length) {
      const n = fs.readSync(fd, buf, got, buf.length - got, start + got);
      if (!n) break;
      got += n;
    }
    const lines = buf.subarray(0, got).toString('utf8').split('\n');
    return end > size ? lines.slice(1) : lines;
  } finally {
    fs.closeSync(fd);
  }
}

function parse(raw) {
  try {
    const row = JSON.parse(raw);
    return row && typeof row === 'object' && !Array.isArray(row) ? row : {};
  } catch {
    return {};
  }
}

function textOf(row) {
  const content = (row.message || {}).content;
  if (typeof content === 'string') return content;
  return (Array.isArray(content) ? content : [])
    .filter((b) => b && typeof b === 'object' && b.type === 'text')
    .map((b) => String(b.text || ''))
    .join('\n');
}

function splitTurn(lines) {
  for (let i = lines.length - 1; i >= 0; i--) {
    if (!lines[i].includes('"human"')) continue;
    const row = parse(lines[i]);
    if (row.type === 'user' && !row.isSidechain && (row.origin || {}).kind === 'human') return row;
  }
  return null;
}

function lastPrompt(transcript) {
  if (!transcript) return '';
  try {
    const row = splitTurn(readTail(transcript, TRANSCRIPT_TAIL));
    return row ? textOf(row) : '';
  } catch {
    return '';
  }
}

module.exports = { lastPrompt };
