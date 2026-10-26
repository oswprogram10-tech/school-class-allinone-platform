"""HTTP route dispatch for Together Inquiry Lab APIs and file transfer."""
import base64
from urllib.parse import parse_qs, quote, unquote, urlsplit
from .identity import IdentityError

def dispatch_inquiry_route(self, path, *, settings, identity_provider, inquiry_service_provider, account_setup_provider):
    identity = identity_provider
    inquiry_service = inquiry_service_provider
    account_setup = account_setup_provider
    if not path.startswith("/api/inquiry/"):
        return False
    action = path.removeprefix("/api/inquiry/")
    query = parse_qs(urlsplit(self.path).query)
    q = lambda key, default="": query.get(key, [default])[0]

    is_get = self.command in {"GET", "HEAD"}
    is_post = self.command == "POST"

    if not (is_get or is_post):
        return False

    try:
        # ---------------------------------------------------------
        # Public / Code Join Endpoints (student or unauthenticated)
        # ---------------------------------------------------------
        if action == "code-info" and is_get:
            code = q("code").strip().upper()
            svc = inquiry_service()
            result = svc.join_activity_by_code(code)
            self.send_json(200, result)
            return True

        if action == "join" and is_post:
            if self.headers.get("Origin", "") and self.headers.get("Origin", "") != settings.public_origin:
                self.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
                return True
            payload = self.read_json(max_bytes=64 * 1024)
            if payload is None:
                return True
            code = str(payload.get("code") or "").strip().upper()
            student_id = None
            set_cookie_header = None

            # 1. Try authenticated actor from session cookie
            if self.cookie_value():
                try:
                    actor = identity().session(self.cookie_value())
                    if actor.get("role") == "student":
                        student_id = actor["id"]
                except Exception:
                    actor = None

            # 2. Try credential login if not authenticated by cookie
            if not student_id:
                login = str(payload.get("login") or "").strip()
                password = str(payload.get("password") or "").strip()
                if login and password:
                    client_ip = self.client_address[0] if self.client_address else "local"
                    user, session = identity().login({"login": login, "password": password}, client_ip)
                    if user.get("role") == "student":
                        student_id = user["id"]
                        cookie = identity().cookie_header(session, settings.mode == "cloud")
                        set_cookie_header = (("Set-Cookie", cookie),)

            svc = inquiry_service()
            result = svc.join_activity_by_code(code, student_id)
            headers = set_cookie_header if set_cookie_header else ()
            self.send_json(200, result, headers=headers)
            return True

        # ---------------------------------------------------------
        # Authenticated Endpoints
        # ---------------------------------------------------------
        actor = identity().session(self.cookie_value())
        svc = inquiry_service()

        if is_get:
            if action == "student-activities":
                self.send_json(200, {"activities": svc.list_student_activities(actor)})
                return True
            if action == "classes":
                result = svc.list_teacher_classes(actor)
            elif action == "class-students":
                class_id = q("class_id")
                if not class_id:
                    raise IdentityError("class_id가 필요합니다.", 400, "INVALID_REQUEST")
                result = svc.list_class_students(actor, class_id)
            elif action == "available-resources":
                result = svc.get_available_resources(actor)
            elif action == "activities":
                class_id = q("class_id") or None
                result = svc.list_activities(actor, class_id)
            elif action == "activity":
                activity_id = q("id")
                if not activity_id:
                    raise IdentityError("활동 ID(id)가 필요합니다.", 400, "INVALID_REQUEST")
                result = svc.get_activity(actor, activity_id)
            elif action == "workspace":
                activity_id = q("activity_id")
                group_id = q("group_id") or None
                if not activity_id:
                    raise IdentityError("activity_id가 필요합니다.", 400, "INVALID_REQUEST")
                result = svc.get_group_workspace(actor, activity_id, group_id)
            elif action == "summary":
                activity_id = q("activity_id")
                if not activity_id:
                    raise IdentityError("activity_id가 필요합니다.", 400, "INVALID_REQUEST")
                result = svc.get_activity_summary(actor, activity_id)
            elif action == "groups-history":
                activity_id = q("activity_id")
                if not activity_id:
                    raise IdentityError("activity_id가 필요합니다.", 400, "INVALID_REQUEST")
                result = svc.get_group_history(actor, activity_id)
            elif action == "game-launch":
                activity_id = q("activity_id")
                game_id = q("game_id") or None
                if not activity_id:
                    raise IdentityError("activity_id가 필요합니다.", 400, "INVALID_REQUEST")
                result = svc.verify_game_launch(actor, activity_id, game_id)
            elif action == "files":
                activity_id = q("activity_id")
                group_id = q("group_id") or None
                if not activity_id:
                    raise IdentityError("activity_id가 필요합니다.", 400, "INVALID_REQUEST")
                result = svc.list_group_files(actor, activity_id, group_id)
                self.send_json(200, {"files": result})
                return True
            elif action == "file-slides":
                file_id = q("file_id")
                if not file_id:
                    raise IdentityError("file_id가 필요합니다.", 400, "INVALID_REQUEST")
                result = svc.get_group_file_slides(actor, file_id)
                self.send_json(200, result)
                return True
            elif action == "file-download":
                file_id = q("file_id")
                if not file_id:
                    raise IdentityError("file_id가 필요합니다.", 400, "INVALID_REQUEST")
                file_bytes, file_name, mime, file_type = svc.get_group_file(actor, file_id)
                is_attachment = q("download") == "1"
                disposition = "attachment" if is_attachment else "inline"
                headers = (
                    ("Content-Disposition", f"{disposition}; filename*=UTF-8''{quote(file_name)}"),
                    ("Content-Security-Policy", "default-src 'none'; sandbox"),
                    ("Cache-Control", "private, no-store"),
                    ("X-Content-Type-Options", "nosniff"),
                )
                self.reply(200, file_bytes, mime, headers=headers)
                return True
            elif action == "jigsaw-personal-summary":
                activity_id = q("activity_id")
                student_id = q("student_id") or None
                if not activity_id:
                    raise IdentityError("activity_id가 필요합니다.", 400, "INVALID_REQUEST")
                result = svc.get_personal_summary(actor, activity_id, student_id)
                self.send_json(200, result)
                return True
            elif action == "jigsaw-gate":
                activity_id = q("activity_id")
                group_id = q("group_id")
                if not activity_id or not group_id:
                    raise IdentityError("activity_id와 group_id가 필요합니다.", 400, "INVALID_REQUEST")
                result = svc.check_final_submission_gate(actor, activity_id, group_id)
                self.send_json(200, result)
                return True
            elif action == "jigsaw-events":
                activity_id = q("activity_id")
                group_id = q("group_id") or None
                student_id = q("student_id") or None
                if not activity_id:
                    raise IdentityError("activity_id가 필요합니다.", 400, "INVALID_REQUEST")
                result = svc.list_process_events(actor, activity_id, group_id, student_id)
                self.send_json(200, {"events": result})
                return True
            else:
                return False
            self.send_json(200, result)
            return True

        elif is_post:
            if self.headers.get("Origin", "") and self.headers.get("Origin", "") != settings.public_origin:
                self.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
                return True

            if action == "file-upload":
                try:
                    content_length = int(self.headers.get("Content-Length", 0))
                except (ValueError, TypeError):
                    content_length = 0

                if content_length > 28 * 1024 * 1024:
                    self.send_json(413, {"error": "파일 크기가 허용 범위(20MB)를 초과했습니다.", "code": "REQUEST_TOO_LARGE"})
                    return True

                content_type = self.headers.get("Content-Type", "")
                if "application/json" in content_type:
                    payload = self.read_json(max_bytes=28 * 1024 * 1024)
                    if payload is None:
                        return True
                    activity_id = payload.get("activity_id")
                    group_id = payload.get("group_id")
                    file_name = payload.get("file_name") or payload.get("filename")
                    base64_data = payload.get("base64") or payload.get("file_base64") or payload.get("content_base64") or ""
                    if not activity_id or not group_id or not file_name or not base64_data:
                        raise IdentityError("activity_id, group_id, file_name, base64 데이터가 필요합니다.", 400, "INVALID_REQUEST")
                    try:
                        raw_bytes = base64.b64decode(base64_data)
                    except Exception:
                        raise IdentityError("Base64 인코딩 형식이 올바르지 않습니다.", 400, "INVALID_REQUEST")
                    result = svc.upload_group_file(actor, activity_id, group_id, file_name, raw_bytes)
                    self.send_json(201, result)
                    return True
                else:
                    activity_id = q("activity_id")
                    group_id = q("group_id")
                    file_name = unquote(q("filename") or q("file_name"))
                    if not activity_id or not group_id or not file_name:
                        raise IdentityError("activity_id, group_id, filename 쿼리 매개변수가 필요합니다.", 400, "INVALID_REQUEST")
                    if content_length <= 0:
                        raise IdentityError("업로드할 파일 내용이 비어 있습니다.", 400, "EMPTY_FILE")
                    if content_length > 20 * 1024 * 1024:
                        self.send_json(413, {"error": "파일 크기가 허용 범위(20MB)를 초과했습니다.", "code": "REQUEST_TOO_LARGE"})
                        return True
                    raw_bytes = self.rfile.read(content_length)
                    result = svc.upload_group_file(actor, activity_id, group_id, file_name, raw_bytes)
                    self.send_json(201, result)
                    return True

            elif action == "file-delete":
                payload = self.read_json(max_bytes=64 * 1024)
                if payload is None:
                    return True
                file_id = payload.get("file_id")
                if not file_id:
                    raise IdentityError("file_id가 필요합니다.", 400, "INVALID_REQUEST")
                result = svc.delete_group_file(actor, file_id)
                self.send_json(200, result)
                return True

            payload = self.read_json(max_bytes=256 * 1024)
            if payload is None:
                return True

            if action == "activity-create":
                result = svc.create_activity(actor, payload)
                self.send_json(201, result)
                return True
            elif action == "activity-update":
                activity_id = payload.get("activity_id")
                if not activity_id:
                    raise IdentityError("activity_id가 필요합니다.", 400, "INVALID_REQUEST")
                result = svc.update_activity(actor, activity_id, payload)
                self.send_json(200, result)
                return True
            elif action == "activity-status":
                activity_id = payload.get("activity_id")
                status = payload.get("status")
                if not activity_id or not status:
                    raise IdentityError("activity_id와 status가 필요합니다.", 400, "INVALID_REQUEST")
                result = svc.set_activity_status(actor, activity_id, status)
                self.send_json(200, result)
                return True
            elif action == "activity-stage":
                activity_id = payload.get("activity_id")
                stage_index = int(payload.get("stage_index", 0))
                if not activity_id:
                    raise IdentityError("activity_id가 필요합니다.", 400, "INVALID_REQUEST")
                result = svc.set_activity_stage(actor, activity_id, stage_index)
                self.send_json(200, result)
                return True
            elif action == "activity-clone":
                activity_id = payload.get("activity_id")
                if not activity_id:
                    raise IdentityError("activity_id가 필요합니다.", 400, "INVALID_REQUEST")
                result = svc.clone_activity(actor, activity_id)
                self.send_json(201, result)
                return True
            elif action == "activity-delete":
                activity_id = payload.get("activity_id")
                if not activity_id:
                    raise IdentityError("activity_id가 필요합니다.", 400, "INVALID_REQUEST")
                result = svc.delete_activity(actor, activity_id)
                self.send_json(200, result)
                return True
            elif action == "groups-auto":
                activity_id = payload.get("activity_id")
                group_size = int(payload.get("group_size", 4))
                method = payload.get("method", "random")
                if not activity_id:
                    raise IdentityError("activity_id가 필요합니다.", 400, "INVALID_REQUEST")
                result = svc.auto_assign_groups(actor, activity_id, group_size, method)
                self.send_json(200, result)
                return True
            elif action == "groups-manual":
                activity_id = payload.get("activity_id")
                groups_data = payload.get("groups")
                if not activity_id or not groups_data:
                    raise IdentityError("activity_id와 groups 정보가 필요합니다.", 400, "INVALID_REQUEST")
                result = svc.manual_assign_groups(actor, activity_id, groups_data)
                self.send_json(200, result)
                return True
            elif action == "roles-rotate":
                activity_id = payload.get("activity_id")
                group_id = payload.get("group_id")
                if not activity_id:
                    raise IdentityError("activity_id가 필요합니다.", 400, "INVALID_REQUEST")
                result = svc.rotate_group_roles(actor, activity_id, group_id)
                self.send_json(200, result)
                return True
            elif action == "groups-restore":
                activity_id = payload.get("activity_id")
                history_id = payload.get("history_id")
                if not activity_id or not history_id:
                    raise IdentityError("activity_id와 history_id가 필요합니다.", 400, "INVALID_REQUEST")
                result = svc.restore_group_snapshot(actor, activity_id, history_id)
                self.send_json(200, result)
                return True
            elif action == "notes-sync":
                activity_id = payload.get("activity_id")
                group_id = payload.get("group_id")
                if not activity_id or not group_id:
                    raise IdentityError("activity_id와 group_id가 필요합니다.", 400, "INVALID_REQUEST")
                result = svc.sync_shared_notes(actor, activity_id, group_id, payload)
                status_code = 409 if result.get("conflict") else 200
                self.send_json(status_code, result)
                return True
            elif action == "card-add":
                activity_id = payload.get("activity_id")
                group_id = payload.get("group_id")
                if not activity_id or not group_id:
                    raise IdentityError("activity_id와 group_id가 필요합니다.", 400, "INVALID_REQUEST")
                result = svc.add_idea_card(actor, activity_id, group_id, payload)
                self.send_json(201, result)
                return True
            elif action == "reflection-update":
                activity_id = payload.get("activity_id")
                group_id = payload.get("group_id")
                if not activity_id or not group_id:
                    raise IdentityError("activity_id와 group_id가 필요합니다.", 400, "INVALID_REQUEST")
                result = svc.update_group_reflection(actor, activity_id, group_id, payload)
                self.send_json(200, result)
                return True
            elif action == "exit-ticket-submit":
                activity_id = payload.get("activity_id")
                if not activity_id:
                    raise IdentityError("activity_id가 필요합니다.", 400, "INVALID_REQUEST")
                result = svc.submit_exit_ticket(actor, activity_id, payload)
                self.send_json(200, result)
                return True
            elif action == "teacher-note-save":
                activity_id = payload.get("activity_id")
                group_id = payload.get("group_id")
                note = payload.get("note", "")
                if not activity_id or not group_id:
                    raise IdentityError("activity_id와 group_id가 필요합니다.", 400, "INVALID_REQUEST")
                result = svc.save_teacher_note(actor, activity_id, group_id, note)
                self.send_json(200, result)
                return True
            elif action == "file-delete":
                file_id = payload.get("file_id")
                if not file_id:
                    raise IdentityError("file_id가 필요합니다.", 400, "INVALID_REQUEST")
                result = svc.delete_group_file(actor, file_id)
                self.send_json(200, result)
                return True
            elif action == "jigsaw-topics":
                activity_id = payload.get("activity_id")
                if not activity_id:
                    raise IdentityError("activity_id가 필요합니다.", 400, "INVALID_REQUEST")
                result = svc.configure_jigsaw_topics(actor, activity_id, payload)
                self.send_json(200, result)
                return True
            elif action == "jigsaw-assign":
                activity_id = payload.get("activity_id")
                if not activity_id:
                    raise IdentityError("activity_id가 필요합니다.", 400, "INVALID_REQUEST")
                result = svc.assign_jigsaw_groups(actor, activity_id, payload)
                self.send_json(200, result)
                return True
            elif action == "jigsaw-stage":
                activity_id = payload.get("activity_id")
                if not activity_id:
                    raise IdentityError("activity_id가 필요합니다.", 400, "INVALID_REQUEST")
                result = svc.set_jigsaw_stage(actor, activity_id, payload)
                self.send_json(200, result)
                return True
            elif action == "jigsaw-personal-summary":
                activity_id = payload.get("activity_id")
                if not activity_id:
                    raise IdentityError("activity_id가 필요합니다.", 400, "INVALID_REQUEST")
                result = svc.save_personal_summary(actor, activity_id, payload)
                self.send_json(200, result)
                return True
            elif action == "jigsaw-explain-report":
                activity_id = payload.get("activity_id")
                if not activity_id:
                    raise IdentityError("activity_id가 필요합니다.", 400, "INVALID_REQUEST")
                result = svc.report_jigsaw_explanation(actor, activity_id, payload)
                self.send_json(200, result)
                return True
            elif action == "jigsaw-explain-confirm":
                activity_id = payload.get("activity_id")
                if not activity_id:
                    raise IdentityError("activity_id가 필요합니다.", 400, "INVALID_REQUEST")
                result = svc.confirm_jigsaw_explanation(actor, activity_id, payload)
                self.send_json(200, result)
                return True
            elif action == "jigsaw-exemption":
                activity_id = payload.get("activity_id")
                if not activity_id:
                    raise IdentityError("activity_id가 필요합니다.", 400, "INVALID_REQUEST")
                result = svc.set_student_jigsaw_exemption(actor, activity_id, payload)
                self.send_json(200, result)
                return True
            elif action == "jigsaw-final-submit":
                activity_id = payload.get("activity_id")
                group_id = payload.get("group_id")
                if not activity_id or not group_id:
                    raise IdentityError("activity_id와 group_id가 필요합니다.", 400, "INVALID_REQUEST")
                result = svc.submit_final_jigsaw(actor, activity_id, group_id, payload)
                self.send_json(200, result)
                return True
            else:
                return False
    except Exception as error:
        self.identity_error(error)
        return True
    return False

