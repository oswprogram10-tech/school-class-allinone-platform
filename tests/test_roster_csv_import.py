"""Synthetic checks for B06 roster CSV preview/apply and export permission.

No real roster, school, or Firebase project is used. CSV fixtures are invented
and live only inside the test process.
"""
import copy
import json
import pathlib
import threading
import unittest
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace

from cloud.classroom_data import ClassroomDataService
from cloud.evaluation_exports import EvaluationExportsMixin
from cloud.identity import IdentityError

ROOT = pathlib.Path(__file__).resolve().parents[1]


class MockSnapshot:
    def __init__(self, doc_id, data, exists=True, col_ref=None):
        self.id = doc_id
        self._data = copy.deepcopy(data) if data is not None else None
        self.exists = exists
        self.reference = MockDocumentReference(col_ref, doc_id) if col_ref else None

    def to_dict(self):
        return copy.deepcopy(self._data) if self._data is not None else None


class MockDocumentReference:
    def __init__(self, col_ref, doc_id):
        self.col_ref = col_ref
        self.id = doc_id

    def get(self, transaction=None):
        return self.col_ref._get_snapshot(self.id)

    def set(self, data):
        self.col_ref._set_data(self.id, data)

    def create(self, data):
        if self.id in self.col_ref._docs:
            raise AssertionError("create must not overwrite an existing document")
        self.col_ref._set_data(self.id, data)

    def update(self, data):
        self.col_ref._update_data(self.id, data)


class MockQuery:
    def __init__(self, col_ref, filters=None):
        self.col_ref = col_ref
        self.filters = filters or []

    def where(self, field, op, value):
        return MockQuery(self.col_ref, self.filters + [(field, op, value)])

    def stream(self):
        for doc_id, data in list(self.col_ref._docs.items()):
            if all(data.get(field) == value for field, _, value in self.filters):
                yield MockSnapshot(doc_id, data, exists=True, col_ref=self.col_ref)


class MockCollectionReference:
    def __init__(self, db, name):
        self.db = db
        self.name = name
        self._docs = {}

    def document(self, doc_id=None):
        return MockDocumentReference(self, str(doc_id or uuid.uuid4().hex))

    def _get_snapshot(self, doc_id):
        if doc_id in self._docs:
            return MockSnapshot(doc_id, self._docs[doc_id], exists=True, col_ref=self)
        return MockSnapshot(doc_id, None, exists=False, col_ref=self)

    def _set_data(self, doc_id, data):
        self._docs[doc_id] = copy.deepcopy(data)
        self.db.revision += 1

    def _update_data(self, doc_id, data):
        self._docs.setdefault(doc_id, {}).update(copy.deepcopy(data))
        self.db.revision += 1

    def where(self, field, op, value):
        return MockQuery(self, [(field, op, value)])

    def stream(self):
        for doc_id, data in list(self._docs.items()):
            yield MockSnapshot(doc_id, data, exists=True, col_ref=self)


class MockTransaction:
    def __init__(self, db):
        self.db = db
        self._actions = []

    def set(self, ref, data):
        self._actions.append(("set", ref, data))

    def update(self, ref, data):
        self._actions.append(("update", ref, data))

    def create(self, ref, data):
        self._actions.append(("create", ref, data))

    def commit(self):
        saved = {name: copy.deepcopy(col._docs) for name, col in self.db._cols.items()}
        try:
            for action, ref, data in self._actions:
                if action == "create":
                    ref.create(data)
                elif action == "set":
                    ref.set(data)
                else:
                    ref.update(data)
        except Exception:
            for name, col in self.db._cols.items():
                col._docs = saved.get(name, {})
            raise
        finally:
            self._actions.clear()


class MockFirestore:
    def __init__(self):
        self._cols = {}
        self.revision = 0
        self.lock = threading.RLock()

    def collection(self, name):
        if name not in self._cols:
            self._cols[name] = MockCollectionReference(self, name)
        return self._cols[name]

    def transaction(self, max_attempts=5):
        return MockTransaction(self)


class FakeIdentity:
    app = object()

    def __init__(self, db):
        self.db = db
        self.allow_non_owner = False
        self.denied = False

    @property
    def _transactional(self):
        def decorator(fn):
            def wrapper(*args, **kwargs):
                transaction = args[0]
                with self.db.lock:
                    for _ in range(5):
                        transaction._actions.clear()
                        revision = self.db.revision
                        result = fn(*args, **kwargs)
                        if revision != self.db.revision:
                            continue
                        transaction.commit()
                        return result
                    raise IdentityError("동시 변경이 감지되었습니다.", 409, "CONCURRENCY_CONFLICT")
            return wrapper
        return decorator

    def _teacher_profile(self, uid):
        for snapshot in self.db.collection("teachers").stream():
            row = snapshot.to_dict()
            if row.get("uid") == uid and row.get("active") is True:
                return row
        raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")

    def authorize_teacher_class(self, uid, class_id, action="read", subject=None, roster=False):
        if self.denied:
            raise IdentityError("학급 또는 작업 권한을 확인해 주세요.", 403, "CLASS_ACCESS_DENIED")
        teacher_id = None
        for snapshot in self.db.collection("teachers").stream():
            row = snapshot.to_dict()
            if row.get("uid") == uid and row.get("active") is True:
                teacher_id = snapshot.id
                break
        if not teacher_id:
            raise IdentityError("교사 계정을 확인할 수 없습니다.", 403, "CLASS_ACCESS_DENIED")
        room_snapshot = self.db.collection("classes").document(class_id).get()
        room = room_snapshot.to_dict() if room_snapshot.exists else None
        if not room or room.get("active") is not True:
            raise IdentityError("학급 접근 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")
        if room.get("owner_id") != teacher_id and not self.allow_non_owner:
            raise IdentityError("학급 또는 작업 권한을 확인해 주세요.", 403, "CLASS_ACCESS_DENIED")
        return room

    def new_student_access_code(self, student_id):
        return "654321", {"code_salt": "salt-" + student_id[:8],
                          "code_hash": "hash-" + student_id[:8]}


TEACHER = {"id": "teacher-a", "role": "teacher"}
OTHER_TEACHER = {"id": "teacher-b", "role": "teacher"}


def seed(db):
    db.collection("teachers").document("teacher-a").set(
        {"uid": "uid-a", "active": True, "name": "합성 교사"})
    db.collection("teachers").document("teacher-b").set(
        {"uid": "uid-b", "active": True, "name": "다른 교사"})
    db.collection("classes").document("class-a").set(
        {"id": "class-a", "name": "합성 1반", "owner_id": "teacher-a", "active": True})
    db.collection("classes").document("class-b").set(
        {"id": "class-b", "name": "합성 2반", "owner_id": "teacher-b", "active": True})
    db.collection("students").document("student-1").set(
        {"uid": "student-1", "name": "김하늘", "active": True, "login": "s-existing"})
    db.collection("classMemberships").document("class-a__student-1").set({
        "class_id": "class-a", "student_id": "student-1", "active": True, "number": "1"})
    db.collection("students").document("student-other").set(
        {"uid": "student-other", "name": "다른반학생", "active": True})
    db.collection("classMemberships").document("class-b__student-other").set({
        "class_id": "class-b", "student_id": "student-other", "active": True, "number": "1"})


class RosterImportTests(unittest.TestCase):
    def setUp(self):
        self.db = MockFirestore()
        seed(self.db)
        self.identity = FakeIdentity(self.db)
        self.service = ClassroomDataService(self.identity)

    def payload(self, text, **extra):
        base = {"class_id": "class-a", "csv_text": text}
        base.update(extra)
        return base

    def test_preview_maps_alias_columns_and_apply_creates_student(self):
        preview = self.service.preview_roster_import(
            TEACHER, self.payload("성명,학번\n김바다,2\n"))

        self.assertEqual(preview["headers"], ["성명", "학번"])
        self.assertEqual(preview["mapping"], {"name": "성명", "number": "학번"})
        self.assertEqual(preview["total_rows"], 1)
        self.assertEqual(preview["new_rows"], 1)
        self.assertEqual(preview["error_rows"], 0)
        self.assertEqual(preview["conflict_rows"], 0)
        self.assertEqual(preview["preview_rows"][0]["name"], "김바다")
        self.assertTrue(preview["requires_confirmation"])
        self.assertTrue(preview["preview_digest"])

        result = self.service.apply_roster_import(
            TEACHER, self.payload("성명,학번\n김바다,2\n",
                                  confirm=True, preview_digest=preview["preview_digest"]))

        self.assertEqual(result["created_count"], 1)
        self.assertEqual(result["skipped_existing"], 0)
        self.assertEqual(len(result["credentials"]), 1)
        credential = result["credentials"][0]
        self.assertEqual(credential["number"], "2")
        self.assertEqual(credential["login"][:2], "s-")
        self.assertEqual(credential["code"], "654321")
        self.assertNotIn("name", credential)
        self.assertNotIn("김바다", json.dumps(result["credentials"], ensure_ascii=False))

        created = [snapshot.to_dict() for snapshot in self.db.collection("students").stream()
                   if snapshot.to_dict().get("name") == "김바다"]
        self.assertEqual(len(created), 1)
        student_id = created[0]["uid"]
        self.assertTrue(created[0]["active"])
        membership = self.db.collection("classMemberships").document(
            "class-a__" + student_id).get().to_dict()
        self.assertEqual(membership["number"], "2")
        self.assertTrue(membership["active"])

        audits = [snapshot.to_dict() for snapshot in self.db.collection("auditLogs").stream()]
        self.assertEqual(len(audits), 1)
        self.assertEqual(audits[0]["details"], {"created_count": 1})
        self.assertEqual(set(audits[0]),
                         {"actor_id", "action", "target_type", "target_id", "details", "created_at"})
        audit_text = json.dumps(audits[0], ensure_ascii=False, default=str)
        self.assertNotIn("김바다", audit_text)
        self.assertNotIn("654321", audit_text)

    def test_confirmation_and_digest_are_required(self):
        preview = self.service.preview_roster_import(
            TEACHER, self.payload("이름,번호\n김바다,2\n"))

        with self.assertRaises(IdentityError) as raised:
            self.service.apply_roster_import(
                TEACHER, self.payload("이름,번호\n김바다,2\n",
                                      preview_digest=preview["preview_digest"]))
        self.assertEqual(raised.exception.code, "IMPORT_CONFIRMATION_REQUIRED")

        with self.assertRaises(IdentityError) as raised:
            self.service.apply_roster_import(
                TEACHER, self.payload("이름,번호\n김바다,2\n", confirm=True))
        self.assertEqual(raised.exception.code, "IMPORT_PREVIEW_REQUIRED")

        with self.assertRaises(IdentityError) as raised:
            self.service.apply_roster_import(
                TEACHER, self.payload("이름,번호\n김바다,2\n", confirm=True,
                                      preview_digest="0" * 64))
        self.assertEqual(raised.exception.code, "IMPORT_PREVIEW_STALE")

    def test_digest_becomes_stale_after_roster_change(self):
        preview = self.service.preview_roster_import(
            TEACHER, self.payload("이름,번호\n김바다,2\n"))
        self.db.collection("students").document("student-new").set(
            {"uid": "student-new", "name": "새학생", "active": True})
        self.db.collection("classMemberships").document("class-a__student-new").set({
            "class_id": "class-a", "student_id": "student-new", "active": True, "number": "3"})

        with self.assertRaises(IdentityError) as raised:
            self.service.apply_roster_import(
                TEACHER, self.payload("이름,번호\n김바다,2\n", confirm=True,
                                      preview_digest=preview["preview_digest"]))
        self.assertEqual(raised.exception.code, "IMPORT_PREVIEW_STALE")

    def test_invalid_rows_block_apply_with_row_level_errors(self):
        preview = self.service.preview_roster_import(
            TEACHER, self.payload("이름,번호\n,2\n김바다,3\n"))

        self.assertEqual(preview["total_rows"], 2)
        self.assertEqual(preview["error_rows"], 1)
        self.assertEqual(preview["new_rows"], 1)
        error = preview["errors"][0]
        self.assertEqual(error["line"], 2)
        self.assertEqual(error["errors"][0]["field"], "name")
        self.assertEqual(error["errors"][0]["code"], "INVALID_NAME")

        with self.assertRaises(IdentityError) as raised:
            self.service.apply_roster_import(
                TEACHER, self.payload("이름,번호\n,2\n김바다,3\n", confirm=True,
                                      preview_digest=preview["preview_digest"]))
        self.assertEqual(raised.exception.code, "IMPORT_NEEDS_REVIEW")
        self.assertFalse(any(snapshot.to_dict().get("name") == "김바다"
                             for snapshot in self.db.collection("students").stream()))

    def test_duplicate_rows_inside_file_are_reported(self):
        preview = self.service.preview_roster_import(
            TEACHER, self.payload("이름,번호\n새학생,9\n새학생,9\n"))

        self.assertEqual(preview["duplicate_rows"], 1)
        self.assertEqual(preview["error_rows"], 1)
        self.assertEqual(preview["new_rows"], 1)
        second = preview["errors"][0]
        self.assertEqual(second["line"], 3)
        self.assertIn("DUPLICATE_IN_FILE",
                      [error["code"] for error in second["errors"]])

        with self.assertRaises(IdentityError) as raised:
            self.service.apply_roster_import(
                TEACHER, self.payload("이름,번호\n새학생,9\n새학생,9\n", confirm=True,
                                      preview_digest=preview["preview_digest"]))
        self.assertEqual(raised.exception.code, "IMPORT_NEEDS_REVIEW")

    def test_existing_students_are_skipped_and_conflicts_block_apply(self):
        preview = self.service.preview_roster_import(
            TEACHER, self.payload("이름,번호\n김하늘,1\n김바다,2\n"))
        self.assertEqual(preview["existing_rows"], 1)
        self.assertEqual(preview["new_rows"], 1)
        self.assertEqual(preview["conflict_rows"], 0)
        self.assertEqual(preview["preview_rows"][0]["status"], "existing")
        self.assertEqual(preview["preview_rows"][1]["status"], "new")

        conflict = self.service.preview_roster_import(
            TEACHER, self.payload("이름,번호\n김하늘,7\n"))
        self.assertEqual(conflict["conflict_rows"], 1)
        self.assertEqual(conflict["preview_rows"][0]["status"], "conflict")
        self.assertEqual(conflict["errors"][0]["errors"][0]["code"], "NUMBER_CONFLICT")

        number_conflict = self.service.preview_roster_import(
            TEACHER, self.payload("이름,번호\n다른학생,1\n"))
        self.assertEqual(number_conflict["conflict_rows"], 1)

        with self.assertRaises(IdentityError) as raised:
            self.service.apply_roster_import(
                TEACHER, self.payload("이름,번호\n김하늘,7\n", confirm=True,
                                      preview_digest=conflict["preview_digest"]))
        self.assertEqual(raised.exception.code, "IMPORT_NEEDS_REVIEW")

    def test_ambiguous_existing_name_is_a_conflict(self):
        self.db.collection("students").document("student-2").set(
            {"uid": "student-2", "name": "김하늘", "active": True})
        self.db.collection("classMemberships").document("class-a__student-2").set({
            "class_id": "class-a", "student_id": "student-2", "active": True, "number": "2"})

        preview = self.service.preview_roster_import(
            TEACHER, self.payload("이름,번호\n김하늘,3\n"))
        self.assertEqual(preview["conflict_rows"], 1)
        self.assertEqual(preview["errors"][0]["errors"][0]["code"], "AMBIGUOUS_NAME")

    def test_permission_and_ownership_are_checked_server_side(self):
        csv_text = "이름,번호\n김바다,2\n"
        with self.assertRaises(IdentityError) as raised:
            self.service.preview_roster_import(OTHER_TEACHER, self.payload(csv_text))
        self.assertEqual(raised.exception.code, "CLASS_ACCESS_DENIED")

        with self.assertRaises(IdentityError) as raised:
            self.service.preview_roster_import({"id": "student-1", "role": "student"},
                                               self.payload(csv_text))
        self.assertEqual(raised.exception.code, "CLASS_ACCESS_DENIED")

        self.identity.allow_non_owner = True
        with self.assertRaises(IdentityError) as raised:
            self.service.preview_roster_import(OTHER_TEACHER, self.payload(csv_text))
        self.assertEqual(raised.exception.code, "ROSTER_OWNER_REQUIRED")

        preview = self.service.preview_roster_import(TEACHER, self.payload(csv_text))
        with self.assertRaises(IdentityError) as raised:
            self.service.apply_roster_import(
                OTHER_TEACHER, self.payload(csv_text, confirm=True,
                                            preview_digest=preview["preview_digest"]))
        self.assertEqual(raised.exception.code, "ROSTER_OWNER_REQUIRED")

    def test_header_mapping_errors_are_reported_before_apply(self):
        with self.assertRaises(IdentityError) as raised:
            self.service.preview_roster_import(
                TEACHER, self.payload("성명,학번\n김바다,2\n",
                                      mapping={"name": "없는열"}))
        self.assertEqual(raised.exception.code, "UNKNOWN_COLUMN")

        with self.assertRaises(IdentityError) as raised:
            self.service.preview_roster_import(
                TEACHER, self.payload("학번,반\n2,3\n"))
        self.assertEqual(raised.exception.code, "NAME_COLUMN_REQUIRED")

        with self.assertRaises(IdentityError) as raised:
            self.service.preview_roster_import(
                TEACHER, self.payload("이름,이름,번호\n김바다,김바다,2\n",
                                      mapping={"name": "이름"}))
        self.assertEqual(raised.exception.code, "DUPLICATE_HEADER")

    def test_binary_and_nul_bytes_are_rejected(self):
        with self.assertRaises(IdentityError) as raised:
            self.service.preview_roster_import(
                TEACHER, self.payload("이름,번호\n김바다,\x00\n"))
        self.assertEqual(raised.exception.code, "INVALID_CSV")

    def test_trailing_empty_column_does_not_hide_name(self):
        preview = self.service.preview_roster_import(
            TEACHER, self.payload("이름,번호\n김바다,2,\n"))
        self.assertEqual(preview["new_rows"], 1)
        self.assertEqual(preview["error_rows"], 0)

    def test_number_text_does_not_collide_with_same_student_name(self):
        preview = self.service.preview_roster_import(
            TEACHER, self.payload("이름,번호\n가나다,김하늘\n김하늘,\n"))
        self.assertEqual(preview["total_rows"], 2)
        self.assertEqual(preview["duplicate_rows"], 0)
        self.assertEqual(preview["error_rows"], 0)

    def test_import_row_limit_is_enforced_before_any_write(self):
        lines = ["이름,번호"] + [f"학생{i},{i}" for i in range(1, 102)]
        with self.assertRaises(IdentityError) as raised:
            self.service.preview_roster_import(TEACHER, self.payload("\n".join(lines) + "\n"))
        self.assertEqual(raised.exception.code, "IMPORT_TOO_MANY_ROWS")


class ClientCsvEncodingTests(unittest.TestCase):
    def test_client_decodes_csv_as_strict_utf8_before_any_request(self):
        source = (ROOT / "학생용_프로그램" / "essay.js").read_text(encoding="utf-8")
        self.assertIn("new TextDecoder('utf-8',{fatal:true})", source)
        self.assertIn("new TextDecoder('euc-kr',{fatal:true})", source)
        # dashboard(parent) lives in essay-dashboard.js, loaded right after essay.js (plan 5-3).
        dashboard = (ROOT / "학생용_프로그램" / "essay-dashboard.js").read_text(encoding="utf-8")
        # weeklyCalendarView(parent) lives in essay-weekly-calendar.js, loaded after essay.js (plan 5-3).
        weekly_calendar = (ROOT / "학생용_프로그램" / "essay-weekly-calendar.js").read_text(encoding="utf-8")
        # problemView(parent) lives in essay-problem.js, loaded after essay.js (plan 5-3).
        problem_screen = (ROOT / "학생용_프로그램" / "essay-problem.js").read_text(encoding="utf-8")
        # openAIAuthoringModal(...) lives in essay-ai-authoring.js, loaded after essay.js (plan 5-3).
        ai_authoring_screen = (ROOT / "학생용_프로그램" / "essay-ai-authoring.js").read_text(encoding="utf-8")
        # studentAnswer(parent, id, options) lives in essay-student-answer.js, loaded after essay.js (plan 5-3).
        student_answer_screen = (ROOT / "학생용_프로그램" / "essay-student-answer.js").read_text(encoding="utf-8")
        # studentHome(parent) lives in essay-student-home.js, loaded after essay.js (plan 5-3).
        student_home_screen = (ROOT / "학생용_프로그램" / "essay-student-home.js").read_text(encoding="utf-8")
        # studentCoursesView(parent) lives in essay-student-courses.js, loaded after essay.js (plan 5-3).
        student_courses_screen = (ROOT / "학생용_프로그램" / "essay-student-courses.js").read_text(encoding="utf-8")
        self.assertNotIn("await selected.text()", source + dashboard + weekly_calendar + problem_screen + ai_authoring_screen + student_answer_screen + student_home_screen + student_courses_screen)

        start = source.index("fileInput.onchange=async()=>{")
        end = source.index("const box=card(parent,'학생 목록')", start)
        handler = source[start:end]
        self.assertIn("resetPreview();csvText='';fileInput.value='';", handler)
        # UTF-8 (fatal) first, EUC-KR (fatal) only after it fails; the file is
        # rejected only when both fail, and that path returns before headers/preview.
        self.assertLess(handler.index("new TextDecoder('utf-8'"), handler.index("new TextDecoder('euc-kr'"))
        self.assertIn("한글(EUC-KR) 파일로 읽었습니다.", handler)
        self.assertIn("엑셀에서 'CSV UTF-8'로 다시 저장해 보세요.", handler)
        self.assertNotIn("지원하지 않습니다", handler)
        euckr_at = handler.index("new TextDecoder('euc-kr'")
        inner_catch_at = handler.index("catch{", euckr_at)
        return_at = handler.index("return;", inner_catch_at)
        self.assertLess(return_at, handler.index("const headers="))
        self.assertIn("resetPreview();csvText='';fileInput.value='';", handler[inner_catch_at:return_at])
        self.assertNotIn("roster-import-preview", handler[euckr_at:return_at])
        self.assertNotIn("roster-import-apply", handler[euckr_at:return_at])


class ExportPermissionTests(unittest.TestCase):
    def test_export_requires_export_action_and_roster_scope(self):
        calls = []

        class FakeIdentity:
            def authorize_teacher_class(self, uid, class_id, action="read",
                                        subject=None, roster=False):
                calls.append((uid, class_id, action, roster))
                if action != "export":
                    raise IdentityError("내보내기 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")
                return {"id": class_id, "owner_id": "teacher-a"}

        class FakeExport(EvaluationExportsMixin):
            def __init__(self):
                self.identity = FakeIdentity()
                self.db = MockFirestore()
                self.assessment = None

            def _teacher(self, actor):
                if actor.get("role") != "teacher":
                    raise IdentityError("교사 권한이 필요합니다.", 403, "TEACHER_REQUIRED")
                return actor["id"]

            def _teacher_uid(self, actor):
                return "uid-a"

        export = FakeExport()
        result = export.export_csv(TEACHER, "class-a")
        self.assertEqual(calls, [("uid-a", "class-a", "export", True)])
        self.assertTrue(result.lstrip("\N{BYTE ORDER MARK}").startswith("과제명"))
        self.assertFalse(hasattr(export, "preview_education_office_csv"))


if __name__ == "__main__":
    unittest.main()
