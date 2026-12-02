"""Multiset diff of whitespace-stripped lines between two revs: shows what changed ignoring moves/indentation."""
import sys, subprocess, collections
old, new = sys.argv[1], sys.argv[2]
for f in sys.argv[3:]:
    a = subprocess.run(['git', 'show', f'{old}:{f}'], capture_output=True, text=True).stdout.splitlines()
    b = subprocess.run(['git', 'show', f'{new}:{f}'], capture_output=True, text=True).stdout.splitlines()
    ca = collections.Counter(l.strip() for l in a if l.strip()); cb = collections.Counter(l.strip() for l in b if l.strip())
    rem = ca - cb; add = cb - ca
    print(f'=== {f}: lines {len(a)} -> {len(b)}; removed {sum(rem.values())} distinct-ish, added {sum(add.values())}')
    for l, n in sorted(rem.items()): print(f'  - [{n}] {l[:170]}')
    for l, n in sorted(add.items()): print(f'  + [{n}] {l[:170]}')
