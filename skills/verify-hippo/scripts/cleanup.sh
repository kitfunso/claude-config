#!/usr/bin/env bash
# Removes worktrees and run dirs this verification created; refuses anything else, and never the evidence.
set -u

if [ $# -lt 1 ]; then
  echo "usage: cleanup.sh <worktree-or-run-dir> ..." >&2
  exit 64
fi

status=0
for target in "$@"; do
  target=${target%/}
  if ! node -e '
const fs = require("fs"), os = require("os"), path = require("path");
const [t, ev] = process.argv.slice(1);
const real = (p) => fs.realpathSync.native(p).toLowerCase();
if (!fs.existsSync(t)) { console.error(`cleanup: ${t} does not exist`); process.exit(1); }
const rel = path.relative(real(os.tmpdir()), real(t));
if (!rel || rel.startsWith("..") || path.isAbsolute(rel)) { console.error(`cleanup: ${t} is not under the temp root`); process.exit(1); }
if (ev && fs.existsSync(ev)) {
  const r = path.relative(real(t), real(ev));
  if (!r || (!r.startsWith("..") && !path.isAbsolute(r))) { console.error(`cleanup: ${t} holds EVIDENCE_DIR ${ev}`); process.exit(1); }
}' "$target" "${EVIDENCE_DIR:-}"; then
    status=1
    continue
  fi

  if [ -f "$target/.git" ]; then
    # The episode's head worktree also sits under the temp root; only a detached base worktree is ours.
    if git -C "$target" symbolic-ref -q HEAD >/dev/null; then
      echo "cleanup: $target is on a branch, so it is not a detached base worktree; left alone" >&2
      status=1
      continue
    fi
    common=$(git -C "$target" rev-parse --path-format=absolute --git-common-dir)
    main=$(dirname "$common")
    # git worktree remove follows a node_modules junction and empties its target, so drop the link first.
    if node -e 'process.exit(require("fs").lstatSync(process.argv[1]).isSymbolicLink() ? 0 : 1)' "$target/node_modules" 2>/dev/null; then
      if command -v cygpath >/dev/null; then cmd //c rmdir "$(cygpath -w "$target/node_modules")"; else rm "$target/node_modules"; fi || {
        echo "cleanup: could not drop the node_modules link in $target; left the worktree alone" >&2
        status=1
        continue
      }
      echo "cleanup: removed node_modules link in $target"
    fi
    if git -C "$main" worktree remove --force "$target"; then
      echo "cleanup: removed worktree $target (repo $main)"
    else
      status=1
    fi
  elif [ -d "$target/home" ] && [ -d "$target/cwd" ] && [ -d "$target/user" ]; then
    if rm -rf -- "$target"; then echo "cleanup: removed run dir $target"; else status=1; fi
  else
    echo "cleanup: $target is neither a linked worktree nor a hippo-iso run dir; left alone" >&2
    status=1
  fi
done
exit "$status"
