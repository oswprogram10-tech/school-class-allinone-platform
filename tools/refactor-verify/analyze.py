"""Area analysis: unused defs, duplicate function bodies, long functions."""
import ast, sys, subprocess, hashlib, collections, pathlib, re
files = [f for f in sys.argv[1:]]
defs = []  # (file, qualname, name, lineno, length, bodyhash)
for f in files:
    src = pathlib.Path(f).read_text(encoding='utf-8')
    tree = ast.parse(src)
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            child._parent = node
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            par = getattr(node, '_parent', None)
            q = (par.name + '.' if isinstance(par, ast.ClassDef) else ('<nested>.' if not isinstance(par, ast.Module) else '')) + node.name
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], 'value', None), ast.Constant) and isinstance(body[0].value.value, str):
                body = body[1:]
            h = hashlib.md5((ast.dump(ast.Module(body=body, type_ignores=[])) + ast.dump(node.args) if not isinstance(node, ast.ClassDef) else ast.dump(node)).encode()).hexdigest()
            defs.append((f, q, node.name, node.lineno, node.end_lineno - node.lineno + 1, h, isinstance(node, ast.ClassDef)))
# word counts across repo
allsrc = subprocess.run(['git', 'grep', '-h', '-o', '-w', '-E', '[A-Za-z_][A-Za-z0-9_]*', '--', '*.py', '*.js', '*.html', '*.json', '*.md', '*.ps1', '*.bat', '*.yml', '*.yaml', '*.toml', '*.txt', '*.sh'], capture_output=True, text=True).stdout
cnt = collections.Counter(allsrc.split())
print('== UNUSED CANDIDATES (name appears once in repo) ==')
for f, q, n, ln, length, h, iscls in defs:
    if cnt[n] <= 1 and not (n.startswith('__') and n.endswith('__')):
        print(f'{f}:{ln} {q} ({length} lines) count={cnt[n]}')
print('== LOW USE (count==2) ==')
for f, q, n, ln, length, h, iscls in defs:
    if cnt[n] == 2 and not q.startswith('<nested>'):
        print(f'{f}:{ln} {q} ({length} lines)')
print('== DUPLICATE BODIES ==')
by = collections.defaultdict(list)
for d in defs:
    if d[4] >= 3 and not d[6]:
        by[d[5]].append(d)
for h, ds in by.items():
    if len(ds) > 1:
        print(' | '.join(f'{d[0]}:{d[3]} {d[1]}({d[4]})' for d in ds))
print('== LONG FUNCTIONS (>=120 lines) ==')
for f, q, n, ln, length, h, iscls in sorted(defs, key=lambda d: -d[4]):
    if not iscls and length >= 120:
        print(f'{f}:{ln} {q} ({length} lines)')
