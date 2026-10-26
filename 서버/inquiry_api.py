"""HTTP API dispatcher for '함께 탐구실' (Together Inquiry Lab).

Handles teacher activity control, group formation, role rotation,
student join by code/QR, workspace synchronization with optimistic locking,
group reflections, private exit tickets, and teacher observation summaries.
"""

from __future__ import annotations

import base64
import json
import os
import threading
from http.cookies import SimpleCookie, CookieError
from urllib.parse import parse_qs, quote, unquote, urlparse
from typing import Any, Dict, Optional

from .inquiry_service import InquiryError, InquiryService
from .essay_api import cookie_token, store as essay_store, EssayError, set_cookie


_inquiry_store: Optional[InquiryService] = None
_inquiry_lock = threading.Lock()


def get_inquiry_service() -> InquiryService:
    global _inquiry_store
    with _inquiry_lock:
        if _inquiry_store is None:
            _inquiry_store = InquiryService(
                os.environ.get(
                    "ESSAY_DB_PATH",
                    os.path.join(os.path.dirname(__file__), "data", "essay_assessment.sqlite3"),
                )
            )
        return _inquiry_store


def authenticate_actor(handler) -> Dict[str, Any]:
    """Retrieve authenticated user from essay_session cookie."""
    token = cookie_token(handler)
    if not token:
        raise InquiryError("로그인이 필요합니다.", 401)
    try:
        user = essay_store().authenticate(token)
        return user
    except EssayError as err:
        raise InquiryError(str(err), getattr(err, "status", 401))


def dispatch(handler) -> bool:
    parsed = urlparse(handler.path)
    if not parsed.path.startswith("/api/inquiry/"):
        return False

    action = parsed.path[len("/api/inquiry/") :]
    service = get_inquiry_service()

    try:
        payload: Dict[str, Any] = {}
        query = parse_qs(parsed.query)
        q = lambda key, default="": query.get(key, [default])[0]

        if handler.command == "POST":
            if not handler.same_origin():
                raise InquiryError("다른 사이트의 요청은 허용되지 않습니다.", 403)
            length = int(handler.headers.get("Content-Length", 0))
            max_limit = (28 * 1024 * 1024) if action == "file-upload" else 512000
            if length < 0 or length > max_limit:
                raise InquiryError("요청 크기가 너무 큽니다.", 413)

            content_type = handler.headers.get("Content-Type", "")
            if action == "file-upload" and "application/json" not in content_type:
                # Raw binary stream handled directly in file-upload action block
                pass
            else:
                raw_body = handler.rfile.read(length).decode("utf-8") or "{}"
                payload = json.loads(raw_body)
                if not isinstance(payload, dict):
                    raise InquiryError("JSON 객체가 필요합니다.", 400)
        elif handler.command != "GET":
            raise InquiryError("지원하지 않는 요청 메서드입니다.", 405)

        # -------------------------------------------------------------
        # Public / Code Join Endpoints (student or unauthenticated entry)
        # -------------------------------------------------------------
        if action == "code-info" and handler.command == "GET":
            code = q("code").strip().upper()
            result = service.join_activity_by_code(code)
            handler.json_response(200, result)
            return True

        if action == "join" and handler.command == "POST":
            code = str(payload.get("code") or "").strip().upper()
            student_id = None
            try:
                user = authenticate_actor(handler)
                if user.get("role") == "student":
                    student_id = user["id"]
            except InquiryError:
                # Never accept raw unauthenticated student_id from payload!
                # If valid student credentials are provided, attempt authentication.
                login = str(payload.get("login") or "").strip()
                password = str(payload.get("password") or "").strip()
                if login and password:
                    try:
                        token, logged_in_user = essay_store().login({"login": login, "password": password})
                        if logged_in_user.get("role") == "student":
                            student_id = logged_in_user["id"]
                            set_cookie(handler, token)
                    except EssayError as e:
                        raise InquiryError(str(e), getattr(e, "status", 401))

            result = service.join_activity_by_code(code, student_id)
            handler.json_response(200, result)
            return True

        # -------------------------------------------------------------
        # Authenticated Endpoints
        # -------------------------------------------------------------
        user = authenticate_actor(handler)
        actor = user["id"]
        role = user.get("role")

        # --- Student Home: only activities assigned to this student ---
        if action == "student-activities" and handler.command == "GET":
            activities = service.list_student_activities(actor)
            handler.json_response(200, {"activities": activities})
            return True

        # --- Teacher Activity Management ---
        if action == "classes" and handler.command == "GET":
            # List teacher's classes with student counts
            with service.read_connection() as db:
                service._verify_teacher(db, actor)
                classes = db.execute(
                    """
                    SELECT c.id, c.name, c.grade, c.section,
                           (SELECT COUNT(*) FROM class_members m WHERE m.class_id=c.id AND m.status='active') AS student_count
                    FROM classes c
                    WHERE c.teacher_id=? AND c.status='active'
                    ORDER BY c.created_at
                    """,
                    (actor,),
                ).fetchall()
                handler.json_response(200, [dict(c) for c in classes])
            return True

        if action == "class-students" and handler.command == "GET":
            class_id = q("class_id")
            if not class_id:
                raise InquiryError("class_id가 필요합니다.", 400)
            with service.read_connection() as db:
                service._verify_class_owner(db, actor, class_id)
                students = db.execute(
                    """
                    SELECT u.id, u.display_name, cm.number
                    FROM class_members cm
                    JOIN users u ON u.id=cm.student_id
                    WHERE cm.class_id=? AND cm.status='active' AND u.status='active'
                    ORDER BY CAST(cm.number AS INTEGER), u.display_name
                    """,
                    (class_id,),
                ).fetchall()
                handler.json_response(200, [dict(s) for s in students])
            return True

        if action == "available-resources" and handler.command == "GET":
            # Returns available quizzes and games to link
            with service.read_connection() as db:
                service._verify_teacher(db, actor)
                problems = db.execute(
                    """
                    SELECT id, title, body, evaluation_mode, created_at
                    FROM problems
                    WHERE author_id=? AND status='active'
                    ORDER BY created_at DESC LIMIT 50
                    """,
                    (actor,),
                ).fetchall()

            # Import available games scanner from start_server
            from .start_server import scan_available_games

            games = scan_available_games()
            handler.json_response(
                200,
                {
                    "quizzes": [dict(p) for p in problems],
                    "games": games,
                },
            )
            return True

        if action == "activities" and handler.command == "GET":
            class_id = q("class_id") or None
            results = service.list_activities(actor, class_id)
            handler.json_response(200, results)
            return True

        if action == "activity-create" and handler.command == "POST":
            activity = service.create_activity(actor, payload)
            handler.json_response(201, activity)
            return True

        if action == "activity" and handler.command == "GET":
            activity_id = q("id")
            if not activity_id:
                raise InquiryError("활동 ID(id)가 필요합니다.", 400)
            data = service.get_activity(actor, activity_id)
            handler.json_response(200, data)
            return True

        if action == "activity-update" and handler.command == "POST":
            activity_id = payload.get("activity_id")
            if not activity_id:
                raise InquiryError("activity_id가 필요합니다.", 400)
            activity = service.update_activity(actor, activity_id, payload)
            handler.json_response(200, activity)
            return True

        if action == "activity-status" and handler.command == "POST":
            activity_id = payload.get("activity_id")
            status = payload.get("status")
            if not activity_id or not status:
                raise InquiryError("activity_id와 status가 필요합니다.", 400)
            res = service.set_activity_status(actor, activity_id, status)
            handler.json_response(200, res)
            return True

        if action == "activity-stage" and handler.command == "POST":
            activity_id = payload.get("activity_id")
            stage_index = int(payload.get("stage_index", 0))
            if not activity_id:
                raise InquiryError("activity_id가 필요합니다.", 400)
            res = service.set_activity_stage(actor, activity_id, stage_index)
            handler.json_response(200, res)
            return True

        if action == "activity-clone" and handler.command == "POST":
            activity_id = payload.get("activity_id")
            if not activity_id:
                raise InquiryError("activity_id가 필요합니다.", 400)
            cloned = service.clone_activity(actor, activity_id)
            handler.json_response(201, cloned)
            return True

        if action == "activity-delete" and handler.command == "POST":
            activity_id = payload.get("activity_id")
            if not activity_id:
                raise InquiryError("activity_id가 필요합니다.", 400)
            res = service.delete_activity(actor, activity_id)
            handler.json_response(200, res)
            return True

        # --- Group Formation & Roles ---
        if action == "groups-auto" and handler.command == "POST":
            activity_id = payload.get("activity_id")
            group_size = int(payload.get("group_size", 4))
            method = payload.get("method", "random")
            if not activity_id:
                raise InquiryError("activity_id가 필요합니다.", 400)
            groups = service.auto_assign_groups(actor, activity_id, group_size, method)
            handler.json_response(200, groups)
            return True

        if action == "groups-manual" and handler.command == "POST":
            activity_id = payload.get("activity_id")
            groups_data = payload.get("groups")
            if not activity_id or not groups_data:
                raise InquiryError("activity_id와 groups 정보가 필요합니다.", 400)
            groups = service.manual_assign_groups(actor, activity_id, groups_data)
            handler.json_response(200, groups)
            return True

        if action == "roles-rotate" and handler.command == "POST":
            activity_id = payload.get("activity_id")
            group_id = payload.get("group_id")
            if not activity_id:
                raise InquiryError("activity_id가 필요합니다.", 400)
            groups = service.rotate_group_roles(actor, activity_id, group_id)
            handler.json_response(200, groups)
            return True

        if action == "groups-history" and handler.command == "GET":
            activity_id = q("activity_id")
            if not activity_id:
                raise InquiryError("activity_id가 필요합니다.", 400)
            history = service.get_group_history(actor, activity_id)
            handler.json_response(200, history)
            return True

        if action == "groups-restore" and handler.command == "POST":
            activity_id = payload.get("activity_id")
            history_id = payload.get("history_id")
            if not activity_id or not history_id:
                raise InquiryError("activity_id와 history_id가 필요합니다.", 400)
            groups = service.restore_group_snapshot(actor, activity_id, history_id)
            handler.json_response(200, groups)
            return True

        # --- Workspace (Shared notes, Cards, Reflection, Exit Tickets) ---
        if action == "workspace" and handler.command == "GET":
            activity_id = q("activity_id")
            group_id = q("group_id") or None
            if not activity_id:
                raise InquiryError("activity_id가 필요합니다.", 400)
            workspace = service.get_group_workspace(actor, activity_id, group_id)
            handler.json_response(200, workspace)
            return True

        if action == "notes-sync" and handler.command == "POST":
            activity_id = payload.get("activity_id")
            group_id = payload.get("group_id")
            if not activity_id or not group_id:
                raise InquiryError("activity_id와 group_id가 필요합니다.", 400)
            res = service.sync_shared_notes(actor, activity_id, group_id, payload)
            status_code = 409 if res.get("conflict") else 200
            handler.json_response(status_code, res)
            return True

        if action == "card-add" and handler.command == "POST":
            activity_id = payload.get("activity_id")
            group_id = payload.get("group_id")
            if not activity_id or not group_id:
                raise InquiryError("activity_id와 group_id가 필요합니다.", 400)
            res = service.add_idea_card(actor, activity_id, group_id, payload)
            handler.json_response(201, res)
            return True

        if action == "reflection-update" and handler.command == "POST":
            activity_id = payload.get("activity_id")
            group_id = payload.get("group_id")
            if not activity_id or not group_id:
                raise InquiryError("activity_id와 group_id가 필요합니다.", 400)
            res = service.update_group_reflection(actor, activity_id, group_id, payload)
            handler.json_response(200, res)
            return True

        if action == "exit-ticket-submit" and handler.command == "POST":
            activity_id = payload.get("activity_id")
            if not activity_id:
                raise InquiryError("activity_id가 필요합니다.", 400)
            res = service.submit_exit_ticket(actor, activity_id, payload)
            handler.json_response(200, res)
            return True

        # --- Teacher Observation & Live Summary ---
        if action == "teacher-note-save" and handler.command == "POST":
            activity_id = payload.get("activity_id")
            group_id = payload.get("group_id")
            note = payload.get("note", "")
            if not activity_id or not group_id:
                raise InquiryError("activity_id와 group_id가 필요합니다.", 400)
            res = service.save_teacher_note(actor, activity_id, group_id, note)
            handler.json_response(200, res)
            return True

        if action == "summary" and handler.command == "GET":
            activity_id = q("activity_id")
            if not activity_id:
                raise InquiryError("activity_id가 필요합니다.", 400)
            summary = service.get_activity_summary(actor, activity_id)
            handler.json_response(200, summary)
            return True

        if action == "game-launch" and handler.command == "GET":
            activity_id = q("activity_id")
            game_id = q("game_id") or None
            if not activity_id:
                raise InquiryError("activity_id가 필요합니다.", 400)
            res = service.verify_game_launch(actor, activity_id, game_id)
            handler.json_response(200, res)
            return True

        # --- Group File Management & Presentation (PDF·PPTX) ---
        if action == "files" and handler.command == "GET":
            activity_id = q("activity_id")
            group_id = q("group_id") or None
            if not activity_id:
                raise InquiryError("activity_id가 필요합니다.", 400)
            files = service.list_group_files(actor, activity_id, group_id)
            handler.json_response(200, {"files": files})
            return True

        if action == "file-slides" and handler.command == "GET":
            file_id = q("file_id")
            if not file_id:
                raise InquiryError("file_id가 필요합니다.", 400)
            slides = service.get_group_file_slides(actor, file_id)
            handler.json_response(200, slides)
            return True

        if action == "file-download" and handler.command == "GET":
            file_id = q("file_id")
            if not file_id:
                raise InquiryError("file_id가 필요합니다.", 400)
            file_bytes, file_name, mime, file_type = service.get_group_file(actor, file_id)
            is_attachment = q("download") == "1"
            disposition = "attachment" if is_attachment else "inline"
            handler.send_response(200)
            handler.send_header("Content-Type", mime)
            handler.send_header("Content-Length", str(len(file_bytes)))
            handler.send_header("Content-Disposition", f"{disposition}; filename*=UTF-8''{quote(file_name)}")
            handler.send_header("Content-Security-Policy", "default-src 'none'; sandbox")
            handler.send_header("Cache-Control", "private, no-store")
            handler.send_header("X-Content-Type-Options", "nosniff")
            handler.end_headers()
            handler.wfile.write(file_bytes)
            return True

        if action == "file-upload" and handler.command == "POST":
            content_type = handler.headers.get("Content-Type", "")
            if "application/json" in content_type:
                activity_id = payload.get("activity_id")
                group_id = payload.get("group_id")
                file_name = payload.get("file_name") or payload.get("filename")
                base64_data = payload.get("base64") or payload.get("file_base64") or payload.get("content_base64") or ""
                if not activity_id or not group_id or not file_name or not base64_data:
                    raise InquiryError("activity_id, group_id, file_name, base64 데이터가 필요합니다.", 400)
                try:
                    raw_bytes = base64.b64decode(base64_data)
                except Exception:
                    raise InquiryError("Base64 인코딩 형식이 올바르지 않습니다.", 400)
            else:
                activity_id = q("activity_id")
                group_id = q("group_id")
                file_name = unquote(q("filename") or q("file_name"))
                if not activity_id or not group_id or not file_name:
                    raise InquiryError("activity_id, group_id, filename 쿼리 매개변수가 필요합니다.", 400)
                length = int(handler.headers.get("Content-Length", 0))
                if length <= 0:
                    raise InquiryError("업로드할 파일 내용이 비어 있습니다.", 400)
                if length > 20 * 1024 * 1024:
                    raise InquiryError("파일 크기가 허용 범위(20MB)를 초과했습니다.", 413)
                raw_bytes = handler.rfile.read(length)

            res = service.upload_group_file(actor, activity_id, group_id, file_name, raw_bytes)
            handler.json_response(201, res)
            return True

        if action == "file-delete" and handler.command == "POST":
            file_id = payload.get("file_id")
            if not file_id:
                raise InquiryError("file_id가 필요합니다.", 400)
            res = service.delete_group_file(actor, file_id)
            handler.json_response(200, res)
            return True

        # --- Jigsaw Learning Routes ---
        if action == "jigsaw-personal-summary" and handler.command == "GET":
            activity_id = q("activity_id")
            student_id = q("student_id") or None
            if not activity_id:
                raise InquiryError("activity_id가 필요합니다.", 400)
            res = service.get_personal_summary(actor, activity_id, student_id)
            handler.json_response(200, res)
            return True

        if action == "jigsaw-gate" and handler.command == "GET":
            activity_id = q("activity_id")
            group_id = q("group_id")
            if not activity_id or not group_id:
                raise InquiryError("activity_id와 group_id가 필요합니다.", 400)
            res = service.check_final_submission_gate(actor, activity_id, group_id)
            handler.json_response(200, res)
            return True

        if action == "jigsaw-events" and handler.command == "GET":
            activity_id = q("activity_id")
            group_id = q("group_id") or None
            student_id = q("student_id") or None
            if not activity_id:
                raise InquiryError("activity_id가 필요합니다.", 400)
            res = service.list_process_events(actor, activity_id, group_id, student_id)
            handler.json_response(200, {"events": res})
            return True

        if action == "jigsaw-topics" and handler.command == "POST":
            activity_id = payload.get("activity_id")
            if not activity_id:
                raise InquiryError("activity_id가 필요합니다.", 400)
            res = service.configure_jigsaw_topics(actor, activity_id, payload)
            handler.json_response(200, res)
            return True

        if action == "jigsaw-assign" and handler.command == "POST":
            activity_id = payload.get("activity_id")
            if not activity_id:
                raise InquiryError("activity_id가 필요합니다.", 400)
            res = service.assign_jigsaw_groups(actor, activity_id, payload)
            handler.json_response(200, res)
            return True

        if action == "jigsaw-stage" and handler.command == "POST":
            activity_id = payload.get("activity_id")
            if not activity_id:
                raise InquiryError("activity_id가 필요합니다.", 400)
            res = service.set_jigsaw_stage(actor, activity_id, payload)
            handler.json_response(200, res)
            return True

        if action == "jigsaw-personal-summary" and handler.command == "POST":
            activity_id = payload.get("activity_id")
            if not activity_id:
                raise InquiryError("activity_id가 필요합니다.", 400)
            res = service.save_personal_summary(actor, activity_id, payload)
            handler.json_response(200, res)
            return True

        if action == "jigsaw-explain-report" and handler.command == "POST":
            activity_id = payload.get("activity_id")
            if not activity_id:
                raise InquiryError("activity_id가 필요합니다.", 400)
            res = service.report_jigsaw_explanation(actor, activity_id, payload)
            handler.json_response(200, res)
            return True

        if action == "jigsaw-explain-confirm" and handler.command == "POST":
            activity_id = payload.get("activity_id")
            if not activity_id:
                raise InquiryError("activity_id가 필요합니다.", 400)
            res = service.confirm_jigsaw_explanation(actor, activity_id, payload)
            handler.json_response(200, res)
            return True

        if action == "jigsaw-exemption" and handler.command == "POST":
            activity_id = payload.get("activity_id")
            if not activity_id:
                raise InquiryError("activity_id가 필요합니다.", 400)
            res = service.set_student_jigsaw_exemption(actor, activity_id, payload)
            handler.json_response(200, res)
            return True

        if action == "jigsaw-final-submit" and handler.command == "POST":
            activity_id = payload.get("activity_id")
            group_id = payload.get("group_id")
            if not activity_id or not group_id:
                raise InquiryError("activity_id와 group_id가 필요합니다.", 400)
            res = service.submit_final_jigsaw(actor, activity_id, group_id, payload)
            handler.json_response(200, res)
            return True

        raise InquiryError(f"알 수 없는 요청 경로입니다: {action}", 404)

    except InquiryError as err:
        handler.json_response(err.status, {"error": str(err)})
        return True
    except Exception as err:
        handler.json_response(500, {"error": f"서버 내부 오류: {str(err)}"})
        return True
