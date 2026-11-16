#!/usr/bin/env bash
# Local container test for the uploaded-game scanners (GAME-M). Needs Docker and
# network access (image build downloads tools; freshclam downloads the ClamAV DB).
# Run from the repository root:  bash tests/run_game_scan_container.sh
# Nothing is pushed or deployed; the image keeps a local tag only.
set -u
export MSYS_NO_PATHCONV=1   # Git Bash on Windows must not rewrite /app paths
cd "$(dirname "$0")/.." || exit 2

IMAGE=think-grow-scan:test
NAME=tg-scan-test-$$
STATS=$(mktemp)
finish() { docker rm -f "$NAME" >/dev/null 2>&1; kill "${SAMPLER:-0}" >/dev/null 2>&1; rm -f "$STATS"; }
fail() { echo "$1"; echo "GAME SCAN CONTAINER FAIL"; finish; exit 1; }
trap finish EXIT

echo "== 1. build (from the same clean source list the real deploy archives)"
CTX=$(mktemp -d)
CTX_PY=$(cygpath -m "$CTX" 2>/dev/null || echo "$CTX")
"${PYTHON:-python}" -B - "$CTX_PY" <<'PY' || fail "could not assemble build context"
import shutil, sys
from pathlib import Path
sys.path.insert(0, ".")
from scripts.firebase_deploy import ROOT, build_source_files
dest = Path(sys.argv[1])
for name in build_source_files():
    target = dest / name
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / name, target)
PY
docker build -f "$CTX_PY/cloud/Dockerfile" -t "$IMAGE" "$CTX_PY" || fail "build failed"
rm -rf "$CTX"
docker image ls "$IMAGE" --format 'image size: {{.Size}}'

echo "== 2. start container (no entrypoint daemon) and update the ClamAV database"
docker run -d --name "$NAME" --entrypoint sleep "$IMAGE" 3600 >/dev/null || fail "start failed"
docker exec "$NAME" freshclam --user=app --datadir=/var/lib/clamav --log=/tmp/freshclam.log \
  || fail "freshclam failed (network needed)"

echo "== 3. tool versions"
docker exec "$NAME" /usr/bin/clamscan --version | head -1
docker exec "$NAME" /opt/guarddog/bin/guarddog --version 2>/dev/null | head -1
docker exec "$NAME" node /opt/retire/node_modules/retire/lib/cli.js --version | head -1
docker exec "$NAME" python -c "import importlib.metadata as m; print('yara-x', m.version('yara-x'))"

echo "== 4. scan cases (docker stats sampled once a second for peak memory)"
( while true; do docker stats --no-stream --format '{{.MemUsage}}' "$NAME" >> "$STATS" 2>/dev/null; sleep 1; done ) &
SAMPLER=$!
docker cp tests/game_scan_container_check.py "$NAME":/tmp/game_scan_container_check.py
docker exec "$NAME" python -B /tmp/game_scan_container_check.py
RESULT=$?
kill "$SAMPLER" >/dev/null 2>&1; SAMPLER=0

echo "== 5. peak container memory during scans (docker stats): $(sed 's# /.*##' "$STATS" | awk '
function mb(v){ if (v ~ /GiB/) return v*1024; if (v ~ /MiB/) return v+0; if (v ~ /KiB/) return v/1024; return 0 }
{ m = mb($1); if (m > max) max = m } END { printf "%.0f MiB", max }')"

if [ "$RESULT" -eq 0 ]; then
  echo "GAME SCAN CONTAINER OK"
else
  echo "GAME SCAN CONTAINER FAIL"
  exit 1
fi
