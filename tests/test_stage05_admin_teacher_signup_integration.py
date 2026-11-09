"""Cross-repository signup acceptance flow against isolated Firebase emulators.

Run from thinkgrow-admin with its test environment while Auth/Firestore emulators
are running. All created identities and documents are synthetic and cleaned up.
"""
import hashlib
import json
import os
from http.client import HTTPConnection
from pathlib import Path
import socket
import sys
import threading
import unittest
import uuid

try:
    import pytest
    import requests
    from fastapi.testclient import TestClient
    from firebase_admin import auth
    from google.auth.credentials import AnonymousCredentials
    from google.cloud import firestore
except ImportError as missing:  # plain unittest runs (CI) have no pytest/admin test stack
    raise unittest.SkipTest(f"admin signup emulator test needs the thinkgrow-admin test environment: {missing}")


ADMIN_ROOT = Path(__file__).resolve().parents[2] / "thinkgrow-admin"
PLATFORM_ROOT = Path(__file__).resolve().parents[1]
if ADMIN_ROOT.is_dir():
    sys.path.insert(0, str(ADMIN_ROOT))
sys.path.insert(0, str(PLATFORM_ROOT))

try:
    from api.app import app
    from api.config import settings as admin_settings
except ImportError as missing:  # needs the sibling thinkgrow-admin checkout
    raise unittest.SkipTest(f"admin signup emulator test needs the sibling thinkgrow-admin repo: {missing}")


PROJECT = "demo-thinkgrow-admin"
AUTH_HOST, AUTH_PORT = "127.0.0.1", 9099
FIRESTORE_HOST, FIRESTORE_PORT = "127.0.0.1", 8080


def _port_open(host, port):
    try:
        with socket.create_connection((host, port), timeout=0.4):
            return True
    except OSError:
        return False


def _teacher_request(server, method, path, payload=None, cookie=None, origin="http://127.0.0.1:5200"):
    connection = HTTPConnection("127.0.0.1", server.server_port, timeout=25)
    headers = {}
    if payload is not None:
        headers.update({"Content-Type": "application/json", "Origin": origin})
    if cookie:
        headers["Cookie"] = cookie
    try:
        connection.request(method, path,
                           json.dumps(payload) if payload is not None else None,
                           headers=headers)
        response = connection.getresponse()
        body = response.read()
        return response.status, json.loads(body) if body else {}, dict(response.getheaders())
    finally:
        connection.close()


@pytest.mark.emulator
def test_admin_issue_approve_teacher_register_and_create_class_end_to_end():
    """AT01-05/07/10/12/13/18/20/21/23/24/25 across both separate apps."""
    if not (ADMIN_ROOT.is_dir() and admin_settings.firebase_project_id == PROJECT):
        pytest.skip("Requires sibling thinkgrow-admin repo configured for demo-thinkgrow-admin")
    if not (_port_open(AUTH_HOST, AUTH_PORT) and _port_open(FIRESTORE_HOST, FIRESTORE_PORT)):
        pytest.skip("Requires isolated Firebase Auth (9099) and Firestore (8080) emulators")

    # The teacher service receives only explicit loopback emulator configuration.
    os.environ["FIREBASE_AUTH_EMULATOR_HOST"] = f"{AUTH_HOST}:{AUTH_PORT}"
    os.environ["FIRESTORE_EMULATOR_HOST"] = f"{FIRESTORE_HOST}:{FIRESTORE_PORT}"
    os.environ["GCLOUD_PROJECT"] = PROJECT
    from cloud.api_server import ThreadingHTTPServer, handler_for
    from cloud.classroom_data import ClassroomDataService
    from cloud.config import Settings
    from cloud.identity import IdentityService

    teacher_settings = Settings.load({
        "THINKGROW_ENV": "emulator",
        "GCLOUD_PROJECT": PROJECT,
        "PORT": "5200",
        "THINKGROW_PUBLIC_ORIGIN": "http://127.0.0.1:5200",
        "FIREBASE_AUTH_EMULATOR_HOST": f"{AUTH_HOST}:{AUTH_PORT}",
        "FIRESTORE_EMULATOR_HOST": f"{FIRESTORE_HOST}:{FIRESTORE_PORT}",
        "THINKGROW_TEACHER_SIGNUP_MODE": "school_approval",
    })
    identity = IdentityService(teacher_settings)
    teacher_server = ThreadingHTTPServer(
        ("127.0.0.1", 0), handler_for(teacher_settings, identity_service=identity))
    teacher_thread = threading.Thread(target=teacher_server.serve_forever, daemon=True)
    db = firestore.Client(project=PROJECT, credentials=AnonymousCredentials())

    run_id = uuid.uuid4().hex[:12]
    admin_email = f"stage5-admin-{run_id}@example.invalid"
    teacher_email = f"stage5-teacher-{run_id}@example.invalid"
    admin_password = f"Admin-{uuid.uuid4().hex[:20]}!"
    teacher_password = f"Teacher-{uuid.uuid4().hex[:20]}!"
    admin_uid = teacher_uid = school_id = invite_id = request_id = teacher_id = class_id = None
    created_refs = []
    rate_ids_before = {doc.id for doc in db.collection("publicSignupRateLimits").stream()}
    now = __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat()

    try:
        teacher_thread.start()
        # Create a synthetic Firebase Auth admin; the app itself must still authorize
        # through the separate adminUsers allow-list and the real admin API session.
        auth_response = requests.post(
            f"http://{AUTH_HOST}:{AUTH_PORT}/identitytoolkit.googleapis.com/v1/accounts:signUp?key=demo-key",
            json={"email": admin_email, "password": admin_password, "returnSecureToken": True}, timeout=10)
        auth_response.raise_for_status()
        admin_auth = auth_response.json()
        admin_uid, admin_id_token = admin_auth["localId"], admin_auth["idToken"]
        permissions = ["schools.read", "schools.write", "invites.issue",
                       "join_requests.read", "join_requests.decide", "audit.read"]
        db.collection("adminUsers").document(admin_uid).set({
            "schema_version": 1, "uid": admin_uid, "email": admin_email,
            "active": True, "permissions": permissions, "revision": 1,
            "created_at": now, "updated_at": now,
        })

        with TestClient(app) as admin_client:
            origin = admin_settings.allowed_origins[0]
            login = admin_client.post("/api/admin/session", json={"id_token": admin_id_token},
                                       headers={"Origin": origin})
            assert login.status_code == 200, login.text
            csrf = login.json()["csrf_token"]
            session_cookie = login.cookies.get(admin_settings.cookie_name)
            assert session_cookie
            admin_client.cookies.set(admin_settings.cookie_name, session_cookie)
            admin_headers = {"Origin": origin, "x-csrf-token": csrf}

            # The administrator creates the school and issues a single-use code.
            school_response = admin_client.post(
                "/api/admin/schools", json={"name": f"합성통합초등학교-{run_id}", "region": "합성 지역"},
                headers=admin_headers)
            assert school_response.status_code == 201, school_response.text
            school_id = school_response.json()["school"]["school_id"]
            invite_response = admin_client.post(
                f"/api/admin/schools/{school_id}/invites", json={"max_uses": 1, "expires_days": 30},
                headers=admin_headers)
            assert invite_response.status_code == 201, invite_response.text
            invite_code = invite_response.json()["code"]
            invite_id = invite_response.json()["invite"]["invite_id"]

            # The teacher program previews and applies through its own HTTP routes.
            status, preview, _ = _teacher_request(
                teacher_server, "POST", "/api/essay/signup-school-preview", {"invite_code": invite_code})
            assert status == 200 and preview["can_signup"] is True, preview
            assert preview["school_name"] == f"합성통합초등학교-{run_id}"
            status, application, _ = _teacher_request(
                teacher_server, "POST", "/api/essay/join-requests", {
                    "invite_code": invite_code, "name": "합성 교사", "email": teacher_email,
                })
            assert status == 202, application
            request_id = application["request_id"]
            applicant_key = application["applicant_key"]
            assert application["status"] == "pending"
            with pytest.raises(identity.auth.UserNotFoundError):
                identity.auth.get_user_by_email(teacher_email, app=identity.app)

            # The actual administrator endpoint, not a seeded Firestore approval,
            # reserves the sole seat and writes the audit record.
            request_res = admin_client.get(f"/api/admin/join-requests/{request_id}")
            assert request_res.status_code == 200, request_res.text
            request = request_res.json()
            assert request["school_id"] == school_id and request["status"] == "pending"
            approval = admin_client.post(
                f"/api/admin/join-requests/{request_id}/approve",
                json={"expected_revision": request["revision"]}, headers=admin_headers)
            assert approval.status_code == 200, approval.text
            assert approval.json()["status"] == "approved"
            assert approval.json()["capacity_reserved"] is True
            assert invite_code not in approval.text
            status, public_state, _ = _teacher_request(
                teacher_server, "POST", "/api/essay/join-requests/status",
                {"request_id": request_id, "applicant_key": applicant_key})
            assert status == 200 and public_state["status"] == "approved", public_state
            assert "internal_note" not in public_state

            # Completion is only possible for this approved request/email/revision.
            status, rejected, _ = _teacher_request(
                teacher_server, "POST", "/api/essay/register", {
                    "request_id": request_id, "applicant_key": applicant_key,
                    "approval_revision": public_state["approval_revision"],
                    "email": f"different-{run_id}@example.invalid", "password": teacher_password,
                })
            assert status == 409 and rejected["code"] == "APPROVED_EMAIL_MISMATCH", rejected
            status, registration, _ = _teacher_request(
                teacher_server, "POST", "/api/essay/register", {
                    "request_id": request_id, "applicant_key": applicant_key,
                    "approval_revision": public_state["approval_revision"],
                    "email": teacher_email, "password": teacher_password,
                })
            assert status == 201 and registration["success"] is True, registration
            teacher_id = registration["id"]
            teacher_uid = identity.auth.get_user_by_email(teacher_email, app=identity.app).uid

            # Verify the teacher identity has the authoritative affiliation, and
            # then exercise authenticated class creation through the teacher API.
            teacher_profile = identity._teacher_profile(teacher_uid)
            assert teacher_profile["school_id"] == school_id
            assert teacher_profile["school_name"] == f"합성통합초등학교-{run_id}"
            assert teacher_profile["membership_status"] == "active"
            status, logged_in, login_headers = _teacher_request(
                teacher_server, "POST", "/api/essay/login",
                {"login": teacher_email, "password": teacher_password})
            assert status == 200 and logged_in["id"] == teacher_id, logged_in
            set_cookie = login_headers.get("Set-Cookie", "")
            cookie = set_cookie.split(";", 1)[0]
            assert cookie.startswith("__session=")
            status, created_class, _ = _teacher_request(
                teacher_server, "POST", "/api/essay/class",
                {"name": f"합성 4학년 1반-{run_id}", "grade": "4", "section": "1"}, cookie)
            assert status == 200, created_class
            class_id = created_class["id"]
            assert created_class["school_id"] == school_id
            status, forbidden, _ = _teacher_request(
                teacher_server, "POST", "/api/essay/class",
                {"name": "위조 학교 학급", "school_id": "sch_forged_other"}, cookie)
            assert status == 400 and forbidden["code"] == "INVALID_SCHOOL_ID", forbidden

            directory = admin_client.get(f"/api/admin/schools/{school_id}/members")
            assert directory.status_code == 200, directory.text
            members = directory.json()["members"]
            assert len(members) == 1 and members[0]["teacher_id"] == teacher_id
            assert members[0]["school_id"] == school_id

            # Verify the code itself is never persisted in the invite or audit data.
            invite_doc = db.collection("schoolInvites").document(invite_id).get().to_dict()
            assert invite_code not in json.dumps(invite_doc)
            audits = list(db.collection("adminAuditLogs").where("target_id", "==", request_id).stream())
            assert audits and all(invite_code not in json.dumps(a.to_dict()) for a in audits)

    finally:
        teacher_server.shutdown()
        teacher_server.server_close()
        teacher_thread.join(timeout=5)
        if teacher_uid:
            try:
                auth.delete_user(teacher_uid)
            except Exception:
                pass
        if admin_uid:
            try:
                auth.delete_user(admin_uid)
            except Exception:
                pass
        if teacher_id:
            for collection in ("teachers", "schoolMemberships", "teacherRecovery"):
                doc_id = teacher_uid if collection == "teacherRecovery" else teacher_id
                db.collection(collection).document(doc_id).delete()
        if teacher_uid:
            db.collection("uidMappings").document(teacher_uid).delete()
        if teacher_email:
            email_hash = hashlib.sha256(teacher_email.casefold().encode()).hexdigest()
            for collection in ("teacherEmails", "teacherJoinRequestEmailIndex"):
                db.collection(collection).document(email_hash).delete()
        if request_id:
            db.collection("teacherJoinRequests").document(request_id).delete()
            approval_rev = 2
            job_id = "signup_" + hashlib.sha256(f"{request_id}:{approval_rev}".encode()).hexdigest()[:40]
            db.collection("schoolSignupRequests").document(job_id).delete()
            for doc in db.collection("adminAuditLogs").where("target_id", "==", request_id).stream():
                doc.reference.delete()
        if invite_id:
            db.collection("schoolInvites").document(invite_id).delete()
        if school_id:
            db.collection("schools").document(school_id).delete()
        if class_id:
            db.collection("classes").document(class_id).delete()
            for doc in db.collection("auditLogs").where("target_id", "==", class_id).stream():
                doc.reference.delete()
        if admin_uid:
            db.collection("adminUsers").document(admin_uid).delete()
            for doc in db.collection("adminSessions").where("uid", "==", admin_uid).stream():
                doc.reference.delete()
        for doc in db.collection("publicSignupRateLimits").stream():
            if doc.id not in rate_ids_before:
                doc.reference.delete()
        db.close()
