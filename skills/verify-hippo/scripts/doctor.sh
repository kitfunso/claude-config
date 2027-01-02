#!/usr/bin/env bash
# Checks a checkout and run dir are worth driving, writing only under the run dir and EVIDENCE_DIR; exits 1 on any FAIL.
set -u

if [ $# -lt 2 ]; then
  echo "usage: doctor.sh <checkout> <run-dir> [marker]" >&2
  exit 64
fi
checkout=${1%/}
run=${2%/}
marker=${3:-}
here=$(cd "$(dirname "$0")" && pwd)
fails=0
lines=()
say() { lines+=("$1"); echo "$1"; case $1 in FAIL*) fails=$((fails + 1)) ;; esac; }

head_sha=$(git -C "$checkout" rev-parse HEAD 2>/dev/null) || { echo "FAIL not a git checkout: $checkout"; exit 1; }
branch=$(git -C "$checkout" symbolic-ref --short -q HEAD || echo detached)
say "INFO checkout $checkout HEAD=$head_sha ($branch), $(git -C "$checkout" status --porcelain | wc -l | tr -d ' ') uncommitted paths"

if [ ! -f "$checkout/dist/cli.js" ]; then
  say "FAIL no dist/cli.js: build the checkout (SKILL.md Launch)"
elif ! newer=$(find "$checkout/src" -type f -newer "$checkout/dist/cli.js" -print -quit); then
  say "FAIL could not compare $checkout/src with dist/cli.js"
elif [ -n "$newer" ]; then
  say "FAIL stale build: $newer is newer than dist/cli.js; run npm run build"
else
  say "PASS build is newer than every file in src/"
fi

# A refused call writes no .last.out, so reading it would judge the previous call's output.
refused() { case $1 in 64|65|66|67|70) say "FAIL hippo-iso.sh refused the run (exit $1)"; return 0 ;; esac; return 1; }

want=$(node -p "require(process.argv[1]).version" "$checkout/package.json")
bash "$here/hippo-iso.sh" "$checkout" "$run" --version >/dev/null
if ! refused $?; then
  got=$(tr -d '\r\n' <"$run/.last.out")
  if [ "$got" = "$want" ]; then say "PASS version $got matches package.json"; else say "FAIL version '$got' but package.json says $want"; fi
fi

bash "$here/hippo-iso.sh" "$checkout" "$run" doctor --json >/dev/null
if ! refused $?; then
iso=$(node -e '
const fs = require("fs"), path = require("path");
const [out, run] = process.argv.slice(1);
const j = JSON.parse(fs.readFileSync(out, "utf8"));
const norm = (p) => path.resolve(p).toLowerCase();
const store = j.checks.find((c) => c.id === "store") || {};
if (j.store === null) {
  const hidden = /no hippo store found/.test(store.detail || "");
  console.log(hidden ? "PASS no store visible from the run cwd: the real stores are hidden" : "FAIL store check: " + store.detail);
} else {
  const inside = norm(j.store).startsWith(norm(run) + path.sep);
  console.log((inside ? "PASS store under run dir: " : "FAIL store outside run dir: ") + j.store);
}
const cc = j.checks.find((c) => c.id === "claude-code");
if (cc) console.log("INFO claude-code check: " + cc.detail);
' "$run/.last.out" "$run" 2>&1) || iso="FAIL could not parse hippo doctor --json: $iso"
while IFS= read -r l; do say "$l"; done <<<"$iso"
fi

real_global=$(node -e '
const os = require("os"), path = require("path"), e = process.env;
const h = (e.HIPPO_HOME || "").trim(), x = (e.XDG_DATA_HOME || "").trim();
console.log(h || (x ? path.join(x, "hippo") : path.join(os.homedir(), ".hippo")));')
common=$(git -C "$checkout" rev-parse --path-format=absolute --git-common-dir)
repo_store="$(dirname "$common")/.hippo"
if [ -f "$run/home/hippo.db" ]; then say "INFO global-store writes landed in $run/home"; fi
if [ -z "$marker" ]; then
  say "INFO real stores: $real_global and $repo_store. Rerun with a marker after the drive to prove them untouched."
  say "INFO suggested marker: vh-$(od -An -N4 -tx1 /dev/urandom | tr -d ' \n')"
else
  for s in "$real_global" "$repo_store"; do
    hits=0
    for f in "$s/hippo.db" "$s/hippo.db-wal"; do
      [ -f "$f" ] && hits=$((hits + $(grep -c -a -F -- "$marker" "$f")))
    done
    if [ "$hits" -eq 0 ]; then say "PASS marker '$marker' absent from $s"; else say "FAIL marker '$marker' found $hits times in $s"; fi
  done
fi

if [ -n "${EVIDENCE_DIR:-}" ]; then
  mkdir -p "$EVIDENCE_DIR"
  {
    printf '### %s: doctor.sh%s\n\n```text\n' "$(basename "$run")" "${marker:+ (marker $marker)}"
    printf '%s\n' "${lines[@]}"
    printf '[doctor fails: %s]\n```\n\n' "$fails"
  } >>"$EVIDENCE_DIR/evidence.md"
fi
[ "$fails" -eq 0 ]
