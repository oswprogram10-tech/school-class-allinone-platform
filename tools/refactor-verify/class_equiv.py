"""For each class defined in main's version of the given cloud modules, check every method resolves
(through the MRO) in the current checkout to a function with identical AST (annotations ignored),
and that the globals each moved method reads are the same objects/definitions. Report attrs gained."""
import ast, inspect, subprocess, importlib, textwrap, sys
def norm(src):
    t = ast.parse(textwrap.dedent(src))
    for n in ast.walk(t):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            n.returns = None; n.decorator_list = []
            for a in n.args.args + n.args.kwonlyargs + n.args.posonlyargs: a.annotation = None
            if n.body and isinstance(n.body[0], ast.Expr) and isinstance(getattr(n.body[0], 'value', None), ast.Constant) and isinstance(n.body[0].value.value, str) and len(n.body) > 1:
                n.body = n.body[1:]
    return ast.dump(t)
bad = 0; total = 0; moved = 0
for mod in sys.argv[1:]:
    src = subprocess.check_output(['git', 'show', f'main:cloud/{mod}.py'], text=True)
    tree = ast.parse(src)
    M = importlib.import_module('cloud.' + mod)
    for c in tree.body:
        if not isinstance(c, ast.ClassDef): continue
        C = getattr(M, c.name)
        old_names = set()
        for f in c.body:
            if not isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)): continue
            old_names.add(f.name); total += 1
            raw = inspect.getattr_static(C, f.name)
            fn = raw.__func__ if isinstance(raw, (staticmethod, classmethod)) else (raw.fget if isinstance(raw, property) else raw)
            same = norm(ast.get_source_segment(src, f)) == norm(inspect.getsource(fn))
            where = fn.__module__
            if where != 'cloud.' + mod:
                moved += 1
                # globals read by the moved function must be equivalent in both modules
                names = {n.id for n in ast.walk(f) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
                home = importlib.import_module(where)
                for g in sorted(names):
                    if hasattr(M, g) and hasattr(home, g):
                        a, b = getattr(M, g), getattr(home, g)
                        eq = a is b or (inspect.isfunction(a) and inspect.isfunction(b) and norm(inspect.getsource(a)) == norm(inspect.getsource(b)))
                        if not eq: bad += 1; print('GLOBAL DIFF', mod, c.name, f.name, g)
            if not same: bad += 1; print('DIFF', mod, c.name, f.name, '->', where)
        # attributes gained relative to main (public surface drift)
        base_attrs = set()
        for b in C.__mro__[1:]:
            base_attrs |= {k for k, v in vars(b).items() if inspect.isfunction(v) or isinstance(v, (staticmethod, classmethod))}
        gained = sorted(base_attrs - old_names - set(dir(object)))
        own_new = sorted({k for k, v in vars(C).items() if (inspect.isfunction(v) or isinstance(v, (staticmethod, classmethod)))} - old_names)
        print(f'{mod}.{c.name}: methods={len(old_names)} inherited_extra={gained} new_own={own_new}')
print(f'checked {total} methods, {moved} now resolved from another module, problems={bad}')
