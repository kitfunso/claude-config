// codex-review-pinned.sh drops codex-review.running in the repo's git dir for the length of a review.
// Codex runs the repo's own builds, so a build or e2e run in the same tree rewrites out/ under it.

const fs = require('fs');
const path = require('path');

const MARKER = 'codex-review.running';
const STALE_MS = 2 * 60 * 60 * 1000;
const BUILDS = /\b(?:playwright\s+test|npm\s+(?:--prefix\s+\S+\s+)?run\s+(?:build|test:e2e)\S*)/;
const DIRS = /(?:^|[\s;&|(])(?:cd|pushd|--prefix|-C)\s+["']?((?:\/[A-Za-z]\/|[A-Za-z]:[\\/]|\/)[^"'\s;&|)]*)/g;

function nativePath(p) {
  const m = /^\/([A-Za-z])\/(.*)$/.exec(p);
  return m ? `${m[1]}:/${m[2]}` : p;
}

function gitDir(dir) {
  for (let d = path.resolve(dir); ; d = path.dirname(d)) {
    const dotgit = path.join(d, '.git');
    try {
      if (fs.statSync(dotgit).isDirectory()) return dotgit;
      const m = /^gitdir:\s*(.+)$/m.exec(fs.readFileSync(dotgit, 'utf8'));
      return m ? path.resolve(d, m[1].trim()) : null;
    } catch {
      if (path.dirname(d) === d) return null;
    }
  }
}

// SHORTCUT: sees only a build named in the command line, not one inside a script it runs.
function codexReviewDenial(command, now = Date.now()) {
  if (!BUILDS.test(command)) return null;
  for (const m of command.matchAll(DIRS)) {
    const dir = nativePath(m[1]);
    const g = gitDir(dir);
    if (!g) continue;
    let st;
    try {
      st = fs.statSync(path.join(g, MARKER));
    } catch {
      continue;
    }
    if (now - st.mtimeMs > STALE_MS) continue;
    return (
      `A codex review is running in ${dir} (marker ${path.join(g, MARKER)}). Codex runs this repo's ` +
      'own builds, so a build or browser test here rewrites out/ under it. Run it in a second ' +
      'checkout, or wait for codex-review-pinned.sh to finish.'
    );
  }
  return null;
}

module.exports = { codexReviewDenial, MARKER };
