"""Owned local-demo regression + real Chromium/API/Firestore/Storage workflow.

Invoked only by firebase_local.py stage2 inside freshly started, non-persistent
demo emulators. No live credentials, production project, exports or deployments.
"""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from http.client import HTTPConnection
from http.cookies import SimpleCookie
from http.server import ThreadingHTTPServer
import base64
import copy
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import threading

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from cloud.api_server import handler_for
from cloud.config import Settings, EMULATOR_HOSTS
from cloud.account_setup import defaults
from cloud.identity import IdentityService
from test_firebase_assessment_data import reviewed_problem, synthetic_package
from test_firebase_inquiry import make_test_pptx
from test_firebase_game_submissions import _package


def browser_pdf():
    """Valid synthetic PDF: accurate xref offsets and standard local font."""
    stream = b"BT /F1 24 Tf 60 700 Td (Stage2 Synthetic PDF) Tj ET"
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>",
               b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
               b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    result = b"%PDF-1.4\n"; offsets = [0]
    for index, obj in enumerate(objects, 1):
        offsets.append(len(result))
        result += str(index).encode() + b" 0 obj\n" + obj + b"\nendobj\n"
    xref = len(result)
    result += b"xref\n0 6\n0000000000 65535 f \n"
    result += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets[1:])
    return result + f"trailer << /Size 6 /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()


def main():
    settings = Settings.load()
    if (settings.mode != "emulator" or settings.project_id != "demo-think-grow"
            or any(os.environ.get(key) != value for key, value in EMULATOR_HOSTS.items())
            or os.environ.get("GOOGLE_APPLICATION_CREDENTIALS") or os.environ.get("FIREBASE_TOKEN")):
        raise RuntimeError("Stage 2 refuses anything except the owned local demo emulators")
    full_regression = os.environ.get("THINKGROW_STAGE2_BROWSER_ONLY") != "1"
    if full_regression:
        from scripts.firebase_emulator_smoke import run
        run()  # The existing mandatory regression suite must finish without skips.
    else:
        print("Diagnostic browser-only run: mandatory emulator regression is NOT included", flush=True)
    server = ThreadingHTTPServer(("127.0.0.1", 0), None)
    origin = f"http://127.0.0.1:{server.server_port}"
    settings = replace(settings, port=server.server_port, public_origin=origin,
                       onboarding_required=True, student_qr_login_required=True)
    identity = IdentityService(settings)
    server.RequestHandlerClass = handler_for(settings, ROOT / "dist/firebase/hosting", identity_service=identity)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    def call(path, payload=None, cookie="", expected=200):
        conn = HTTPConnection("127.0.0.1", server.server_port, timeout=45)
        try:
            headers = {"Origin": origin, "Content-Type": "application/json", "Cookie": "__session=" + cookie}
            conn.request("POST" if payload is not None else "GET", path,
                         json.dumps(payload) if payload is not None else None, headers)
            response = conn.getresponse()
            body = response.read()
            result = json.loads(body)
            if response.status != expected:
                raise RuntimeError(f"Synthetic fixture API failed: {path.split('?')[0]}: {response.status}: {result.get('code', '')}")
            jar = SimpleCookie(); jar.load(response.getheader("Set-Cookie", ""))
            return result, jar["__session"].value if "__session" in jar else ""
        finally:
            conn.close()
    def teacher(label, approved=True):
        login = "stage2-" + label + "-" + secrets.token_hex(6) + "@example.invalid"
        password = "Synthetic-Stage2-" + secrets.token_urlsafe(18)
        profile, _ = call("/api/essay/register", {"name": "합성 교사 " + label, "login": login, "password": password}, expected=201)
        _, cookie = call("/api/essay/login", {"login": login, "password": password})
        if approved:
            document = defaults(); document.update(school="합성 학교 (실제 승인 아님)", acknowledged=True)
            call("/api/essay/teacher-setup-save", {"revision": 0, "complete": True, "document": document,
                "policy": {**{key: "로컬 합성 시험 정책" for key in ("purpose", "items", "retention", "contact",
                    "deletion_procedure", "backup_retention", "consent_procedure", "confirmation_note")}, "approved": True},
                "cloud_approvals": {"school_processing": "approved", "overseas_storage": "approved",
                    "public_endpoint": "approved", "approver": "합성 담당자", "reference": "로컬 합성 시험"}}, cookie)
        return {"id": profile["id"], "login": login, "password": password, "cookie": cookie}
    try:
        a, b, pending = teacher("A"), teacher("B"), teacher("pending", False)
        reviewer = teacher("reviewer")
        reviewer_doc = identity.db.collection("teachers").document(reviewer["id"]).get().to_dict()
        os.environ["THINKGROW_GAME_PACKAGE_REVIEWER_UIDS"] = reviewer_doc["uid"]  # Synthetic local server only.
        class_a, _ = call("/api/essay/class", {"name": "합성 A반", "grade": "4", "section": "1"}, a["cookie"])
        class_b, _ = call("/api/essay/class", {"name": "합성 B반", "grade": "4", "section": "2"}, b["cookie"])
        students = []
        for owner, room, label in ((a, class_a, "A1"), (a, class_a, "A2"), (b, class_b, "B1")):
            pupil, _ = call("/api/essay/student", {"class_id": room["id"], "name": "합성 학생 " + label, "number": str(len(students) + 1)}, owner["cookie"])
            pupil["name"] = "합성 학생 " + label
            students.append(pupil)
        lesson_a, _ = call("/api/essay/lesson-open", {"class_id": class_a["id"], "minutes": 60}, a["cookie"])
        lesson_b, _ = call("/api/essay/lesson-open", {"class_id": class_b["id"], "minutes": 60}, b["cookie"])
        package = synthetic_package()
        preview, _ = call("/api/essay/curriculum-preview", {"package": package}, a["cookie"])
        call("/api/essay/curriculum-import", {"package": preview["package"], "preview_hash": preview["preview_hash"], "reviewed": True}, a["cookie"])
        standards, _ = call("/api/essay/curriculum?query=SYN-ASSESS", cookie=a["cookie"])
        configs = {
            "essay": {}, "true_false": {"correct_answer": True, "max_score": 10},
            "multiple_choice": {"options": [{"id": "choice-a", "text": "증발"}, {"id": "choice-b", "text": "동결"}], "correct_option_id": "choice-a", "max_score": 10},
            "matching": {"left_items": [{"id": "animal-camel", "text": "낙타"}, {"id": "animal-bear", "text": "북극곰"}], "right_items": [{"id": "home-desert", "text": "사막"}, {"id": "home-ice", "text": "빙하"}], "pairs": [{"left_id": "animal-camel", "right_id": "home-desert"}, {"left_id": "animal-bear", "right_id": "home-ice"}], "points_per_pair": 5},
            "ordering": {"items": [{"id": "egg-stage", "text": "알"}, {"id": "frog-stage", "text": "개구리"}], "max_score": 10},
            "short_answer": {"canonical_answer": "증발", "max_score": 10},
            "fill_in_blank": {"blanks": [{"id": "gap-a", "canonical_answer": "증발", "max_score": 10}]}}
        assignments, problems = [], []
        for kind, config in configs.items():
            payload = copy.deepcopy(reviewed_problem(standards["standards"][0]["id"]))
            payload["problem"].update(title="Stage2 " + kind, question_type=kind, question_config=config,
                                      model_answer="SYNTHETIC-PRIVATE-MODEL")
            if kind == "fill_in_blank": payload["problem"]["body"] = "물이 기체가 되는 현상은 [[blank:gap-a]]입니다."
            problem, _ = call("/api/essay/problem", payload, a["cookie"])
            problems.append(problem)
            now = datetime.now(timezone.utc)
            assignment, _ = call("/api/essay/assignment", {"problem_id": problem["id"], "class_id": class_a["id"],
                "starts_at": (now - timedelta(minutes=5)).isoformat(), "due_at": (now + timedelta(days=1)).isoformat()}, a["cookie"])
            assignments.append({"id": assignment["id"], "kind": kind, "problem_id": problem["id"], "title": "Stage2 " + kind})
        pdf = browser_pdf()
        call("/api/essay/attachment-add", {"problem_id": problems[0]["id"], "name": "synthetic-reference.pdf",
            "mime": "application/pdf", "base64": base64.b64encode(pdf).decode()}, a["cookie"])
        activity, _ = call("/api/inquiry/activity-create", {"class_id": class_a["id"], "title": "Stage2 함께 탐구",
            "learning_goal": "합성 자료를 함께 설명합니다.", "stages": ["탐색", "토의", "발표"]}, a["cookie"], expected=201)
        call("/api/inquiry/groups-auto", {"activity_id": activity["id"], "group_size": 2}, a["cookie"])
        call("/api/inquiry/activity-status", {"activity_id": activity["id"], "status": "in_progress"}, a["cookie"])
        fixture = {"origin": origin, "emulatorRegressionIncluded": full_regression, "teachers": {"a": a, "b": b, "pending": pending, "reviewer": reviewer},
            "classes": {"a": class_a, "b": class_b}, "students": students, "lessons": [lesson_a, lesson_b],
            "assignments": assignments, "activity": activity,
            "files": {"pdf": base64.b64encode(pdf).decode(), "pptx": base64.b64encode(make_test_pptx("Stage2 Synthetic Slide", ["Synthetic body"])).decode(),
                      "game": _package("stage2-synthetic-game", body="Stage2 isolated game")}}
        # Synthetic credentials are passed through a private child pipe, never
        # command arguments, source files, screenshots or the public report.
        result = subprocess.run(["node", "tests/run_online_stage2_browser.js"], input=json.dumps(fixture),
                                text=True, encoding="utf-8", cwd=ROOT, timeout=420)
        return result.returncode
    finally:
        server.shutdown(); server.server_close(); thread.join(5)
        # firebase_local owns the fresh, non-persistent emulators. Their shutdown
        # discards these demo fixtures; no exports or production records exist.


if __name__ == "__main__":
    raise SystemExit(main())
