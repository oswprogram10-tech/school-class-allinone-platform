import sys, ast
for f in sys.argv[1:]:
    lines = open(f, encoding='utf-8').read().split('\n')
    norm = [l.strip() for l in lines]
    seen = {}
    N = 4
    reported = set()
    for i in range(len(norm) - N):
        blk = tuple(norm[i:i + N])
        if sum(1 for x in blk if len(x) > 3) < N or all(x in ('', ')', '}', ']') for x in blk):
            continue
        seen.setdefault(blk, []).append(i + 1)
    out = []
    for blk, locs in seen.items():
        if len(locs) > 1:
            out.append((locs, blk[0][:70]))
    out.sort()
    # collapse adjacent
    last = None
    for locs, first in out:
        if last and all(a - b <= 1 for a, b in zip(locs, last[0])) and len(locs) == len(last[0]):
            last = (locs, first)
            continue
        print(f, locs, first)
        last = (locs, first)
    t = ast.parse('\n'.join(lines))
    for n in ast.walk(t):
        if isinstance(n, ast.FunctionDef) and n.end_lineno - n.lineno + 1 > 100:
            print(f, 'LONG', n.name, n.lineno, n.end_lineno - n.lineno + 1)
