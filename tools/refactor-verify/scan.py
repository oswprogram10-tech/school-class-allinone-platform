import ast, sys, re, subprocess
from collections import Counter

files = sys.argv[1:]
lst = subprocess.run(['git', 'ls-files', '*.py', '*.js', '*.html', '*.json', '*.md'],
                     capture_output=True, text=True).stdout.split('\n')
tok = re.compile(r'[A-Za-z_][A-Za-z0-9_]*')
total = Counter()
for f in lst:
    if not f or f.startswith('graphify-out'):
        continue
    try:
        if len(open(f, 'rb').read(3_000_000)) > 2_000_000:
            continue
        total.update(tok.findall(open(f, encoding='utf-8').read()))
    except Exception:
        pass

for f in files:
    src = open(f, encoding='utf-8').read()
    own_c = Counter(tok.findall(src))
    t = ast.parse(src)
    names = {}
    for n in t.body:
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            for a in n.names:
                names[(a.asname or a.name).split('.')[0]] = 'import'
        elif isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)):
            names[n.name] = 'def'
        elif isinstance(n, ast.Assign):
            for tg in n.targets:
                if isinstance(tg, ast.Name):
                    names[tg.id] = 'const'
        if isinstance(n, ast.ClassDef):
            for m in n.body:
                if isinstance(m, ast.FunctionDef) and m.name.startswith('_') and not m.name.startswith('__'):
                    names[m.name] = 'method'
    for nm, k in names.items():
        own = own_c[nm]
        if k == 'import':
            if own <= 1:
                print(f, nm, 'UNUSED-IMPORT-IN-FILE (total repo', total[nm], ')')
            continue
        if own <= 1 and total[nm] <= 1:
            print(f, nm, k, 'DEAD (own', own, 'total', total[nm], ')')
        elif own <= 1:
            print('  used-elsewhere', f, nm, k, 'total', total[nm])
        elif k == 'method' and total[nm] <= 1:
            print(f, nm, k, 'DEAD?')
