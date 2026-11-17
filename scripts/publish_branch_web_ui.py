"""Bring the live web pages up to this branch, keeping the live Hosting configuration.

A full `firebase deploy --only hosting` would replace the live Hosting config too,
and the live config carries routes (for example /api/offline/**) that a stale
config file can drop. This script instead:
  1. builds the branch Hosting output with scripts/firebase_prepare.prepare;
  2. compares every branch file with the bytes the live site serves (line endings
     ignored), and picks only files that are new or really changed;
  3. checks that live-only fixes are still in the branch build;
  4. with --publish, clones the active version, uploads only those files, releases,
     and reads every published file back.
Default is a read-only plan. Files the branch does not build are left as they are.
"""
import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import sys
import urllib.parse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.firebase_prepare import TEACHER_REGISTRATION_LISTENER, prepare
from scripts.publish_download_page import Client, active, files, read_live
from scripts.publish_school_admin_pages import publish_assets
from scripts.publish_teacher_offline_marker import MARKER

REPORT = ROOT / 'docs/branch-web-ui-hosting-release-2026-11-05.json'
RESERVED = '/__/'
# Paths the branch build removed on purpose (T5). Engine games under /play/ are served by Cloud Run.
RETIRED_PATTERNS = (
    r'^/play/(drawer-sort|shape-clippers|edu-road|colorful-lab)/',
    r'^/games/',
    r'^/game_sdk\.js$',
)
RETIRED = [re.compile(pattern) for pattern in RETIRED_PATTERNS]


def retired(path):
    return any(pattern.search(path) for pattern in RETIRED)
OFFLINE_MARKER_PARTS = (
    "s.version?.input_mode==='student_offline'",
    "'설치판 오프라인 제출'",
    "s.offline_arrived_late?' · 마감 뒤 도착(기기 제출 시각으로 정시 인정)'",
)


def same_text(a, b):
    return a.replace(b'\r\n', b'\n') == b.replace(b'\r\n', b'\n')


def branch_files(public):
    return {'/' + p.relative_to(public).as_posix(): p.read_bytes() for p in sorted(public.rglob('*')) if p.is_file()}


def check_branch(branch):
    """Fixes published straight to live must also be in the branch build."""
    teacher = branch['/교사용_프로그램/essay-app.js'].decode('utf-8')
    # Check the feature, not one exact line: the roster layout may move the marker.
    if not all(part in teacher for part in OFFLINE_MARKER_PARTS):
        raise RuntimeError('Teacher offline marker missing from branch build')
    if TEACHER_REGISTRATION_LISTENER.strip() not in teacher or '/cloud-signup-ui.js' not in branch:
        raise RuntimeError('School-approved signup missing from branch build')
    for page in ('/student-entry.html', '/학생용_프로그램/lesson-entry.html'):
        if '/학생용_프로그램/essay.html' not in branch[page].decode('utf-8'):
            raise RuntimeError(page + ' must lead to the student login page')


def select(branch, live_paths, read):
    back = sorted(p for p in branch if retired(p))
    if back:
        raise RuntimeError('Retired path is back in the branch build: ' + ', '.join(back[:10]))
    live_only = sorted(p for p in live_paths if p not in branch and not p.startswith(RESERVED))
    missing = [p for p in live_only if not retired(p)]
    if missing:
        raise RuntimeError('Live files the branch no longer builds: ' + ', '.join(missing[:10]))
    removed = live_only
    assets = {}
    for path, data in branch.items():
        if path not in live_paths or not same_text(read(path), data):
            assets[path] = data
    return assets, removed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--publish', action='store_true')
    parser.add_argument('--report', type=Path, default=REPORT, help='where to write the release report')
    parser.add_argument('--message', default='Web pages: release branch UI')
    args = parser.parse_args()
    output = ROOT / 'dist/branch-web-ui' / datetime.now().strftime('%Y%m%d-%H%M%S')
    branch = branch_files(Path(prepare(ROOT, output)['output']))
    check_branch(branch)
    client = Client()
    before = active(client)
    live_paths = set(files(client, before['name']))
    assets, removed = select(branch, live_paths, lambda path: read_live(urllib.parse.quote(path)))
    print(json.dumps({'build': str(output), 'new': sorted(p for p in assets if p not in live_paths),
                      'changed': sorted(p for p in assets if p in live_paths),
                      'removed': removed}, ensure_ascii=False))
    publish_assets(assets, args.report, args.message, args.publish, client=client, before=before, removed=removed)


if __name__ == '__main__':
    main()
