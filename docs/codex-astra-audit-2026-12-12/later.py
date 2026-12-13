import collections
import glob
import json
import os
import re
import subprocess
import sys

rows = [r for r in json.load(open(sys.argv[1], encoding='utf-8'))
        if r['state'] == 'MERGED' and r['merge'] and r['p'] in ('P1', 'P2')]


def git(*a: str) -> tuple[int, str]:
    p = subprocess.run(['git', *a], capture_output=True, text=True, encoding='utf-8', errors='replace')
    return p.returncode, p.stdout


def norm(p: str) -> str:
    return re.sub(r'^.*?/wt-rev\d+/', '', (p or '').replace(chr(92), '/'))


led = collections.defaultdict(list)
for f in glob.glob(os.path.expanduser('~/.claude/review-ledger/kitfunso__hippo-memory/*.json')):
    d = json.load(open(f, encoding='utf-8'))
    for e in d.get('findings', []):
        led[norm(e.get('path'))].append(e.get('start') or 0)

stats = collections.Counter()
fix = collections.Counter()
for r in rows:
    m, path, ln = r['merge'], r['path'], r['line'] or 0
    if git('cat-file', '-e', f'{m}:{path}')[0]:
        r['later'] = 'file-gone-at-merge'
    elif git('cat-file', '-e', f'origin/master:{path}')[0]:
        r['later'] = 'file-deleted-later'
    else:
        _, log = git('log', '--format=%h %s', f'{m}..origin/master', '-L', f'{max(1, ln - 2)},{ln + 2}:{path}', '--no-patch')
        commits = [line for line in log.splitlines() if re.match(r'^[0-9a-f]{7,} ', line)]
        r['later_commits'] = commits[:3]
        r['later'] = 'line-changed-later' if commits else 'line-unchanged-on-master'
        for c in commits[:1]:
            fix[c.split(' ', 1)[1][:80]] += 1
    stats[r['later']] += 1
    r['in_ledger'] = any(abs(s - ln) <= 8 for s in led.get(path, []))

print(dict(stats))
print('also in a local ledger (same file, within 8 lines):', sum(1 for r in rows if r.get('in_ledger')), 'of', len(rows))
print('first later commit touching a flagged line:')
for s, n in fix.most_common(10):
    print(f'  {n:3} {s}')
json.dump(rows, open(sys.argv[1].replace('threads.json', 'merged.json'), 'w'), indent=1)
