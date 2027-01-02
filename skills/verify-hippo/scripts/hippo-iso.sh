#!/usr/bin/env bash
# Runs one hippo CLI call from a given checkout against throwaway stores, and logs it as evidence.
set -u

if [ $# -lt 3 ]; then
  echo "usage: hippo-iso.sh <checkout> <run-dir> [NAME=VALUE ...] <hippo args...>" >&2
  exit 64
fi
checkout=${1%/}
run=${2%/}
shift 2

if [ ! -f "$checkout/dist/cli.js" ] || [ ! -f "$checkout/bin/hippo.js" ]; then
  echo "hippo-iso: $checkout has no dist/cli.js or bin/hippo.js. Build it first (SKILL.md Launch)." >&2
  exit 65
fi
# HOME is faked below, so only the temp-root stop keeps hippo's .hippo walk-up from reaching a real store.
node -e '
const fs = require("fs"), os = require("os"), path = require("path");
// Case-fold only to compare, and only on Windows: a lowercased path misses real files on Linux.
const fold = (p) => (process.platform === "win32" ? p.toLowerCase() : p);
const real = (p) => fs.realpathSync.native(p);
let p = path.resolve(process.argv[1]); const rest = [];
while (!fs.existsSync(p)) { rest.unshift(path.basename(p)); p = path.dirname(p); }
const tmp = real(os.tmpdir()), run = path.join(real(p), ...rest);
const rel = path.relative(fold(tmp), fold(run));
if (!rel || rel.startsWith("..") || path.isAbsolute(rel)) {
  console.error(`hippo-iso: run-dir ${run} is not under the temp root ${tmp}`); process.exit(1);
}
for (let d = run; fold(d) !== fold(tmp) && path.dirname(d) !== d; d = path.dirname(d)) {
  if (fs.existsSync(path.join(d, ".hippo"))) { console.error(`hippo-iso: stray store ${path.join(d, ".hippo")} would capture the drive`); process.exit(1); }
}' "$run" || exit 67
mkdir -p "$run/home" "$run/cwd" "$run/user/AppData/Roaming" "$run/user/AppData/Local"

node_dir=$(dirname "$(command -v node)")
git_dir=$(dirname "$(command -v git)")
# hippo rewrites any codex launcher it finds on PATH, so refuse a PATH dir that holds one.
for d in "$node_dir" "$git_dir"; do
  if compgen -G "$d/codex*" >/dev/null; then
    echo "hippo-iso: a codex launcher sits in $d; refusing to run" >&2
    exit 66
  fi
done

extra=()
while [ $# -gt 0 ] && [[ $1 =~ ^[A-Z_][A-Z0-9_]*= ]]; do
  if [[ ${1%%=*} =~ (KEY|TOKEN|SECRET|PASSWORD)$ ]]; then
    echo "hippo-iso: refusing ${1%%=*}: a secret would reach the drive and be copied into evidence.md" >&2
    exit 64
  fi
  extra+=("$1")
  shift
done

# Allowlist, not denylist: API keys, tenant, session and agent-home vars never reach the CLI.
keep=()
for v in SYSTEMROOT WINDIR COMSPEC PATHEXT TEMP TMP TMPDIR LANG; do
  if [ -n "${!v:-}" ]; then keep+=("$v=${!v}"); fi
done

quote() {
  local a out=""
  for a in "$@"; do
    if [[ $a =~ ^[A-Za-z0-9_./:=@%+,-]+$ ]]; then out+="$a "; else out+="'${a//\'/\'\\\'\'}' "; fi
  done
  printf '%s' "${out% }"
}

sha=$(git -C "$checkout" rev-parse --short HEAD 2>/dev/null || echo unknown)
label="$(basename "$run") @ $sha"
cmdline="\$ hippo $(quote "$@")"

nl_if_needed() { if [ -s "$1" ] && [ -n "$(tail -c1 "$1")" ]; then echo; fi; }
tail_part() {
  if [ -s "$run/.last.err" ]; then
    printf -- '--- stderr ---\n'
    cat "$run/.last.err"
    nl_if_needed "$run/.last.err"
  fi
  printf '[exit %s]\n' "$code"
}

printf '[%s] %s\n' "$label" "$cmdline"
# stdout streams live through tee, so a client such as mcp-session.mjs can read replies as they come.
(
  cd "$run/cwd" || exit 70
  # Extras go first: env applies assignments left to right, so the isolation values always win.
  env -i ${extra[@]+"${extra[@]}"} "${keep[@]}" \
    PATH="$node_dir:$git_dir:/usr/bin" \
    HOME="$run/user" USERPROFILE="$run/user" \
    APPDATA="$run/user/AppData/Roaming" LOCALAPPDATA="$run/user/AppData/Local" \
    HIPPO_HOME="$run/home" \
    HIPPO_SKIP_AUTO_INTEGRATIONS=1 HIPPO_SKIP_SCHEDULE=1 HIPPO_SKIP_POSTINSTALL=1 \
    node "$checkout/bin/hippo.js" "$@"
) 2>"$run/.last.err" | tee "$run/.last.out"
code=${PIPESTATUS[0]}
nl_if_needed "$run/.last.out"
tail_part
echo
if [ -n "${EVIDENCE_DIR:-}" ]; then
  mkdir -p "$EVIDENCE_DIR"
  {
    printf '### %s: %s\n' "$label" "${cmdline#\$ }"
    printf 'checkout: %s | run: %s%s\n\n```text\n%s\n' "$checkout" "$run" "${extra[*]:+ | env: ${extra[*]}}" "$cmdline"
    cat "$run/.last.out"
    nl_if_needed "$run/.last.out"
    tail_part
    printf '```\n\n'
  } >>"$EVIDENCE_DIR/evidence.md"
fi
exit "$code"
