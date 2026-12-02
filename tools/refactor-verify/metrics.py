import ast, subprocess, sys
def fl(rev, f):
    src = subprocess.run(['git', 'show', f'{rev}:{f}'], capture_output=True, text=True).stdout
    t = ast.parse(src)
    out = {}
    for n in ast.walk(t):
        for c in ast.iter_child_nodes(n): c._p = n
    for n in ast.walk(t):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            p = getattr(n, '_p', None)
            q = (p.name + '.' if isinstance(p, ast.ClassDef) else '') + n.name
            out[q] = n.end_lineno - n.lineno + 1
    return out, len(src.splitlines())
for label, br in [('A', 'claude/refactor-a-evaluation-lesson'), ('B', 'claude/refactor-b-class-guardian-inquiry'), ('C', 'claude/refactor-c-classroom-server')]:
    files = subprocess.run(['git', '-c', 'core.quotepath=false', 'diff', '--name-only', 'main', br], capture_output=True, text=True).stdout.split('\n')
    files = [f for f in files if f.endswith('.py')]
    o100 = n100 = 0; ol = nl = 0; rows = []; of = nf = 0
    for f in files:
        a, la = fl('main', f); b, lb = fl(br, f)
        ol += la; nl += lb; of += len(a); nf += len(b)
        o100 += sum(1 for v in a.values() if v >= 100); n100 += sum(1 for v in b.values() if v >= 100)
        for k, v in a.items():
            if k in b and v - b[k] >= 40: rows.append((v, b[k], f.split('/')[-1], k))
    rows.sort(reverse=True)
    st = subprocess.run(['git', 'diff', '--shortstat', 'main', br], capture_output=True, text=True).stdout.strip()
    print(f'## {label}: {st}; total lines {ol}->{nl} ({nl-ol:+}); functions {of}->{nf}; >=100-line functions {o100}->{n100}')
    for v, w, f, k in rows: print(f'   {f} {k}: {v} -> {w}')
