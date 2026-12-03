"""Synthetic cases and a replay harness for the local class analysis golden (plan 4-5, step a6).

tests/fixtures/learning_analysis_local_golden_4_5.json was recorded from
EssayStage2Mixin.learning_analysis (서버/essay_stage2.py, the classroom-PC SQLite
server) BEFORE that method was split into smaller private methods, and is
replayed afterwards. The older tests/fixtures/learning_analysis_golden_w3.json
only covers the shared response-analysis helpers, not this method, and the
behavioural tests in tests/test_essay_stage2.py and tests/test_essay_curriculum.py
leave a few branches untouched; this golden adds those branches and the order of
the SQL statements.

Each case builds a synthetic class world with plain INSERTs into the schema that
EssayService creates (fixed ids and timestamps, nothing is generated), then calls
``service.learning_analysis(actor, class_id)`` for a list of (actor, class id)
steps. For every step it records the result (or the error type, status and
message) and every SQL statement the call ran, in order, with its arguments
filled in (sqlite3 ``set_trace_callback`` on the read connection). Long lists are
recorded as length, sha256 and the first and last rows. A move that changes the
result, the order of the guidance and standards sections, the order or the text
of the SQL, or which error comes first fails the replay. The method reads the
clock nowhere, so no patching is needed. Synthetic data only.

Regenerate the fixture ONLY from the pre-split code (never from the split code),
from the repository root, with one line:

    python -B -c "import sys; sys.path[:0] = ['.', 'tests']; from golden_learning_analysis_local import record; record()"

``record()`` is never called while the tests run; the tests only replay.
"""
import hashlib
import json
import sqlite3
import tempfile
from contextlib import closing, contextmanager
from pathlib import Path

from 서버.essay_service import EssayService

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "learning_analysis_local_golden_4_5.json"
LONG_LIST = 40
LONG_LOG = 60


class World:
    """Plain INSERT helpers; every id and timestamp is given by the case."""

    def __init__(self, db):
        self.db = db

    def run(self, sql, params):
        self.db.execute(sql, params)

    def user(self, user_id, role, name, status="active"):
        self.run("INSERT INTO users(id,role,display_name,status,created_at) VALUES (?,?,?,?,?)",
                 (user_id, role, name, status, "2026-10-01T00:00:00+00:00"))

    def klass(self, class_id, teacher_id, status="active"):
        self.run("INSERT INTO classes(id,name,grade,section,teacher_id,status,created_at) VALUES (?,?,?,?,?,?,?)",
                 (class_id, "반 " + class_id, "4", "1", teacher_id, status, "2026-10-01T00:00:00+00:00"))

    def member(self, class_id, student_id, number="", status="active"):
        self.run("INSERT INTO class_members(class_id,student_id,status,joined_at,number) VALUES (?,?,?,?,?)",
                 (class_id, student_id, status, "2026-10-01T00:00:00+00:00", number))

    def grant(self, class_id, teacher_id, subjects, actions, expires=None, revoked=0):
        self.run("INSERT INTO class_teacher_grants VALUES (?,?,?,?,?,?,?,?,?)",
                 (class_id, teacher_id, json.dumps(subjects), json.dumps(actions), expires, revoked, 1,
                  "t1", "2026-10-01T00:00:00+00:00"))

    def release(self, release_id, owner_id, document, archived=0):
        if isinstance(document, dict):
            document = json.dumps(document, ensure_ascii=False)
        self.run("INSERT INTO curriculum_releases(id,owner_id,content_hash,document,reviewed_at,archived) "
                 "VALUES (?,?,?,?,?,?)",
                 (release_id, owner_id, "hash-" + release_id, document, "2026-10-01T00:00:00+00:00", archived))

    def standard(self, standard_id, release_id, code, body=None, subject="과학", grade_band="3~4학년군",
                 content_area="물질"):
        self.run("INSERT INTO standards VALUES (?,?,?,?,?,?,?,?)",
                 (standard_id, release_id, code, body or ("본문 " + code), subject, grade_band, content_area,
                  "합성 문서"))

    def problem(self, problem_id, title, author_id="t1"):
        self.run("INSERT INTO problems(id,title,subject,body,author_id,created_at,updated_at) VALUES (?,?,?,?,?,?,?)",
                 (problem_id, title, "과학", "본문", author_id, "2026-10-01T00:00:00+00:00",
                  "2026-10-01T00:00:00+00:00"))

    def spec(self, problem_id, document):
        if isinstance(document, (dict, list)):
            document = json.dumps(document, ensure_ascii=False)
        self.run("INSERT INTO problem_learning_specs VALUES (?,?)", (problem_id, document))

    def assignment(self, assignment_id, problem_id, class_id, student_id=None, status="published"):
        self.run("INSERT INTO assignments(id,problem_id,class_id,student_id,status,created_at) VALUES (?,?,?,?,?,?)",
                 (assignment_id, problem_id, class_id, student_id, status, "2026-10-01T00:00:00+00:00"))

    def answer(self, assignment_id, student_id, status, current_version):
        answer_id = "ans-%s-%s" % (assignment_id, student_id)
        self.run("INSERT INTO answers(id,assignment_id,student_id,submission_status,current_version) "
                 "VALUES (?,?,?,?,?)", (answer_id, assignment_id, student_id, status, current_version))
        return answer_id

    def version(self, assignment_id, student_id, number, submitted_at):
        answer_id = "ans-%s-%s" % (assignment_id, student_id)
        version_id = "ver-%s-%s-%s" % (assignment_id, student_id, number)
        self.run("INSERT INTO answer_versions(id,answer_id,version,body,saved_at,submitted_at) VALUES (?,?,?,?,?,?)",
                 (version_id, answer_id, number, "본문", "2026-10-01T00:00:00+00:00", submitted_at))
        return version_id

    def grading(self, grading_id, version_id, confirmed, created_at, public=None):
        self.run("INSERT INTO grading_results(id,answer_version_id,confirmed,created_at,updated_at) VALUES (?,?,?,?,?)",
                 (grading_id, version_id, confirmed, created_at, created_at))
        if public is not None:
            self.run("INSERT INTO feedback(id,grading_id,body,public,created_at,updated_at) VALUES (?,?,?,?,?,?)",
                     ("fb-" + grading_id, grading_id, "피드백", public, created_at, created_at))

    def reflection(self, reflection_id, assignment_id, student_id, version_id, understanding, note, created_at):
        self.run("INSERT INTO self_reflections(id,assignment_id,student_id,version_id,understanding,note,created_at) "
                 "VALUES (?,?,?,?,?,?,?)",
                 (reflection_id, assignment_id, student_id, version_id, understanding, note, created_at))

    def submitted(self, assignment_id, student_id, submitted_at, status="submitted", number=1):
        """An answer with its current version submitted at the given time; returns the version id."""
        self.answer(assignment_id, student_id, status, number)
        return self.version(assignment_id, student_id, number, submitted_at)


def world_access(w):
    for teacher in ("t1", "t2", "t-inactive", "t-revoked", "t-expired", "t-noaction", "t-subject", "t-ok", "t-future"):
        w.user(teacher, "teacher", "선생 " + teacher, "inactive" if teacher == "t-inactive" else "active")
    w.user("s1", "student", "학생일")
    w.klass("c1", "t1")
    w.klass("c-arch", "t1", "archived")
    w.member("c1", "s1", "1")
    w.grant("c1", "t-revoked", [], ["analyze"], revoked=1)
    w.grant("c1", "t-expired", [], ["analyze"], expires=1.0)
    w.grant("c1", "t-noaction", [], ["read"])
    w.grant("c1", "t-subject", ["과학"], ["analyze"])
    w.grant("c1", "t-ok", [], ["analyze"])
    w.grant("c1", "t-future", [], ["read", "analyze"], expires=4102444800.0)
    w.release("rel-t1", "t1", {"review_status": "reviewed"})
    w.standard("std-1", "rel-t1", "K-01")
    w.problem("p1", "과제 하나")
    w.spec("p1", {"standards": [{"id": "std-1"}]})
    w.assignment("a1", "p1", "c1")
    w.submitted("a1", "s1", "2026-10-02T09:00:00+00:00")


def world_empty(w):
    w.user("t1", "teacher", "선생")
    w.klass("c1", "t1")


def world_co_teacher(w):
    w.user("t1", "teacher", "선생")
    w.user("t-co", "teacher", "공동 선생")
    w.user("s1", "student", "학생일")
    w.klass("c1", "t1")
    w.member("c1", "s1", "1")
    w.grant("c1", "t-co", [], ["analyze"])
    w.release("rel-1", "t1", {"review_status": "reviewed"})
    w.release("rel-co", "t-co", {"review_status": "reviewed"})
    w.standard("std-1", "rel-1", "K-01")
    w.standard("std-co", "rel-co", "C-01")
    w.problem("p1", "공동 과제")
    w.spec("p1", {"standards": [{"id": "std-1"}, {"id": "std-co"}]})
    w.assignment("a1", "p1", "c1")
    w.submitted("a1", "s1", "2026-10-02T09:00:00+00:00")


def world_release_not_object(w):
    # A release document that is valid JSON but not an object is not guarded: the call fails (recorded as is).
    w.user("t1", "teacher", "선생")
    w.klass("c1", "t1")
    w.release("rel-1", "t1", "[1]")
    w.standard("std-a1", "rel-1", "K-01")


def world_candidates(w):
    w.user("t1", "teacher", "선생")
    for number, name in (("1", "학생일"), ("2", "학생이"), ("3", "학생삼"), ("4", "학생사"), ("5", "학생오"),
                         ("6", "학생육"), ("7", "학생칠"), ("8", ""), ("9", "학생구")):
        w.user("s" + number, "student", name)
    w.klass("c1", "t1")
    w.klass("c2", "t1")
    for number in ("1", "2", "3", "4", "5", "6", "8"):
        w.member("c1", "s" + number, number)
    w.member("c1", "s9", "9", "removed")
    w.member("c2", "s7", "7")
    w.problem("p1", "과제 하나")
    w.problem("p2", "과제 둘")
    w.assignment("a1", "p1", "c1")
    w.assignment("a2", "p2", "c1")
    w.assignment("a-other", "p1", "c2")
    # Help requests: only the latest reflection of a student on an assignment counts.
    w.reflection("r1a", "a1", "s1", "v1", "need_help", "처음에는 막힘", "2026-10-05T07:00:00+00:00")
    w.reflection("r1b", "a1", "s1", "v2", "understood", "이제 알겠음", "2026-10-05T07:30:00+00:00")
    w.reflection("r2", "a1", "s2", "v1", "need_help", "도움 필요 둘", "2026-10-05T08:00:00+00:00")
    # Same created_at: the later row (rowid) is the latest one.
    w.reflection("r3a", "a1", "s3", "v1", "understood", "같은 시각 앞", "2026-10-05T06:00:00+00:00")
    w.reflection("r3b", "a1", "s3", "v2", "need_help", "같은 시각 뒤", "2026-10-05T06:00:00+00:00")
    w.reflection("r3c", "a2", "s3", "v1", "understood", "다른 과제 이해", "2026-10-05T06:10:00+00:00")
    w.reflection("r4", "a1", "s4", "v1", "need_help", None, "2026-10-05T09:00:00+00:00")
    # Not counted: removed member, another class's assignment, a student outside the class.
    w.reflection("r9", "a1", "s9", "v1", "need_help", "명단 밖", "2026-10-05T10:00:00+00:00")
    w.reflection("r5", "a-other", "s5", "v1", "need_help", "다른 학급 과제", "2026-10-05T10:10:00+00:00")
    w.reflection("r7", "a1", "s7", "v1", "need_help", "학급 학생 아님", "2026-10-05T10:20:00+00:00")
    # A student with both a help request and a revision in progress.
    w.reflection("r6", "a1", "s6", "v1", "need_help", "둘 다", "2026-10-05T05:00:00+00:00")
    w.answer("a1", "s6", "revision_allowed", 1)
    w.answer("a2", "s8", "resubmission_complete", 1)
    w.answer("a2", "s2", "submitted", 1)
    w.answer("a1", "s7", "revision_allowed", 1)
    w.answer("a2", "s9", "revision_allowed", 1)
    w.answer("a-other", "s1", "revision_allowed", 1)


def world_candidates_limit(w):
    w.user("t1", "teacher", "선생")
    w.klass("c1", "t1")
    w.problem("p1", "과제 하나")
    w.assignment("a1", "p1", "c1")
    for index in range(1, 23):
        student = "s%02d" % index
        w.user(student, "student", "학생%02d" % index)
        w.member("c1", student, str(index))
        w.reflection("r" + student, "a1", student, "v1", "need_help", "도움 %02d" % index,
                     "2026-10-05T%02d:00:00+00:00" % index)
        # At most 20 revision rows: that query has no ORDER BY, so a cut at 20 would depend on the query plan.
        w.answer("a1", student, "revision_allowed" if index <= 5 else "in_progress", 1)


def world_standards_main(w):
    w.user("t1", "teacher", "선생")
    w.user("t2", "teacher", "타교사")
    names = {"s08": "", "s10": "학생십", "s11": "학생11", "s12": "학생12", "s13": "학생13", "s15": "학생15",
             "s14": "학생14", "s09": "학생구"}
    for index in range(1, 16):
        student = "s%02d" % index
        w.user(student, "student", names.get(student, "학생%02d" % index))
    w.klass("c1", "t1")
    w.klass("c2", "t1")
    for index in range(1, 16):
        student = "s%02d" % index
        if student == "s14":
            continue
        w.member("c1", student, "" if student == "s08" else str(index), "removed" if student == "s09" else "active")
    w.member("c2", "s14", "14")
    # Releases of the acting teacher: reviewed, no review status, unverified, archived, unreadable document.
    w.release("rel-1", "t1", {"review_status": "reviewed"})
    w.release("rel-1b", "t1", {})
    w.release("rel-unverified", "t1", {"review_status": "unverified"})
    w.release("rel-archived", "t1", {"review_status": "reviewed"}, archived=1)
    w.release("rel-badjson", "t1", "not json")
    w.release("rel-other", "t2", {"review_status": "reviewed"})
    w.standard("std-a1", "rel-1", "K-01", "라이브 본문 K-01", "과학", "3~4학년군", "물질")
    w.standard("std-a2", "rel-1", "K-02", "라이브 본문 K-02", "수학", "5~6학년군", "수와 연산")
    w.standard("std-a3", "rel-1", "K-03")
    w.standard("std-a4", "rel-1", "K-04")
    w.standard("std-a5", "rel-1", "K-05")
    w.standard("std-0b1", "rel-1b", "K-01", "라이브 본문 B1")
    w.standard("std-u1", "rel-unverified", "U-01")
    w.standard("std-x1", "rel-archived", "X-01")
    w.standard("std-d1", "rel-badjson", "D-01")
    w.standard("std-f1", "rel-other", "F-01")
    # Learning spec snapshots in many shapes.
    for index in range(1, 12):
        w.problem("p%d" % index, "과제 %d" % index)
    w.spec("p1", {"standards": [
        {"id": "std-a1", "code": "SNAP-01", "body": "스냅샷 본문", "subject": "스냅과학",
         "grade_band": "스냅 학년", "content_area": "스냅영역"},
        {"id": "std-a2"}, "not-a-dict", {"id": "std-u1"}, {"id": "std-f1"}, {"id": "std-x1"},
        {"id": "std-d1"}, {}, {"id": None}]})
    w.spec("p2", {"standards": [{"id": "std-a1", "code": "LATE-01"}, {"id": "std-a1"}, {"id": "std-0b1"}]})
    w.spec("p3", {"standards": [{"id": "std-a3"}]})
    w.spec("p4", {"standards": [{"id": "std-a4"}]})
    w.spec("p5", {"standards": [{"id": "std-a5"}]})
    w.spec("p7", "not json")
    w.spec("p8", 7)
    w.spec("p9", "[1, 2]")
    w.spec("p10", {"standards": "x"})
    w.spec("p11", {"standards": [{"id": "std-f1"}, {"id": "std-u1"}]})
    w.spec("p-ghost", {"standards": [{"id": "std-a2"}]})
    w.assignment("a1", "p1", "c1")
    w.assignment("a2", "p2", "c1", status="closed")
    w.assignment("a3", "p3", "c1", status="draft")
    w.assignment("a4", "p4", "c1", student_id="s01")
    w.assignment("a5", "p5", "c1")
    for index in range(6, 12):
        w.assignment("a%d" % index, "p%d" % index, "c1")
    w.assignment("a12", "p1", "c1", status="archived")
    w.assignment("a-ghost", "p-ghost", "c1")
    w.assignment("a-c2", "p1", "c2")
    # a1: every way an answer is counted or skipped.
    v = w.submitted("a1", "s01", "2026-10-01T09:00:00+00:00")
    w.grading("g-s01", v, 1, "2026-10-02T09:00:00+00:00", public=1)
    w.answer("a1", "s02", "submitted", 2)
    w.version("a1", "s02", 1, "2026-09-30T09:00:00+00:00")
    v = w.version("a1", "s02", 2, "2026-10-03T09:00:00+00:00")
    w.grading("g-s02a", v, 1, "2026-10-04T09:00:00+00:00", public=1)
    w.grading("g-s02b", v, 1, "2026-10-05T09:00:00+00:00", public=0)
    v = w.submitted("a1", "s03", "2026-10-01T08:00:00+00:00", "resubmission_complete")
    w.grading("g-s03", v, 0, "2026-10-06T09:00:00+00:00", public=1)
    w.answer("a1", "s04", "in_progress", 1)
    w.answer("a1", "s05", "revision_allowed", 1)
    w.answer("a1", "s06", "submitted", 0)
    w.answer("a1", "s07", "submitted", -1)
    v = w.submitted("a1", "s08", "2026-10-01T10:00:00+00:00")
    w.grading("g-s08", v, 1, "2026-10-01T09:30:00+00:00", public=0)
    w.submitted("a1", "s09", "2026-10-01T11:00:00+00:00")
    w.submitted("a1", "s10", None)
    w.answer("a1", "s11", "submitted", 1)
    w.answer("a1", "s12", "submitted", 1.5)
    w.answer("a1", "s13", "submitted", "abc")
    v = w.submitted("a1", "s15", "2026-10-01T12:00:00+00:00")
    w.grading("g-s15", v, 1, "", public=None)
    # a2: a duplicated link, an older submission, an older confirmation.
    v = w.submitted("a2", "s01", "2026-10-06T09:00:00+00:00")
    w.grading("g2-s01", v, 1, "2026-10-07T09:00:00+00:00")
    w.submitted("a2", "s02", "2026-09-29T09:00:00+00:00")
    v = w.submitted("a2", "s03", "2026-10-07T09:00:00+00:00", "resubmission_complete")
    w.grading("g2-s03", v, 1, "2026-09-01T09:00:00+00:00", public=1)
    # a3 is a draft; a4 is for one student; a5 has no submitted answer; a12 is archived.
    w.submitted("a3", "s01", "2026-10-08T09:00:00+00:00")
    w.submitted("a4", "s01", "2026-10-08T10:00:00+00:00")
    w.submitted("a4", "s02", "2026-10-08T11:00:00+00:00")
    w.answer("a5", "s01", "in_progress", 1)
    w.submitted("a12", "s01", "2026-10-08T12:00:00+00:00")
    w.submitted("a-ghost", "s02", "2026-10-09T09:00:00+00:00")
    w.submitted("a-c2", "s14", "2026-10-09T10:00:00+00:00")
    # Guidance candidates next to the standards.
    w.reflection("r-s02", "a1", "s02", "ver-a1-s02-2", "need_help", "도움 필요", "2026-10-05T08:00:00+00:00")


def world_truncate_evidence(w):
    w.user("t1", "teacher", "선생")
    w.klass("c1", "t1")
    w.release("rel-1", "t1", {"review_status": "reviewed"})
    w.standard("std-a1", "rel-1", "K-01")
    w.standard("std-a2", "rel-1", "K-02")
    w.problem("p1", "과제 하나")
    w.spec("p1", {"standards": [{"id": "std-a1"}, {"id": "std-a2"}]})
    w.assignment("a1", "p1", "c1")
    for index in range(301):
        student = "s%03d" % index
        w.user(student, "student", "학생%03d" % index)
        w.member("c1", student, str(index))
        w.submitted("a1", student, "2026-10-02T09:%02d:00+00:00" % (index % 60))


def world_truncate_standards(w):
    w.user("t1", "teacher", "선생")
    w.user("s1", "student", "학생일")
    w.klass("c1", "t1")
    w.member("c1", "s1", "1")
    w.release("rel-1", "t1", {"review_status": "reviewed"})
    links = []
    for index in range(201):
        w.standard("std-%03d" % index, "rel-1", "C-%03d" % (200 - index))
        links.append({"id": "std-%03d" % index})
    w.problem("p1", "과제 하나")
    w.spec("p1", {"standards": links})
    w.assignment("a1", "p1", "c1")
    w.submitted("a1", "s1", "2026-10-02T09:00:00+00:00")


WORLDS = {
    "access_errors": (world_access, [
        ["s1", "c1"], ["s1", "c-missing"], ["nobody", "c1"], ["t-inactive", "c1"], ["t2", "c1"],
        ["t2", "c-missing"], ["t1", "c-missing"], ["t1", "c-arch"], ["t-revoked", "c1"], ["t-expired", "c1"],
        ["t-noaction", "c1"], ["t-subject", "c1"], ["t-ok", "c1"], ["t-future", "c1"], ["t1", "c1"]]),
    "empty_class": (world_empty, [["t1", "c1"]]),
    "release_not_object": (world_release_not_object, [["t1", "c1"]]),
    "co_teacher_own_standards": (world_co_teacher, [["t1", "c1"], ["t-co", "c1"]]),
    "candidates": (world_candidates, [["t1", "c1"], ["t1", "c2"]]),
    "candidates_limit": (world_candidates_limit, [["t1", "c1"]]),
    "standards_main": (world_standards_main, [["t1", "c1"], ["t1", "c2"], ["t2", "c1"]]),
    "truncate_evidence": (world_truncate_evidence, [["t1", "c1"]]),
    "truncate_standards": (world_truncate_standards, [["t1", "c1"]]),
}


def CASES():
    return [{"name": name, "args": [list(step) for step in steps]} for name, (_, steps) in WORLDS.items()]


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def squeeze(value, limit=LONG_LIST):
    """Long lists become length, sha256 and the first and last rows; everything else stays as it is."""
    if isinstance(value, dict):
        return {key: squeeze(item, limit) for key, item in value.items()}
    if isinstance(value, list):
        if len(value) > limit:
            return {"len": len(value), "sha256": digest(value),
                    "head": [squeeze(item, limit) for item in value[:3]],
                    "tail": [squeeze(item, limit) for item in value[-3:]]}
        return [squeeze(item, limit) for item in value]
    return value


def squeeze_log(log):
    if len(log) > LONG_LOG:
        return {"len": len(log), "sha256": digest(log), "head": log[:20], "tail": log[-10:]}
    return log


def traced(service, log):
    original = type(service).read_connection

    @contextmanager
    def read_connection():
        with original(service) as db:
            log.append("OPEN read_connection")
            db.set_trace_callback(lambda statement: log.append(" ".join(statement.split())))
            yield db
    return read_connection


def run_case(name, args):
    build = WORLDS[name][0]
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "analysis.sqlite3"
        service = EssayService(path)
        with closing(sqlite3.connect(str(path))) as db:
            build(World(db))
            db.commit()
        results = []
        for actor, class_id in args:
            log = []
            service.read_connection = traced(service, log)
            try:
                step = {"result": squeeze(service.learning_analysis(actor, class_id))}
            except Exception as error:
                kind = {"type": type(error).__name__, "message": str(error)}
                if hasattr(error, "status"):
                    kind["status"] = error.status
                step = {"error": kind}
            step["sql"] = squeeze_log(log)
            results.append(step)
        return results


def record():
    cases = []
    for case in CASES():
        cases.append(dict(case, expected=run_case(case["name"], case["args"])))
    FIXTURE.write_text(json.dumps({"cases": cases}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
