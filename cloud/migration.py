"""Teacher-confirmed, non-destructive import of allowlisted local class data.

The migration format excludes credentials and places student work and other
historical records in a private archive. It creates new online question copies
and draft assignments in an existing teacher-owned class; it never overwrites
an existing online record or activates archived policy/state automatically.
"""
import copy
import base64
import hashlib
import io
import json
import re
import zipfile
from datetime import datetime, timedelta, timezone

from .identity import IdentityError
from .learning_common import iso as _iso


MIGRATION_FORMAT = "think-grow-local-migration/v2"
SUPPORTED_MIGRATION_FORMATS = {"think-grow-local-migration/v1", MIGRATION_FORMAT}
MAX_MIGRATION_PROBLEMS = 100
MAX_MIGRATION_ASSIGNMENTS = 200
MAX_MIGRATION_STUDENTS = 200
MAX_MIGRATION_RECORDS = 3000
MAX_MIGRATION_RECORD_BYTES = 256 * 1024
REVIEW_KEYS = ("alignment", "language", "evidence", "fairness")
_SOURCE_ID = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
MIGRATION_RECORD_CATEGORIES = frozenset({
    "answers", "answer_versions", "grading_results", "grading_scores", "feedback",
    "assignment_resubmission_policies", "essay_exceptions",
    "audit_logs", "essay_retake_options", "essay_policies", "essay_privacy_requests",
    "retention_policies", "retention_deletion_logs", "class_teacher_grants",
    "student_processing_permissions", "curriculum_releases", "standards",
    "problem_learning_specs", "observations", "self_reflections", "answer_revisions",
    "game_activity_logs", "lesson_templates", "classroom_ai_promises",
    "student_ai_acknowledgments", "scaffold_usage_logs", "student_support_profiles",
    "teacher_voice_feedbacks", "peer_review_pairs", "peer_reviews",
    "ai_virtual_deliberations", "student_portfolios", "school_record_drafts",
    "local_evidence_records", "general_tasks", "general_task_records", "announcements",
    "announcement_reads", "class_timers", "focus_guides", "class_boards", "class_pickers",
    "game_content_sets", "game_content_sessions", "game_content_participants",
    "game_content_progress", "game_content_attempts", "inquiry_activities", "inquiry_groups",
    "inquiry_group_members", "inquiry_shared_notes", "inquiry_group_reflections",
    "inquiry_exit_tickets", "inquiry_teacher_notes", "inquiry_group_history",
    "inquiry_personal_summaries", "inquiry_process_events", "inquiry_files", "essay_library",
    "essay_ai_proposals", "essay_common_receipts", "votes",
})
MAX_MIGRATION_GAME_PACKAGES = 20
MAX_MIGRATION_GAME_BYTES = 5 * 1024 * 1024
_FORBIDDEN_RECORD_KEYS = frozenset({
    "password", "password_hash", "secret_hash", "encrypted_key", "api_key", "token",
    "token_hash", "session_token", "recovery_code", "private_key", "cookie", "join_code",
    "entry_code", "offline_key", "file_blob", "content_blob", "authorization", "refresh_token",
    "email", "ip", "ip_address", "user_agent",
})
_FORBIDDEN_RECORD_KEY_FRAGMENTS = (
    "password", "api_key", "secret", "credential", "cookie", "private_key",
    "access_token", "refresh_token", "session_token", "recovery_code", "join_code",
    "entry_code", "offline_key", "authorization", "email", "ip_address", "user_agent",
)
_REVIEW_REQUIRED_CATEGORIES = frozenset({
    "essay_policies", "essay_privacy_requests", "retention_policies", "retention_deletion_logs",
    "class_teacher_grants", "student_processing_permissions",
})
_CURRICULUM_CATEGORIES = frozenset({"curriculum_releases", "standards", "problem_learning_specs"})


def _digest(value):
    import json
    body = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def _canonical_record(value):
    import json
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _contains_forbidden_record_key(value):
    if isinstance(value, dict):
        return any(str(key).lower() in _FORBIDDEN_RECORD_KEYS
                   or any(fragment in str(key).lower() for fragment in _FORBIDDEN_RECORD_KEY_FRAGMENTS)
                   or _contains_forbidden_record_key(item) for key, item in value.items())
    if isinstance(value, list):
        return any(_contains_forbidden_record_key(item) for item in value)
    return False


class MigrationMixin:
    def _migration_problem_package(self, item, created_at=""):
        source_problem = item.get("problem") if isinstance(item, dict) else None
        rubrics = item.get("rubrics") if isinstance(item, dict) else None
        if not isinstance(source_problem, dict) or not isinstance(rubrics, list) or len(rubrics) > 30:
            raise IdentityError("이관 파일의 문제·평가 기준 형식을 확인해 주세요.", 400, "INVALID_MIGRATION_PACKAGE")
        problem = {key: copy.deepcopy(source_problem.get(key)) for key in (
            "title", "grade", "subject", "unit", "body", "model_answer", "hint",
            "evaluation_mode", "show_hint", "teacher_memo", "char_limit",
            "question_type", "question_config") if key in source_problem}
        package = {
            "format": "think-grow-package/v1",
            "exported_at": created_at or "1970-01-01T00:00:00+00:00",
            "problem": problem,
            "rubrics": [{key: copy.deepcopy(row.get(key)) for key in (
                "label", "max_score", "description", "level_guide", "student_description")}
                for row in rubrics if isinstance(row, dict)],
            # Source curriculum IDs and previous review approvals are never copied.
            # The imported question must be reviewed again before publication.
            "learning_spec": {"standard_ids": [], "review": {key: False for key in REVIEW_KEYS}},
        }
        package["manifest"] = {"sha256": _digest(package), "schema_version": 7}
        return package

    def _validate_migration_package(self, actor, payload):
        self._teacher(actor)
        package = payload.get("package")
        target_class_id = payload.get("target_class_id")
        student_map = payload.get("student_map")
        if not isinstance(package, dict) or package.get("format") not in SUPPORTED_MIGRATION_FORMATS:
            raise IdentityError("생각쑥쑥 이관 파일 형식 또는 버전이 올바르지 않습니다.", 400, "INVALID_MIGRATION_PACKAGE")
        allowed = {"format", "created_at", "source", "students", "problems", "assignments", "excluded", "import_policy"}
        if package["format"] == MIGRATION_FORMAT:
            allowed |= {"records", "record_count", "game_packages"}
        if set(package) != allowed:
            raise IdentityError("이관 파일의 항목 구성이 올바르지 않습니다.", 400, "INVALID_MIGRATION_PACKAGE")
        source = package.get("source")
        source_class = source.get("class") if isinstance(source, dict) else None
        if (not isinstance(source_class, dict) or source.get("application") != "생각쑥쑥"
                or not isinstance(target_class_id, str) or not target_class_id
                or len(target_class_id) > 128):
            raise IdentityError("원본·대상 학급 정보를 확인해 주세요.", 400, "INVALID_MIGRATION_PACKAGE")
        students = package.get("students")
        problems = package.get("problems")
        assignments = package.get("assignments")
        if (not isinstance(students, list) or len(students) > MAX_MIGRATION_STUDENTS
                or not isinstance(problems, list) or len(problems) > MAX_MIGRATION_PROBLEMS
                or not isinstance(assignments, list) or len(assignments) > MAX_MIGRATION_ASSIGNMENTS):
            raise IdentityError("학급별 이관 한도를 넘었거나 목록 형식이 올바르지 않습니다.", 413, "MIGRATION_LIMIT_EXCEEDED")
        records = package.get("records", {})
        record_count = 0
        if package["format"] == MIGRATION_FORMAT:
            if not isinstance(records, dict) or set(records) - MIGRATION_RECORD_CATEGORIES:
                raise IdentityError("허용되지 않은 이관 자료 유형이 포함되어 있습니다.", 400, "MIGRATION_CATEGORY_NOT_ALLOWED")
            for category, rows in records.items():
                if not isinstance(rows, list):
                    raise IdentityError("이관 자료 목록 형식이 올바르지 않습니다.", 400, "INVALID_MIGRATION_PACKAGE")
                record_count += len(rows)
                seen_record_ids = set()
                for row in rows:
                    if not isinstance(row, dict):
                        raise IdentityError("이관 자료 항목 형식이 올바르지 않습니다.", 400, "INVALID_MIGRATION_PACKAGE")
                    source_record_id = row.get("source_id")
                    if not isinstance(source_record_id, str) or not _SOURCE_ID.fullmatch(source_record_id):
                        raise IdentityError("이관 자료 원본 식별자를 확인해 주세요.", 400, "INVALID_MIGRATION_PACKAGE")
                    if source_record_id in seen_record_ids:
                        raise IdentityError("이관 자료 안에 중복 원본 식별자가 있습니다.", 400, "INVALID_MIGRATION_PACKAGE")
                    seen_record_ids.add(source_record_id)
                    encoded = _canonical_record(row)
                    if len(encoded) > MAX_MIGRATION_RECORD_BYTES:
                        raise IdentityError("개별 이관 자료가 허용 크기를 넘었습니다.", 413, "MIGRATION_RECORD_TOO_LARGE")
                    if _contains_forbidden_record_key(row):
                        raise IdentityError("계정·인증·접속 비밀정보는 이관할 수 없습니다.", 400, "MIGRATION_SECRET_NOT_ALLOWED")
            if record_count != package.get("record_count") or record_count > MAX_MIGRATION_RECORDS:
                raise IdentityError("이관 자료 건수 또는 한도를 확인해 주세요.", 413, "MIGRATION_LIMIT_EXCEEDED")
        game_previews = self._inspect_migration_game_packages(actor, package.get("game_packages", []))
        source_ids = [row.get("source_id") for row in students if isinstance(row, dict)]
        problem_ids = [row.get("source_id") for row in problems if isinstance(row, dict)]
        assignment_ids = [row.get("source_id") for row in assignments if isinstance(row, dict)]
        if (len(source_ids) != len(students) or len(set(source_ids)) != len(source_ids)
                or any(not isinstance(value, str) or not _SOURCE_ID.fullmatch(value) for value in source_ids)
                or len(problem_ids) != len(problems) or len(set(problem_ids)) != len(problem_ids)
                or any(not isinstance(value, str) or not _SOURCE_ID.fullmatch(value) for value in problem_ids)
                or len(assignment_ids) != len(assignments) or len(set(assignment_ids)) != len(assignment_ids)
                or any(not isinstance(value, str) or not _SOURCE_ID.fullmatch(value) for value in assignment_ids)):
            raise IdentityError("이관 파일에 중복되거나 잘못된 원본 식별자가 있습니다.", 400, "INVALID_MIGRATION_PACKAGE")
        if not isinstance(student_map, dict) or set(student_map) != set(source_ids):
            raise IdentityError("원본 학생 전체를 대상 온라인 학생과 연결해 주세요.", 400, "MIGRATION_STUDENT_MAP_REQUIRED")
        if any(not isinstance(value, str) or not value or len(value) > 128 for value in student_map.values()):
            raise IdentityError("학생 연결 정보를 확인해 주세요.", 400, "INVALID_MIGRATION_PACKAGE")
        if len(set(student_map.values())) != len(student_map):
            raise IdentityError("서로 다른 원본 학생을 같은 온라인 학생에 연결할 수 없습니다.", 400, "MIGRATION_STUDENT_MAP_CONFLICT")

        uid = self._teacher_uid(actor)
        self.identity.authorize_teacher_class(uid, target_class_id, "assign", roster=True)
        online_students = self.classroom.list_students(actor, target_class_id)
        online_ids = {row.get("id") for row in online_students}
        if not set(student_map.values()).issubset(online_ids):
            raise IdentityError("선택한 온라인 학생이 대상 학급에 없습니다.", 403, "MIGRATION_STUDENT_MAP_DENIED")

        problem_ids_set = set(problem_ids)
        if not problem_ids:
            raise IdentityError("가져올 문제가 없습니다.", 400, "INVALID_MIGRATION_PACKAGE")
        previews = []
        for item in problems:
            converted = self._migration_problem_package(item, package.get("created_at", ""))
            previews.append(self.preview_problem_package(actor, converted))
        for row in assignments:
            if not isinstance(row, dict) or row.get("problem_source_id") not in problem_ids_set:
                raise IdentityError("과제가 이관 파일 안의 문제를 참조하지 않습니다.", 400, "INVALID_MIGRATION_PACKAGE")
            sid = row.get("student_source_id")
            if sid is not None and sid not in student_map:
                raise IdentityError("과제 대상 학생의 연결 정보가 없습니다.", 400, "INVALID_MIGRATION_PACKAGE")
        fingerprint = _digest({"package": package, "target_class_id": target_class_id, "student_map": student_map})
        return package, target_class_id, student_map, previews, game_previews, fingerprint

    def _inspect_migration_game_packages(self, actor, packages):
        if not isinstance(packages, list) or len(packages) > MAX_MIGRATION_GAME_PACKAGES:
            raise IdentityError("이관 게임 수가 허용 범위를 넘었습니다.", 413, "MIGRATION_LIMIT_EXCEEDED")
        if not packages:
            return []
        total_bytes = 0
        previews = []
        seen = set()
        for item in packages:
            if (not isinstance(item, dict) or set(item) != {
                    "source_id", "title", "version", "runtime_type", "package_base64"}):
                raise IdentityError("게임 이관 항목 형식이 올바르지 않습니다.", 400, "INVALID_MIGRATION_PACKAGE")
            source_id = item.get("source_id")
            encoded = item.get("package_base64")
            if not isinstance(source_id, str) or not _SOURCE_ID.fullmatch(source_id) or source_id in seen:
                raise IdentityError("게임 원본 식별자가 중복되거나 올바르지 않습니다.", 400, "INVALID_MIGRATION_PACKAGE")
            seen.add(source_id)
            if not isinstance(encoded, str) or len(encoded) > 7 * 1024 * 1024:
                raise IdentityError("게임 패키지의 인코딩 크기가 허용 범위를 넘었습니다.", 413, "MIGRATION_LIMIT_EXCEEDED")
            try:
                raw = base64.b64decode(encoded, validate=True)
                with zipfile.ZipFile(io.BytesIO(raw), "r") as archive:
                    names = archive.namelist()
                    if len(names) > 1000 or "manifest.json" not in names:
                        raise ValueError("manifest or file count")
                    total_unpacked = sum(info.file_size for info in archive.infolist())
                    if total_unpacked > 100 * 1024 * 1024:
                        raise ValueError("unpacked size")
                    manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
            except Exception as error:
                raise IdentityError("게임 패키지 ZIP 형식 또는 manifest.json을 확인해 주세요.", 400,
                                    "INVALID_MIGRATION_GAME_PACKAGE") from error
            total_bytes += len(raw)
            if not raw or total_bytes > MAX_MIGRATION_GAME_BYTES:
                raise IdentityError("게임 패키지 총 용량이 5MB를 넘습니다.", 413, "MIGRATION_LIMIT_EXCEEDED")
            runtime = (manifest.get("runtime") or {}).get("type") if isinstance(manifest, dict) else None
            if runtime != item.get("runtime_type"):
                raise IdentityError("게임 실행 유형이 manifest와 일치하지 않습니다.", 400, "INVALID_MIGRATION_GAME_PACKAGE")
            if runtime == "static":
                if self.game_service_provider is None:
                    raise IdentityError("정적 게임 검증 서비스를 사용할 수 없습니다.", 503, "GAME_VALIDATION_UNAVAILABLE")
                inspection = self.game_service_provider().inspect_submission(actor, {"package_base64": encoded})
                preview = {"source_id": source_id, "title": inspection.get("title", item.get("title", "")),
                           "version": inspection.get("version", item.get("version", "")), "runtime_type": runtime}
            elif runtime in {"server", "container", "node_server", "python_server"}:
                if self.server_game_service_provider is None:
                    raise IdentityError("서버형 게임 검증 서비스를 사용할 수 없습니다.", 503, "GAME_VALIDATION_UNAVAILABLE")
                inspection = self.server_game_service_provider().inspect_server_game(
                    actor, {"package_base64": encoded})
                if inspection.get("valid") is not True:
                    raise IdentityError("서버형 게임이 격리 검사 기준을 통과하지 못했습니다.", 400,
                                        "MIGRATION_GAME_INSPECTION_FAILED")
                preview = {"source_id": source_id,
                           "title": (inspection.get("manifest") or {}).get("name", item.get("title", "")),
                           "version": (inspection.get("manifest") or {}).get("version", item.get("version", "")),
                           "runtime_type": runtime}
            else:
                raise IdentityError("지원하지 않는 게임 실행 유형입니다.", 400, "UNSUPPORTED_GAME_RUNTIME")
            previews.append(preview)
        return previews

    def preview_migration(self, actor, payload):
        package, target_class_id, student_map, previews, game_previews, fingerprint = self._validate_migration_package(actor, payload)
        return {
            "format": MIGRATION_FORMAT,
            "preview_hash": _digest({"teacher_id": actor["id"], "fingerprint": fingerprint}),
            "source_class": package["source"]["class"].get("name", "원본 학급"),
            "target_class_id": target_class_id,
            "student_count": len(package["students"]),
            "problem_count": len(previews),
            "assignment_count": len(package["assignments"]),
            "game_package_count": len(game_previews),
            "game_titles": [row["title"] for row in game_previews],
            "record_count": package.get("record_count", 0),
            "record_category_counts": {key: len(rows) for key, rows in package.get("records", {}).items()},
            "problem_titles": [row["title"] for row in previews],
            "warnings": [
                "문제는 새 온라인 문제은행 사본(초안)으로 생성됩니다.",
                "과제는 대상 학급에 비공개 초안으로 생성되며 자동 공개되지 않습니다.",
                "학생은 이미 대상 온라인 학급에 등록되어 있어야 하며, 연결은 교사가 직접 지정합니다.",
                "과제·학생별 재제출 허용 상태는 비공개 이관 보관함에 보존되지만, 새 과제 초안에서는 자동으로 허용되지 않습니다.",
                "계정·인증정보·API 키·실행 중인 접속 코드는 이관하지 않습니다.",
                "기록·확장 자료는 온라인의 비공개 이관 보관함에 보존되며 일반 화면에서 자동 활성화되지 않습니다.",
                "학교 승인·개인정보·보존 정책은 온라인에서 다시 확인해야 합니다.",
                "교육과정 원본 식별자와 검수 이력은 참고용으로 보존되며 온라인에서 다시 연결·검토해야 합니다.",
                "투표와 게임 세션은 종료 상태로 보존되며 기존 참여 코드·실시간 세션은 재사용되지 않습니다.",
                "첨부 바이너리와 질문·답안 미디어는 이관하지 않습니다.",
                "게임 파일은 서버 검사 후 격리·검토 대기 상태로 제출되며 설치·공개되지 않습니다.",
            ],
        }

    @staticmethod
    def _migration_record_links(record, target_class_id, target_teacher_id, student_map, problem_map, assignment_map):
        source_refs = {}
        target_refs = {"class_id": target_class_id}
        for key, value in record.items():
            if not key.endswith("_id") or not isinstance(value, str):
                continue
            source_refs[key] = value
            if key in {"student_id", "reviewer_id", "reviewee_id"}:
                target_refs[key] = student_map.get(value)
            elif key in {"created_by", "teacher_id", "author_id", "owner_id", "actor_id",
                         "grader_id", "updated_by", "configured_by"}:
                target_refs[key] = target_teacher_id
            elif key == "class_id":
                target_refs[key] = target_class_id
            elif key == "problem_id":
                target_refs[key] = problem_map.get(value)
            elif key == "assignment_id":
                target_refs[key] = assignment_map.get(value)
        return source_refs, {key: value for key, value in target_refs.items() if value is not None}

    def _archive_migration_records(self, actor, package, job_id, target_class_id, student_map,
                                   problem_map, assignment_map):
        records = package.get("records", {})
        owner_id = actor["id"]
        teacher_id = self._teacher(actor)
        imported = 0
        for category, rows in records.items():
            for row in rows:
                source_record_id = row["source_id"]
                record_id = _digest({"job": job_id, "category": category, "source_id": source_record_id})
                ref = self.db.collection("migrationRecords").document(record_id)
                snapshot = ref.get()
                payload_hash = _digest(row)
                if snapshot.exists:
                    current = snapshot.to_dict() or {}
                    if (current.get("owner_id") != owner_id or current.get("job_id") != job_id
                            or current.get("payload_hash") != payload_hash):
                        raise IdentityError("이관 보관함의 기존 항목과 충돌했습니다.", 409, "MIGRATION_RECORD_CONFLICT")
                    continue
                source_refs, target_refs = self._migration_record_links(
                    row, target_class_id, owner_id, student_map, problem_map, assignment_map)
                if category == "audit_logs":
                    review_state = "historical_unverified"
                elif category in _CURRICULUM_CATEGORIES:
                    review_state = "requires_relink_and_review"
                elif category in _REVIEW_REQUIRED_CATEGORIES:
                    review_state = "pending_online_confirmation"
                else:
                    review_state = "archived_not_activated"
                ref.set({
                    "id": record_id, "owner_id": owner_id, "teacher_uid": teacher_id,
                    "job_id": job_id, "category": category, "source_record_id": source_record_id,
                    "source_class_id": package["source"]["class"]["id"],
                    "target_class_id": target_class_id, "source_refs": source_refs,
                    "target_refs": target_refs, "record": copy.deepcopy(row),
                    "payload_hash": payload_hash, "review_state": review_state,
                    "imported_at": datetime.now(timezone.utc),
                })
                imported += 1
        return imported

    def import_migration(self, actor, payload):
        if payload.get("reviewed") is not True:
            raise IdentityError("미리보기와 개인정보 포함 여부를 확인한 뒤 이관을 확정해 주세요.", 400, "MIGRATION_REVIEW_REQUIRED")
        package, target_class_id, student_map, previews, game_previews, fingerprint = self._validate_migration_package(actor, payload)
        expected = _digest({"teacher_id": actor["id"], "fingerprint": fingerprint})
        if payload.get("preview_hash") != expected:
            raise IdentityError("파일·대상 학급·학생 연결이 미리보기 후 바뀌었습니다. 다시 검토해 주세요.", 409, "MIGRATION_PREVIEW_CHANGED")

        job_id = _digest({"teacher_id": actor["id"], "fingerprint": fingerprint})
        job_ref = self.db.collection("migrationImports").document(job_id)
        job_snap = job_ref.get()
        job = job_snap.to_dict() if job_snap.exists else None
        if job and job.get("status") == "completed":
            return copy.deepcopy(job.get("result") or {})
        if job and job.get("status") == "running":
            updated = job.get("updated_at")
            if isinstance(updated, datetime) and updated > datetime.now(timezone.utc) - timedelta(minutes=5):
                raise IdentityError("같은 이관 작업이 진행 중입니다. 잠시 후 상태를 다시 확인해 주세요.", 409, "MIGRATION_IN_PROGRESS")

        problem_map = dict((job or {}).get("problem_map") or {})
        assignment_map = dict((job or {}).get("assignment_map") or {})
        game_map = dict((job or {}).get("game_map") or {})
        now = datetime.now(timezone.utc)
        job_ref.set({"owner_id": actor["id"], "target_class_id": target_class_id,
                     "fingerprint": fingerprint, "status": "running", "problem_map": problem_map,
                     "assignment_map": assignment_map, "game_map": game_map, "updated_at": now,
                     "created_at": (job or {}).get("created_at", now)}, merge=True)
        try:
            for item, preview in zip(package["problems"], previews):
                source_id = item["source_id"]
                if source_id in problem_map:
                    continue
                converted = self._migration_problem_package(item, package.get("created_at", ""))
                migration_key = _digest({"job": job_id, "kind": "problem", "source_id": source_id})
                imported = self.import_problem_package(actor, {
                    "package": converted, "preview_hash": preview["preview_hash"],
                    "reviewed": True, "_migration_key": migration_key,
                })
                problem_map[source_id] = imported["id"]
                job_ref.set({"problem_map": problem_map, "updated_at": datetime.now(timezone.utc)}, merge=True)

            for assignment in package["assignments"]:
                source_id = assignment["source_id"]
                if source_id in assignment_map:
                    continue
                source_student_id = assignment.get("student_source_id")
                created = self.assessment.create_assignment(actor, {
                    "problem_id": problem_map[assignment["problem_source_id"]],
                    "class_id": target_class_id,
                    "student_id": student_map[source_student_id] if source_student_id else None,
                    "starts_at": assignment.get("starts_at"),
                    "due_at": assignment.get("due_at"),
                    "allow_late": assignment.get("allow_late") is True,
                    "draft": True,
                    "_migration_key": _digest({"job": job_id, "kind": "assignment", "source_id": source_id}),
                })
                assignment_map[source_id] = created["id"]
                job_ref.set({"assignment_map": assignment_map, "updated_at": datetime.now(timezone.utc)}, merge=True)

            archived_record_count = self._archive_migration_records(
                actor, package, job_id, target_class_id, student_map, problem_map, assignment_map)

            for item in package.get("game_packages", []):
                source_id = item["source_id"]
                if source_id in game_map:
                    continue
                migration_key = _digest({"job": job_id, "kind": "game", "source_id": source_id})
                game_payload = {"package_base64": item["package_base64"], "privacy_confirmed": True,
                                "_migration_key": migration_key}
                if item["runtime_type"] == "static":
                    imported_game = self.game_service_provider().submit_game_package(actor, game_payload)
                else:
                    imported_game = self.server_game_service_provider().submit_server_game(actor, game_payload)
                game_map[source_id] = imported_game["id"]
                job_ref.set({"game_map": game_map, "updated_at": datetime.now(timezone.utc)}, merge=True)

            result = {"job_id": job_id, "status": "completed", "target_class_id": target_class_id,
                      "problem_count": len(problem_map), "assignment_count": len(assignment_map),
                      "game_package_count": len(game_map),
                      "record_count": archived_record_count,
                      "record_category_counts": {key: len(rows) for key, rows in package.get("records", {}).items()},
                      "note": "문제와 과제는 새 초안으로 복사했습니다. 추가 기록은 비공개 이관 보관함에 보존되며 온라인 기능에 자동 반영되지는 않습니다."}
            # Keep only the aggregate receipt after success. Source-to-student
            # mappings are deliberately not retained after the idempotent job ends.
            job_ref.set({"status": "completed", "result": result, "problem_map": {},
                         "assignment_map": {}, "game_map": {}, "updated_at": datetime.now(timezone.utc)}, merge=True)
            return result
        except Exception as error:
            job_ref.set({"status": "partial", "problem_map": problem_map,
                         "assignment_map": assignment_map, "game_map": game_map,
                         "updated_at": datetime.now(timezone.utc),
                         "error_code": getattr(error, "code", "MIGRATION_PARTIAL")}, merge=True)
            raise
