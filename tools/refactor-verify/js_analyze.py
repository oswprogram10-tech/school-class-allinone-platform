import re, subprocess, collections, sys, pathlib, hashlib
files = sys.argv[1:]
out = subprocess.run(['git','-c','core.quotepath=false','grep','-h','-o','-w','-E','[A-Za-z_$][A-Za-z0-9_$]*','--','*.js','*.html','*.py','*.gs','*.json'],capture_output=True,text=True).stdout
cnt = collections.Counter(out.split())
tests = subprocess.run(['git','-c','core.quotepath=false','grep','-h','-o','-w','-E','[A-Za-z_$][A-Za-z0-9_$]*','--','tests/'],capture_output=True,text=True).stdout
tcnt = collections.Counter(tests.split())
pat = re.compile(r'^\s*(?:async\s+)?function\s*\*?\s*([A-Za-z_$][\w$]*)\s*\(|^\s*(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?(?:function\b|\([^)]*\)\s*=>|[A-Za-z_$][\w$]*\s*=>)', re.M)
for f in files:
    src = pathlib.Path(f).read_text(encoding='utf-8')
    names = [m.group(1) or m.group(2) for m in pat.finditer(src)]
    local = collections.Counter(re.findall(r'[A-Za-z_$][\w$]*', src))
    dead = [n for n in names if cnt[n] - tcnt[n] <= 1]
    dup = [n for n, c in collections.Counter(names).items() if c > 1]
    print(f'{f}: {len(names)} funcs; once-only: {dead}; redefined: {dup}')
