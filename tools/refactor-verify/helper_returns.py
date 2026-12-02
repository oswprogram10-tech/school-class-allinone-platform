"""List return/yield statements inside NEW private helpers (names absent in old rev) so early-returns moved out of a parent can be eyeballed."""
import ast, sys, subprocess
old, new = sys.argv[1], sys.argv[2]
for f in sys.argv[3:]:
    a = ast.parse(subprocess.run(['git', 'show', f'{old}:{f}'], capture_output=True, text=True).stdout)
    bsrc = subprocess.run(['git', 'show', f'{new}:{f}'], capture_output=True, text=True).stdout
    b = ast.parse(bsrc)
    oldnames = {n.name for n in ast.walk(a) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    for n in ast.walk(b):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name not in oldnames:
            rets = []
            def visit(node, depth_fn):
                for ch in ast.iter_child_nodes(node):
                    if isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)): continue
                    if isinstance(ch, ast.Return): rets.append((ch.lineno, ast.get_source_segment(bsrc, ch)[:90].replace('\n', ' ')))
                    visit(ch, depth_fn)
            visit(n, 0)
            last = n.body[-1]
            flag = [r for r in rets if r[0] != last.lineno]
            print(f'{f}:{n.lineno} {n.name}: returns={len(rets)}' + (''.join(f'\n      NON-FINAL L{l}: {s}' for l, s in flag)))
