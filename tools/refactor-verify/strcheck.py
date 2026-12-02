"""Compare non-docstring string/number literals, call names and raise sites between two git revs of files."""
import ast, sys, subprocess, collections
old, new = sys.argv[1], sys.argv[2]
def lits(src):
    t = ast.parse(src); doc = set()
    for n in ast.walk(t):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Module)) and n.body and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant) and isinstance(n.body[0].value.value, str):
            doc.add(id(n.body[0].value))
    c = collections.Counter(); calls = collections.Counter()
    for n in ast.walk(t):
        if isinstance(n, ast.Constant) and id(n) not in doc and not isinstance(n.value, (type(None), bool)):
            c[repr(n.value)] += 1
        if isinstance(n, ast.Call):
            f = n.func
            name = f.attr if isinstance(f, ast.Attribute) else getattr(f, 'id', '?')
            calls[name] += 1
        if isinstance(n, ast.Raise): calls['<raise>'] += 1
    return c, calls
for f in sys.argv[3:]:
    a = subprocess.run(['git', 'show', f'{old}:{f}'], capture_output=True, text=True).stdout
    b = subprocess.run(['git', 'show', f'{new}:{f}'], capture_output=True, text=True).stdout
    (la, ca), (lb, cb) = lits(a), lits(b)
    dl = {k: (la[k], lb[k]) for k in set(la) | set(lb) if la[k] != lb[k]}
    dc = {k: (ca[k], cb[k]) for k in set(ca) | set(cb) if ca[k] != cb[k]}
    print(f, 'LITERALS', 'same' if not dl else dl)
    print('   CALLS', 'same' if not dc else dict(sorted(dc.items())))
