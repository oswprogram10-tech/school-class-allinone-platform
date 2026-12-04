"""O8: an inquiry activity stores its subject (classroom PC / SQLite edition).

Covers the service (create / update / clone / read), the added column on an
old database, and the growth timeline (including a database that the inquiry
service has not initialised yet). Uses a temporary SQLite file only.
"""
import os
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from 서버.essay_service import EssayService
from 서버.inquiry_service import InquiryError, InquiryService

NOW = "2026-10-18T00:00:00Z"
KINDS = {"inquiry_reflection", "inquiry_product", "inquiry_personal_summary"}

# The UPDATE statement of update_activity before O8, character for character.
OLD_UPDATE_SQL = """
                UPDATE inquiry_activities
                SET title=?, learning_goal=?, guide=?, expected_duration=?,
                    stages=?, mission_config=?, updated_at=?
                WHERE id=?
                """

# inquiry_* tables as they were before O8 (inquiry_activities without subject).
OLD_INQUIRY_TABLES = """
CREATE TABLE inquiry_activities (
    id TEXT PRIMARY KEY,
    class_id TEXT NOT NULL REFERENCES classes(id),
    teacher_id TEXT NOT NULL REFERENCES users(id),
    title TEXT NOT NULL,
    learning_goal TEXT NOT NULL,
    guide TEXT NOT NULL DEFAULT '',
    expected_duration INTEGER NOT NULL DEFAULT 40,
    stages TEXT NOT NULL DEFAULT '["문제 탐색", "모둠 토의", "결론 도출", "공유 및 성찰"]',
    current_stage_index INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'waiting',
    entry_code TEXT NOT NULL UNIQUE,
    code_active INTEGER NOT NULL DEFAULT 1,
    mission_config TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    closed_at TEXT DEFAULT NULL,
    mode TEXT NOT NULL DEFAULT 'standard',
    jigsaw_config TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE inquiry_groups (
    id TEXT PRIMARY KEY,
    activity_id TEXT NOT NULL REFERENCES inquiry_activities(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    color TEXT NOT NULL DEFAULT '#1E6B4B',
    order_index INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL,
    group_type TEXT NOT NULL DEFAULT 'standard',
    topic_id TEXT
);
CREATE TABLE inquiry_group_members (
    id TEXT PRIMARY KEY,
    group_id TEXT NOT NULL REFERENCES inquiry_groups(id) ON DELETE CASCADE,
    activity_id TEXT NOT NULL REFERENCES inquiry_activities(id) ON DELETE CASCADE,
    student_id TEXT NOT NULL REFERENCES users(id),
    role TEXT NOT NULL DEFAULT '진행자',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    home_group_id TEXT,
    expert_group_id TEXT,
    topic_id TEXT,
    UNIQUE(activity_id, student_id)
);
CREATE TABLE inquiry_exit_tickets (
    id TEXT PRIMARY KEY,
    activity_id TEXT NOT NULL REFERENCES inquiry_activities(id) ON DELETE CASCADE,
    group_id TEXT NOT NULL REFERENCES inquiry_groups(id),
    student_id TEXT NOT NULL REFERENCES users(id),
    my_contribution TEXT NOT NULL DEFAULT '',
    learned_new TEXT NOT NULL DEFAULT '',
    remaining_questions TEXT NOT NULL DEFAULT '',
    submitted_at TEXT NOT NULL,
    UNIQUE(activity_id, student_id)
);
CREATE TABLE inquiry_files (
    id TEXT PRIMARY KEY,
    activity_id TEXT NOT NULL REFERENCES inquiry_activities(id) ON DELETE CASCADE,
    group_id TEXT NOT NULL REFERENCES inquiry_groups(id) ON DELETE CASCADE,
    class_id TEXT NOT NULL REFERENCES classes(id),
    file_name TEXT NOT NULL,
    file_type TEXT NOT NULL,
    file_size INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    uploader_id TEXT NOT NULL REFERENCES users(id),
    uploader_name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL,
    file_blob BLOB
);
CREATE TABLE inquiry_personal_summaries (
    id TEXT PRIMARY KEY,
    activity_id TEXT NOT NULL REFERENCES inquiry_activities(id) ON DELETE CASCADE,
    student_id TEXT NOT NULL REFERENCES users(id),
    topic_id TEXT NOT NULL,
    summary_text TEXT NOT NULL DEFAULT '',
    key_points TEXT NOT NULL DEFAULT '[]',
    updated_at TEXT NOT NULL,
    UNIQUE(activity_id, student_id)
);
"""


def seed_people(db):
    for uid, role, name in (("t1", "teacher", "합성교사"), ("t_social", "teacher", "사회교사"),
                            ("s1", "student", "합성학생")):
        db.execute("INSERT INTO users (id, role, display_name, status, created_at) VALUES (?, ?, ?, 'active', ?)",
                   (uid, role, name, NOW))
    db.execute("INSERT INTO classes (id, name, teacher_id, grade, section, status, created_at) "
               "VALUES ('c1', '합성반', 't1', '5', '1', 'active', ?)", (NOW,))
    db.execute("INSERT INTO class_members (class_id, student_id, number, status, joined_at) "
               "VALUES ('c1', 's1', '1', 'active', ?)", (NOW,))
    db.execute(
        "INSERT INTO class_teacher_grants(class_id, teacher_id, subjects, actions, expires, revoked, revision, updated_by, updated_at) "
        "VALUES ('c1', 't_social', '[\"사회\"]', '[\"read\"]', NULL, 0, 1, 't1', ?)", (NOW,))


def seed_evidence(db, act_id):
    grp = f"grp_{act_id}"
    db.execute("INSERT INTO inquiry_groups (id, activity_id, name, created_at) VALUES (?, ?, '모둠', ?)", (grp, act_id, NOW))
    db.execute("INSERT INTO inquiry_group_members (id, group_id, activity_id, student_id, created_at, updated_at) "
               "VALUES (?, ?, ?, 's1', ?, ?)", (f"gm_{act_id}", grp, act_id, NOW, NOW))
    db.execute("INSERT INTO inquiry_exit_tickets (id, activity_id, group_id, student_id, my_contribution, submitted_at) "
               "VALUES (?, ?, ?, 's1', '합성 기여', '2026-10-16T10:00:00Z')", (f"et_{act_id}", act_id, grp))
    db.execute("INSERT INTO inquiry_files (id, activity_id, group_id, class_id, file_name, file_type, file_size, sha256, "
               "uploader_id, uploader_name, status, created_at) "
               "VALUES (?, ?, ?, 'c1', '합성.pdf', 'pdf', 10, 'sha', 's1', '합성학생', 'active', '2026-10-16T11:00:00Z')",
               (f"f_{act_id}", act_id, grp))
    db.execute("INSERT INTO inquiry_personal_summaries (id, activity_id, student_id, topic_id, summary_text, updated_at) "
               "VALUES (?, ?, 's1', 'top_1', '합성 요약', '2026-10-16T12:00:00Z')", (f"ps_{act_id}", act_id))


def inquiry_subjects(essay, actor, filters=None):
    res = essay.get_growth_timeline(actor, "c1", "s1", dict(filters or {}, limit=100))
    out = {}
    for it in res["items"]:
        if it["source_type"].startswith("inquiry_"):
            out.setdefault(it["details"]["activity_id"], {})[it["source_type"]] = it["subject"]
    return out


class RecordingConnection:
    """Forwards to a real sqlite3 connection and records every execute(sql, params)."""

    def __init__(self, conn, log):
        object.__setattr__(self, "_conn", conn)
        object.__setattr__(self, "_log", log)

    def execute(self, sql, params=()):
        self._log.append((sql, tuple(params)))
        return self._conn.execute(sql, params)

    def __getattr__(self, name):
        return getattr(self._conn, name)

    def __setattr__(self, name, value):
        setattr(self._conn, name, value)


class LocalInquirySubjectBase(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "subject.sqlite3")

    def tearDown(self):
        self.temp_dir.cleanup()

    def columns(self):
        with sqlite3.connect(self.db_path) as conn:
            return {row[1]: row for row in conn.execute("PRAGMA table_info(inquiry_activities)")}

    def stored_subject(self, activity_id):
        with sqlite3.connect(self.db_path) as conn:
            return conn.execute("SELECT subject FROM inquiry_activities WHERE id=?", (activity_id,)).fetchone()[0]


class LocalInquirySubjectServiceTests(LocalInquirySubjectBase):
    def setUp(self):
        super().setUp()
        self.essay = EssayService(self.db_path)
        self.service = InquiryService(self.db_path)
        with self.service.connection() as db:
            seed_people(db)

    def _create(self, **extra):
        payload = {"class_id": "c1", "title": "합성 탐구", "learning_goal": "합성 목표"}
        payload.update(extra)
        return self.service.create_activity("t1", payload)

    def _update(self, activity_id, **extra):
        payload = {"title": "고친 탐구", "learning_goal": "고친 목표"}
        payload.update(extra)
        return self.service.update_activity("t1", activity_id, payload)

    def _update_recorded(self, activity_id, **extra):
        log = []
        real_connect = sqlite3.connect

        def connect(*args, **kwargs):
            return RecordingConnection(real_connect(*args, **kwargs), log)

        with mock.patch("sqlite3.connect", connect):
            result = self._update(activity_id, **extra)
        updates = [(sql, params) for sql, params in log if "UPDATE inquiry_activities" in sql]
        self.assertEqual(len(updates), 1)
        return result, updates[0]

    def test_column_added_with_default(self):
        col = self.columns()["subject"]
        self.assertEqual(col[2].upper(), "TEXT")
        self.assertEqual(col[3], 1)  # NOT NULL
        self.assertEqual(col[4], "'과학'")

    # create ------------------------------------------------------------------
    def test_create_with_subject(self):
        act = self._create(subject="사회")
        self.assertEqual(act["subject"], "사회")
        self.assertEqual(self.stored_subject(act["id"]), "사회")

    def test_create_defaults(self):
        for extra in ({}, {"subject": "물리학"}, {"subject": ""}, {"subject": None}, {"subject": 3},
                      {"subject": ["사회"]}, {"subject": "사회과"}):
            with self.subTest(extra=extra):
                act = self._create(**extra)
                self.assertEqual(self.stored_subject(act["id"]), "과학")

    def test_create_strips_surrounding_spaces(self):
        act = self._create(subject=" 슬기로운 생활  ")
        self.assertEqual(self.stored_subject(act["id"]), "슬기로운 생활")

    # update ------------------------------------------------------------------
    def test_update_with_valid_subject_changes_it(self):
        act = self._create()
        result, (sql, params) = self._update_recorded(act["id"], subject="국어 ")
        self.assertIn("subject=?", sql)
        self.assertIn("국어", params)
        self.assertEqual(result["subject"], "국어")
        self.assertEqual(self.stored_subject(act["id"]), "국어")

    def test_update_without_subject_keeps_it_and_runs_same_statement(self):
        act = self._create(subject="사회")
        result, (sql, params) = self._update_recorded(act["id"])
        self.assertEqual(sql, OLD_UPDATE_SQL)
        self.assertEqual(len(params), 8)
        self.assertEqual(params[0], "고친 탐구")
        self.assertEqual(params[-1], act["id"])
        self.assertEqual(result["subject"], "사회")
        self.assertEqual(self.stored_subject(act["id"]), "사회")

    def test_update_with_unknown_subject_keeps_it_and_runs_same_statement(self):
        act = self._create(subject="사회")
        for value in ("화학", "", None, 5):
            with self.subTest(value=value):
                _, (sql, params) = self._update_recorded(act["id"], subject=value)
                self.assertEqual(sql, OLD_UPDATE_SQL)
                self.assertEqual(len(params), 8)
                self.assertEqual(self.stored_subject(act["id"]), "사회")

    def test_update_without_subject_sends_the_same_eight_values(self):
        act = self._create(subject="사회")
        with mock.patch("서버.inquiry_service.utc_now", return_value="2026-11-01T00:00:00+00:00"):
            _, (sql, params) = self._update_recorded(act["id"])
        self.assertEqual(sql, OLD_UPDATE_SQL)
        self.assertEqual(params, (
            "고친 탐구", "고친 목표", "", 40,
            '["문제 탐색", "모둠 토의", "결론 도출", "공유 및 성찰"]', "{}",
            "2026-11-01T00:00:00+00:00", act["id"],
        ))

    def _rows(self, ids):
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            return {i: dict(conn.execute("SELECT * FROM inquiry_activities WHERE id=?", (i,)).fetchone()) for i in ids}

    def test_update_leaves_other_activities_untouched(self):
        with self.service.connection() as db:
            db.execute("INSERT INTO classes (id, name, teacher_id, grade, section, status, created_at) "
                       "VALUES ('c2', '다른반', 't1', '5', '2', 'active', ?)", (NOW,))
        a = self._create(subject="국어")
        b = self._create(subject="수학", title="B 탐구")
        c = self.service.create_activity("t1", {"class_id": "c2", "title": "C 탐구", "learning_goal": "C 목표",
                                                "subject": "미술"})
        before = self._rows([b["id"], c["id"]])
        self._update(a["id"], subject="사회")
        self.assertEqual(self.stored_subject(a["id"]), "사회")
        self.assertEqual(self._rows(before), before)
        self._update(a["id"], title="제목만 바꿈")
        self.assertEqual(self.stored_subject(a["id"]), "사회")
        self.assertEqual(self._rows(before), before)

    # Leading/trailing whitespace, newlines included (str.strip), is cut off; inner spacing must match.
    def test_create_boundaries_strip_surrounding_whitespace_and_newlines(self):
        cases = {"바른생활": "과학", "국어\n": "국어", "　과학": "과학", "　사회　": "사회", "\t음악\r\n": "음악"}
        for value, expected in cases.items():
            with self.subTest(value=value):
                act = self._create(subject=value)
                self.assertEqual(self.stored_subject(act["id"]), expected)

    def test_update_boundaries_strip_surrounding_whitespace_and_newlines(self):
        cases = {"바른생활": "사회", "국어\n": "국어", "　과학": "과학"}
        for value, expected in cases.items():
            with self.subTest(value=value):
                act = self._create(subject="사회")
                _, (sql, _params) = self._update_recorded(act["id"], subject=value)
                self.assertEqual(self.stored_subject(act["id"]), expected)
                if expected == "사회":
                    self.assertEqual(sql, OLD_UPDATE_SQL)

    def _update_refused(self, activity_id, actor="t1", **extra):
        """Run update_activity expecting an InquiryError; returns (error, UPDATE inquiry_activities statements run)."""
        payload = {"title": "고친 탐구", "learning_goal": "고친 목표"}
        payload.update(extra)
        log = []
        real_connect = sqlite3.connect

        def connect(*args, **kwargs):
            return RecordingConnection(real_connect(*args, **kwargs), log)

        with mock.patch("sqlite3.connect", connect):
            with self.assertRaises(InquiryError) as ctx:
                self.service.update_activity(actor, activity_id, payload)
        updates = [sql for sql, _params in log if "UPDATE inquiry_activities" in sql]
        return ctx.exception, updates

    def test_update_of_finished_activity_is_refused_and_changes_nothing(self):
        # O26 (2026-12-04): a finished activity can no longer be edited.
        act = self._create(subject="국어")
        self.service.set_activity_status("t1", act["id"], "finished")
        before = self._rows([act["id"]])
        err, updates = self._update_refused(act["id"], subject="사회")
        self.assertEqual(str(err), "종료된 활동은 수정할 수 없습니다.")
        self.assertEqual(err.status, 403)
        self.assertEqual(updates, [])
        after = self._rows([act["id"]])
        self.assertEqual(after, before)
        row = after[act["id"]]
        self.assertEqual(row["subject"], "국어")
        self.assertEqual(row["status"], "finished")
        self.assertEqual(row["title"], "합성 탐구")

    def test_update_still_works_while_waiting_in_progress_or_paused(self):
        for status in ("waiting", "in_progress", "paused"):
            with self.subTest(status=status):
                act = self._create(subject="국어")
                if status != "waiting":
                    self.service.set_activity_status("t1", act["id"], status)
                result = self._update(act["id"], subject="사회")
                self.assertEqual(result["subject"], "사회")
                self.assertEqual(self.stored_subject(act["id"]), "사회")
                self.assertEqual(self._rows([act["id"]])[act["id"]]["status"], status)

    def test_update_works_again_after_reopening_a_finished_activity(self):
        act = self._create(subject="국어")
        self.service.set_activity_status("t1", act["id"], "finished")
        self.service.set_activity_status("t1", act["id"], "in_progress")
        result = self._update(act["id"], subject="사회")
        self.assertEqual(result["subject"], "사회")
        self.assertEqual(self.stored_subject(act["id"]), "사회")

    def test_finished_check_comes_before_input_validation(self):
        act = self._create()
        self.service.set_activity_status("t1", act["id"], "finished")
        err, updates = self._update_refused(act["id"], title="")
        self.assertEqual(str(err), "종료된 활동은 수정할 수 없습니다.")
        self.assertEqual(err.status, 403)
        self.assertEqual(updates, [])

    def test_owner_check_comes_before_finished_check(self):
        act = self._create()
        self.service.set_activity_status("t1", act["id"], "finished")
        err, updates = self._update_refused(act["id"], actor="t_social")
        self.assertEqual(str(err), "해당 활동에 대한 관리 권한이 없습니다.")
        self.assertEqual(err.status, 403)
        self.assertEqual(updates, [])

    def test_clone_and_delete_of_finished_activity_still_work(self):
        act = self._create(subject="음악")
        self.service.set_activity_status("t1", act["id"], "finished")
        clone = self.service.clone_activity("t1", act["id"])
        self.assertNotEqual(clone["id"], act["id"])
        self.assertEqual(self.stored_subject(clone["id"]), "음악")
        self.service.delete_activity("t1", act["id"])
        with sqlite3.connect(self.db_path) as conn:
            self.assertIsNone(conn.execute("SELECT id FROM inquiry_activities WHERE id=?", (act["id"],)).fetchone())
            self.assertIsNotNone(conn.execute("SELECT id FROM inquiry_activities WHERE id=?", (clone["id"],)).fetchone())

    def test_clone_of_clone_keeps_subject(self):
        a = self._create(subject="사회")
        b = self.service.clone_activity("t1", a["id"])
        c = self.service.clone_activity("t1", b["id"])
        self.assertEqual(len({a["id"], b["id"], c["id"]}), 3)
        self.assertEqual(self.stored_subject(c["id"]), "사회")

    # clone -------------------------------------------------------------------
    def test_clone_keeps_subject(self):
        act = self._create(subject="체육")
        clone = self.service.clone_activity("t1", act["id"])
        self.assertNotEqual(clone["id"], act["id"])
        self.assertEqual(clone["subject"], "체육")
        self.assertEqual(self.stored_subject(clone["id"]), "체육")

    def test_clone_of_unknown_stored_subject_is_science(self):
        act = self._create()
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("UPDATE inquiry_activities SET subject='물리학' WHERE id=?", (act["id"],))
        clone = self.service.clone_activity("t1", act["id"])
        self.assertEqual(self.stored_subject(clone["id"]), "과학")

    # read --------------------------------------------------------------------
    def test_get_and_list_carry_subject(self):
        act = self._create(subject="영어")
        self.assertEqual(self.service.get_activity("t1", act["id"])["subject"], "영어")
        listed = {a["id"]: a for a in self.service.list_activities("t1", "c1")}
        self.assertEqual(listed[act["id"]]["subject"], "영어")

    # growth timeline -----------------------------------------------------------
    def _timeline_setup(self):
        social = self._create(subject="사회")
        science = self._create()
        with self.service.connection() as db:
            seed_evidence(db, social["id"])
            seed_evidence(db, science["id"])
        return social["id"], science["id"]

    def test_timeline_three_kinds_carry_subject(self):
        social, science = self._timeline_setup()
        got = inquiry_subjects(self.essay, "t1")
        self.assertEqual(got[social], dict.fromkeys(KINDS, "사회"))
        self.assertEqual(got[science], dict.fromkeys(KINDS, "과학"))

    def test_timeline_subject_filter(self):
        social, science = self._timeline_setup()
        self.assertEqual(set(inquiry_subjects(self.essay, "t1", {"subject": "사회"})), {social})
        self.assertEqual(set(inquiry_subjects(self.essay, "t1", {"subject": "과학"})), {science})

    def test_timeline_empty_stored_subject_reads_as_science(self):
        social, _ = self._timeline_setup()
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("UPDATE inquiry_activities SET subject='' WHERE id=?", (social,))
        got = inquiry_subjects(self.essay, "t1")
        self.assertEqual(got[social], dict.fromkeys(KINDS, "과학"))

    def test_timeline_co_teacher_with_social_only(self):
        social, _ = self._timeline_setup()
        got = inquiry_subjects(self.essay, "t_social")
        self.assertEqual(set(got), {social})
        self.assertEqual(len(got[social]), 3)


class LocalInquirySubjectOldDatabaseTests(LocalInquirySubjectBase):
    """A database whose inquiry tables were made before O8."""

    def setUp(self):
        super().setUp()
        self.essay = EssayService(self.db_path)
        with self.essay.connection() as db:
            seed_people(db)
            db.executescript(OLD_INQUIRY_TABLES)
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute("INSERT INTO inquiry_activities (id, class_id, teacher_id, title, learning_goal, entry_code, "
                         "created_at, updated_at) VALUES ('inq_old', 'c1', 't1', '옛 탐구', '옛 목표', 'OLD234', ?, ?)",
                         (NOW, NOW))
            seed_evidence(conn, "inq_old")
        self.assertNotIn("subject", self.columns())

    def test_timeline_before_inquiry_service_starts(self):
        # Restarted classroom server: only the essay store exists, no /api/inquiry/ request yet.
        essay = EssayService(self.db_path)
        self.assertNotIn("subject", self.columns())
        got = inquiry_subjects(essay, "t1")
        self.assertEqual(got["inq_old"], dict.fromkeys(KINDS, "과학"))
        self.assertNotIn("subject", self.columns())

    def test_initialising_adds_column_and_old_row_is_science(self):
        InquiryService(self.db_path)
        self.assertIn("subject", self.columns())
        self.assertEqual(self.stored_subject("inq_old"), "과학")
        InquiryService(self.db_path)  # second start: no error
        self.assertEqual(self.stored_subject("inq_old"), "과학")
        got = inquiry_subjects(EssayService(self.db_path), "t1")
        self.assertEqual(got["inq_old"], dict.fromkeys(KINDS, "과학"))

    def test_full_flow_old_db_two_starts_then_edit_and_timeline(self):
        self.assertEqual(inquiry_subjects(EssayService(self.db_path), "t1")["inq_old"], dict.fromkeys(KINDS, "과학"))
        InquiryService(self.db_path)
        service = InquiryService(self.db_path)
        with sqlite3.connect(self.db_path) as conn:
            names = [row[1] for row in conn.execute("PRAGMA table_info(inquiry_activities)")]
        self.assertEqual(names.count("subject"), 1)
        self.assertEqual(self.stored_subject("inq_old"), "과학")
        updated = service.update_activity("t1", "inq_old", {"title": "옛 탐구", "learning_goal": "옛 목표", "subject": "사회"})
        self.assertEqual(updated["subject"], "사회")
        self.assertEqual(self.stored_subject("inq_old"), "사회")
        got = inquiry_subjects(EssayService(self.db_path), "t1")
        self.assertEqual(got["inq_old"], dict.fromkeys(KINDS, "사회"))
        self.assertEqual(set(inquiry_subjects(EssayService(self.db_path), "t_social")), {"inq_old"})

    def test_after_initialising_an_edited_subject_shows(self):
        service = InquiryService(self.db_path)
        service.update_activity("t1", "inq_old", {"title": "옛 탐구", "learning_goal": "옛 목표", "subject": "사회"})
        got = inquiry_subjects(EssayService(self.db_path), "t1")
        self.assertEqual(got["inq_old"], dict.fromkeys(KINDS, "사회"))


if __name__ == "__main__":
    unittest.main()
