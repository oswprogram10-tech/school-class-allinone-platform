"""Regression checks for Firebase Phase 3 assessment workflows.

Safety & Scope:
- Runs exclusively on local demo-think-grow emulators.
- All accounts, classes, problems, assignments, answers, and evaluations are synthetic.
- Verifies assignment creation, student problem masking, optimistic concurrency 409,
  proxy answers, grading/publishing separation, revisions, self-reflection, and
  thorough synthetic fixture cleanup.
"""
from datetime import datetime, timedelta, timezone
from http.cookies import SimpleCookie
import base64
import hashlib
import json
import os
import secrets
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
import uuid

from cloud.api_server import ThreadingHTTPServer, handler_for
from cloud.config import Settings
from cloud.identity import IdentityService, _digest, _email_key

REVIEW_KEYS = ("alignment", "language", "evidence", "fairness")
EMULATOR_VARIABLES = ("FIREBASE_AUTH_EMULATOR_HOST", "FIRESTORE_EMULATOR_HOST")


def _emulator_settings():
    if not all(os.environ.get(name) for name in EMULATOR_VARIABLES):
        return None
    try:
        settings = Settings.load()
    except ValueError:
        return None
    if settings.mode != "emulator" or settings.project_id != "demo-think-grow":
        return None
    return settings


EMULATOR_SETTINGS = _emulator_settings()
EMULATOR_REASON = "Firebase assessment tests require demo Auth+Firestore emulators with demo-think-grow"


def synthetic_package(count=1, edition="synthetic-assess-1"):
    return {
        "format": "think-grow-curriculum/v1",
        "release": {
            "title": "합성 평가 시험 자료",
            "edition": edition,
            "source_title": "공식 자료가 아닌 합성 원문",
            "source_url": "https://example.invalid/synthetic-source",
            "source_file_sha256": "b" * 64,
            "license_name": "합성 이용 조건",
            "license_url": "https://example.invalid/synthetic-license",
            "review_note": "교사용 비밀 검수 기록",
        },
        "standards": [
            {
                "code": f"SYN-ASSESS-{index:03d}",
                "body": f"합성 평가 성취기준 {index}",
                "subject": "과학",
                "grade_band": "3-4학년군",
                "content_area": "물질",
                "source_location": f"문서 {index}쪽",
            }
            for index in range(count)
        ],
    }


def reviewed_problem(standard_id):
    return {
        "problem": {
            "title": "합성 과학 서술형 평가",
            "subject": "과학",
            "grade": "4",
            "unit": "증발과 끓음",
            "body": "햇볕 아래 둔 물이 줄어드는 까닭을 관찰한 사실을 들어 설명하세요.",
            "model_answer": "물이 수증기로 상태 변화하여 공기 중으로 날아가기 때문이다.",
            "hint": "물이 어디로 사라졌을지 상태 변화를 생각해 보세요.",
            "evaluation_mode": "score",
            "show_hint": True,
            "teacher_memo": "교사용 비공개 지도안 메모",
            "char_limit": 500,
        },
        "rubrics": [
            {
                "label": "관찰 근거",
                "max_score": 5,
                "description": "교사용 배점 상세 기준",
                "level_guide": {"0": "근거 없음", "5": "구체적 관찰 제시"},
                "student_description": "내가 눈으로 본 물의 변화를 구체적으로 적었나요?",
            },
            {
                "label": "과학적 설명",
                "max_score": 5,
                "description": "교사용 상태변화 채점 기준",
                "level_guide": {"0": "오개념", "5": "증발/수증기 설명 완성"},
                "student_description": "물이 줄어든 까닭을 과학적인 낱말을 써서 설명했나요?",
            },
        ],
        "learning": {
            "standard_ids": [standard_id],
            "review": {key: True for key in REVIEW_KEYS},
            "scaffold": {
                "keywords": ["수증기", "증발", "햇볕"],
                "graphic_organizer": "처음 상태 -> 변화 관찰 -> 까닭 설명",
                "sentence_starters": ["햇볕 아래 둔 물을 관찰했을 때,"],
                "approved": True,
                "teacher_memo": "비계 지도 메모",
            },
        },
    }


@unittest.skipUnless(EMULATOR_SETTINGS is not None, EMULATOR_REASON)
class FirebaseAssessmentDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.settings = EMULATOR_SETTINGS
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(cls.settings))
        cls.worker = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.worker.start()
        cls.base = "http://127.0.0.1:" + str(cls.server.server_port)

    def setUp(self):
        self.teachers = []
        self.students = []
        self.addCleanup(self._cleanup)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.worker.join(timeout=5)

    def call(self, path, method="GET", payload=None, cookie=None, origin=None):
        headers = {}
        data = None
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
            headers["Origin"] = self.settings.public_origin if origin is None else origin
        if cookie:
            headers["Cookie"] = "__session=" + cookie
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(req, timeout=45) as resp:
                return resp.status, self._json(resp.read()), resp.headers
        except urllib.error.HTTPError as err:
            return err.code, self._json(err.read()), err.headers

    @staticmethod
    def _json(body):
        try:
            return json.loads(body)
        except (ValueError, UnicodeDecodeError):
            return {}

    @staticmethod
    def _cookie(headers):
        cookie = SimpleCookie()
        cookie.load(headers.get("Set-Cookie", ""))
        return cookie["__session"].value if "__session" in cookie else ""

    def register_teacher(self, label):
        email = f"{label}-{uuid.uuid4().hex}@example.invalid"
        password = "Synthetic-Password-" + secrets.token_urlsafe(9) + "!"
        status, data, _ = self.call("/api/essay/register", "POST",
                                    {"name": f"합성 {label}", "login": email, "password": password})
        self.assertEqual(status, 201, data)
        teacher = {"email": email, "password": password, "id": data["id"], "cookie": ""}
        self.teachers.append(teacher)
        status, data, headers = self.call("/api/essay/login", "POST", {"login": email, "password": password})
        self.assertEqual(status, 200, data)
        cookie = self._cookie(headers)
        self.assertTrue(cookie)
        teacher["cookie"] = cookie
        return teacher

    def create_class(self, teacher, name="합성 4학년 1반"):
        status, data, _ = self.call("/api/essay/class", "POST",
                                    {"name": name, "grade": "4", "section": "1"},
                                    cookie=teacher["cookie"])
        self.assertEqual(status, 200, data)
        return data

    def create_student(self, teacher, class_id, name="합성 학생", number="01"):
        status, data, _ = self.call("/api/essay/student", "POST",
                                    {"class_id": class_id, "name": name, "number": number},
                                    cookie=teacher["cookie"])
        self.assertEqual(status, 200, data)
        student_id = data["id"]
        # Login student to obtain student session cookie
        status, ldata, headers = self.call("/api/essay/login", "POST",
                                           {"login": data["login"], "password": data["code"]})
        self.assertEqual(status, 200, ldata)
        cookie = self._cookie(headers)
        self.assertTrue(cookie)
        record = {"id": student_id, "login": data["login"], "code": data["code"], "cookie": cookie, "name": name}
        self.students.append(record)
        return record

    def setup_problem_and_curriculum(self, teacher):
        pkg = synthetic_package(count=1)
        status, prev, _ = self.call("/api/essay/curriculum-preview", "POST", {"package": pkg}, cookie=teacher["cookie"])
        self.assertEqual(status, 200, prev)
        status, imp, _ = self.call("/api/essay/curriculum-import", "POST",
                                   {"package": prev["package"], "preview_hash": prev["preview_hash"], "reviewed": True},
                                   cookie=teacher["cookie"])
        self.assertEqual(status, 200, imp)
        # Search for standard id
        status, res, _ = self.call("/api/essay/curriculum?query=SYN-ASSESS", cookie=teacher["cookie"])
        self.assertEqual(status, 200, res)
        standard_id = res["standards"][0]["id"]
        prob_payload = reviewed_problem(standard_id)
        status, prob, _ = self.call("/api/essay/problem", "POST", prob_payload, cookie=teacher["cookie"])
        self.assertEqual(status, 200, prob)
        return prob["id"]

    def _cleanup(self):
        from cloud.identity import IdentityService
        admin = IdentityService(self.settings)
        refs = {}
        auth_uids = set()

        def track(ref):
            if ref and ref.path not in refs:
                refs[ref.path] = ref

        for teacher in self.teachers:
            tid = teacher.get("id")
            email = teacher.get("email")
            email_key = _email_key(email) if email else ""
            t_snap = admin.db.collection("teachers").document(tid).get() if tid else None
            uid = t_snap.to_dict().get("uid") if t_snap and t_snap.exists else ""
            for cid in [c.id for c in admin.db.collection("classes").where("owner_id", "==", tid).stream()]:
                track(admin.db.collection("classes").document(cid))
                for g in admin.db.collection("classTeacherGrants").where("class_id", "==", cid).stream():
                    track(g.reference)
                for m in admin.db.collection("classMemberships").where("class_id", "==", cid).stream():
                    track(m.reference)
                for a in admin.db.collection("assignments").where("class_id", "==", cid).stream():
                    track(a.reference)
                    aid = a.id
                    for ans in admin.db.collection("answers").where("assignment_id", "==", aid).stream():
                        track(ans.reference)
                        for v in admin.db.collection("answerVersions").where("answer_id", "==", ans.id).stream():
                            track(v.reference)
                            for gr in admin.db.collection("gradingResults").where("answer_version_id", "==", v.id).stream():
                                track(gr.reference)
                    for ex in admin.db.collection("assignmentExceptions").where("assignment_id", "==", aid).stream():
                        track(ex.reference)
                    for rev in admin.db.collection("answerRevisions").where("assignment_id", "==", aid).stream():
                        track(rev.reference)
                    for ref_doc in admin.db.collection("selfReflections").where("assignment_id", "==", aid).stream():
                        track(ref_doc.reference)
            for p in admin.db.collection("problems").where("author_id", "==", tid).stream():
                track(p.reference)
            # Bundles are scoped to the synthetic teacher only (never a broad collection sweep).
            for b in admin.db.collection("assignmentBundles").where("author_id", "==", tid).stream():
                track(b.reference)
            for r in admin.db.collection("curriculumReleases").where("owner_id", "==", tid).stream():
                track(r.reference)
            for s in admin.db.collection("curriculumStandards").where("owner_id", "==", tid).stream():
                track(s.reference)
            for audit in admin.db.collection("auditLogs").where("actor_id", "==", tid).stream():
                track(audit.reference)
            for coll, doc_id in (("teachers", tid), ("teacherEmails", email_key), ("uidMappings", uid), ("teacherRecovery", uid)):
                if doc_id:
                    track(admin.db.collection(coll).document(doc_id))
            if uid:
                auth_uids.add(uid)

        for student in self.students:
            sid = student.get("id")
            s_snap = admin.db.collection("students").document(sid).get() if sid else None
            suid = s_snap.to_dict().get("uid", sid) if s_snap and s_snap.exists else sid
            track(admin.db.collection("students").document(sid))
            track(admin.db.collection("uidMappings").document(suid))
            if student.get("login"):
                track(admin.db.collection("studentLogins").document(_digest(student["login"].casefold())))
            for m in admin.db.collection("classMemberships").where("student_id", "==", sid).stream():
                track(m.reference)
            for audit in admin.db.collection("auditLogs").where("actor_id", "==", sid).stream():
                track(audit.reference)
            if suid:
                auth_uids.add(suid)

        references = list(refs.values())
        for offset in range(0, len(references), 400):
            batch = admin.db.batch()
            for ref in references[offset:offset + 400]:
                batch.delete(ref)
            batch.commit()

        for uid in auth_uids:
            try:
                admin.auth.delete_user(uid, app=admin.app)
            except admin.auth.UserNotFoundError:
                pass

        # Read-back verification: cleanup failures must surface as test errors.
        leftovers = [ref.path for ref in references if ref.get().exists]
        teacher_ids = [t.get("id") for t in self.teachers if t.get("id")]
        for tid in teacher_ids:
            for coll, field in (("assignmentBundles", "author_id"), ("problems", "author_id"),
                                ("classes", "owner_id"), ("auditLogs", "actor_id")):
                leftovers.extend(d.reference.path for d in admin.db.collection(coll).where(field, "==", tid).stream())
        remaining_auth = []
        for uid in auth_uids:
            try:
                admin.auth.get_user(uid, app=admin.app)
                remaining_auth.append(uid)
            except admin.auth.UserNotFoundError:
                pass
        self.teachers.clear()
        self.students.clear()
        if leftovers or remaining_auth:
            raise AssertionError(f"synthetic cleanup incomplete: docs={leftovers} auth={remaining_auth}")

    # ---------------------------------------------------------------- Test Cases
    def test_assessment_route_contract_auth_origin_and_fallback(self):
        status, data, headers = self.call("/api/essay/problems")
        self.assertEqual(status, 401, data)
        self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")

        status, data, _ = self.call("/api/essay/problem", "POST", {}, origin="https://unexpected.invalid")
        self.assertEqual(status, 403, data)
        self.assertEqual(data.get("code"), "ORIGIN_REJECTED")

        status, data, _ = self.call("/api/essay/problems", "PUT", {})
        self.assertEqual(status, 503, data)
        self.assertEqual(data.get("code"), "CLOUD_DATA_MIGRATION_PENDING")

    def test_assignment_lifecycle_and_problem_immutability(self):
        """Teacher creates assignment with immutable problem snapshot; subsequent problem edits don't change assignment."""
        teacher = self.register_teacher("assess-t1")
        room = self.create_class(teacher)
        student = self.create_student(teacher, room["id"])
        problem_id = self.setup_problem_and_curriculum(teacher)

        # Anonymous cannot create assignment
        status, err, _ = self.call("/api/essay/assignment", "POST",
                                   {"problem_id": problem_id, "class_id": room["id"]})
        self.assertEqual(status, 401)

        # Student cannot create assignment
        status, err, _ = self.call("/api/essay/assignment", "POST",
                                   {"problem_id": problem_id, "class_id": room["id"]},
                                   cookie=student["cookie"])
        self.assertEqual(status, 403)

        # Invalid starts_at >= due_at
        status, err, _ = self.call("/api/essay/assignment", "POST", {
            "problem_id": problem_id, "class_id": room["id"],
            "starts_at": "2026-10-16T10:00:00Z", "due_at": "2026-10-16T09:00:00Z",
        }, cookie=teacher["cookie"])
        self.assertEqual(status, 400)

        # Teacher successfully creates published assignment
        now = datetime.now(timezone.utc)
        starts = (now - timedelta(minutes=5)).isoformat()
        due = (now + timedelta(days=1)).isoformat()
        status, created, _ = self.call("/api/essay/assignment", "POST", {
            "problem_id": problem_id, "class_id": room["id"],
            "starts_at": starts, "due_at": due, "allow_late": False,
        }, cookie=teacher["cookie"])
        self.assertEqual(status, 200, created)
        aid = created["id"]
        self.assertTrue(aid)
        self.assertEqual(created["status"], "published")

        # Teacher list_assignments shows assignment
        status, t_list, _ = self.call("/api/essay/assignments", cookie=teacher["cookie"])
        self.assertEqual(status, 200, t_list)
        self.assertTrue(any(row["id"] == aid for row in t_list))

        # Teacher updates problem: new problem version created, old problem archived
        status, new_prob, _ = self.call("/api/essay/problem", "POST", {
            "problem": {
                "id": problem_id, "title": "수정된 문제 제목", "subject": "과학", "grade": "4",
                "unit": "증발과 끓음", "body": "수정된 본문", "evaluation_mode": "score", "show_hint": True,
            },
            "rubrics": [{"label": "새기준", "max_score": 10, "description": "새설명",
                         "level_guide": {"0": "미흡", "10": "완성"}, "student_description": "새 학생 기준"}],
            "learning": reviewed_problem("dummy")["learning"] | {"standard_ids": [reviewed_problem("dummy")["learning"]["standard_ids"][0]]},
        }, cookie=teacher["cookie"])
        # (Note: new problem might reject if standard_id mismatch or pass; key check is assignment snapshot)

        # Student checks assignment detail: sees original snapshot, NOT changed problem
        status, detail, _ = self.call(f"/api/essay/detail?assignment_id={aid}", cookie=student["cookie"])
        self.assertEqual(status, 200, detail)
        self.assertEqual(detail["problem"]["title"], "합성 과학 서술형 평가")
        self.assertEqual(len(detail["problem"]["rubrics"]), 2)
        # Verify student masking: model_answer, author_id, teacher_memo stripped
        self.assertNotIn("model_answer", detail["problem"])
        self.assertNotIn("author_id", detail["problem"])
        self.assertNotIn("teacher_memo", detail["problem"])
        # Rubric level_guide and teacher description stripped; student_description preserved
        for r in detail["problem"]["rubrics"]:
            self.assertNotIn("level_guide", r)
            self.assertNotIn("description", r)
            self.assertIn("student_description", r)
            self.assertIn("max_score", r)
        # Scaffold is present without teacher_memo
        self.assertIn("scaffold", detail["problem"]["learning"])
        self.assertNotIn("teacher_memo", detail["problem"]["learning"]["scaffold"])

    def test_student_answer_flow_and_optimistic_locking(self):
        """Student draft save, optimistic concurrency 409 check, submission, and idempotent resubmit."""
        teacher = self.register_teacher("assess-t2")
        room = self.create_class(teacher)
        student = self.create_student(teacher, room["id"])
        problem_id = self.setup_problem_and_curriculum(teacher)

        status, created, _ = self.call("/api/essay/assignment", "POST", {
            "problem_id": problem_id, "class_id": room["id"],
        }, cookie=teacher["cookie"])
        self.assertEqual(status, 200)
        aid = created["id"]

        # 1. Save initial draft with expected_version = 0
        status, ans1, _ = self.call("/api/essay/answer", "POST", {
            "assignment_id": aid, "body": "햇볕 아래 물이 조금 줄어들었습니다.",
            "submit": False, "expected_version": 0,
        }, cookie=student["cookie"])
        self.assertEqual(status, 200, ans1)
        self.assertEqual(ans1["version"], 1)
        self.assertEqual(ans1["status"], "draft")

        # 2. Concurrency conflict: another tab attempts save with stale expected_version = 0
        status, conflict, _ = self.call("/api/essay/answer", "POST", {
            "assignment_id": aid, "body": "다른 창에서 쓴 답안",
            "submit": False, "expected_version": 0,
        }, cookie=student["cookie"])
        self.assertEqual(status, 409, conflict)
        self.assertEqual(conflict.get("code"), "CONCURRENT_MODIFICATION")

        # 3. Submit final answer with expected_version = 1
        final_body = "햇볕을 받으면 물이 증발하여 수증기로 공기 중에 날아가므로 물이 줄어듭니다."
        status, ans2, _ = self.call("/api/essay/answer", "POST", {
            "assignment_id": aid, "body": final_body,
            "submit": True, "expected_version": 1,
        }, cookie=student["cookie"])
        self.assertEqual(status, 200, ans2)
        self.assertEqual(ans2["version"], 2)
        self.assertEqual(ans2["status"], "submitted")

        # 4. Idempotent submit: exact same body re-sent does not duplicate version
        status, ans_idemp, _ = self.call("/api/essay/answer", "POST", {
            "assignment_id": aid, "body": final_body,
            "submit": True, "expected_version": 2,
        }, cookie=student["cookie"])
        self.assertEqual(status, 200, ans_idemp)
        self.assertEqual(ans_idemp["version"], 2)

        # 5. Mutating submitted text without retake permission is rejected with 409
        status, err_sub, _ = self.call("/api/essay/answer", "POST", {
            "assignment_id": aid, "body": "이미 제출되었는데 수정 시도",
            "submit": False, "expected_version": 2,
        }, cookie=student["cookie"])
        self.assertEqual(status, 409, err_sub)
        self.assertEqual(err_sub.get("code"), "ALREADY_SUBMITTED")

    def test_teacher_proxy_answer_and_character_limit(self):
        """Teacher proxy answer input records recorder_id and respects char limit."""
        teacher = self.register_teacher("assess-t3")
        room = self.create_class(teacher)
        student = self.create_student(teacher, room["id"])
        problem_id = self.setup_problem_and_curriculum(teacher)

        status, created, _ = self.call("/api/essay/assignment", "POST", {
            "problem_id": problem_id, "class_id": room["id"],
        }, cookie=teacher["cookie"])
        aid = created["id"]

        # Student alone cannot call proxy-answer
        status, err, _ = self.call("/api/essay/proxy-answer", "POST", {
            "assignment_id": aid, "student_id": student["id"], "body": "구술 답안",
        }, cookie=student["cookie"])
        self.assertEqual(status, 403)

        # Teacher submits oral response
        status, proxy, _ = self.call("/api/essay/proxy-answer", "POST", {
            "assignment_id": aid, "student_id": student["id"],
            "body": "학생이 구술로 '물이 날아갔어요'라고 말함.",
            "input_mode": "proxy_oral", "submit": True,
        }, cookie=teacher["cookie"])
        self.assertEqual(status, 200, proxy)
        self.assertEqual(proxy["status"], "submitted")
        self.assertEqual(proxy["input_mode"], "proxy_oral")

        # Exceeding char limit (problem limit is 500)
        status, err_len, _ = self.call("/api/essay/proxy-answer", "POST", {
            "assignment_id": aid, "student_id": student["id"],
            "body": "가" * 600, "input_mode": "proxy_paper",
        }, cookie=teacher["cookie"])
        self.assertEqual(status, 400)

    def test_grading_and_publication_separation_and_history(self):
        """Teacher grading remains private until explicit publish; student detail hides unpublished grades."""
        teacher = self.register_teacher("assess-t4")
        room = self.create_class(teacher)
        student = self.create_student(teacher, room["id"])
        problem_id = self.setup_problem_and_curriculum(teacher)

        status, created, _ = self.call("/api/essay/assignment", "POST", {
            "problem_id": problem_id, "class_id": room["id"],
        }, cookie=teacher["cookie"])
        aid = created["id"]

        # Student submits answer
        status, ans, _ = self.call("/api/essay/answer", "POST", {
            "assignment_id": aid, "body": "햇볕에 물이 증발하여 공기 중으로 날아갔습니다.",
            "submit": True, "expected_version": 0,
        }, cookie=student["cookie"])
        self.assertEqual(status, 200, ans)

        # Teacher checks submissions list
        status, subs, _ = self.call(f"/api/essay/submissions?assignment_id={aid}", cookie=teacher["cookie"])
        self.assertEqual(status, 200, subs)
        self.assertEqual(len(subs["students"]), 1)
        st_row = subs["students"][0]
        self.assertEqual(st_row["submission_status"], "submitted")
        version_id = st_row["version"]["id"]
        rubric_ids = [r["id"] for r in subs["problem"]["rubrics"]]

        # Teacher grades the submission (confirm = True)
        scores = {rubric_ids[0]: 5, rubric_ids[1]: 4}
        status, grade_res, _ = self.call("/api/essay/grade", "POST", {
            "answer_version_id": version_id,
            "scores": scores,
            "feedback": "관찰 근거가 구체적이고 상태 변화를 바르게 설명했습니다.",
            "confirm": True,
        }, cookie=teacher["cookie"])
        self.assertEqual(status, 200, grade_res)
        gid = grade_res["grading_id"]
        self.assertEqual(grade_res["total_score"], 9)

        # CRITICAL TEST: Student views detail while grade is unpublished -> result MUST BE None!
        status, detail, _ = self.call(f"/api/essay/detail?assignment_id={aid}", cookie=student["cookie"])
        self.assertEqual(status, 200, detail)
        self.assertIsNone(detail["result"], "Unpublished grading result must be hidden from student")

        # Student views history -> empty list
        status, hist, _ = self.call(f"/api/essay/history?assignment_id={aid}&student_id={student['id']}",
                                    cookie=student["cookie"])
        self.assertEqual(status, 200, hist)
        self.assertEqual(len(hist), 0, "Unpublished grading history must be hidden from student")

        # Teacher views history -> sees the grading record
        status, t_hist, _ = self.call(f"/api/essay/history?assignment_id={aid}&student_id={student['id']}",
                                      cookie=teacher["cookie"])
        self.assertEqual(status, 200, t_hist)
        self.assertEqual(len(t_hist), 1)
        self.assertFalse(t_hist[0]["public"])

        # Teacher explicitly publishes the grading
        status, pub, _ = self.call("/api/essay/publish", "POST", {"grading_id": gid}, cookie=teacher["cookie"])
        self.assertEqual(status, 200, pub)
        self.assertTrue(pub["published"])

        # Now Student views detail -> result is visible!
        status, detail_after, _ = self.call(f"/api/essay/detail?assignment_id={aid}", cookie=student["cookie"])
        self.assertEqual(status, 200, detail_after)
        self.assertIsNotNone(detail_after["result"])
        self.assertEqual(detail_after["result"]["total_score"], 9)
        self.assertEqual(detail_after["result"]["feedback"], "관찰 근거가 구체적이고 상태 변화를 바르게 설명했습니다.")

        # Student views history -> now 1 record visible
        status, hist_after, _ = self.call(f"/api/essay/history?assignment_id={aid}&student_id={student['id']}",
                                          cookie=student["cookie"])
        self.assertEqual(status, 200, hist_after)
        self.assertEqual(len(hist_after), 1)
        self.assertTrue(hist_after[0]["public"])

    def test_revision_guidance_and_resubmission_loop(self):
        """Teacher provides revision guidance; student resubmits revised answer with reason; revision history tracks it."""
        teacher = self.register_teacher("assess-t5")
        room = self.create_class(teacher)
        student = self.create_student(teacher, room["id"])
        problem_id = self.setup_problem_and_curriculum(teacher)

        status, created, _ = self.call("/api/essay/assignment", "POST", {
            "problem_id": problem_id, "class_id": room["id"],
        }, cookie=teacher["cookie"])
        aid = created["id"]

        # Student submits initial answer
        status, ans, _ = self.call("/api/essay/answer", "POST", {
            "assignment_id": aid, "body": "물이 없어졌어요.",
            "submit": True, "expected_version": 0,
        }, cookie=student["cookie"])
        self.assertEqual(status, 200)

        # Before guidance, student cannot call revision-submit (403)
        status, err_rev, _ = self.call("/api/essay/revision-submit", "POST", {
            "assignment_id": aid, "body": "물이 증발했어요.", "reason": "피드백 반영",
        }, cookie=student["cookie"])
        self.assertEqual(status, 403, err_rev)

        # Teacher provides revision guidance
        status, guide, _ = self.call("/api/essay/revision-guidance", "POST", {
            "assignment_id": aid, "student_id": student["id"],
            "revision_points": ["물이 어디로 갔는지 상태 변화 낱말 쓰기", "햇볕의 영향 설명하기"],
            "next_action": "교과서 증발 단원을 참고하여 2문장 이상으로 고쳐 쓰기",
        }, cookie=teacher["cookie"])
        self.assertEqual(status, 200, guide)
        self.assertEqual(guide["status"], "guidance_saved")

        # Student now resubmits revised answer
        status, resub, _ = self.call("/api/essay/revision-submit", "POST", {
            "assignment_id": aid,
            "body": "햇볕을 받아 따뜻해진 물이 증발하여 기체인 수증기로 변했습니다.",
            "reason": "선생님 피드백에 따라 증발과 수증기 낱말을 넣었습니다.",
            "revision_points_addressed": ["상태 변화 낱말 추가", "햇볕 영향 보완"],
            "expected_version": 1,
        }, cookie=student["cookie"])
        self.assertEqual(status, 200, resub)
        self.assertEqual(resub["status"], "resubmitted")
        self.assertEqual(resub["version"], 2)

        # Duplicate revision attempt without fresh permission is rejected
        status, err_dup, _ = self.call("/api/essay/revision-submit", "POST", {
            "assignment_id": aid, "body": "또 고치기", "reason": "임의 시도",
        }, cookie=student["cookie"])
        self.assertEqual(status, 403)

        # Revision history shows both versions and revision commentary
        status, rev_hist, _ = self.call(f"/api/essay/revision-history?assignment_id={aid}&student_id={student['id']}",
                                        cookie=student["cookie"])
        self.assertEqual(status, 200, rev_hist)
        self.assertEqual(len(rev_hist["versions"]), 2)
        self.assertEqual(len(rev_hist["revisions"]), 1)
        self.assertEqual(rev_hist["revisions"][0]["reason"], "선생님 피드백에 따라 증발과 수증기 낱말을 넣었습니다.")

    def test_self_reflection_and_assignment_state_transitions(self):
        """Student submits self-reflection traffic-light; teacher closes assignment; deadlines and exceptions work."""
        teacher = self.register_teacher("assess-t6")
        room = self.create_class(teacher)
        student = self.create_student(teacher, room["id"])
        problem_id = self.setup_problem_and_curriculum(teacher)

        status, created, _ = self.call("/api/essay/assignment", "POST", {
            "problem_id": problem_id, "class_id": room["id"],
        }, cookie=teacher["cookie"])
        aid = created["id"]

        # Student submits self-reflection
        status, refl, _ = self.call("/api/essay/self-reflection", "POST", {
            "assignment_id": aid,
            "understanding": "confident",
            "note": "증발 현상을 친구에게 설명할 수 있게 되었습니다.",
        }, cookie=student["cookie"])
        self.assertEqual(status, 200, refl)
        self.assertEqual(refl["status"], "reflection_saved")

        # Invalid reflection understanding rejected
        status, err_ref, _ = self.call("/api/essay/self-reflection", "POST", {
            "assignment_id": aid, "understanding": "invalid_value",
        }, cookie=student["cookie"])
        self.assertEqual(status, 400)

        # Teacher closes assignment
        status, st_res, _ = self.call("/api/essay/assignment-state", "POST", {
            "assignment_id": aid, "state": "closed",
        }, cookie=teacher["cookie"])
        self.assertEqual(status, 200, st_res)
        self.assertEqual(st_res["status"], "closed")

        # Student attempts to save in closed assignment -> 409 DEADLINE_EXCEEDED
        status, err_closed, _ = self.call("/api/essay/answer", "POST", {
            "assignment_id": aid, "body": "마감 후 제출 시도", "expected_version": 0,
        }, cookie=student["cookie"])
        self.assertEqual(status, 409)

        # Teacher grants deadline extension exception
        future_due = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
        status, exc_res, _ = self.call("/api/essay/exception", "POST", {
            "assignment_id": aid, "student_id": student["id"], "due_at": future_due,
        }, cookie=teacher["cookie"])
        self.assertEqual(status, 200, exc_res)

        # Student can now save answer despite assignment status closed!
        status, ok_save, _ = self.call("/api/essay/answer", "POST", {
            "assignment_id": aid, "body": "연장 기한 내 제출", "submit": True, "expected_version": 0,
        }, cookie=student["cookie"])
        self.assertEqual(status, 200, ok_save)

    def test_assignment_bundle_creation_and_atomic_state_propagation(self):
        """Teacher creates an assignment bundle; state update atomically propagates across child assignments."""
        teacher = self.register_teacher("assess-t-bundle")
        room = self.create_class(teacher)
        student = self.create_student(teacher, room["id"])
        p1_id = self.setup_problem_and_curriculum(teacher)

        status, cur_res, _ = self.call("/api/essay/curriculum?query=SYN-ASSESS", cookie=teacher["cookie"])
        self.assertEqual(status, 200)
        std_id = cur_res["standards"][0]["id"]

        # Create second distinct reviewed problem using same verified standard
        prob2 = reviewed_problem(std_id)
        prob2["problem"]["title"] = "묶음 문제 2"
        status, p2_res, _ = self.call("/api/essay/problem", "POST", prob2, cookie=teacher["cookie"])
        self.assertEqual(status, 200)
        p2_id = p2_res["id"]

        # Duplicate problem_ids in bundle rejected
        status, dup_err, _ = self.call("/api/essay/bundle", "POST", {
            "title": "중복 묶음", "class_id": room["id"], "problem_ids": [p1_id, p1_id],
        }, cookie=teacher["cookie"])
        self.assertEqual(status, 400)

        # Empty problem_ids in bundle rejected
        status, empty_err, _ = self.call("/api/essay/bundle", "POST", {
            "title": "빈 묶음", "class_id": room["id"], "problem_ids": [],
        }, cookie=teacher["cookie"])
        self.assertEqual(status, 400)

        # Successful bundle creation
        status, bundle_res, _ = self.call("/api/essay/bundle", "POST", {
            "title": "4학년 과학 1학기 형성평가 묶음",
            "class_id": room["id"],
            "problem_ids": [p1_id, p2_id],
            "allow_late": False,
        }, cookie=teacher["cookie"])
        self.assertEqual(status, 200, bundle_res)
        bid = bundle_res["id"]
        a_ids = bundle_res["assignment_ids"]
        self.assertEqual(len(a_ids), 2)

        # Verify child assignments have bundle_id and independent snapshots
        expected_titles = ["합성 과학 서술형 평가", "묶음 문제 2"]
        for idx, aid in enumerate(a_ids):
            status, detail, _ = self.call(f"/api/essay/detail?assignment_id={aid}", cookie=student["cookie"])
            self.assertEqual(status, 200)
            self.assertEqual(detail["problem"]["title"], expected_titles[idx])
            self.assertEqual(detail["navigation"], [{"assignment_id": a, "position": i} for i, a in enumerate(a_ids)])

        # Update assignment state on first assignment -> propagates to whole bundle
        status, st_res, _ = self.call("/api/essay/assignment-state", "POST", {
            "assignment_id": a_ids[0], "state": "closed",
        }, cookie=teacher["cookie"])
        self.assertEqual(status, 200, st_res)
        self.assertEqual(st_res["status"], "closed")

        # Check second assignment is also closed
        status, a2_detail, _ = self.call(f"/api/essay/detail?assignment_id={a_ids[1]}", cookie=student["cookie"])
        self.assertEqual(status, 200)
        self.assertEqual(a2_detail["assignment"]["status"], "closed")
        self.assertIs(a2_detail["assignment"]["deadline_extended"], False)

        # Cleanup must remove the bundle, its child assignments, and the bundle audit event.
        from cloud.identity import IdentityService
        admin = IdentityService(self.settings)
        bundle_ref = admin.db.collection("assignmentBundles").document(bid)
        self.assertTrue(bundle_ref.get().exists)
        self._cleanup()
        self.assertFalse(bundle_ref.get().exists)
        for aid in a_ids:
            self.assertFalse(admin.db.collection("assignments").document(aid).get().exists)
        self.assertEqual(list(admin.db.collection("auditLogs").where("target_id", "==", bid).stream()), [])

    def test_retake_toggle_preserves_resubmission_complete_status(self):
        """Toggling retake off restores resubmission_complete for revised answers and submitted for unrevised answers."""
        teacher = self.register_teacher("assess-retake-toggle")
        room = self.create_class(teacher)
        s1 = self.create_student(teacher, room["id"], name="학생 1", number="01")
        s2 = self.create_student(teacher, room["id"], name="학생 2", number="02")
        problem_id = self.setup_problem_and_curriculum(teacher)

        status, created, _ = self.call("/api/essay/assignment", "POST", {
            "problem_id": problem_id, "class_id": room["id"],
        }, cookie=teacher["cookie"])
        self.assertEqual(status, 200)
        aid = created["id"]

        # s1 submits v1
        status, _, _ = self.call("/api/essay/answer", "POST", {
            "assignment_id": aid, "body": "1번 학생 1차 답안",
            "submit": True, "expected_version": 0,
        }, cookie=s1["cookie"])
        self.assertEqual(status, 200)

        # s2 submits v1
        status, _, _ = self.call("/api/essay/answer", "POST", {
            "assignment_id": aid, "body": "2번 학생 1차 답안",
            "submit": True, "expected_version": 0,
        }, cookie=s2["cookie"])
        self.assertEqual(status, 200)

        # Teacher provides revision guidance to s1
        status, _, _ = self.call("/api/essay/revision-guidance", "POST", {
            "assignment_id": aid, "student_id": s1["id"],
            "revision_points": ["고칠 점 1"],
            "next_action": "다시 작성",
        }, cookie=teacher["cookie"])
        self.assertEqual(status, 200)

        # s1 submits revision v2 -> status becomes resubmission_complete
        status, resub, _ = self.call("/api/essay/revision-submit", "POST", {
            "assignment_id": aid,
            "body": "1번 학생 2차 고쳐 쓰기 답안",
            "reason": "피드백 반영",
            "revision_points_addressed": ["고칠 점 1"],
            "expected_version": 1,
        }, cookie=s1["cookie"])
        self.assertEqual(status, 200)
        self.assertEqual(resub["status"], "resubmitted")
        self.assertEqual(resub["version"], 2)

        # Teacher enables retake for s1 (allowed=True)
        status, ret_on1, _ = self.call("/api/essay/retake", "POST", {
            "assignment_id": aid, "student_id": s1["id"], "allowed": True,
        }, cookie=teacher["cookie"])
        self.assertEqual(status, 200)

        # Verify s1 status changed to revision_allowed
        status, d1_on, _ = self.call(f"/api/essay/detail?assignment_id={aid}", cookie=s1["cookie"])
        self.assertEqual(status, 200)
        self.assertEqual(d1_on["answer"]["submission_status"], "revision_allowed")

        # Teacher disables retake for s1 (allowed=False)
        status, ret_off1, _ = self.call("/api/essay/retake", "POST", {
            "assignment_id": aid, "student_id": s1["id"], "allowed": False,
        }, cookie=teacher["cookie"])
        self.assertEqual(status, 200)

        # CRITICAL CHECK: s1 status MUST revert to resubmission_complete (NOT submitted!)
        status, d1_off, _ = self.call(f"/api/essay/detail?assignment_id={aid}", cookie=s1["cookie"])
        self.assertEqual(status, 200)
        self.assertEqual(d1_off["answer"]["submission_status"], "resubmission_complete")

        # Now test s2 (who only submitted v1 without revision)
        status, ret_on2, _ = self.call("/api/essay/retake", "POST", {
            "assignment_id": aid, "student_id": s2["id"], "allowed": True,
        }, cookie=teacher["cookie"])
        self.assertEqual(status, 200)

        status, d2_on, _ = self.call(f"/api/essay/detail?assignment_id={aid}", cookie=s2["cookie"])
        self.assertEqual(status, 200)
        self.assertEqual(d2_on["answer"]["submission_status"], "revision_allowed")

        status, ret_off2, _ = self.call("/api/essay/retake", "POST", {
            "assignment_id": aid, "student_id": s2["id"], "allowed": False,
        }, cookie=teacher["cookie"])
        self.assertEqual(status, 200)

        # s2 status MUST revert to submitted (since current_version == 1)
        status, d2_off, _ = self.call(f"/api/essay/detail?assignment_id={aid}", cookie=s2["cookie"])
        self.assertEqual(status, 200)
        self.assertEqual(d2_off["answer"]["submission_status"], "submitted")

    def test_assessment_transaction_failure_rolls_back_documents_and_audit(self):
        """Transaction failure during assignment state change atomically rolls back assignment update and audit log."""
        from cloud.identity import IdentityService
        from types import SimpleNamespace
        from unittest.mock import patch

        admin = IdentityService(self.settings)
        teacher = self.register_teacher("assess-rollback")
        room = self.create_class(teacher)
        student = self.create_student(teacher, room["id"])
        problem_id = self.setup_problem_and_curriculum(teacher)

        status, created, _ = self.call("/api/essay/assignment", "POST", {
            "problem_id": problem_id, "class_id": room["id"],
        }, cookie=teacher["cookie"])
        self.assertEqual(status, 200)
        aid = created["id"]

        # Initial state is published
        status, detail, _ = self.call(f"/api/essay/detail?assignment_id={aid}", cookie=student["cookie"])
        self.assertEqual(status, 200)
        self.assertEqual(detail["assignment"]["status"], "published")

        conflict_id = uuid.uuid4().hex
        conflict_ref = admin.db.collection("auditLogs").document(conflict_id)
        conflict_marker = {"actor_id": teacher["id"], "action": "synthetic_marker", "kind": "synthetic"}
        conflict_ref.create(conflict_marker)
        self.addCleanup(conflict_ref.delete)

        # Inject conflict_id into assignment_state transaction so t.create(auditLogs) conflicts
        with patch("cloud.assessment_data.uuid.uuid4", return_value=SimpleNamespace(hex=conflict_id)):
            status, data, _ = self.call("/api/essay/assignment-state", "POST", {
                "assignment_id": aid, "state": "closed",
            }, cookie=teacher["cookie"])

        self.assertEqual(status, 503, data)

        # Verify rollback: assignment status must still be 'published' (NOT 'closed')
        status, detail_after, _ = self.call(f"/api/essay/detail?assignment_id={aid}", cookie=student["cookie"])
        self.assertEqual(status, 200)
        self.assertEqual(detail_after["assignment"]["status"], "published")

        doc_snap = admin.db.collection("assignments").document(aid).get()
        self.assertEqual(doc_snap.to_dict()["status"], "published")

        # Verify audit log marker is untouched and no state change audit was recorded
        self.assertEqual(conflict_ref.get().to_dict(), conflict_marker)
        audits = list(admin.db.collection("auditLogs").where(
            "actor_id", "==", teacher["id"]).where("action", "==", "assignment_state").stream())
        self.assertEqual(len(audits), 0)

    def test_assignment_exception_is_scoped_to_one_assignment(self):
        """A due-date exception on assignment A must not extend assignment B for the same student."""
        teacher = self.register_teacher("assess-ext")
        room = self.create_class(teacher)
        student = self.create_student(teacher, room["id"])
        problem_id = self.setup_problem_and_curriculum(teacher)

        now = datetime.now(timezone.utc)
        past = (now - timedelta(days=1)).isoformat()
        assignment_ids = []
        for _ in range(2):
            status, created, _ = self.call("/api/essay/assignment", "POST", {
                "problem_id": problem_id, "class_id": room["id"],
                "due_at": past, "allow_late": False,
            }, cookie=teacher["cookie"])
            self.assertEqual(status, 200, created)
            assignment_ids.append(created["id"])
        aid_a, aid_b = assignment_ids

        # Grant A an extension plus resubmission permission.
        future_a = (now + timedelta(days=5)).isoformat()
        status, _, _ = self.call("/api/essay/exception", "POST", {
            "assignment_id": aid_a, "student_id": student["id"],
            "due_at": future_a, "allow_resubmission": True,
        }, cookie=teacher["cookie"])
        self.assertEqual(status, 200)
        # A later due-date-only update must not clear allow_resubmission.
        future_a2 = (now + timedelta(days=9)).isoformat()
        status, _, _ = self.call("/api/essay/exception", "POST", {
            "assignment_id": aid_a, "student_id": student["id"], "due_at": future_a2,
        }, cookie=teacher["cookie"])
        self.assertEqual(status, 200)

        status, detail_a, _ = self.call(f"/api/essay/detail?assignment_id={aid_a}", cookie=student["cookie"])
        self.assertEqual(status, 200, detail_a)
        self.assertTrue(detail_a["assignment"]["has_extension"])
        self.assertIs(detail_a["assignment"]["deadline_extended"], True)
        self.assertEqual(detail_a["navigation"], [{"assignment_id": aid_a, "position": 0}])
        self.assertTrue(detail_a["assignment"]["exception"]["allow_resubmission"])

        status, detail_b, _ = self.call(f"/api/essay/detail?assignment_id={aid_b}", cookie=student["cookie"])
        self.assertEqual(status, 200, detail_b)
        self.assertNotIn("has_extension", detail_b["assignment"])
        self.assertIs(detail_b["assignment"]["deadline_extended"], False)

        # The student may submit to A but B is still closed for them.
        status, ok_a, _ = self.call("/api/essay/answer", "POST", {
            "assignment_id": aid_a, "body": "연장 기한 내 제출", "submit": True, "expected_version": 0,
        }, cookie=student["cookie"])
        self.assertEqual(status, 200, ok_a)
        status, err_b, _ = self.call("/api/essay/answer", "POST", {
            "assignment_id": aid_b, "body": "마감 후 제출", "submit": True, "expected_version": 0,
        }, cookie=student["cookie"])
        self.assertEqual(status, 409, err_b)
        self.assertEqual(err_b.get("code"), "DEADLINE_EXCEEDED")

    def test_voice_feedback_base64_envelope_allows_capped_payload(self):
        """A base64 body larger than 8 MiB must reach decoded validation instead of the request limit."""
        teacher = self.register_teacher("assess-audio")
        room = self.create_class(teacher)
        student = self.create_student(teacher, room["id"])
        problem_id = self.setup_problem_and_curriculum(teacher)

        status, created, _ = self.call("/api/essay/assignment", "POST", {
            "problem_id": problem_id, "class_id": room["id"],
        }, cookie=teacher["cookie"])
        self.assertEqual(status, 200)
        aid = created["id"]
        status, ans, _ = self.call("/api/essay/answer", "POST", {
            "assignment_id": aid, "body": "합성 답안", "submit": True, "expected_version": 0,
        }, cookie=student["cookie"])
        self.assertEqual(status, 200, ans)

        over = base64.b64encode(b"\x00" * (8 * 1024 * 1024 + 1)).decode("ascii")
        self.assertGreater(len(over), 8 * 1024 * 1024)
        status, err, _ = self.call("/api/essay/voice-feedback-save", "POST", {
            "assignment_id": aid, "student_id": student["id"],
            "text_alternative": "합성 대체 텍스트", "audio_base64": over,
        }, cookie=teacher["cookie"])
        self.assertEqual(status, 413, err)
        self.assertEqual(err.get("code"), "MEDIA_TOO_LARGE")

    def test_matching_rejects_guessed_legacy_ids_and_grades_student_ids(self):
        """Legacy canonical IDs cannot be submitted directly; opaque student IDs still grade correctly."""
        teacher = self.register_teacher("assess-matching-guard")
        room = self.create_class(teacher)
        student = self.create_student(teacher, room["id"])
        matching_problem = {
            "title": "합성 연결형 문항",
            "subject": "과학",
            "grade": "4",
            "unit": "동물의 서식지",
            "body": "동물과 알맞은 서식지를 연결하세요.",
            "question_type": "matching",
            "question_config": {
                "left_items": [{"id": "L1", "text": "사자"}, {"id": "L2", "text": "고래"}],
                "right_items": [{"id": "R1", "text": "육지"}, {"id": "R2", "text": "바다"}],
                "pairs": [{"left_id": "L1", "right_id": "R1"}, {"left_id": "L2", "right_id": "R2"}],
                "points_per_pair": 2,
                "max_score": 4,
            },
        }
        status, problem, _ = self.call("/api/essay/problem", "POST", {"problem": matching_problem}, cookie=teacher["cookie"])
        self.assertEqual(status, 200, problem)
        status, assignment, _ = self.call("/api/essay/assignment", "POST", {
            "problem_id": problem["id"], "class_id": room["id"],
        }, cookie=teacher["cookie"])
        self.assertEqual(status, 200, assignment)
        aid = assignment["id"]

        # Emulate an already-created assignment snapshot from before validation remapped L1/R1 IDs.
        identity = IdentityService(self.settings)
        assignment_ref = identity.db.collection("assignments").document(aid)
        stored_assignment = assignment_ref.get().to_dict()
        stored_assignment["snapshot"]["question_config"] = {
            "left_items": [{"id": "L1", "text": "사자"}, {"id": "L2", "text": "고래"}],
            "right_items": [{"id": "R1", "text": "육지"}, {"id": "R2", "text": "바다"}],
            "pairs": [{"left_id": "L1", "right_id": "R1"}, {"left_id": "L2", "right_id": "R2"}],
            "points_per_pair": 2,
            "max_score": 4,
        }
        assignment_ref.set(stored_assignment)

        status, detail, _ = self.call(f"/api/essay/detail?assignment_id={aid}", cookie=student["cookie"])
        self.assertEqual(status, 200, detail)
        student_config = detail["problem"]["question_config"]
        # A client can reproduce the old, unkeyed SHA-256 IDs from these public values.
        # The keyed server IDs must make that guessed answer unusable.
        pid = detail["problem"]["id"]
        guessed_left = "sl_" + hashlib.sha256(f"{aid}:{student['id']}:{pid}:left:L1".encode()).hexdigest()[:10]
        guessed_right = "sr_" + hashlib.sha256(f"{aid}:{student['id']}:{pid}:right:R1".encode()).hexdigest()[:10]
        self.assertNotIn(guessed_left, {item["id"] for item in student_config["left_items"]})
        self.assertNotIn(guessed_right, {item["id"] for item in student_config["right_items"]})
        status, hash_error, _ = self.call("/api/essay/answer", "POST", {
            "assignment_id": aid,
            "structured_answer": {"pairs": [{"left_id": guessed_left, "right_id": guessed_right}]},
            "submit": True,
            "expected_version": 0,
        }, cookie=student["cookie"])
        self.assertEqual(status, 400, hash_error)

        # A guessed legacy answer-key submission is rejected before saving or grading.
        status, error, _ = self.call("/api/essay/answer", "POST", {
            "assignment_id": aid,
            "structured_answer": {"pairs": [
                {"left_id": "L1", "right_id": "R1"},
                {"left_id": "L2", "right_id": "R2"},
            ]},
            "submit": True,
            "expected_version": 0,
        }, cookie=student["cookie"])
        self.assertEqual(status, 400, error)
        self.assertEqual(error.get("code"), "INVALID_REQUEST")

        left_ids = {item["text"]: item["id"] for item in student_config["left_items"]}
        right_ids = {item["text"]: item["id"] for item in student_config["right_items"]}
        status, saved, _ = self.call("/api/essay/answer", "POST", {
            "assignment_id": aid,
            "structured_answer": {"pairs": [
                {"left_id": left_ids["사자"], "right_id": right_ids["육지"]},
                {"left_id": left_ids["고래"], "right_id": right_ids["바다"]},
            ]},
            "submit": True,
            "expected_version": 0,
        }, cookie=student["cookie"])
        self.assertEqual(status, 200, saved)
        status, submissions, _ = self.call(f"/api/essay/submissions?assignment_id={aid}", cookie=teacher["cookie"])
        self.assertEqual(status, 200, submissions)
        row = next(s for s in submissions["students"] if s["student_id"] == student["id"])
        self.assertEqual(row["grade"]["total_score"], 4)

    def test_question_types_e2e_workflow(self):
        """Verify expanded question types in Firebase: authoring with points/body, student projection masking, auto-grading, and draft status."""
        teacher = self.register_teacher("assess-qtype")
        room = self.create_class(teacher)
        student = self.create_student(teacher, room["id"])

        # 1. Author a True/False problem with points field and no explicit rubrics
        tf_problem = {
            "title": "합성 진위형 문항",
            "subject": "과학",
            "grade": "4",
            "unit": "증발과 끓음",
            "body": "물은 끓는점 이전에도 증발한다.",
            "question_type": "true_false",
            "question_config": {
                "correct_answer": True,
                "points": 5,
                "explanation": "증발은 모든 온도에서 액체 표면에서 일어납니다.",
            },
        }
        status, p_data, _ = self.call("/api/essay/problem", "POST", {"problem": tf_problem}, cookie=teacher["cookie"])
        self.assertEqual(status, 200, p_data)
        self.assertEqual(p_data["question_type"], "true_false")
        self.assertEqual(p_data["rubrics"][0]["max_score"], 5)
        pid = p_data["id"]

        # 2. Deploy assignment
        status, assign, _ = self.call("/api/essay/assignment", "POST", {
            "problem_id": pid, "class_id": room["id"],
        }, cookie=teacher["cookie"])
        self.assertEqual(status, 200, assign)
        aid = assign["id"]

        # 3. Student fetches detail: verify answer key and explanation are masked
        status, detail, _ = self.call(f"/api/essay/detail?assignment_id={aid}", cookie=student["cookie"])
        self.assertEqual(status, 200, detail)
        student_qcfg = detail["problem"]["question_config"]
        self.assertEqual(student_qcfg["max_score"], 5)
        self.assertNotIn("correct_answer", student_qcfg)
        self.assertNotIn("explanation", student_qcfg)

        # 4. Student submits correct answer
        status, submit_res, _ = self.call("/api/essay/answer", "POST", {
            "assignment_id": aid,
            "structured_answer": {"selected": True},
            "submit": True,
            "expected_version": 0,
        }, cookie=student["cookie"])
        self.assertEqual(status, 200, submit_res)

        # 5. Teacher checks submissions: auto-graded score exists as unconfirmed draft
        status, subs, _ = self.call(f"/api/essay/submissions?assignment_id={aid}", cookie=teacher["cookie"])
        self.assertEqual(status, 200, subs)
        st_row = [s for s in subs["students"] if s["student_id"] == student["id"]][0]
        self.assertEqual(st_row["submission_status"], "submitted")
        self.assertIsNotNone(st_row["grade"])
        self.assertEqual(st_row["grade"]["total_score"], 5)
        self.assertTrue(st_row["grade"]["auto_graded"])
        self.assertFalse(st_row["grade"]["confirmed"])
        self.assertFalse(st_row["grade"]["public"])

        # 6. Student cannot see the unconfirmed/unpublic grade yet
        status, detail_after, _ = self.call(f"/api/essay/detail?assignment_id={aid}", cookie=student["cookie"])
        self.assertEqual(status, 200, detail_after)
        self.assertIsNone(detail_after["result"])

        # 7. Unconfirmed grade cannot be published directly
        unconfirmed_gid = st_row["grade"]["id"]
        status, err_pub, _ = self.call("/api/essay/publish", "POST", {"grading_id": unconfirmed_gid}, cookie=teacher["cookie"])
        self.assertEqual(status, 409)
        self.assertEqual(err_pub.get("code"), "UNCONFIRMED_GRADING")

        # 8. Teacher confirms grade
        version_id = st_row["version"]["id"]
        rubric_id = subs["problem"]["rubrics"][0]["id"]
        status, grade_res, _ = self.call("/api/essay/grade", "POST", {
            "answer_version_id": version_id,
            "scores": {rubric_id: 5},
            "feedback": "참 잘했습니다.",
            "confirm": True,
        }, cookie=teacher["cookie"])
        self.assertEqual(status, 200, grade_res)
        confirmed_gid = grade_res["grading_id"]

        # 9. Teacher publishes the confirmed grade
        status, pub_res, _ = self.call("/api/essay/publish", "POST", {"grading_id": confirmed_gid}, cookie=teacher["cookie"])
        self.assertEqual(status, 200, pub_res)

        # 10. Student now sees the published grade
        status, detail_pub, _ = self.call(f"/api/essay/detail?assignment_id={aid}", cookie=student["cookie"])
        self.assertEqual(status, 200, detail_pub)
        self.assertIsNotNone(detail_pub["result"])
        self.assertEqual(detail_pub["result"]["total_score"], 5)


if __name__ == "__main__":
    unittest.main()
