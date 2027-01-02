'use strict';
const { test } = require('node:test');
const assert = require('node:assert');
const path = require('node:path');
const { runHook, isDeny } = require('./helpers');

const HOOK = path.join(__dirname, '..', 'kill-by-name-guard.js');
const run = (command, tool_name = 'Bash') => runHook(HOOK, { tool_name, tool_input: { command } });

const DENY_BASH = [
  'taskkill //F //IM node.exe >/dev/null 2>&1; echo killed',
  'TASKKILL /f /im claude.exe',
  'taskkill -im node.exe',
  'taskkill //F //FI "IMAGENAME eq node.exe"',
  'taskkill /FI "WINDOWTITLE eq x*" /F',
  'powershell -NoProfile -Command "Stop-Process -Name node -Force"',
  'pkill -f node',
  'killall node',
  'kill $(pgrep -f vitest)',
  "ps -W | grep node | awk '{print $1}' | xargs kill -9",
  "ps -W | grep node | awk '{print $1}' | xargs -I{} taskkill //PID {} //F",
  'wmic process where name="node.exe" delete',
  'wmic process where "name=\'node.exe\'" call terminate',
  "bash <<'EOF'\ntaskkill //IM node.exe\nEOF",
  "echo 'taskkill /IM node.exe' | cmd",
  'python -c "import os; os.system(\'taskkill /IM node.exe\')"',
  'node -e "require(\'child_process\').execSync(\'taskkill /IM node.exe\')"',
  'grep foo x.txt; taskkill /IM node.exe',
  "cat <<'EOF' | bash\ntaskkill //IM node.exe\nEOF",
  "python - <<'EOF'\nimport os\nos.system('taskkill /IM node.exe')\nEOF",
  'X="taskkill /IM node.exe"; eval "$X"',
  'kill -9 $(pgrep node)',
  "cat > run1.sh <<'EOF'\ntaskkill //F //IM typeperf.exe > /dev/null 2>&1\nEOF\nchmod +x run1.sh",
  "wsl -e bash -lc 'pkill -f \"gunicorn app:server\" || true'",
  "ps -ef | grep -E \"http.server 8731\" | grep -v grep | awk '{print $2}' | xargs -r kill",
  'hippo remember "a note"; taskkill //IM node.exe',
  'git commit -m "$(taskkill //IM node.exe)"',
  'echo "== $(cat x.json | grep -o \'"a":"[^"]*"\')"; taskkill //IM node.exe',
  'bash -c "taskkill //PID 1 //F; taskkill //IM node.exe"',
  "ev \"label\" bash -c 'pkill -f x'",
  'X="taskkill /IM node.exe"; bash -c "$X"',
  'P=$(pgrep -f vitest); kill $P',
  'kill -9 `pgrep node`',
  'for p in $(pgrep -f x); do kill -9 $p; done',
  "cat > k.js <<'EOF'\nrequire('child_process').execSync('taskkill /IM node.exe');\nEOF",
  "wsl -e bash -lc 'pkill -f mem_linux.py; sleep 1; pgrep -fa mem_linux.py || echo none'",
  'powershell -NoProfile -Command "Get-Process node | Stop-Process"',
  "MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -u root --exec bash -c \"for p in \\$(pgrep -f test-370.sh); do kill \\$p; done\"",
];

const DENY_PS = [
  'taskkill /IM node.exe /F',
  'Stop-Process -Name node',
  'spps -n node',
  'kill -Name node',
  'kill -n node',
  'Get-Process node | Stop-Process -Force',
  'gps node* | kill',
  'Stop-Process -Id (Get-Process -Name node).Id',
  "Get-Process | Where-Object { $_.Name -eq 'node' } | Stop-Process",
  "[System.Diagnostics.Process]::GetProcessesByName('node') | % { $_.Kill() }",
  '$p = Get-Process node; $p.Kill()',
  'Get-CimInstance Win32_Process -Filter "Name=\'node.exe\'" | Invoke-CimMethod -MethodName Terminate',
  "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'vitest' } | Remove-CimInstance",
  "@'\ntaskkill /IM node.exe\n'@ | iex",
  "$c = 'taskkill /IM node.exe'; iex $c",
  '$(Get-Process node) | Stop-Process',
  'Get-Process "Docker Desktop","com.docker.backend" -ErrorAction SilentlyContinue | Stop-Process -Force -Confirm:$false',
  '$all = Get-Process; $all | Where-Object { $_.Name -eq "node" } | Stop-Process',
  '$procs = Get-Process -Name node; Stop-Process -InputObject $procs',
  '"C:\\dir\\"; Stop-Process -Name node',
];

const ALLOW_BASH = [
  'taskkill //PID 60532 //T //F',
  'taskkill //F //FI "PID eq 123"',
  'kill 1234',
  'kill -9 1234',
  'kill -n 9 1234',
  'powershell -NoProfile -Command "$p = Get-CimInstance Win32_Process -Filter \'ProcessId=60532\'; if ($p -and $p.CommandLine -match \'z0-runs\') { taskkill /PID 60532 /T /F }"',
  "grep -rn 'taskkill //F //IM node.exe' notes.txt",
  'rg "Stop-Process -Name" docs/',
  "cat > notes.md <<'EOF'\n- ran taskkill //F //IM node.exe at 18:37\nEOF\necho done",
  'echo "never run taskkill /IM node.exe" >> notes.md',
  'git -C C:/repo log --oneline',
  'ps -W | grep node',
  'tasklist //FI "IMAGENAME eq node.exe"',
  'L="12-01 STOP: a sub-agent ran taskkill /F /IM node.exe"; echo "$L" >> notes.md',
  "F=$(grep -l 'taskkill //F //IM node.exe' -r .) && echo \"$F\"",
  "find . -name '*.jsonl' | while read f; do grep -c 'taskkill //IM node.exe' \"$f\"; done",
  "node - <<'EOF'\nconst s = 'taskkill /IM node.exe was the incident';\nrequire('fs').writeFileSync('pr.md', s);\nEOF",
  'python -c "print(\'pkill -f node\')"',
  'hippo remember "Sub-agent ran taskkill /F /IM node.exe on 2026-11-11 15:04 UTC and killed every node.exe"',
  "cd C:/x && hippo remember \"An agent can run 'taskkill //F //IM python.exe', which kills every python process\"",
  'hippo remember "Get-Process node | Stop-Process killed the runner"',
  'git commit -m "fix: never run pkill -f node"',
  "ev \"stop 1: stop cloudflared (PID $CW)\" bash -c \"taskkill //PID $CW //F; sleep 2; tasklist //FI 'IMAGENAME eq cloudflared.exe' | tail -n +4\"",
  'bash -c "taskkill //PID $SW //F; sleep 1; tasklist //FI \\"PID eq $SW\\" | tail -1"',
  'grep -n "taskkill\\|Stop-Process\\|kill " $W/*.sh $W/*.ps1 | cut -c1-200',
  "for f in $(grep -lE 'taskkill[^\"]{0,40}node|pkill[^\"]{0,20}node|killall' */a.jsonl); do echo \"== $f $(cat ${f%.jsonl}.meta.json | grep -oE '\"d\":\"[^\"]*\"')\"; grep -oE '(taskkill|pkill|killall)[^\"]{0,80}' \"$f\" | head -6; done",
  "cd /c/eval-authors; cat > x.md <<'EOF'\nran taskkill //IM node.exe\nEOF",
  'python devrl.py episode-friction X --note "kill cause: taskkill /f /im node.exe"',
  "bash -c \"echo 'taskkill /IM x' >> notes.md\"",
  "wsl -e bash -lc 'kill 1234; ps aux | grep gunicorn'",
  "wsl -e bash -lc 'kill 21099 2>/dev/null; pgrep -f \"python mem_linux\" || echo none'",
  "wsl.exe -e bash -c 'kill 47851 47859 2>&1; sleep 2; pgrep -af \"dolphin_official|ingest-370\" | head'",
  "cat > show.js <<'EOF'\nconst re = /taskkill|pkill|stop-process/;\nconsole.log(re.test(process.argv[2]));\nEOF",
];

const ALLOW_PS = [
  'taskkill /PID 123 /T /F',
  'Stop-Process -Id 4242 -Force',
  'Get-Process -Id 4242 | Stop-Process',
  'Get-Process | Sort-Object WS -Descending | Select-Object -First 5',
  "Get-CimInstance Win32_Process -Filter 'ProcessId=60532' | Invoke-CimMethod -MethodName Terminate",
  "Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'node.exe' } | Select-Object ProcessId, CommandLine",
  "@'\nnever run taskkill /IM node.exe\n'@ | Set-Content -Encoding utf8 notes.md",
  "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'delete-ok|rmtree' } | Select-Object ProcessId",
  'Stop-Process -Id 13416 -Force; Get-Process epmd -ErrorAction SilentlyContinue | Measure-Object',
  '$pids = Get-NetTCPConnection -LocalPort 4713 | Select-Object -ExpandProperty OwningProcess -Unique; foreach ($p in $pids) { Stop-Process -Id $p -Force -Confirm:$false }; Get-Process node -ErrorAction SilentlyContinue',
  "$a = Get-CimInstance Win32_Process -Filter 'ProcessId=31880'; if ($a.Name -ne 'agy.exe') { throw \"pid 31880 is no longer agy: $($a.Name)\" }; Stop-Process -Id 31880 -Force",
  '$p = Get-Process -Id 4242; $p.Kill()',
  '$n = Get-Process node -ErrorAction SilentlyContinue; if ($n) { "running" }; Stop-Process -Id 123',
  'git commit -m "C:\\dir\\"; hippo remember "never run taskkill /IM node.exe"',
];

for (const c of DENY_BASH) test(`Bash denies: ${c}`, () => assert.ok(isDeny(run(c, 'Bash'))));
for (const c of DENY_PS) test(`PowerShell denies: ${c}`, () => assert.ok(isDeny(run(c, 'PowerShell'))));
for (const c of ALLOW_BASH) test(`Bash allows: ${c}`, () => assert.strictEqual(run(c, 'Bash'), null));
for (const c of ALLOW_PS) test(`PowerShell allows: ${c}`, () => assert.strictEqual(run(c, 'PowerShell'), null));

test('other tools pass in silence', () => {
  assert.strictEqual(runHook(HOOK, { tool_name: 'Edit', tool_input: { command: 'taskkill /IM node.exe' } }), null);
});

test('the deny reason names PID kills as the way out', () => {
  const out = run('taskkill //IM node.exe');
  assert.match(out.hookSpecificOutput.permissionDecisionReason, /taskkill \/PID <pid>/);
});
