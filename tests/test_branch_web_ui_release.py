import unittest

from scripts.firebase_prepare import TEACHER_REGISTRATION_LISTENER
from scripts.publish_branch_web_ui import check_branch, select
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
                         {'/changed.js': b'new', '/new.js': b'n'})

    def test_select_refuses_when_branch_drops_a_live_file(self):
        with self.assertRaisesRegex(RuntimeError, 'no longer builds'):
            select({'/a': b''}, {'/a', '/gone.html'}, lambda path: b'')

    def test_branch_must_keep_live_only_fixes_and_id_login_entry(self):
        check_branch(build())
        moved = MARKER.replace('add(row,', 'add(main,')
        check_branch(build(**{'/교사용_프로그램/essay-app.js': ('x' + moved + TEACHER_REGISTRATION_LISTENER).encode('utf-8')}))
        with self.assertRaisesRegex(RuntimeError, 'offline marker'):
            check_branch(build(**{'/교사용_프로그램/essay-app.js': TEACHER_REGISTRATION_LISTENER.encode('utf-8')}))
        with self.assertRaisesRegex(RuntimeError, 'student login page'):
            check_branch(build(**{'/student-entry.html': b'scan QR first'}))


if __name__ == '__main__':
    unittest.main()
