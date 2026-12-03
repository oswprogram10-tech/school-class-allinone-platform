"""Cross-screen card X4: teacher-facing copy must not show developer words, leading emoji or long walls of text.

The check reads the string literals of the teacher build files (comments are skipped on purpose, so
codes such as A04 may stay in comments). X4a lists its own files; X4b adds the rest.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / '학생용_프로그램'
CLOUD = ROOT / 'cloud' / 'site'

# X4a files first, then the X4b files (essay.js and the cloud modules).
TEACHER_FILES = [
    APP / 'essay-stage2.js',
    APP / 'essay-stage3.js',
    APP / 'essay-stage4.js',
    APP / 'essay-setup.js',
    APP / 'essay-extra.js',
    APP / 'essay-toolkit.js',
    APP / 'essay-curriculum.js',
    APP / 'essay-foundation.js',
    # X4b
    APP / 'essay.js',
    APP / 'essay-dashboard.js',
    APP / 'essay-weekly-calendar.js',
    APP / 'essay-problem.js',
    APP / 'essay-ai-authoring.js',
    APP / 'essay-student-answer.js',
    APP / 'essay-student-home.js',
    APP / 'essay-student-courses.js',
    CLOUD / 'cloud-backup-ui.js',
    CLOUD / 'cloud-learning-ui.js',
    CLOUD / 'cloud-class-academic-ui.js',
    CLOUD / 'cloud-network-diagnostics-ui.js',
    CLOUD / 'cloud-adaptive-diagnostics-ui.js',
    CLOUD / 'cloud-interactive-materials-ui.js',
    CLOUD / 'cloud-class-focus-ui.js',
    CLOUD / 'cloud-guardian-teacher-ui.js',
    # X5b
    CLOUD / 'cloud-vote-ui.js',
]

BANNED_WORDS = [
    '(A11)', '(A04)', '(A17)', 'W19', 'W26', 'Teacher Gate', '시제품', '어댑터', 'RPM', 'p95',
    'Clone', '유료 과금', '인젝션', '게이트웨이', 'iframe sandbox', 'Web Speech API', 'Tesseract',
    'SSID', '이벤트 API', '토큰 사용량',
]

# Whole literals (or their starts) that used to open a teacher card title, a button or a list line.
TEACHER_EMOJI_STARTS = [
    '💡 글쓰기 비계 설정', '🧰', '⏱️ 타이머', '📣', '🎲', '✏️ 간단 판서', '🔔', '🔕', '⏸️', '⏱️ ',
    '📚', '📦 문제 공유', '📦 준비물', '🎮', '⭐ 기본', '⭐ 모범', '🤝 공동', '🤝 동료 피드백 관리', '✏️ 내가', '🎯', '❓',
    '💡 비계 도움', '👍 칭찬', '💡 도움말', '🚨 학생', '🔍 근거', '⚖️', '📊', '🌱 학생 성장', '📝 학교생활',
    '💡 교육부', '📁', '🔒', '🛡️', '⚠️ 보존', '🔔 지금은',
]

# Notices that must stay whole (privacy / retention wording) even though they are long.
LONG_ALLOWED_PREFIXES = [
    '⚠️ 안내: 브라우저에 들어 있는 음성 인식은',
    '교사 PC에 설치된 글자 인식 기능으로',
    # License grant wording for shared materials.
    '게시하면 로그인한 다른 교사에게',
    # Dashboard card detail folded by X3.
    '현재 진행 중인 서술형 과제와 게시된',
]


def string_literals(source):
    """Yield (line, text) for every string literal outside comments."""
    i, n, line = 0, len(source), 1
    while i < n:
        c = source[i]
        if c == '\n':
            line += 1
            i += 1
        elif source.startswith('//', i):
            while i < n and source[i] != '\n':
                i += 1
        elif source.startswith('/*', i):
            end = source.find('*/', i + 2)
            end = n if end < 0 else end + 2
            line += source.count('\n', i, end)
            i = end
        elif c in '\'"`':
            quote, start, buf = c, line, []
            i += 1
            while i < n and source[i] != quote:
                if source[i] == '\\' and i + 1 < n:
                    buf.append(source[i + 1])
                    i += 2
                    continue
                if source[i] == '\n':
                    line += 1
                    if quote != '`':
                        break
                buf.append(source[i])
                i += 1
            i += 1
            yield start, ''.join(buf)
        else:
            i += 1


class TeacherCopyX4Test(unittest.TestCase):
    def literals(self):
        for path in TEACHER_FILES:
            source = path.read_text(encoding='utf-8')
            for line, text in string_literals(source):
                yield path.name, line, text

    def test_files_exist(self):
        for path in TEACHER_FILES:
            self.assertTrue(path.exists(), path)

    def test_no_developer_words_in_strings(self):
        found = [(f, l, w) for f, l, t in self.literals() for w in BANNED_WORDS if w in t]
        self.assertEqual(found, [])

    def test_no_teacher_title_emoji(self):
        found = []
        for f, l, t in self.literals():
            stripped = t.lstrip()
            for start in TEACHER_EMOJI_STARTS:
                if stripped.startswith(start):
                    found.append((f, l, start))
        self.assertEqual(found, [])

    def test_long_notices_are_folded(self):
        too_long = []
        sources = {p.name: p.read_text(encoding='utf-8').splitlines() for p in TEACHER_FILES}
        for f, l, t in self.literals():
            if re.match(r'\s*<', t) or 'helpNote(' in sources[f][l - 1]:
                continue  # HTML templates, and the folded part of helpNote calls
            if len(t) > 120 and '${' not in t and re.search('[가-힣]', t) and not any(t.startswith(p) for p in LONG_ALLOWED_PREFIXES):
                too_long.append((f, l, len(t)))
        self.assertEqual(too_long, [])

    def test_cloud_wrong_words_are_guarded(self):
        for name in ('essay-stage3.js', 'essay-extra.js'):
            source = (APP / name).read_text(encoding='utf-8')
            self.assertIn('isCloudMode()', source, name)
        stage3 = (APP / 'essay-stage3.js').read_text(encoding='utf-8')
        self.assertIn('처리 위치: 생각쑥쑥 서버', stage3)
        extra = (APP / 'essay-extra.js').read_text(encoding='utf-8')
        self.assertRegex(extra, r"if\(isCloudMode\(\)\)empty\(backupBox")

    def test_long_help_uses_helpnote(self):
        setup = (APP / 'essay-setup.js').read_text(encoding='utf-8')
        self.assertIn("helpNote(pages[1],'보유 기간은 앱이 대신 정하지 않습니다.", setup)
        toolkit = (APP / 'essay-toolkit.js').read_text(encoding='utf-8')
        self.assertIn('helpNote(box, scopeShort, scopeLong)', toolkit)

    def test_raw_status_values_go_through_status_text(self):
        extra = (APP / 'essay-extra.js').read_text(encoding='utf-8')
        stage4 = (APP / 'essay-stage4.js').read_text(encoding='utf-8')
        foundation = (APP / 'essay-foundation.js').read_text(encoding='utf-8')
        self.assertIn('statusText(m.status)', stage4)
        self.assertIn('||statusText(value)', foundation)
        self.assertIn('aiProposalState(p.state)', extra)
        self.assertNotIn("p.kind+' · '+p.state", extra)
        self.assertNotIn("r.kind+' · '+r.status", extra)


if __name__ == '__main__':
    unittest.main()
