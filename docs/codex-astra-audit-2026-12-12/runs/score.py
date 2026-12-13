import glob
import os
import re
import sys

BUGS = {
    '1453': {
        'docker': lambda t: re.search(r'docker|mcp image', t),
        'pkgroot': lambda t: re.search(r'package[- ]root', t),
        'embeddings': lambda t: re.search(r'embedding', t),
        'launcher': lambda t: 'check-cli-start' in t and not re.search(r'embedding', t)
        and re.search(r'launch|entry|bin/hippo|bin\\hippo|--help|shipped|start gate|start check|startup gate', t),
    },
    '1482': {
        'cache-private': lambda t: re.search(r'compile[- ]cache', t) and re.search(r'private|permission|shared|world|mode|uid|other user|tmp|temp', t),
        'watch-rebuild': lambda t: re.search(r'watch|rebuild|each build|stale hook', t),
        'junction': lambda t: re.search(r'junction|realpath|symlink', t),
    },
    '1484': {
        'store-recheck': lambda t: re.search(r'context-prompt|prompt-hook-target|hook body|prompt body', t)
        and re.search(r'link|junction|moved|replac|recheck|revalidat|resolve|fresh|swap|point', t)
        and re.search(r'store|target|\.hippo|director', t),
        'pin-refresh': lambda t: re.search(r'pin', t) and re.search(r'refresh|skip|resend|late|ledger|budget', t),
    },
    '1483': {
        'required-pins-first': lambda t: re.search(r'required|pinned|pin read', t) and re.search(r'reader|slot|capacity|queue', t),
        'recorder-blocks-pilot': lambda t: re.search(r'recorder', t) and re.search(r'pilot|lookup|arm|holdout', t),
        'recorder-in-budget': lambda t: re.search(r'recorder', t) and re.search(r'budget|deadline|delay|recall time', t),
    },
}


def findings(path: str) -> list[str]:
    lines = open(path, encoding='utf-8', errors='replace').read().splitlines()
    start = max((i for i, line in enumerate(lines) if line.strip() == 'codex'), default=0)
    out = []
    for i, line in enumerate(lines[start:], start):
        if re.match(r'^\s*-?\s*\[P[0-3]\]', line):
            body = ' '.join(lines[i:i + 4])
            out.append(body.lower())
    return list(dict.fromkeys(out))


def main(root: str) -> None:
    for f in sorted(glob.glob(os.path.join(root, '1*-*.txt'))):
        name = os.path.basename(f)[:-4]
        pr = name.split('-')[0]
        fs = findings(f)
        hit = sorted(b for b, match in BUGS[pr].items() if any(match(t) for t in fs))
        tags = [re.search(r'\[(p[0-3])\]', t).group(1) for t in fs]
        print(f'{name:10} found {len(hit)}/{len(BUGS[pr])} {",".join(hit):40} all={len(fs)} {"".join(t[1] for t in tags)}')


if __name__ == '__main__':
    main(sys.argv[1])
