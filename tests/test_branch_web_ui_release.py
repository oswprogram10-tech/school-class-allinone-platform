import gzip
import hashlib
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from scripts.firebase_prepare import TEACHER_REGISTRATION_LISTENER
from scripts.publish_branch_web_ui import check_branch, retired, select
from scripts.publish_teacher_offline_marker import MARKER

ENTRY = '<meta http-equiv="refresh" content="0;url=/학생용_프로그램/essay.html">'.encode('utf-8')


def build(**extra):
    teacher = ('x' + MARKER + TEACHER_REGISTRATION_LISTENER).encode('utf-8')
    return {'/교사용_프로그램/essay-app.js': teacher, '/cloud-signup-ui.js': b's',
            '/student-entry.html': ENTRY, '/학생용_프로그램/lesson-entry.html': ENTRY, **extra}


class BranchWebUiReleaseTests(unittest.TestCase):
    def test_select_keeps_only_new_and_really_changed_files(self):
        branch = {'/same.html': b'a\r\nb', '/changed.js': b'new', '/new.js': b'n'}
        live = {'/same.html': b'a\nb', '/changed.js': b'old'}
        self.assertEqual(select(branch, set(live) | {'/__/firebase/init.js'}, live.__getitem__),
                         ({'/changed.js': b'new', '/new.js': b'n'}, []))

    def test_select_refuses_when_branch_drops_a_live_file(self):
        with self.assertRaisesRegex(RuntimeError, 'no longer builds'):
            select({'/a': b''}, {'/a', '/gone.html'}, lambda path: b'')

    def test_select_returns_sorted_retired_paths(self):
        live = {'/a': b'', '/games/x/index.html': b'', '/game_sdk.js': b'', '/play/drawer-sort/index.html': b''}
        assets, removed = select({'/a': b''}, set(live), lambda path: b'')
        self.assertEqual(assets, {})
        self.assertEqual(removed, ['/game_sdk.js', '/games/x/index.html', '/play/drawer-sort/index.html'])

    def test_unlisted_and_engine_paths_still_stop(self):
        for path in ('/play/alley8/x', '/game_sdk.js.map', '/play/drawer-sorted/x', '/other.html'):
            with self.assertRaisesRegex(RuntimeError, 'no longer builds'):
                select({'/a': b''}, {'/a', path}, lambda p: b'')

    def test_retired_matcher(self):
        for path in ('/play/drawer-sort/index.html', '/games/fraction_blitz/index.html', '/game_sdk.js'):
            self.assertTrue(retired(path), path)
        for path in ('/game_sdk.js.map', '/play/drawer-sorted/x', '/play/alley8/x', '/play/donut/a'):
            self.assertFalse(retired(path), path)

    def test_retired_path_in_branch_build_stops(self):
        with self.assertRaisesRegex(RuntimeError, 'Retired path is back'):
            select({'/games/a.html': b''}, set(), lambda p: b'')

    def test_branch_must_keep_live_only_fixes_and_id_login_entry(self):
        check_branch(build())
        moved = MARKER.replace('add(row,', 'add(main,')
        check_branch(build(**{'/교사용_프로그램/essay-app.js': ('x' + moved + TEACHER_REGISTRATION_LISTENER).encode('utf-8')}))
        with self.assertRaisesRegex(RuntimeError, 'offline marker'):
            check_branch(build(**{'/교사용_프로그램/essay-app.js': TEACHER_REGISTRATION_LISTENER.encode('utf-8')}))
        with self.assertRaisesRegex(RuntimeError, 'student login page'):
            check_branch(build(**{'/student-entry.html': b'scan QR first'}))


class FakeClient:
    def __init__(self):
        self.calls = []

    def request(self, host, path, method='GET', body=None, raw=None, content_type=None):
        self.calls.append((path, method, body))
        if path.endswith(':populateFiles'):
            return {'uploadUrl': 'https://upload-firebasehosting.googleapis.com/x', 'uploadRequiredHashes': []}
        if '/releases' in path:
            return {'name': 'rel'}
        return {'config': {'c': 1}}


def run_publish(removed, live_reader, exclude_ignored=False):
    from scripts import publish_school_admin_pages as m
    source = {'/a': 'h1', '/play/drawer-sort/i.html': 'h2', '/game_sdk.js': 'h3'}
    client = FakeClient()
    name = m.SITE + '/versions/new'
    new_hash = hashlib.sha256(gzip.compress(b'B', mtime=0)).hexdigest()

    def fake_files(c, n):
        if n == 'before':
            return source
        kept = source if exclude_ignored else {p: h for p, h in source.items() if p not in removed}
        return kept | {'/b': new_hash}

    report = Path(tempfile.mkdtemp()) / 'r.json'
    with mock.patch.object(m, 'files', fake_files), mock.patch.object(m, 'wait', lambda c, op: {'name': name}), \
            mock.patch.object(m, 'active', lambda c: {'name': 'before', 'config': {'c': 1}}), \
            mock.patch.object(m, 'read_live', live_reader), mock.patch.object(m.time, 'sleep', lambda s: None):
        try:
            m.publish_assets({'/b': b'B'}, report, 'msg', True, client=client,
                             before={'name': 'before', 'config': {'c': 1}}, removed=removed)
            error = None
        except RuntimeError as exc:
            error = exc
    clone = next(b for p, mt, b in client.calls if p.endswith(':clone'))
    data = json.loads(report.read_text(encoding='utf-8')) if report.exists() else None
    run_publish.finalized = any(mt == 'PATCH' for p, mt, b in client.calls)
    return clone, data, error


def live_404(path):
    if path == '/b':
        return b'B'
    raise urllib.error.HTTPError(path, 404, 'nf', {}, None)


class PublishRemovedTests(unittest.TestCase):
    def test_removed_adds_exclude_and_report(self):
        clone, report, error = run_publish(('/play/drawer-sort/i.html', '/game_sdk.js'), live_404)
        self.assertIsNone(error)
        self.assertEqual(clone['exclude'], {'regexes': ['^/game_sdk\\.js$', '^/play/drawer\\-sort/i\\.html$']})
        self.assertEqual(report['removed_paths'], ['/game_sdk.js', '/play/drawer-sort/i.html'])
        self.assertTrue(report['removed_verified'])
        self.assertEqual(report['removed_still_served'], [])

    def test_no_removed_keeps_old_request_and_report(self):
        clone, report, error = run_publish((), live_404)
        self.assertIsNone(error)
        self.assertEqual(set(clone), {'sourceVersion', 'finalize'})
        self.assertFalse(clone['finalize'])
        for key in ('removed_paths', 'removed_verified', 'removed_still_served'):
            self.assertNotIn(key, report)

    def test_exclude_not_applied_stops_before_finalize(self):
        # If Hosting ignores the exclude filter, the clone still holds the retired files:
        # publication must stop before the version is finalized or released.
        clone, report, error = run_publish(('/game_sdk.js',), live_404, exclude_ignored=True)
        self.assertIn('Unrelated Hosting file changed', str(error))
        self.assertFalse(run_publish.finalized)
        self.assertIsNone(report)

    def test_still_served_raises_after_report(self):
        clone, report, error = run_publish(('/game_sdk.js',), lambda path: b'B' if path == '/b' else b'old')
        self.assertIn('still served', str(error))
        self.assertFalse(report['removed_verified'])
        self.assertEqual(report['removed_still_served'], ['/game_sdk.js'])


if __name__ == '__main__':
    unittest.main()
