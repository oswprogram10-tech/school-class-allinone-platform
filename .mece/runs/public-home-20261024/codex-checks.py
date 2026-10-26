from pathlib import Path
import json
import subprocess
import sys

out = Path(__file__).parent / 'codex-review'
out.mkdir(exist_ok=True)
results = []
for pattern in ('test_firebase_foundation.py', 'test_firebase_build_source.py', 'test_essay_assets.py'):
    command = [sys.executable, '-X', 'utf8', '-B', '-m', 'unittest', 'discover', '-s', 'tests', '-p', pattern]
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    (out / (pattern + '.txt')).write_bytes(result.stdout)
    summary = [line for line in result.stdout.decode('utf8', errors='replace').splitlines() if line.startswith(('Ran ', 'OK', 'FAILED', 'FAIL:', 'ERROR:'))]
    results.append({'suite': pattern, 'returncode': result.returncode, 'summary': summary})
    print(json.dumps(results[-1], ensure_ascii=False), flush=True)
(out / 'python-checks.json').write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf8')
sys.exit(any(r['returncode'] for r in results))
