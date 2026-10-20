"""Exercise the real demo emulators using synthetic, disposable records only."""
import json
from pathlib import Path
import os
import secrets
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
import unittest
from datetime import datetime, timedelta, timezone
from http.cookies import SimpleCookie

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cloud.config import Settings, EMULATOR_HOSTS
from cloud.api_server import ThreadingHTTPServer, handler_for
from cloud.identity import IdentityError, IdentityService, _digest, _email_key


def request(url, method="GET", body=None, headers=None):
    data = None if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {"Content-Type": "application/json"})
    # Local demo calls must never use a machine-wide HTTP proxy.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=15) as response:
            return response.status, response.read(), response.headers
    except urllib.error.HTTPError as error:
        return error.code, error.read(), error.headers


def identity_smoke(settings):
    """Exercise phase-2 identities only on demo emulators with disposable synthetic records."""
    if settings.mode != "emulator" or not settings.project_id.startswith("demo-"):
        raise ValueError("Identity smoke tests are restricted to demo Firebase emulators")
    service = IdentityService(settings)
    checks, limitations, cleanup_refs, auth_uids = [], [], [], []
    teacher_records = []
    class_a = class_b = student_id = student_login = student_code = problem_a = None
    lesson_id, lesson_token = "smoke-lesson-" + uuid.uuid4().hex, secrets.token_urlsafe(32)
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(settings))
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    origin = settings.public_origin
    api = "http://127.0.0.1:" + str(server.server_port)

    def post(path, payload, headers=None):
        values = {"Content-Type": "application/json", "Origin": origin}
        if headers:
            values.update(headers)
        return request(api + path, "POST", payload, values)

    def json_body(data):
        return json.loads(data)

    def cookie_from(headers):
        cookie = SimpleCookie()
        cookie.load(headers.get("Set-Cookie", ""))
        return cookie["__session"].value if "__session" in cookie else ""

    try:
        # Origin validation happens before any account or database write.
        status, _, _ = post("/api/essay/register", {"name": "합성 교사", "login": "bad@example.invalid",
                                                     "password": "Synthetic-Password-123!"},
                            {"Origin": "https://attacker.invalid"})
        assert status == 403, "cross-origin account creation must be rejected"
        checks.append("identity writes reject an unexpected Origin")

        for label in ("teacher-a", "teacher-b"):
            email = label + "-" + uuid.uuid4().hex + "@example.invalid"
            password = "Synthetic-Password-" + uuid.uuid4().hex[:12] + "!"
            status, data, _ = post("/api/essay/register", {"name": "합성 " + label, "login": email,
                                                               "password": password})
            assert status == 201, "teacher signup failed: " + str(status) + " " + data.decode("utf-8", "replace")
            created = json_body(data)
            assert created.get("recovery_code") and created.get("id"), "signup must issue a one-time recovery code"
            indexed = service.db.collection("teacherEmails").document(_email_key(email)).get().to_dict()
            uid = indexed["uid"]
            auth_uids.append(uid)
            teacher = {"email": email, "password": password, "uid": uid, "app_id": created["id"],
                       "recovery_code": created["recovery_code"]}
            teacher_records.append(teacher)
            cleanup_refs.extend([
                service.db.collection("uidMappings").document(uid),
                service.db.collection("teachers").document(created["id"]),
                service.db.collection("teacherEmails").document(_email_key(email)),
                service.db.collection("teacherRecovery").document(uid),
            ])
        checks.append("two teachers register with independent Firebase UID mappings and recovery hashes")

        # Recovery consumes the original one-time code and rotates it; no plaintext is stored.
        recovery_teacher = teacher_records[1]
        replacement_password = "Recovered-Password-" + uuid.uuid4().hex[:12] + "!"
        status, data, _ = post("/api/essay/recover", {
            "login": recovery_teacher["email"], "recovery_code": recovery_teacher["recovery_code"],
            "new_password": replacement_password,
        })
        assert status == 200, "teacher recovery failed: " + str(status) + " " + data.decode("utf-8", "replace")
        rotated = json_body(data).get("recovery_code")
        assert rotated and rotated != recovery_teacher["recovery_code"]
        recovery_teacher["password"] = replacement_password
        recovery_teacher["recovery_code"] = rotated
        status, _, _ = post("/api/essay/recover", {
            "login": recovery_teacher["email"], "recovery_code": "invalid-old-code",
            "new_password": "Another-Recovery-Password-123!",
        })
        assert status == 401, "an invalid/consumed recovery code must not work"
        status, _, _ = post("/api/essay/login", {
            "login": recovery_teacher["email"], "password": "not-the-recovered-password",
        })
        assert status == 401, "old password must stop working after recovery"
        checks.append("teacher recovery rotates the one-time code and password; prior credentials are rejected")

        teacher_sessions = []
        for teacher in teacher_records:
            status, data, headers = post("/api/essay/login", {"login": teacher["email"], "password": teacher["password"]})
            assert status == 200, "teacher login failed: " + str(status) + " " + data.decode("utf-8", "replace")
            user = json_body(data)
            cookie = cookie_from(headers)
            cookie_header = {"Cookie": "__session=" + cookie}
            assert user["role"] == "teacher" and user["id"] == teacher["app_id"] and cookie
            assert "HttpOnly" in headers.get("Set-Cookie", "") and "SameSite=Strict" in headers.get("Set-Cookie", "")
            status, data, _ = request(api + "/api/essay/session", headers=cookie_header)
            assert status == 200 and json_body(data)["id"] == teacher["app_id"], "teacher session failed"
            teacher_sessions.append({**teacher, "cookie": cookie})
        checks.append("teacher email/password login, HttpOnly session cookie, and cookie restoration")

        # Phase-3A HTTP routes create classes and rosters, while every other data API stays closed.
        status, _, _ = request(api + "/api/essay/classes")
        assert status == 401, "class listings require an authenticated session"
        status, _, _ = post("/api/essay/class", {"name": "차단되어야 하는 학급"},
                            {"Cookie": "__session=" + teacher_sessions[0]["cookie"],
                             "Origin": "https://attacker.invalid"})
        assert status == 403, "class creation must reject an unexpected Origin"
        status, data, _ = post("/api/essay/class", {"name": "합성 5학년 1반", "grade": "5", "section": "1"},
                               {"Cookie": "__session=" + teacher_sessions[0]["cookie"]})
        assert status == 200, "class creation failed: " + str(status) + " " + data.decode("utf-8", "replace")
        class_a = json_body(data)["id"]
        cleanup_refs.append(service.db.collection("classes").document(class_a))
        class_audit = next(service.db.collection("auditLogs").where("target_id", "==", class_a).stream())
        assert class_audit.to_dict()["action"] == "create"
        status, data, _ = post("/api/essay/class", {"name": "합성 6학년 2반", "grade": "6", "section": "2"},
                               {"Cookie": "__session=" + teacher_sessions[1]["cookie"]})
        assert status == 200, "second class creation failed: " + str(status) + " " + data.decode("utf-8", "replace")
        class_b = json_body(data)["id"]
        cleanup_refs.append(service.db.collection("classes").document(class_b))
        status, _, _ = post("/api/essay/student", {"class_id": class_a, "name": "타 교사 학생"},
                            {"Cookie": "__session=" + teacher_sessions[1]["cookie"]})
        assert status == 403, "another teacher must not add a student to this class"
        status, data, _ = request(api + "/api/essay/classes", headers={"Cookie": "__session=" + teacher_sessions[0]["cookie"]})
        assert status == 200 and [row["id"] for row in json_body(data)] == [class_a]
        assert json_body(data)[0]["owner"] is True
        assert service.authorize_teacher_class(teacher_records[0]["uid"], class_a)["owner_id"] == teacher_records[0]["app_id"]
        try:
            service.authorize_teacher_class(teacher_records[0]["uid"], class_b)
            raise AssertionError("teacher A must not access teacher B's class")
        except IdentityError as error:
            assert error.status == 403
        grant_ref = service.db.collection("classTeacherGrants").document(class_a + "__" + teacher_records[1]["app_id"])
        grant_ref.set({"class_id": class_a, "teacher_id": teacher_records[1]["app_id"], "actions": ["read"],
                       "subjects": ["과학"], "revoked": False,
                       "expires_at": datetime.now(timezone.utc) + timedelta(minutes=5)})
        cleanup_refs.append(grant_ref)
        assert service.authorize_teacher_class(teacher_records[1]["uid"], class_a, roster=True)["owner_id"] == teacher_records[0]["app_id"]
        try:
            service.authorize_teacher_class(teacher_records[1]["uid"], class_a, "read", "수학")
            raise AssertionError("a subject-scoped co-teacher must not read another subject's data")
        except IdentityError as error:
            assert error.status == 403
        grant_ref.update({"actions": ["read", "assign"], "subjects": []})
        status, _, _ = post("/api/essay/student", {"class_id": class_a, "name": "공동 교사 명부 수정 시도"},
                            {"Cookie": "__session=" + teacher_sessions[1]["cookie"]})
        assert status == 403, "even an assignment grant must not let a co-teacher mutate the roster"
        grant_ref.update({"actions": ["read"], "subjects": ["과학"]})
        from cloud.classroom_data import ClassroomDataService
        direct_actor = service.session(teacher_sessions[1]["cookie"])
        ClassroomDataService(service).list_students(direct_actor, class_a)
        status, data, _ = request(api + "/api/essay/classes", headers={"Cookie": "__session=" + teacher_sessions[1]["cookie"]})
        assert status == 200 and {row["id"] for row in json_body(data)} == {class_a, class_b}
        assert next(row for row in json_body(data) if row["id"] == class_a)["owner"] is False
        status, _, _ = post("/api/essay/student", {"class_id": class_a, "name": "읽기만 가능한 교사"},
                            {"Cookie": "__session=" + teacher_sessions[1]["cookie"]})
        assert status == 403, "a read-only co-teacher grant must not permit roster changes"
        status, data, _ = request(api + "/api/essay/students?class_id=" + class_a,
                                  headers={"Cookie": "__session=" + teacher_sessions[1]["cookie"]})
        assert status == 200, "a live read grant should permit roster viewing; got " + str(status) + " " + data.decode("utf-8", "replace")
        grant_ref.update({"revoked": True})
        try:
            service.authorize_teacher_class(teacher_records[1]["uid"], class_a)
            raise AssertionError("revoked co-teacher grant must be denied")
        except IdentityError as error:
            assert error.status == 403
        status, data, _ = request(api + "/api/essay/classes", headers={"Cookie": "__session=" + teacher_sessions[1]["cookie"]})
        assert status == 200 and {row["id"] for row in json_body(data)} == {class_b}
        checks.append("Firestore class creation/listing, owner boundary, scoped co-teacher grant, and immediate revocation")

        # The basic problem bank is teacher-owned and edits create a new version.
        status, _, _ = request(api + "/api/essay/problems")
        assert status == 401, "problem listing requires an authenticated session"
        status, _, _ = post("/api/essay/problem", {"problem": {"title": "차단"}},
                            {"Cookie": "__session=" + teacher_sessions[0]["cookie"],
                             "Origin": "https://attacker.invalid"})
        assert status == 403, "problem writes must reject an unexpected Origin"
        base_problem = {"problem": {"title": "합성 분류 문제", "grade": "5", "subject": "과학",
                                    "unit": "분류", "body": "합성 자료를 기준에 따라 분류하세요.",
                                    "model_answer": "분류 기준을 제시한다.", "hint": "비교할 점을 살펴보세요.",
                                    "evaluation_mode": "score", "show_hint": True,
                                    "teacher_memo": "합성 시험용", "char_limit": 500},
                        "rubrics": [{"label": "분류 근거", "max_score": 5,
                                     "description": "기준에 맞는 이유를 설명함", "level_guide": {"5": "분명함"}}]}
        status, data, _ = post("/api/essay/problem", base_problem,
                               {"Cookie": "__session=" + teacher_sessions[0]["cookie"]})
        assert status == 200, "problem creation failed: " + str(status) + " " + data.decode("utf-8", "replace")
        created_problem = json_body(data)
        problem_a = created_problem["id"]
        cleanup_refs.append(service.db.collection("problems").document(problem_a))
        assert created_problem["version"] == 1 and created_problem["rubrics"][0]["max_score"] == 5
        problem_audit = next(service.db.collection("auditLogs").where("target_id", "==", problem_a).stream())
        assert problem_audit.to_dict()["action"] == "save_problem"
        status, data, _ = request(api + "/api/essay/problems", headers={"Cookie": "__session=" + teacher_sessions[0]["cookie"]})
        assert status == 200 and [item["id"] for item in json_body(data)] == [problem_a]
        status, data, _ = request(api + "/api/essay/problems", headers={"Cookie": "__session=" + teacher_sessions[1]["cookie"]})
        assert status == 200 and json_body(data) == [], "teachers must see only their authored problems"
        unauthorized_update = {"problem": {**base_problem["problem"], "id": problem_a, "title": "타 교사 수정 시도"},
                               "rubrics": base_problem["rubrics"]}
        status, _, _ = post("/api/essay/problem", unauthorized_update,
                            {"Cookie": "__session=" + teacher_sessions[1]["cookie"]})
        assert status == 403, "a teacher must not revise another teacher's problem"
        revised_problem = {"problem": {**base_problem["problem"], "id": problem_a, "title": "합성 분류 문제 개정"},
                           "rubrics": base_problem["rubrics"]}
        status, data, _ = post("/api/essay/problem", revised_problem,
                               {"Cookie": "__session=" + teacher_sessions[0]["cookie"]})
        assert status == 200, "copy-on-write problem revision failed"
        revised = json_body(data)
        assert revised["id"] != problem_a and revised["version"] == 2
        cleanup_refs.append(service.db.collection("problems").document(revised["id"]))
        archived = service.db.collection("problems").document(problem_a).get().to_dict()
        assert archived["status"] == "archived" and archived["superseded_by"] == revised["id"]
        status, data, _ = request(api + "/api/essay/problems", headers={"Cookie": "__session=" + teacher_sessions[0]["cookie"]})
        assert status == 200 and [item["id"] for item in json_body(data)] == [revised["id"]]
        learning_problem = {"problem": base_problem["problem"], "rubrics": base_problem["rubrics"],
                            "learning": {"standard_ids": [], "review": {}}}
        status, data, _ = post("/api/essay/problem", learning_problem,
                               {"Cookie": "__session=" + teacher_sessions[0]["cookie"]})
        assert status == 400 and json_body(data)["code"] == "INVALID_REQUEST", "incomplete curriculum review must be rejected"
        invalid_problem = {"problem": base_problem["problem"],
                           "rubrics": [{"label": "범위 밖", "max_score": 1001}]}
        status, _, _ = post("/api/essay/problem", invalid_problem,
                            {"Cookie": "__session=" + teacher_sessions[0]["cookie"]})
        assert status == 400, "invalid rubric score must be rejected before persistence"
        large_problem = {"problem": {**base_problem["problem"], "title": "합성 장문 문제",
                                     "body": "가" * 17000}, "rubrics": base_problem["rubrics"]}
        status, data, _ = post("/api/essay/problem", large_problem,
                               {"Cookie": "__session=" + teacher_sessions[0]["cookie"]})
        assert status == 200 and len(json_body(data)["body"]) == 17000, "problem API must accept the legacy 20,000-character body limit"
        cleanup_refs.append(service.db.collection("problems").document(json_body(data)["id"]))
        checks.append("Firestore teacher-owned problem bank, rubric validation, copy-on-write revision, and curriculum input validation")

        # The owner creates the student; the one-time code is returned only once and stored as a PBKDF2 hash.
        status, data, _ = post("/api/essay/student", {"class_id": class_a, "name": "합성 학생", "number": "03"},
                               {"Cookie": "__session=" + teacher_sessions[0]["cookie"]})
        assert status == 200, "student creation failed: " + str(status) + " " + data.decode("utf-8", "replace")
        student = json_body(data)
        student_id, student_login, student_code = student["id"], student["login"], student["code"]
        assert student_login.startswith("s-") and student_code and "code_hash" not in student
        student_ref = service.db.collection("students").document(student_id)
        login_ref = service.db.collection("studentLogins").document(_digest(student_login.casefold()))
        membership_a = service.db.collection("classMemberships").document(class_a + "__" + student_id)
        assert membership_a.get().exists
        membership_b = service.db.collection("classMemberships").document(class_b + "__" + student_id)
        membership_b.set({"student_id": student_id, "class_id": class_b, "active": False})
        cleanup_refs.extend([student_ref, login_ref, membership_a, membership_b,
                             service.db.collection("uidMappings").document(student_id)])
        stored_student = student_ref.get().to_dict()
        assert stored_student["uid"] == student_id and stored_student["code_hash"] != student_code
        student_audits = list(service.db.collection("auditLogs").where("details.student_id", "==", student_id).stream())
        assert len(student_audits) == 1 and student_audits[0].to_dict()["action"] == "add_student"
        assert student_code not in json.dumps(student_audits[0].to_dict(), default=str)
        status, data, _ = request(api + "/api/essay/students?class_id=" + class_a,
                                  headers={"Cookie": "__session=" + teacher_sessions[0]["cookie"]})
        assert status == 200 and json_body(data)[0]["login"] == student_login
        status, data, _ = post("/api/essay/student", {"class_id": class_a, "id": student_id,
                                                        "name": "수정 합성 학생", "number": "04"},
                               {"Cookie": "__session=" + teacher_sessions[0]["cookie"]})
        assert status == 200 and json_body(data) == {"id": student_id}
        assert student_ref.get().to_dict()["code_hash"] == stored_student["code_hash"]
        status, data, _ = request(api + "/api/essay/students?class_id=" + class_a,
                                  headers={"Cookie": "__session=" + teacher_sessions[0]["cookie"]})
        assert status == 200 and json_body(data)[0]["name"] == "수정 합성 학생" and json_body(data)[0]["number"] == "04"
        assert service.authorize_student_class(student_id, class_a)["id"] == student_id
        try:
            service.authorize_student_class(student_id, class_b)
            raise AssertionError("student must not access an inactive/non-member class")
        except IdentityError as error:
            assert error.status == 403
        status, data, headers = post("/api/essay/login", {"login": student_login, "password": student_code})
        assert status == 200, "student code login failed: " + str(status) + " " + data.decode("utf-8", "replace")
        auth_uids.append(student_id)  # _student_profile creates this stable-UID Auth record.
        student_cookie = cookie_from(headers)
        assert json_body(data)["role"] == "student" and student_cookie
        status, _, _ = request(api + "/api/essay/classes", headers={"Cookie": "__session=" + student_cookie})
        assert status == 403, "students must not access teacher class rosters"
        status, _, _ = post("/api/essay/class", {"name": "학생 생성 시도"},
                            {"Cookie": "__session=" + student_cookie})
        assert status == 403, "students must not create teacher classes"
        checks.append("Firestore roster create/list/update, preserved student credentials, code login, and class boundary")
        status, _, _ = post("/api/essay/login", {"login": student_login, "password": "wrong-code"})
        assert status == 401, "wrong student access code must be rejected"

        lesson_ref = service.db.collection("lessons").document(lesson_id)
        lesson_ref.set({"class_id": class_a, "active": True, "expires_at": datetime.now(timezone.utc) + timedelta(minutes=5),
                        "closed_at": None})
        entry_ref = service.db.collection("lessonEntryTokens").document(_digest(lesson_token))
        entry_ref.set({"lesson_id": lesson_id, "class_id": class_a, "student_id": student_id, "consumed": False})
        cleanup_refs.extend([lesson_ref, entry_ref])
        status, data, headers = post("/api/essay/lesson-login", {"token": lesson_token})
        assert status == 200 and json_body(data)["role"] == "student" and cookie_from(headers)
        status, _, _ = post("/api/essay/lesson-login", {"token": lesson_token})
        assert status == 401, "a QR entry token must be single use"
        checks.append("active lesson QR creates a student session once; replay is rejected")

        # Server-side active-state changes and Firebase token revocation invalidate prior sessions.
        teacher = teacher_sessions[0]
        mapping_ref = service.db.collection("uidMappings").document(teacher["uid"])
        mapping_ref.update({"active": False})
        status, _, _ = request(api + "/api/essay/session", headers={"Cookie": "__session=" + teacher["cookie"]})
        assert status == 401, "deactivated UID mapping must invalidate the session"
        mapping_ref.update({"active": True})
        status, data, headers = post("/api/essay/login", {"login": teacher["email"], "password": teacher["password"]})
        assert status == 200, "an active account must be able to reauthenticate"
        renewed_cookie = cookie_from(headers)
        service.auth.revoke_refresh_tokens(teacher["uid"], app=service.app)
        status, _, _ = request(api + "/api/essay/session", headers={"Cookie": "__session=" + renewed_cookie})
        if status == 401:
            checks.append("active-state revocation, reauthentication, and Firebase session revocation")
        else:
            assert status == 200, "unexpected session-revocation response: " + str(status)
            limitations.append("Auth Emulator accepted a session cookie after revoke_refresh_tokens; production revocation behavior remains unverified locally")
            checks.append("active-state revocation and reauthentication")

        status, data, headers = post("/api/essay/logout", {})
        assert status == 200 and "Max-Age=0" in headers.get("Set-Cookie", "")
        # The Phase 4 portfolio/media API must remain closed even for an authenticated teacher.
        status, data, _ = post("/api/essay/portfolio", {}, {"Cookie": "__session=" + teacher_sessions[1]["cookie"]})
        assert status == 503 and json_body(data).get("code") == "CLOUD_DATA_MIGRATION_PENDING"
        checks.append("logout clears the session cookie; unfinished Phase 4 data APIs stay closed after authentication")
    finally:
        for teacher in teacher_records:
            try:
                for audit in service.db.collection("auditLogs").where("actor_id", "==", teacher["app_id"]).stream():
                    audit.reference.delete()
            except Exception:
                pass
        for ref in reversed(cleanup_refs):
            try:
                ref.delete()
            except Exception:
                pass
        for uid in auth_uids:
            try:
                service.auth.delete_user(uid, app=service.app)
            except Exception:
                pass
        server.shutdown()
        server.server_close()
        worker.join(timeout=5)
    return checks, limitations


def run():
    os.environ.update(EMULATOR_HOSTS)
    settings = Settings.load()
    if settings.mode != "emulator":
        raise ValueError("Smoke tests are restricted to demo emulators")
    endpoints = {name: os.environ.get(name, default) for name, default in EMULATOR_HOSTS.items()}
    # Settings.load has checked every explicit endpoint before any request is sent.
    auth = "http://" + endpoints["FIREBASE_AUTH_EMULATOR_HOST"] + "/identitytoolkit.googleapis.com/v1/accounts:"
    firestore = "http://" + endpoints["FIRESTORE_EMULATOR_HOST"] + f"/v1/projects/{settings.project_id}/databases/(default)/documents/foundation_checks/" + uuid.uuid4().hex
    storage = "http://" + endpoints["FIREBASE_STORAGE_EMULATOR_HOST"] + f"/v0/b/{settings.project_id}.appspot.com/o?uploadType=media&name=foundation-check.txt"
    checks, limitations = [], []
    token = None
    admin_headers = {"Content-Type": "application/json", "Authorization": "Bearer owner"}
    try:
        rules_url = "http://" + endpoints["FIREBASE_STORAGE_EMULATOR_HOST"] + "/internal/setRules"
        status, _, _ = request(rules_url, "PUT", {"rules": {"files": [{"name": "storage.rules", "content": (ROOT / "cloud/storage.rules").read_text(encoding="utf-8")}]}})
        assert status == 200, "Storage rules must compile and load, not merely fail closed"
        checks.append("storage rules compile and load")
        status, data, _ = request(auth + "signUp?key=demo-local-only", "POST", {"email": "foundation-" + uuid.uuid4().hex + "@example.invalid", "password": uuid.uuid4().hex, "returnSecureToken": True})
        assert status == 200, "Auth emulator sign-up failed"
        token = json.loads(data)["idToken"]
        checks.append("auth synthetic identity created")
        status, _, _ = request(firestore, "PATCH", {"fields": {"kind": {"stringValue": "synthetic-foundation"}}}, admin_headers)
        assert status == 200, "Firestore emulator admin fixture creation failed"
        for label, headers in (("anonymous", {}), ("authenticated", {"Authorization": "Bearer " + token})):
            assert request(firestore, headers=headers)[0] == 403, "Firestore read rules failed for " + label
            headers = {"Content-Type": "application/json", **headers}
            assert request(firestore, "PATCH", {"fields": {}}, headers)[0] == 403, "Firestore write rules failed for " + label
        checks.append("firestore denies anonymous and signed-in reads/writes")
        for headers in ({"Content-Type": "text/plain"}, {"Content-Type": "text/plain", "Authorization": "Firebase " + token}):
            status, data, _ = request(storage, "POST", b"synthetic only", headers)
            assert status == 403 and b"no loaded ruleset" not in data, "Storage rules must deny uploads after loading"
        checks.append("storage denies anonymous and signed-in uploads")
        assert request("http://127.0.0.1:5100/")[0] == 200, "Hosting preview is unavailable"
        assert request("http://127.0.0.1:5100/서버/data/essay_assessment.sqlite3".replace("서버", "%EC%84%9C%EB%B2%84"))[0] == 404, "Hosting exposed a private file"
        checks.append("hosting serves preview and excludes databases")
        with ThreadingHTTPServer(("127.0.0.1", 0), handler_for(settings, ROOT / "dist/firebase/hosting")) as server:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                origin = "http://127.0.0.1:" + str(server.server_port)
                assert request(origin + "/healthz")[0] == 200
                assert request(origin + "/readyz")[0] == 503
                assert request(origin + "/api/essay/game-modules")[0] == 503
                assert request(origin + "/api/essay/portfolio")[0] == 401
                assert request(origin + "/")[0] == 200
            finally:
                server.shutdown()
                worker.join(timeout=5)
        checks.append("cloud process live; unfinished data APIs stay closed")
        identity_checks, identity_limitations = identity_smoke(settings)
        checks.extend(identity_checks)
        limitations.extend(identity_limitations)
        suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"), pattern="test_firebase_curriculum_data.py")
        curriculum = unittest.TextTestRunner(verbosity=2).run(suite)
        assert curriculum.testsRun > 0 and not curriculum.skipped and curriculum.wasSuccessful(), "Curriculum emulator regression failed or skipped"
        checks.append("curriculum import/archive atomicity, concurrent deduplication, problem links and verified fixture cleanup")
        suite_assess = unittest.defaultTestLoader.discover(str(ROOT / "tests"), pattern="test_firebase_assessment_data.py")
        assess = unittest.TextTestRunner(verbosity=2).run(suite_assess)
        assert assess.testsRun > 0 and not assess.skipped and assess.wasSuccessful(), "Assessment emulator regression failed or skipped"
        checks.append("assessment assignment/answer/grade/publish flow, optimistic concurrency, student masking and verified cleanup")
        suite_stage4 = unittest.defaultTestLoader.discover(str(ROOT / "tests"), pattern="test_firebase_stage4.py")
        stage4_run = unittest.TextTestRunner(verbosity=2).run(suite_stage4)
        assert stage4_run.testsRun > 0 and not stage4_run.skipped and stage4_run.wasSuccessful(), "Evaluation materials emulator regression failed or skipped"
        checks.append("evaluation materials attachments, media, ocr, ai deliberation, portfolio, csv, retention, and verified cleanup")
        suite_stage5 = unittest.defaultTestLoader.discover(str(ROOT / "tests"), pattern="test_firebase_stage5.py")
        stage5_run = unittest.TextTestRunner(verbosity=2).run(suite_stage5)
        assert stage5_run.testsRun > 0 and not stage5_run.skipped and stage5_run.wasSuccessful(), "Phase 5 games and vote emulator regression failed or skipped"
        checks.append("vote, roulette, game rooms and module lifecycle with verified cleanup")
        setup_suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"), pattern="test_firebase_account_setup.py")
        setup_run = unittest.TextTestRunner(verbosity=2).run(setup_suite)
        assert setup_run.testsRun >= 5 and not setup_run.skipped and setup_run.wasSuccessful(), "Account setup gate regression failed or skipped"
        checks.append("account onboarding isolation, school decision withdrawal, secret preservation and maintenance guard")
        completion_results = {}
        for pattern in (
            "test_firebase_game_sharing.py",
            "test_firebase_game_submissions.py",
            "test_firebase_learning_extensions.py",
            "test_firebase_learning_security.py",
            "test_firebase_backup.py",
            "test_firebase_backup_consistency.py",
            "test_firebase_backup_emulator.py",
            "test_firebase_completion.py",
            "test_firebase_backup_schedule.py",
            "test_firebase_backup_modules.py",
            "test_firebase_backup_media.py",
        ):
            suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"), pattern=pattern)
            run = unittest.TextTestRunner(verbosity=2).run(suite)
            assert run.testsRun > 0 and not run.skipped and run.wasSuccessful(), pattern + " failed or skipped"
            completion_results[pattern] = {"run": run.testsRun, "failures": len(run.failures), "errors": len(run.errors), "skipped": len(run.skipped)}
        checks.append("learning and backup completion tests including real demo integration")
    finally:
        request(firestore, "DELETE", headers=admin_headers)
        if token:
            request(auth + "delete?key=demo-local-only", "POST", {"idToken": token})
    result = {"project": settings.project_id, "checks": checks, "passed": len(checks),
              "unverified": len(limitations), "limitations": limitations,
              "curriculum_tests": {"run": curriculum.testsRun, "failures": len(curriculum.failures),
                                   "errors": len(curriculum.errors), "skipped": len(curriculum.skipped)},
              "assessment_tests": {"run": assess.testsRun, "failures": len(assess.failures),
                                   "errors": len(assess.errors), "skipped": len(assess.skipped)},
              "stage4_tests": {"run": stage4_run.testsRun, "failures": len(stage4_run.failures),
                               "errors": len(stage4_run.errors), "skipped": len(stage4_run.skipped)},
              "stage5_tests": {"run": stage5_run.testsRun, "failures": len(stage5_run.failures),
                               "errors": len(stage5_run.errors), "skipped": len(stage5_run.skipped)},
              "account_setup_tests": {"run": setup_run.testsRun, "failures": len(setup_run.failures),
                                      "errors": len(setup_run.errors), "skipped": len(setup_run.skipped)},
              "production_ready": False}
    result["completion_tests"] = completion_results
    output = ROOT / "tests/device-results/firebase-emulator-smoke.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    run()
