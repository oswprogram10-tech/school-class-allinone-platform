"""Firestore-backed learning extensions and collaborative classroom service.

Implements unmigrated Phase 4 learning extensions, classroom grants, lesson tokens,
offline student keys, archive operations, privacy requests, answer diff comparison,
common class feedback, longitudinal statistics, problem packages, dual rubrics,
scaffold tracking, lesson templates, AI promises, student support profiles,
voice feedback, and teacher-moderated anonymous peer reviews.
"""
import base64
import copy
import difflib
import hashlib
import hmac
import json
import re
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone

from .identity import IdentityError, _digest, _email_key, _timestamp
from .assessment_data import REVIEW_KEYS
from .learning_common import iso as _iso, safe_id as _safe_id, text as _text
from .learning_peer_review import DEFAULT_PEER_ALIASES, PeerReviewMixin

try:
    from .question_types import QUESTION_TYPES, validate_question_config, QuestionValidationError
    from .migration import MigrationMixin
except ImportError:
    from question_types import QUESTION_TYPES, validate_question_config, QuestionValidationError
    from migration import MigrationMixin

try:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
except ImportError:
    AESGCM = None

# Public Actions Contract
READ_ACTIONS: frozenset[str] = frozenset({
    "class-grants",
    "lesson-preflight",
    "offline-key",
    "memberships",
    "archived-classes",
    "audit",
    "privacy-requests",
    "compare",
    "statistics",
    "package-export",
    "problem-shares",
    "problem-share-detail",
    "lesson-templates",
    "lesson-template-detail",
    "rubric-templates",
    "reflections-summary",
    "learning-analysis",
    "ai-promise",
    "support-profile",
    "voice-feedback",
    "peer-review-task",
    "peer-reviews-teacher",
    "peer-reviews-received",
    "processing-permissions",
})

WRITE_ACTIONS: frozenset[str] = frozenset({
    "class-grant-save",
    "lesson-open",
    "lesson-close",
    "class-archive",
    "library-archive",
    "privacy-request",
    "privacy-review",
    "common-feedback",
    "package-preview",
    "package-import",
    "migration-preview",
    "migration-import",
    "problem-share-publish",
    "problem-share-withdraw",
    "scaffold-view",
    "lesson-template-clone",
    "remedial-assign",
    "game-event",
    "game-reflection-assign",
    "ai-promise-save",
    "ai-promise-ack",
    "support-profile-save",
    "voice-feedback-save",
    "peer-pairs-assign",
    "peer-review-submit",
    "peer-review-moderate",
    "peer-review-report",
    "processing-save",
})

# Newly introduced collections managed by this service
COLLECTIONS: tuple[str, ...] = (
    "studentOfflineKeys",
    "privacyRequests",
    "commonFeedbackReceipts",
    "scaffoldUsageLogs",
    "lessonTemplates",
    "classroomAiPromises",
    "studentAiAcknowledgments",
    "gameActivityLogs",
    "supportProfiles",
    "voiceFeedbacks",
    "peerReviewPairs",
    "peerReviews",
    "problemShares",
    "migrationImports",
    "migrationRecords",
)

CLASS_ACTIONS = ("read", "assign", "grade", "publish", "export", "analyze", "game")
ALLOWED_RESPONSE_MODES = {"text", "drawing", "mixed", "voice_alternative"}
# A teacher voice-feedback clip is capped at 8 MiB of decoded audio. The JSON
# request may carry the base64 expansion of that payload; only the decoded size
# is limited here.
MAX_VOICE_MEDIA_BYTES = 8 * 1024 * 1024
PROBLEM_SHARE_REUSE_TERMS_VERSION = "teacher-classroom-reuse-v1"
PROBLEM_BUNDLE_FORMAT = "think-grow-problem-bundle/v1"
PROBLEM_BUNDLE_MAX_ITEMS = 30
PROBLEM_SHARE_MAX_SNAPSHOT_BYTES = 512 * 1024
PROBLEM_SHARE_MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024
FORBIDDEN_CLINICAL_TERMS = ("adhd", "자폐", "장애", "난독", "우울", "진단", "disorder", "syndrome", "deficit")

LEVEL_TEMPLATES = {
    "3_level": [
        {"score": 0, "label": "미도달", "description": "현상을 관찰하지 못하거나 오개념을 보임"},
        {"score": 1, "label": "보통", "description": "현상을 관찰했으나 까닭 설명이 불완전함"},
        {"score": 2, "label": "우수", "description": "관찰 근거를 바탕으로 상태 변화 까닭을 바르게 설명함"},
    ],
    "4_level": [
        {"score": 0, "label": "미노력", "description": "답안을 작성하지 않거나 관련 없는 내용 작성"},
        {"score": 1, "label": "기본 이해", "description": "물의 양이 줄어든 사실만 기술함"},
        {"score": 2, "label": "적용/설명", "description": "증발로 물이 공기 중으로 이동한 까닭을 기술함"},
        {"score": 3, "label": "심화/종합", "description": "조건 비교 및 관찰 근거를 종합하여 인과관계를 완성도 높게 설명함"},
    ],
}

BUILTIN_W32_TEMPLATE = {
    "id": "builtin-w32-science-evaporation",
    "title": "초등 과학 3차시 — 햇볕 아래 둔 물이 줄어드는 까닭을 관찰하고 설명하기 (증발)",
    "grade_band": "교사 확인 필요 (3~4학년군 후보)",
    "subject": "과학",
    "overview": "현상 관찰부터 까닭 설명, 조건 비교 후속 탐구와 배움 성찰로 이어지는 3차시 통합 수업 모델입니다. 점수화 대신 진단 기록과 단계적 비계를 제공합니다.",
    "is_builtin": True,
    "created_by": "system",
    "created_at": "2026-10-14T00:00:00Z",
    "sessions": [
        {
            "session": 1,
            "title": "1차시: 현상 관찰, 학생의 기존 생각과 질문 기록",
            "goal": "햇볕 아래 둔 물의 변화를 관찰하고, 눈으로 본 사실과 내 생각을 구별하여 질문을 만든다.",
            "diagnostic_only": True,
            "materials": "투명 컵 2개, 물, 유성 매직, 시간별 관찰 기록지 또는 사진 카드",
            "intro_question": "어제 운동장에 고여 있던 물웅덩이는 왜 오늘은 보이지 않을까요?",
            "student_activities": [
                "1. 교실 창가 햇볕이 드는 곳에 물을 담은 컵을 두고 수면 높이를 매직으로 표시한다.",
                "2. 25~30분 뒤 또는 다음날 수면 높이 변화를 관찰하고 눈으로 본 것만 기록한다.",
                "3. 물이 줄어들었다면(또는 그대로라면) 왜 그렇게 되었는지 내 생각을 쓰고 궁금한 점을 적는다.",
            ],
            "scaffold_hints": [
                "눈으로 본 것(사실)과 내 생각(추측)을 나누어 써 보세요.",
                "물이 줄어들지 않았더라도 괜찮아요. 관찰한 그대로를 적는 것이 훌륭한 과학 탐구입니다.",
            ],
            "checklist": ["수면 높이 표시 확인", "변화가 미미할 때 사전 준비 자료 활용 안내", "첫 생각 평가 점수화 금지 확인"],
        },
        {
            "session": 2,
            "title": "2차시: 관찰 근거로 설명 문장 만들기, 교사 피드백 뒤 고쳐 쓰기",
            "goal": "관찰한 결과를 근거로 물이 줄어든 까닭을 설명하는 문장을 만들고, 도움말을 받아 고쳐 쓴다.",
            "diagnostic_only": False,
            "materials": "1차시 관찰 기록지, 2차시 활동지, 낱말 카드(증발, 수증기, 공기)",
            "intro_question": "눈에 보이지 않게 된 물은 어디로 갔을까요?",
            "student_activities": [
                "1. 1차시 기록을 다시 읽고 \"물이 줄어든 까닭\"을 한 문장으로 써 본다.",
                "2. 선생님의 도움말(고칠 점 1~2개, 다음 행동 1개)을 확인한다.",
                "3. \"수정 이유\"를 생각하며 더 알기 쉬운 설명 문장으로 고쳐 쓴다.",
            ],
            "scaffold_hints": [
                "낱말 비계: 증발, 공기 중, 수증기",
                "문장 시작: \"물이 줄어든 까닭은 ~ 때문입니다.\"",
                "정리 틀: [햇볕/열을 받음] → [물 표면에서 보이지 않는 상태로 변함] → [공기 중으로 이동]",
            ],
            "checklist": ["학생이 쓴 원문 존중", "정답 단어 강요하지 않기", "고쳐 쓴 글에서 발전한 점 격려"],
        },
        {
            "session": 3,
            "title": "3차시: 조건을 바꾸어 비교하는 간단한 후속 탐구, 배움 성찰",
            "goal": "햇볕에 둔 컵과 그늘에 둔 컵을 비교하는 조건을 설계하고, 3차시 동안 배운 점을 성찰한다.",
            "diagnostic_only": False,
            "materials": "동일한 컵 2개, 동일한 양의 물, 햇볕 장소, 그늘 장소, 3차시 성찰 활동지",
            "intro_question": "햇볕이 없는 그늘에 둔 물은 전혀 줄어들지 않을까요?",
            "student_activities": [
                "1. 같게 할 조건(물의 양, 컵 모양)과 다르게 할 조건(햇볕/그늘)을 정한다.",
                "2. 비교 결과를 관찰하고 차이가 작거나 없더라도 솔직하게 기록한다.",
                "3. 신호등 이해도(○ 스스로 설명 가능 / △ 조금 헷갈림 / □ 도움 요청)와 배움 한 줄을 적는다.",
            ],
            "scaffold_hints": [
                "그늘에서도 물이 줄어들 수 있어요. 햇볕은 증발을 더 빠르게 도와주는 조건입니다.",
                "이해도 표시는 평가 점수가 아니며 선생님이 다음 수업을 준비하는 데 쓰입니다.",
            ],
            "checklist": ["비교 조건 공정성 확인", "차이가 뚜렷하지 않은 결과도 수용", "성찰 응답 비공개 원칙 확인"],
        },
    ],
    "ai_promise": {
        "title": "우리의 AI 사용 약속",
        "rules": [
            "1. AI는 아이디어를 떠올리거나 힌트를 얻는 도구로만 사용해요.",
            "2. AI가 만들어 준 문장을 그대로 베껴 쓰지 않아요.",
            "3. 내 생각과 관찰한 사실을 내 말로 직접 써요.",
            "4. AI의 도움을 받았을 때는 어떤 도움을 받았는지 솔직하게 표시해요.",
        ],
    },
}


def _canonical_json(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


class LearningExtensionsService(MigrationMixin, PeerReviewMixin):
    """Manages Phase 4 educational extensions, classroom operations, and student feedback."""

    def __init__(self, identity, assessment, materials, curriculum, classroom, backups=None,
                 game_service_provider=None, server_game_service_provider=None):
        self.identity = identity
        self.db = identity.db
        self.assessment = assessment
        self.materials = materials
        self.curriculum = curriculum
        self.classroom = classroom
        self.backups = backups
        self.game_service_provider = game_service_provider
        self.server_game_service_provider = server_game_service_provider
        self._local_key_cache = {}

    # --------------------------------------------------------------------------
    # Dispatchers
    # --------------------------------------------------------------------------
    def read(self, actor, action, query):
        if action not in READ_ACTIONS:
            raise IdentityError("지원하지 않는 조회 액션입니다.", 404, "ACTION_NOT_FOUND")
        q = lambda k, default="": query.get(k, [default])[0] if query.get(k) else default

        # A. Classroom & Lesson Operations
        if action == "class-grants":
            return self.get_class_grants(actor, q("class_id"))
        if action == "lesson-preflight":
            return self.get_lesson_preflight(actor, q("class_id"))
        if action == "offline-key":
            return self.get_offline_key(actor)

        # B. Operations, Comparison & Analysis
        if action == "memberships":
            return self.get_memberships(actor)
        if action == "archived-classes":
            return self.get_archived_classes(actor)
        if action == "audit":
            return self.get_audit_logs(actor)
        if action == "privacy-requests":
            return self.get_privacy_requests(actor)
        if action == "compare":
            return self.get_compare(actor, q("assignment_id"), q("student_id") or None)
        if action == "statistics":
            return self.get_statistics(actor, q("class_id"), q("since") or None, q("until") or None)

        # C. Learning Extensions
        if action == "package-export":
            return self.export_problem_package(actor, q("problem_id"))
        if action == "problem-shares":
            return self.list_problem_shares(actor)
        if action == "problem-share-detail":
            return self.get_problem_share(actor, q("id"))
        if action == "lesson-templates":
            return self.list_lesson_templates(actor)
        if action == "lesson-template-detail":
            return self.get_lesson_template(actor, q("id"))
        if action == "rubric-templates":
            return self.get_rubric_templates()
        if action == "reflections-summary":
            return self.get_reflections_summary(actor, q("assignment_id"))
        if action == "learning-analysis":
            return self.get_learning_analysis(actor, q("class_id"))
        if action == "ai-promise":
            return self.get_ai_promise(actor, q("class_id"))

        # D. Student Support & Peer Feedback
        if action == "support-profile":
            return self.get_support_profile(actor, student_id=q("student_id") or None, class_id=q("class_id") or None)
        if action == "voice-feedback":
            return self.get_voice_feedback(actor, q("assignment_id"), q("student_id") or None)
        if action == "peer-review-task":
            return self.get_peer_review_task(actor, q("assignment_id"))
        if action == "peer-reviews-teacher":
            return self.list_peer_reviews_for_teacher(actor, q("assignment_id"), q("status") or None)
        if action == "peer-reviews-received":
            return self.get_received_peer_reviews(actor, q("assignment_id"))

        # Compatibility delegation
        if action == "processing-permissions":
            if hasattr(self.materials, "processing_permissions"):
                return self.materials.processing_permissions(actor, q("class_id"))
            raise IdentityError("평가 자료 서비스에서 처리 권한을 조회할 수 없습니다.", 404, "ACTION_NOT_FOUND")

        raise IdentityError("지원하지 않는 조회 액션입니다.", 404, "ACTION_NOT_FOUND")

    def write(self, actor, action, payload):
        if action not in WRITE_ACTIONS:
            raise IdentityError("지원하지 않는 저장 액션입니다.", 404, "ACTION_NOT_FOUND")
        if not isinstance(payload, dict):
            raise IdentityError("요청 형식이 올바르지 않습니다.", 400, "INVALID_REQUEST")

        # A. Classroom & Lesson Operations
        if action == "class-grant-save":
            return self.save_class_grant(actor, payload)
        if action == "lesson-open":
            return self.open_lesson(actor, payload)
        if action == "lesson-close":
            return self.close_lesson(actor, payload)

        # B. Operations, Comparison & Analysis
        if action == "class-archive":
            return self.archive_class(actor, payload)
        if action == "library-archive":
            return self.archive_library(actor, payload)
        if action == "privacy-request":
            return self.create_privacy_request(actor, payload)
        if action == "privacy-review":
            return self.review_privacy_request(actor, payload)
        if action == "common-feedback":
            return self.save_common_feedback(actor, payload)

        # C. Learning Extensions
        if action == "package-preview":
            return self.preview_problem_package(actor, payload.get("package") or payload)
        if action == "package-import":
            return self.import_problem_package(actor, payload)
        if action == "migration-preview":
            return self.preview_migration(actor, payload)
        if action == "migration-import":
            return self.import_migration(actor, payload)
        if action == "problem-share-publish":
            return self.publish_problem_share(actor, payload)
        if action == "problem-share-withdraw":
            return self.withdraw_problem_share(actor, payload)
        if action == "scaffold-view":
            return self.record_scaffold_view(actor, payload)
        if action == "lesson-template-clone":
            return self.clone_lesson_template(actor, payload.get("id"))
        if action == "remedial-assign":
            return self.assign_remedial_task(actor, payload)
        if action == "game-event":
            return self.log_game_event(actor, payload)
        if action == "game-reflection-assign":
            return self.assign_game_reflection(actor, payload)
        if action == "ai-promise-save":
            return self.save_ai_promise(actor, payload)
        if action == "ai-promise-ack":
            return self.acknowledge_ai_promise(actor, payload)

        # D. Student Support & Peer Feedback
        if action == "support-profile-save":
            return self.save_support_profile(actor, payload)
        if action == "voice-feedback-save":
            return self.save_voice_feedback(actor, payload)
        if action == "peer-pairs-assign":
            return self.assign_peer_pairs(actor, payload)
        if action == "peer-review-submit":
            return self.submit_peer_review(actor, payload)
        if action == "peer-review-moderate":
            return self.moderate_peer_review(actor, payload)
        if action == "peer-review-report":
            return self.report_peer_review(actor, payload)

        # Compatibility delegation
        if action == "processing-save":
            if hasattr(self.materials, "processing_save"):
                return self.materials.processing_save(actor, payload)
            raise IdentityError("평가 자료 서비스에서 처리 권한을 저장할 수 없습니다.", 404, "ACTION_NOT_FOUND")

        raise IdentityError("지원하지 않는 저장 액션입니다.", 404, "ACTION_NOT_FOUND")

    # --------------------------------------------------------------------------
    # Helpers
    # --------------------------------------------------------------------------
    def _teacher(self, actor):
        if not isinstance(actor, dict) or actor.get("role") != "teacher" or not actor.get("id"):
            raise IdentityError("교사 권한이 필요합니다.", 403, "CLASS_ACCESS_DENIED")
        return actor["id"]

    def _student(self, actor):
        if not isinstance(actor, dict) or actor.get("role") != "student" or not actor.get("id"):
            raise IdentityError("학생 권한이 필요합니다.", 403, "CLASS_ACCESS_DENIED")
        return actor["id"]

    def _teacher_uid(self, actor):
        teacher_id = self._teacher(actor)
        teacher_ref = self.db.collection("teachers").document(teacher_id)
        teacher_snap = teacher_ref.get()
        profile = teacher_snap.to_dict() if teacher_snap.exists else None
        uid = profile.get("uid") if profile else None
        if not isinstance(uid, str) or not uid:
            raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        self.identity._teacher_profile(uid)
        return uid

    def _require_class_owner(self, actor, class_id, tx=None):
        uid = self._teacher_uid(actor)
        if tx is not None:
            self.db.collection("teachers").document(actor["id"]).get(transaction=tx)
            self.db.collection("uidMappings").document(uid).get(transaction=tx)
            room_snap = self.db.collection("classes").document(class_id).get(transaction=tx)
            room_data = room_snap.to_dict() if room_snap.exists else {}
            if (room_data.get("owner_id") != actor["id"] or room_data.get("active") is not True
                    or room_data.get("status") == "archived"):
                raise IdentityError("활성 학급의 대표 교사만 접근할 수 있습니다.", 403, "ROSTER_OWNER_REQUIRED")
        room = self.identity.authorize_teacher_class(uid, class_id, action="read", roster=True)
        if room.get("owner_id") != actor["id"]:
            raise IdentityError("학급 대표 교사만 접근할 수 있습니다.", 403, "ROSTER_OWNER_REQUIRED")
        return room

    def _create_audit(self, actor_id, action, target_type, target_id, details=None):
        aid = uuid.uuid4().hex
        now = datetime.now(timezone.utc)
        self.db.collection("auditLogs").document(aid).set({
            "actor_id": actor_id,
            "action": action,
            "target_type": target_type,
            "target_id": target_id,
            "details": details or {},
            "created_at": now,
        })
        return aid

    def _encrypt_bytes(self, plain_bytes: bytes, owner_id: str) -> tuple[str, str]:
        raw = base64.b64encode(plain_bytes).decode("ascii")
        return self.materials._encrypt_secret(raw, owner_id)

    def _decrypt_bytes(self, enc_b64: str, nonce_b64: str, owner_id: str) -> bytes:
        return base64.b64decode(self.materials._decrypt_secret(enc_b64, nonce_b64, owner_id), validate=True)

    def _run_contended_transaction(self, callback):
        """Retry definite aborts with a fresh transaction and bounded jitter.

        The Firestore decorator retries commit aborts immediately, but callback
        reads can also abort and escape its retry loop. Fresh attempts avoid
        repeatedly upgrading the same competing read locks in the emulator.
        Never retry an uncertain commit, permission failure or create conflict.
        """
        from google.api_core.exceptions import Aborted

        for attempt in range(5):
            try:
                return callback(self.db.transaction(max_attempts=1))
            except Exception as error:
                aborted = isinstance(error, Aborted) or (
                    isinstance(error, ValueError) and isinstance(error.__cause__, Aborted))
                if not aborted or attempt == 4:
                    raise
                time.sleep(0.05 * (2 ** attempt) + secrets.randbelow(100) / 1000)

    def _current_answer_version(self, answer, answer_id, tx=None):
        """Answer versions use independent UUIDs, not composed document IDs."""
        query = (self.db.collection("answerVersions")
                 .where("answer_id", "==", answer.get("id") or answer_id)
                 .where("version", "==", answer.get("current_version")))
        versions = list(query.stream(transaction=tx))
        if len(versions) != 1:
            return None
        snap = versions[0]
        version = snap.to_dict() or {}
        if (version.get("assignment_id", answer.get("assignment_id")) != answer.get("assignment_id")
                or version.get("student_id", answer.get("student_id")) != answer.get("student_id")):
            return None
        return {**version, "id": snap.id}

    def _latest_grade(self, version_id, tx=None):
        grades = [dict(s.to_dict() or {}, id=s.id) for s in
                  self.db.collection("gradingResults").where("answer_version_id", "==", version_id)
                  .stream(transaction=tx)]
        return max(grades, key=lambda g: (str(_iso(g.get("created_at")) or ""), g["id"]), default=None)

    def _validate_feedback_media(self, media_id, assignment_id, student_id, version_id):
        media_id = _safe_id(media_id, "미디어 ID")
        snap = self.db.collection("answerMedia").document(media_id).get()
        media = snap.to_dict() if snap.exists else None
        if (not media or media.get("assignment_id") != assignment_id
                or media.get("student_id") != student_id
                or media.get("media_type") != "voice_feedback"
                or media.get("answer_version_id") not in (None, version_id)):
            raise IdentityError("해당 학생의 음성 피드백 미디어만 사용할 수 있습니다.", 403, "FEEDBACK_ACCESS_DENIED")
        return media_id

    def _decoded_audio_within_cap(self, audio_base64):
        """Decode inline audio and enforce the 8 MiB raw-media cap.

        The HTTP layer allows the base64 envelope to exceed 8 MiB, so the decoded
        size check must happen here before the media is uploaded.
        """
        try:
            decoded = base64.b64decode(audio_base64, validate=True)
        except (ValueError, TypeError):
            raise IdentityError("오디오 데이터를 확인해 주세요.", 400, "INVALID_REQUEST")
        if len(decoded) > MAX_VOICE_MEDIA_BYTES:
            raise IdentityError("오디오 파일 크기는 8MB 이하여야 합니다.", 413, "MEDIA_TOO_LARGE")
        return decoded

    # ==========================================================================
    # A. Classroom & Lesson Operations
    # ==========================================================================
    def get_class_grants(self, actor, class_id):
        class_id = _safe_id(class_id, "학급")
        self._require_class_owner(actor, class_id)
        grants_stream = self.db.collection("classTeacherGrants").where("class_id", "==", class_id).stream()
        results = []
        for g_snap in grants_stream:
            g = g_snap.to_dict() or {}
            teacher_id = g.get("teacher_id")
            name = "교사"
            login = ""
            if teacher_id:
                t_snap = self.db.collection("teachers").document(teacher_id).get()
                if t_snap.exists:
                    t_doc = t_snap.to_dict() or {}
                    name = t_doc.get("name", name)
                    login = t_doc.get("email", login)
            results.append({
                "class_id": class_id,
                "teacher_id": teacher_id,
                "name": name,
                "login": login,
                "actions": g.get("actions", []),
                "subjects": g.get("subjects", []),
                "expires": _iso(g.get("expires_at")),
                "expires_at": _iso(g.get("expires_at")),
                "revoked": bool(g.get("revoked")),
                "revision": int(g.get("revision", 0)),
                "updated_by": g.get("updated_by", ""),
                "updated_at": _iso(g.get("updated_at")),
            })
        results.sort(key=lambda item: str(item.get("updated_at") or ""))
        return results

    def save_class_grant(self, actor, payload):
        class_id = _safe_id(payload.get("class_id"), "학급")
        self._require_class_owner(actor, class_id)

        login = _text(payload.get("login"), "공동 교사 로그인 ID", 254).casefold()
        actions = payload.get("actions")
        subjects = payload.get("subjects", [])

        if (not isinstance(actions, list) or not actions
                or any(not isinstance(x, str) or x not in CLASS_ACTIONS for x in actions)
                or "read" not in actions
                or not isinstance(subjects, list) or len(subjects) > 20
                or any(not isinstance(x, str) or not x.strip() or len(x) > 200 for x in subjects)):
            raise IdentityError("열람 권한과 교과·작업 범위를 확인해 주세요.", 400, "INVALID_REQUEST")

        clean_subjects = sorted(set(x.strip() for x in subjects))
        if clean_subjects and "game" in actions:
            raise IdentityError("게임 관리 권한은 교과 한정 권한과 함께 부여할 수 없습니다.", 400, "INVALID_REQUEST")

        expires_val = payload.get("expires")
        expires_dt = None
        if expires_val:
            if isinstance(expires_val, (int, float)):
                expires_dt = datetime.fromtimestamp(expires_val, tz=timezone.utc)
            elif isinstance(expires_val, str):
                try:
                    expires_dt = datetime.fromisoformat(expires_val.replace("Z", "+00:00"))
                except ValueError:
                    raise IdentityError("권한 종료일 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
            if expires_dt and expires_dt.timestamp() <= time.time():
                raise IdentityError("권한 종료일은 현재 이후여야 합니다.", 400, "INVALID_REQUEST")

        # Resolve target teacher by login
        target_teacher_id = None
        email_key = _email_key(login)
        email_snap = self.db.collection("teacherEmails").document(email_key).get()
        if email_snap.exists:
            email_doc = email_snap.to_dict() or {}
            if email_doc.get("active") is True:
                uid = email_doc.get("uid")
                for t_snap in self.db.collection("teachers").where("uid", "==", uid).stream():
                    t_doc = t_snap.to_dict() or {}
                    if t_doc.get("active") is True:
                        target_teacher_id = t_snap.id
                        break
        if not target_teacher_id:
            for t_snap in self.db.collection("teachers").where("email", "==", login).stream():
                t_doc = t_snap.to_dict() or {}
                if t_doc.get("active") is True:
                    target_teacher_id = t_snap.id
                    break

        if not target_teacher_id or target_teacher_id == actor["id"]:
            raise IdentityError("다른 활성 교사 계정을 지정해 주세요.", 400, "INVALID_REQUEST")

        grant_doc_id = f"{class_id}__{target_teacher_id}"
        grant_ref = self.db.collection("classTeacherGrants").document(grant_doc_id)
        expected_revision = payload.get("revision")

        # Concurrency verification & atomic persistence
        tx = self.db.transaction()

        @self.identity._transactional
        def apply_grant(t):
            snap = grant_ref.get(transaction=t)
            current_rev = snap.to_dict().get("revision", 0) if snap.exists else 0
            if type(expected_revision) is not int or expected_revision != current_rev:
                raise IdentityError("권한이 다른 창에서 변경되었습니다. 새로 확인해 주세요.", 409, "GRANT_CONFLICT")
            new_rev = current_rev + 1
            now = datetime.now(timezone.utc)
            t.set(grant_ref, {
                "class_id": class_id,
                "teacher_id": target_teacher_id,
                "actions": sorted(set(actions)),
                "subjects": clean_subjects,
                "expires_at": expires_dt,
                "revoked": bool(payload.get("revoked") is True),
                "revision": new_rev,
                "updated_by": actor["id"],
                "updated_at": now,
            })
            t.create(self.db.collection("auditLogs").document(uuid.uuid4().hex), {
                "actor_id": actor["id"],
                "action": "class_grant_update",
                "target_type": "class",
                "target_id": class_id,
                "details": {
                    "teacher_id": target_teacher_id,
                    "revoked": bool(payload.get("revoked") is True),
                    "actions": actions,
                },
                "created_at": now,
            })
            return new_rev

        new_rev = apply_grant(tx)
        return {"revision": new_rev}

    def get_lesson_preflight(self, actor, class_id):
        class_id = _safe_id(class_id, "학급")
        self._require_class_owner(actor, class_id)

        # Count active student memberships
        active_count = 0
        for m_snap in self.db.collection("classMemberships").where("class_id", "==", class_id).stream():
            m_doc = m_snap.to_dict() or {}
            if m_doc.get("active") is True:
                active_count += 1

        lessons_stream = self.db.collection("lessons").where("class_id", "==", class_id).stream()
        lessons = []
        for l_snap in lessons_stream:
            doc = l_snap.to_dict() or {}
            lessons.append({
                "id": l_snap.id,
                "created_at": _iso(doc.get("created_at")),
                "expires": _timestamp(doc.get("expires_at")),
                "closed_at": _iso(doc.get("closed_at")),
                "backup_state": doc.get("backup_state", "ready"),
                "backup_file": doc.get("backup_file"),
                "backup_error": doc.get("backup_error"),
                "backup_run_id": doc.get("backup_run_id"),
                "backup_pending": doc.get("backup_pending") is True,
                "backup_attempts": doc.get("backup_attempts", 0),
                "backup_retry_after": _iso(doc.get("backup_retry_after")),
            })
        lessons.sort(key=lambda item: str(item.get("created_at") or ""), reverse=True)
        lessons = lessons[:10]

        return {
            "active_student_accounts": active_count,
            "count_kind": "active_login_accounts_not_devices",
            "free_bytes": None,
            "storage_measurement": "not_available_for_managed_cloud_storage",
            "latest_backup_at": max((_iso(s.to_dict().get("completed_at")) or "" for s in
                self.db.collection("backupRuns").where("owner_id", "==", actor["id"]).stream()
                if s.to_dict().get("status") == "complete"), default=None),
            "lessons": lessons,
            "physical_devices_verified": False,
        }

    def open_lesson(self, actor, payload):
        class_id = _safe_id(payload.get("class_id"), "학급")
        self._require_class_owner(actor, class_id)

        minutes = payload.get("minutes", 30)
        if type(minutes) is not int or not 5 <= minutes <= 120:
            raise IdentityError("입장 유효 시간은 5~120분으로 지정해 주세요.", 400, "INVALID_REQUEST")

        lesson_id = uuid.uuid4().hex
        class_ref = self.db.collection("classes").document(class_id)

        @self.identity._transactional
        def persist(tx):
            self._require_class_owner(actor, class_id, tx=tx)
            now = datetime.now(timezone.utc)
            expires_dt = now + timedelta(minutes=minutes)
            # Reading and updating the class serializes even two initially empty
            # lesson queries. Existing lessons are checked inside the same commit.
            for snap in self.db.collection("lessons").where("class_id", "==", class_id).stream(transaction=tx):
                doc = snap.to_dict() or {}
                exp = _timestamp(doc.get("expires_at"))
                if (doc.get("active") is True and doc.get("closed_at") is None
                        and exp is not None and exp > now.timestamp()):
                    raise IdentityError("열린 수업을 종료한 뒤 새 입장 카드를 발급해 주세요.", 409, "LESSON_ACTIVE")
            cards, tokens = [], []
            members = self.db.collection("classMemberships").where("class_id", "==", class_id)
            for m_snap in members.stream(transaction=tx):
                member = m_snap.to_dict() or {}
                sid = member.get("student_id")
                if member.get("active") is not True or not sid:
                    continue
                snap = self.db.collection("students").document(sid).get(transaction=tx)
                student = snap.to_dict() if snap.exists else {}
                if student.get("active") is not True:
                    continue
                token = secrets.token_urlsafe(32)
                token_hash = _digest(token)
                tokens.append((token_hash, sid))
                cards.append({"number": member.get("number", ""), "name": student.get("name", "학생"), "token": token})
            if len(tokens) > 497:
                raise IdentityError("한 번에 발급할 수 있는 카드 수를 초과했습니다.", 400, "REQUEST_TOO_LARGE")
            cards.sort(key=lambda c: (int(c["number"]) if str(c["number"]).isdigit() else 999999, c["name"]))
            for token_hash, sid in tokens:
                tx.create(self.db.collection("lessonEntryTokens").document(token_hash), {
                    "token_hash": token_hash, "lesson_id": lesson_id, "class_id": class_id,
                    "student_id": sid, "consumed": False, "created_at": now,
                })
            tx.create(self.db.collection("lessons").document(lesson_id), {
                "id": lesson_id, "class_id": class_id, "teacher_id": actor["id"],
                "created_at": now, "expires_at": expires_dt, "active": True,
                "closed_at": None, "backup_state": "pending",
            })
            tx.update(class_ref, {"active_lesson_id": lesson_id})
            tx.create(self.db.collection("auditLogs").document(uuid.uuid4().hex), {
                "actor_id": actor["id"], "action": "lesson_open", "target_type": "class",
                "target_id": class_id, "details": {"lesson_id": lesson_id, "cards": len(cards)}, "created_at": now,
            })
            return {"id": lesson_id, "expires": expires_dt.timestamp(),
                    "expires_at": expires_dt.isoformat(), "cards": cards, "single_use": True}

        return self._run_contended_transaction(persist)

    def close_lesson(self, actor, payload):
        self._teacher(actor)
        lesson_id = _safe_id(payload.get("id"), "수업 ID")
        lesson_ref = self.db.collection("lessons").document(lesson_id)
        # The closure and durable backup request share one commit. A worker
        # rechecks the current policy before doing any backup work.
        requested = False
        if self.backups:
            try:
                policy = self.backups.get_policy(actor)
                requested = bool(policy.get("schedulable") and policy.get("backup_on_lesson_close") is True)
            except Exception:
                # Persist a request for the worker to inspect after recovery;
                # it will not create a backup without a confirmed opt-in.
                requested = True

        @self.identity._transactional
        def persist(tx):
            lesson_snap = lesson_ref.get(transaction=tx)
            if not lesson_snap.exists:
                raise IdentityError("수업을 찾을 수 없습니다.", 404, "LESSON_NOT_FOUND")
            lesson = lesson_snap.to_dict() or {}
            if lesson.get("teacher_id") != actor["id"]:
                raise IdentityError("수업을 연 교사만 종료할 수 있습니다.", 403, "LESSON_ACCESS_DENIED")
            class_id = _safe_id(lesson.get("class_id"), "학급")
            self._require_class_owner(actor, class_id, tx=tx)
            if lesson.get("closed_at"):
                return {"closed": True, "backup": lesson.get("backup_state", "not_created"),
                        "backup_run_id": lesson.get("backup_run_id"),
                        "backup_error": lesson.get("backup_error"),
                        "backup_pending": lesson.get("backup_pending") is True}
            class_ref = self.db.collection("classes").document(class_id)
            room = class_ref.get(transaction=tx).to_dict() or {}
            tokens = [s for s in self.db.collection("lessonEntryTokens").where("lesson_id", "==", lesson_id)
                      .stream(transaction=tx) if (s.to_dict() or {}).get("consumed") is not True]
            if len(tokens) > 497:
                raise IdentityError("한 번에 종료할 수 있는 카드 수를 초과했습니다.", 400, "REQUEST_TOO_LARGE")
            now = datetime.now(timezone.utc)
            tx.update(lesson_ref, {"active": False, "closed_at": now,
                                  "backup_state": "pending" if requested else "not_created",
                                  "backup_requested": requested, "backup_pending": requested,
                                  "backup_attempts": 0, "backup_retry_after": None,
                                  "updated_at": now})
            if room.get("active_lesson_id") == lesson_id:
                tx.update(class_ref, {"active_lesson_id": None})
            for snap in tokens:
                tx.update(snap.reference, {"consumed": True, "consumed_at": now})
            tx.create(self.db.collection("auditLogs").document(uuid.uuid4().hex), {
                "actor_id": actor["id"], "action": "lesson_close", "target_type": "class",
                "target_id": class_id, "details": {"lesson_id": lesson_id}, "created_at": now,
            })
            return {"closed": True, "backup": "pending" if requested else "not_created",
                    "backup_pending": requested}

        result = self._run_contended_transaction(persist)
        if not self.backups or not result.get("backup_pending"):
            return result
        try:
            result.update(self.backups.run_lesson_backup(actor, lesson_id, deadline_seconds=3))
        except Exception:
            # Even an unavailable ledger/status write leaves the committed
            # request queued for the next authenticated scheduler tick.
            result.update(backup="pending", backup_error="BACKUP_UNAVAILABLE")
        return result

    def get_offline_key(self, actor):
        student_id = self._student(actor)
        key_ref = self.db.collection("studentOfflineKeys").document(student_id)
        snap = key_ref.get()
        if snap.exists:
            doc = snap.to_dict() or {}
            enc_key = doc.get("encrypted_key")
            nonce = doc.get("key_nonce")
            if enc_key and nonce:
                decrypted = self._decrypt_bytes(enc_key, nonce, student_id)
                return {"key": base64.b64encode(decrypted).decode("ascii")}

        # Concurrently safe first creation
        candidate_bytes = secrets.token_bytes(32)
        enc_key, nonce = self._encrypt_bytes(candidate_bytes, student_id)
        now = datetime.now(timezone.utc)
        tx = self.db.transaction()

        @self.identity._transactional
        def create_key(t):
            existing = key_ref.get(transaction=t)
            if existing.exists:
                d = existing.to_dict() or {}
                dec = self._decrypt_bytes(d["encrypted_key"], d["key_nonce"], student_id)
                return base64.b64encode(dec).decode("ascii")
            t.set(key_ref, {
                "student_id": student_id,
                "encrypted_key": enc_key,
                "key_nonce": nonce,
                "created_at": now,
            })
            return base64.b64encode(candidate_bytes).decode("ascii")

        raw_key = create_key(tx)
        return {"key": raw_key}

    # ==========================================================================
    # B. Operations, Comparison & Analysis
    # ==========================================================================
    def get_memberships(self, actor):
        student_id = self._student(actor)
        members_stream = self.db.collection("classMemberships").where("student_id", "==", student_id).stream()
        results = []
        for m_snap in members_stream:
            m_doc = m_snap.to_dict() or {}
            if m_doc.get("active") is not True:
                continue
            class_id = m_doc.get("class_id")
            if not class_id:
                continue
            c_snap = self.db.collection("classes").document(class_id).get()
            if c_snap.exists:
                c_doc = c_snap.to_dict() or {}
                if c_doc.get("active") is True and c_doc.get("status") == "active":
                    results.append({"id": class_id, "name": c_doc.get("name", "")})
        results.sort(key=lambda item: item["name"])
        return results

    def get_archived_classes(self, actor):
        teacher_id = self._teacher(actor)
        query = self.db.collection("classes").where("owner_id", "==", teacher_id).stream()
        results = []
        for snap in query:
            doc = snap.to_dict() or {}
            if doc.get("active") is not True or doc.get("status") == "archived":
                results.append({"id": snap.id, "name": doc.get("name", "")})
        results.sort(key=lambda item: item["name"])
        return results

    def archive_class(self, actor, payload):
        teacher_id = self._teacher(actor)
        class_id = _safe_id(payload.get("class_id"), "학급")
        class_ref = self.db.collection("classes").document(class_id)
        snap = class_ref.get()
        if not snap.exists:
            raise IdentityError("학급을 찾을 수 없습니다.", 404, "CLASS_NOT_FOUND")
        room = snap.to_dict() or {}
        if room.get("owner_id") != teacher_id:
            raise IdentityError("담당 학급만 보관/복원할 수 있습니다.", 403, "CLASS_ACCESS_DENIED")

        restore = bool(payload.get("restore") is True)
        new_status = "active" if restore else "archived"
        new_active = True if restore else False
        now = datetime.now(timezone.utc)

        batch = self.db.batch()
        batch.update(class_ref, {
            "status": new_status,
            "active": new_active,
            "updated_at": now,
        })

        if not restore:
            # Immediately close any open lessons
            for l_snap in self.db.collection("lessons").where("class_id", "==", class_id).stream():
                l_doc = l_snap.to_dict() or {}
                if l_doc.get("active") is True:
                    batch.update(l_snap.reference, {"active": False, "closed_at": now})

        batch.create(self.db.collection("auditLogs").document(uuid.uuid4().hex), {
            "actor_id": teacher_id,
            "action": f"class_{new_status}",
            "target_type": "class",
            "target_id": class_id,
            "details": {"restore": restore},
            "created_at": now,
        })
        batch.commit()
        return {"status": new_status, "records_preserved": True}

    def get_audit_logs(self, actor):
        teacher_id = self._teacher(actor)
        stream = self.db.collection("auditLogs").where("actor_id", "==", teacher_id).stream()
        logs = []
        for snap in stream:
            doc = snap.to_dict() or {}
            doc["id"] = snap.id
            doc["created_at"] = _iso(doc.get("created_at"))
            logs.append(doc)
        logs.sort(key=lambda item: str(item.get("created_at") or ""), reverse=True)
        return logs[:200]

    def archive_library(self, actor, payload):
        teacher_id = self._teacher(actor)
        lib_id = _safe_id(payload.get("id"), "자료 ID")
        lib_ref = self.db.collection("teacherLibraries").document(lib_id)
        snap = lib_ref.get()
        if not snap.exists:
            raise IdentityError("보관할 자료를 찾을 수 없습니다.", 404, "LIBRARY_NOT_FOUND")
        item = snap.to_dict() or {}
        if item.get("owner_id") != teacher_id:
            raise IdentityError("본인의 자료만 보관할 수 있습니다.", 403, "LIBRARY_ACCESS_DENIED")

        now = datetime.now(timezone.utc)
        batch = self.db.batch()
        batch.update(lib_ref, {"archived": True, "active": False, "updated_at": now})
        batch.create(self.db.collection("auditLogs").document(uuid.uuid4().hex), {
            "actor_id": teacher_id,
            "action": "library_archive",
            "target_type": "library",
            "target_id": lib_id,
            "details": {},
            "created_at": now,
        })
        batch.commit()
        return {"status": "archived"}

    def create_privacy_request(self, actor, payload):
        student_id = self._student(actor)
        class_id = _safe_id(payload.get("class_id"), "학급")
        self.identity.authorize_student_class(student_id, class_id)

        kind = payload.get("kind")
        if kind not in {"access", "correction", "deletion"}:
            raise IdentityError("요청 종류를 확인해 주세요.", 400, "INVALID_REQUEST")
        body = _text(payload.get("body"), "요청 내용", 2000)

        c_snap = self.db.collection("classes").document(class_id).get()
        c_doc = c_snap.to_dict() or {}
        teacher_id = c_doc.get("owner_id")
        if not teacher_id:
            raise IdentityError("담당 교사를 찾을 수 없습니다.", 404, "CLASS_NOT_FOUND")

        req_id = uuid.uuid4().hex
        now = datetime.now(timezone.utc)
        self.db.collection("privacyRequests").document(req_id).set({
            "id": req_id,
            "user_id": student_id,
            "teacher_id": teacher_id,
            "class_id": class_id,
            "kind": kind,
            "body": body,
            "status": "pending",
            "response": "",
            "created_at": now,
            "updated_at": now,
        })
        self._create_audit(student_id, "privacy_request", "privacy_request", req_id, {"kind": kind, "class_id": class_id})
        return {"id": req_id, "status": "pending"}

    def get_privacy_requests(self, actor):
        if actor.get("role") == "teacher":
            field_name = "teacher_id"
            actor_id = self._teacher(actor)
        elif actor.get("role") == "student":
            field_name = "user_id"
            actor_id = self._student(actor)
        else:
            raise IdentityError("로그인이 필요합니다.", 401, "AUTH_REQUIRED")

        stream = self.db.collection("privacyRequests").where(field_name, "==", actor_id).stream()
        results = []
        for snap in stream:
            doc = snap.to_dict() or {}
            doc["id"] = snap.id
            doc["created_at"] = _iso(doc.get("created_at"))
            doc["updated_at"] = _iso(doc.get("updated_at"))
            results.append(doc)
        results.sort(key=lambda item: str(item.get("created_at") or ""), reverse=True)
        return results

    def review_privacy_request(self, actor, payload):
        teacher_id = self._teacher(actor)
        req_id = _safe_id(payload.get("id"), "요청 ID")
        state = payload.get("status")
        if state not in {"reviewing", "approved", "rejected", "completed"}:
            raise IdentityError("처리 상태를 확인해 주세요.", 400, "INVALID_REQUEST")
        response = _text(payload.get("response", ""), "처리 내용", 3000, required=False)

        req_ref = self.db.collection("privacyRequests").document(req_id)
        snap = req_ref.get()
        if not snap.exists:
            raise IdentityError("요청을 찾을 수 없습니다.", 404, "NOT_FOUND")
        req_doc = snap.to_dict() or {}
        if req_doc.get("teacher_id") != teacher_id:
            raise IdentityError("담당 요청만 처리할 수 있습니다.", 403, "PRIVACY_ACCESS_DENIED")

        if req_doc.get("kind") == "deletion" and state in {"approved", "completed"}:
            policy_approved = False
            p_snap = self.db.collection("schoolDecisions").document(teacher_id).get()
            if p_snap.exists:
                p_doc = p_snap.to_dict() or {}
                policy_approved = (p_doc.get("status") == "approved")
            if not policy_approved:
                raise IdentityError("학교 보유/삭제 정책을 먼저 확정해 주세요.", 409, "POLICY_REQUIRED")

        if req_doc.get("kind") == "deletion" and state == "completed":
            raise IdentityError("영구 삭제는 승인된 운영자 절차와 백업 처리 확인 후에만 완료할 수 있습니다.", 409, "MANUAL_DELETION_REQUIRED")

        now = datetime.now(timezone.utc)
        req_ref.update({
            "status": state,
            "response": response,
            "updated_at": now,
        })
        self._create_audit(teacher_id, "privacy_review", "privacy_request", req_id, {"status": state})
        return {"status": state}

    def get_compare(self, actor, assignment_id, student_id=None):
        assignment_id = _safe_id(assignment_id, "과제 ID")
        is_teacher = (actor.get("role") == "teacher")
        if is_teacher:
            self.assessment._authorize_teacher_assignment(actor, assignment_id, "read")
            if not student_id:
                raise IdentityError("학생 ID가 필요합니다.", 400, "INVALID_REQUEST")
            target_sid = student_id
        else:
            self.assessment._authorize_student_assignment(actor, assignment_id)
            if student_id and student_id != actor.get("id"):
                raise IdentityError("다른 학생의 답안 비교는 열람할 수 없습니다.", 403, "CLASS_ACCESS_DENIED")
            target_sid = actor["id"]

        # Fetch versions
        ans_snap = self.db.collection("answers").document(f"{assignment_id}__{target_sid}").get()
        ans = ans_snap.to_dict() if ans_snap.exists else None
        if not ans:
            return {"versions": [], "diff": []}

        versions_stream = (self.db.collection("answerVersions")
                           .where("answer_id", "==", ans["id"])
                           .stream())
        rows = []
        for v_snap in versions_stream:
            v_doc = v_snap.to_dict() or {}
            if v_doc.get("submitted_at") is None:
                continue
            v_doc["id"] = v_snap.id
            v_doc["created_at"] = _iso(v_doc.get("created_at"))
            v_doc["submitted_at"] = _iso(v_doc.get("submitted_at"))

            # Resolve grading result
            g_stream = (self.db.collection("gradingResults")
                        .where("answer_version_id", "==", v_snap.id)
                        .stream())
            g_latest = None
            for g_snap in g_stream:
                g_doc = g_snap.to_dict() or {}
                g_latest = g_doc

            # Enforce privacy boundary: unconfirmed or unannounced results hidden from student
            if not is_teacher:
                if not g_latest or not g_latest.get("confirmed") or not g_latest.get("public"):
                    v_doc["result"] = None
                else:
                    v_doc["result"] = {
                        "total_score": g_latest.get("total_score"),
                        "level": g_latest.get("level"),
                        "feedback": g_latest.get("feedback"),
                    }
            else:
                v_doc["result"] = g_latest

            rows.append(v_doc)

        rows.sort(key=lambda item: int(item.get("version", 0)))
        if not rows:
            return {"versions": [], "diff": []}

        left = rows[0].get("body", "")
        right = rows[-1].get("body", "")
        tokens = lambda s: re.findall(r"\S+|\s+", s)
        a, b = tokens(left), tokens(right)
        if len(a) + len(b) > 5000:
            a, b = [left], [right]
        changes = [
            {"kind": kind, "before": "".join(a[i:j]), "after": "".join(b[k:l])}
            for kind, i, j, k, l in difflib.SequenceMatcher(a=a, b=b).get_opcodes()
        ]
        return {"versions": rows, "diff": changes}

    def save_common_feedback(self, actor, payload):
        teacher_id = self._teacher(actor)
        assignment_id = _safe_id(payload.get("assignment_id"), "과제 ID")
        body = _text(payload.get("body"), "공통 피드백", 5000)
        request_id = _safe_id(_text(payload.get("request_id"), "요청 ID", 100), "요청 ID")

        self.assessment._authorize_teacher_assignment(actor, assignment_id, "grade")

        # Idempotency receipt verification
        receipt_id = f"{teacher_id}__{request_id}"
        receipt_ref = self.db.collection("commonFeedbackReceipts").document(receipt_id)
        current_fp = hashlib.sha256(_canonical_json({"assignment_id": assignment_id, "body": body}).encode("utf-8")).hexdigest()

        @self.identity._transactional
        def persist(t):
            assignment, _ = self.assessment._authorize_teacher_assignment(actor, assignment_id, "grade", tx=t)
            # Track authorization records so revocation competes with the commit.
            self.db.collection("teachers").document(teacher_id).get(transaction=t)
            self.db.collection("classes").document(assignment["class_id"]).get(transaction=t)
            self.db.collection("classTeacherGrants").document(f"{assignment['class_id']}__{teacher_id}").get(transaction=t)
            self.assessment._authorize_teacher_assignment(actor, assignment_id, "grade", tx=t)
            snap = receipt_ref.get(transaction=t)
            if snap.exists:
                doc = snap.to_dict() or {}
                if doc.get("fingerprint") != current_fp:
                    raise IdentityError("동일 요청 ID의 내용이 달라졌습니다.", 409, "IDEMPOTENT_CONFLICT")
                return doc.get("result")

            now = datetime.now(timezone.utc)
            pending = []
            # All reads (including latest grades) precede every transaction write.
            answers = self.db.collection("answers").where("assignment_id", "==", assignment_id)
            for a_snap in answers.stream(transaction=t):
                answer = a_snap.to_dict() or {}
                if answer.get("submission_status") not in {"submitted", "resubmission_complete"}:
                    continue
                student_id = answer.get("student_id")
                if assignment.get("student_id") and assignment["student_id"] != student_id:
                    continue
                self.db.collection("students").document(student_id).get(transaction=t)
                self.db.collection("classMemberships").document(f"{assignment['class_id']}__{student_id}").get(transaction=t)
                self.identity.authorize_student_class(student_id, assignment["class_id"])
                version = self._current_answer_version(answer, a_snap.id, tx=t)
                if not version:
                    continue
                old = self._latest_grade(version["id"], tx=t) or {}
                feedback = (old.get("feedback", "") + "\n\n[학급 공통 피드백]\n" + body).strip()
                if len(feedback) > 10000:
                    raise IdentityError("누적 피드백이 너무 깁니다.", 400, "INVALID_REQUEST")
                gid = uuid.uuid4().hex
                pending.append((a_snap.reference, {
                    "id": gid, "answer_version_id": version["id"],
                    "answer_id": answer.get("id") or a_snap.id, "grader_id": teacher_id,
                    "confirmed": False, "public": False,
                    "total_score": old.get("total_score"), "scores": old.get("scores", {}),
                    "feedback": feedback, "level": old.get("level"),
                    "created_at": now, "updated_at": now,
                }))
            if len(pending) > 249:
                raise IdentityError("한 번에 처리할 수 있는 답안 수를 초과했습니다.", 400, "REQUEST_TOO_LARGE")
            result = {"applied": len(pending), "public": False}
            for answer_ref, grade in pending:
                t.create(self.db.collection("gradingResults").document(grade["id"]), grade)
                t.update(answer_ref, {"grading_status": "grading", "updated_at": now})
            t.create(receipt_ref, {
                "owner_id": teacher_id, "request_id": request_id,
                "fingerprint": current_fp, "result": result, "created_at": now,
            })
            t.create(self.db.collection("auditLogs").document(uuid.uuid4().hex), {
                "actor_id": teacher_id, "action": "common_feedback",
                "target_type": "assignment", "target_id": assignment_id,
                "details": result, "created_at": now,
            })
            return result

        return self._run_contended_transaction(persist)

    def get_statistics(self, actor, class_id, since=None, until=None):
        class_id = _safe_id(class_id, "학급")
        uid = self._teacher_uid(actor)
        self.identity.authorize_teacher_class(uid, class_id, action="analyze", roster=True)

        for val in (since, until):
            if val:
                try:
                    if datetime.strptime(val, "%Y-%m-%d").strftime("%Y-%m-%d") != val:
                        raise ValueError()
                except (ValueError, TypeError):
                    raise IdentityError("통계 기간을 확인해 주세요.", 400, "INVALID_REQUEST")
        if since and until and since > until:
            raise IdentityError("통계 시작일과 종료일을 확인해 주세요.", 400, "INVALID_REQUEST")

        groups = {}
        students = {}
        assignments_stream = self.db.collection("assignments").where("class_id", "==", class_id).stream()

        for a_snap in assignments_stream:
            a_doc = a_snap.to_dict() or {}
            try:
                self.assessment._authorize_teacher_assignment(actor, a_snap.id, "analyze")
            except IdentityError as error:
                if error.status == 403:
                    continue
                raise
            p = a_doc.get("snapshot") or {}
            mode = p.get("evaluation_mode", "score")
            rubrics = p.get("rubrics", [])
            sig = hashlib.sha256(_canonical_json({
                "problem_id": p.get("id"),
                "mode": mode,
                "rubrics": rubrics,
            }).encode("utf-8")).hexdigest()

            group = groups.setdefault(sig, {
                "problem": p.get("title", "과제"),
                "mode": mode,
                "rubrics": rubrics,
                "records": [],
            })

            ans_stream = self.db.collection("answers").where("assignment_id", "==", a_snap.id).stream()
            for ans_snap in ans_stream:
                ans_doc = ans_snap.to_dict() or {}
                sid = ans_doc.get("student_id")
                if not sid:
                    continue

                # Get student name
                st_snap = self.db.collection("students").document(sid).get()
                st_name = (st_snap.to_dict() or {}).get("name", "학생") if st_snap.exists else "학생"
                students[sid] = st_name

                ans_ids = {ans_snap.id}
                if ans_doc.get("id"):
                    ans_ids.add(ans_doc["id"])

                v_list = []
                seen_vids = set()
                for aid in ans_ids:
                    for v_snap in self.db.collection("answerVersions").where("answer_id", "==", aid).stream():
                        if v_snap.id not in seen_vids:
                            seen_vids.add(v_snap.id)
                            v_list.append(v_snap)

                for v_snap in v_list:
                    v_doc = v_snap.to_dict() or {}
                    sub_at = v_doc.get("submitted_at")
                    if not sub_at:
                        continue
                    sub_iso = _iso(sub_at)
                    sub_day = sub_iso[:10]
                    if since and sub_day < since:
                        continue
                    if until and sub_day > until:
                        continue

                    # Grading check
                    g_stream = self.db.collection("gradingResults").where("answer_version_id", "==", v_snap.id).stream()
                    g_conf = None
                    for g_snap in g_stream:
                        g_doc = g_snap.to_dict() or {}
                        if g_doc.get("confirmed") is True:
                            g_conf = g_doc
                    if not g_conf:
                        continue

                    max_score = sum(int(r.get("max_score", 0)) for r in rubrics) if mode == "score" else 0
                    group["records"].append({
                        "student_id": sid,
                        "student": st_name,
                        "at": sub_iso,
                        "version": v_doc.get("version", 1),
                        "total": g_conf.get("total_score"),
                        "maximum": max_score,
                        "level": g_conf.get("level"),
                        "feedback": g_conf.get("feedback"),
                        "public": bool(g_conf.get("public")),
                        "scores": g_conf.get("scores", {}),
                    })

        for g in groups.values():
            latest = {}
            for r in sorted(g["records"], key=lambda item: (item["at"], item["version"])):
                latest[r["student_id"]] = r
            samples = list(latest.values())
            g["sample_students"] = len(samples)
            totals = [r["total"] for r in samples if r.get("total") is not None]
            g["mean"] = sum(totals) / len(totals) if totals else None
            g["levels"] = {lvl: sum(r.get("level") == lvl for r in samples)
                          for lvl in ["매우 잘함", "잘함", "보통", "노력 필요"]}
            g["criterion_means"] = {
                r.get("id"): sum(x.get("scores", {}).get(r.get("id"), 0) for x in samples) / len(samples)
                for r in g["rubrics"]
            } if g["mode"] == "score" and samples else {}

        return {
            "groups": list(groups.values()),
            "students": students,
            "comparison_rule": "동일 문제 버전·평가 방식·루브릭 그룹, 기간 내 학생별 최신 확정 평가만 평균; 전체 버전은 성장 이력에 보존. 점수·수준·피드백형 혼합 평균 없음",
        }

    # ==========================================================================
    # C. Learning Extensions
    # ==========================================================================
    def _read_problem_attachment(self, owner_id, problem_id, attachment_id):
        attachment_id = _safe_id(attachment_id, "첨부 ID")
        snap = self.db.collection("attachments").document(attachment_id).get()
        meta = snap.to_dict() if snap.exists else None
        if (not meta or meta.get("owner_id") != owner_id or meta.get("problem_id") != problem_id
                or meta.get("storage_path") != f"attachments/{attachment_id}"):
            raise IdentityError("문제 첨부의 소유권을 확인할 수 없습니다.", 409, "PROBLEM_ATTACHMENT_INVALID")
        bucket = getattr(self.materials, "bucket", None)
        if bucket is not None:
            blob = bucket.blob(meta["storage_path"])
            if not blob.exists():
                raise IdentityError("문제 첨부 파일이 누락되었습니다.", 409, "PROBLEM_ATTACHMENT_MISSING")
            content = blob.download_as_bytes()
        else:
            content = getattr(self.materials, "blobs", {}).get(attachment_id)
        digest = hashlib.sha256(content or b"").hexdigest()
        size = meta.get("byte_size", meta.get("size_bytes"))
        if (not isinstance(content, bytes) or not content or len(content) > 2 * 1024 * 1024
                or type(size) is not int or size != len(content)
                or not meta.get("sha256") or not hmac.compare_digest(digest, meta["sha256"])):
            raise IdentityError("첨부 파일의 크기 또는 무결성 확인에 실패했습니다.", 409, "PROBLEM_ATTACHMENT_INVALID")
        return meta, content

    def _write_problem_attachment(self, attachment_id, content, mime):
        bucket = getattr(self.materials, "bucket", None)
        if bucket is not None:
            bucket.blob(f"attachments/{attachment_id}").upload_from_string(content, content_type=mime)
        else:
            getattr(self.materials, "blobs", {})[attachment_id] = content

    def _snapshot_problem_attachments(self, teacher_id, problem_id, share_id, public_rows):
        problem_snap = self.db.collection("problems").document(problem_id).get()
        problem = problem_snap.to_dict() if problem_snap.exists else None
        sources = problem.get("attachments", []) if problem else []
        if (not problem or problem.get("author_id") != teacher_id or not isinstance(sources, list)
                or len(sources) != len(public_rows) or len(sources) > 5):
            raise IdentityError("문제 첨부 목록이 변경되었거나 올바르지 않습니다.", 409, "PROBLEM_ATTACHMENT_INVALID")
        copied, created, total = [], [], 0
        try:
            for source, public in zip(sources, public_rows):
                if not isinstance(source, dict):
                    raise IdentityError("문제 첨부 정보를 확인할 수 없습니다.", 409, "PROBLEM_ATTACHMENT_INVALID")
                source_meta, content = self._read_problem_attachment(teacher_id, problem_id, source.get("id"))
                total += len(content)
                if total > PROBLEM_SHARE_MAX_ATTACHMENT_BYTES:
                    raise IdentityError("문제당 공유 첨부 용량은 10MB까지입니다.", 413, "SHARED_PROBLEM_TOO_LARGE")
                if (public.get("name") != source_meta.get("name") or public.get("mime") != source_meta.get("mime")
                        or public.get("sha256") != source_meta.get("sha256") or public.get("bytes") != len(content)):
                    raise IdentityError("문제 첨부가 게시 중 변경되었습니다. 다시 시도해 주세요.", 409,
                                        "PROBLEM_ATTACHMENT_CHANGED")
                new_id = uuid.uuid4().hex
                self._write_problem_attachment(new_id, content, source_meta["mime"])
                created.append(new_id)
                self.db.collection("attachments").document(new_id).set({
                    "id": new_id, "owner_id": teacher_id, "problem_id": problem_id,
                    "name": source_meta["name"], "mime": source_meta["mime"],
                    "sha256": source_meta["sha256"], "byte_size": len(content),
                    "storage_path": f"attachments/{new_id}", "shared_snapshot_id": share_id,
                    "created_at": datetime.now(timezone.utc),
                })
                copied.append({"id": new_id, "name": source_meta["name"], "mime": source_meta["mime"],
                               "sha256": source_meta["sha256"], "bytes": len(content)})
        except Exception:
            for attachment_id in created:
                self.db.collection("attachments").document(attachment_id).delete()
                bucket = getattr(self.materials, "bucket", None)
                if bucket is not None:
                    bucket.blob(f"attachments/{attachment_id}").delete()
                else:
                    getattr(self.materials, "blobs", {}).pop(attachment_id, None)
            raise
        return copied

    def _copy_shared_attachments_to_problem(self, actor, problem_id, problem_data, source_refs, share):
        teacher_id = self._teacher(actor)
        public_rows = problem_data.get("attachments", [])
        if not isinstance(public_rows, list) or len(public_rows) > 5 or len(public_rows) != len(source_refs):
            raise IdentityError("공유 스냅샷의 첨부가 누락되었거나 올바르지 않습니다.", 409, "PROBLEM_ATTACHMENT_MISSING")
        copied, created = [], []
        try:
            for public, ref in zip(public_rows, source_refs):
                if (not isinstance(ref, dict) or ref.get("share_id") != share["id"]
                        or ref.get("owner_id") != share.get("owner_id")):
                    raise IdentityError("게시된 첨부의 소유권을 확인할 수 없습니다.", 409, "PROBLEM_ATTACHMENT_INVALID")
                source_meta, content = self._read_problem_attachment(ref["owner_id"], ref["problem_id"], ref["id"])
                if source_meta.get("shared_snapshot_id") != share["id"]:
                    raise IdentityError("게시된 첨부 스냅샷을 확인할 수 없습니다.", 409, "PROBLEM_ATTACHMENT_INVALID")
                if (public.get("name") != source_meta.get("name") or public.get("mime") != source_meta.get("mime")
                        or public.get("sha256") != source_meta.get("sha256") or public.get("bytes") != len(content)):
                    raise IdentityError("게시된 첨부의 무결성 확인에 실패했습니다.", 409, "PROBLEM_ATTACHMENT_INVALID")
                new_id = uuid.uuid4().hex
                self._write_problem_attachment(new_id, content, source_meta["mime"])
                created.append(new_id)
                self.db.collection("attachments").document(new_id).set({
                    "id": new_id, "owner_id": teacher_id, "problem_id": problem_id,
                    "name": source_meta["name"], "mime": source_meta["mime"],
                    "sha256": source_meta["sha256"], "byte_size": len(content),
                    "storage_path": f"attachments/{new_id}", "created_at": datetime.now(timezone.utc),
                })
                copied.append({"id": new_id, "name": source_meta["name"], "mime": source_meta["mime"],
                               "sha256": source_meta["sha256"], "bytes": len(content)})
            if copied:
                self.db.collection("problems").document(problem_id).update({
                    "attachments": copied, "updated_at": datetime.now(timezone.utc),
                })
        except Exception:
            for attachment_id in created:
                self.db.collection("attachments").document(attachment_id).delete()
                bucket = getattr(self.materials, "bucket", None)
                if bucket is not None:
                    bucket.blob(f"attachments/{attachment_id}").delete()
                else:
                    getattr(self.materials, "blobs", {}).pop(attachment_id, None)
            raise
        return copied

    def list_problem_shares(self, actor):
        """Return the latest published teacher-authored problem packages."""
        teacher_id = self._teacher(actor)
        query = (self.db.collection("problemShares")
                 .where("status", "==", "published")
                 .order_by("published_at", direction="DESCENDING")
                 .limit(100))
        rows = []
        for snap in query.stream():
            share = snap.to_dict() or {}
            rows.append({
                "id": snap.id,
                "title": share.get("title", ""),
                "subject": share.get("subject", ""),
                "unit": share.get("unit", ""),
                "grade_band": share.get("grade_band", ""),
                "problem_count": share.get("problem_count", 1),
                "version": share.get("version", "1"),
                "published_at": share.get("published_at"),
                "is_owner": share.get("owner_id") == teacher_id,
            })
        return rows

    def get_problem_share(self, actor, share_id):
        teacher_id = self._teacher(actor)
        share_id = _safe_id(share_id, "공유 자료 ID")
        snap = self.db.collection("problemShares").document(share_id).get()
        share = snap.to_dict() if snap.exists else None
        if not share or share.get("status") != "published":
            raise IdentityError("공유 중인 문제를 찾을 수 없습니다.", 404, "SHARED_PROBLEM_NOT_FOUND")
        package = share.get("package")
        if not isinstance(package, dict):
            raise IdentityError("공유 자료를 확인할 수 없습니다.", 409, "SHARED_PROBLEM_INVALID")
        return {
            "id": share_id,
            "title": share.get("title", ""),
            "subject": share.get("subject", ""),
            "unit": share.get("unit", ""),
            "grade_band": share.get("grade_band", ""),
            "problem_count": share.get("problem_count", 1),
            "version": share.get("version", "1"),
            "published_at": share.get("published_at"),
            "is_owner": share.get("owner_id") == teacher_id,
            "package": copy.deepcopy(package),
        }

    def publish_problem_share(self, actor, payload):
        teacher_id = self._teacher(actor)
        if payload.get("rights_confirmed") is not True or payload.get("privacy_reviewed") is not True:
            raise IdentityError("공유 권리와 개인정보가 없음을 각각 확인해야 게시할 수 있습니다.", 400, "SHARE_REVIEW_REQUIRED")

        raw_ids = payload.get("problem_ids")
        if raw_ids is None:
            raw_ids = [payload.get("problem_id")]
        if (not isinstance(raw_ids, list) or not 1 <= len(raw_ids) <= PROBLEM_BUNDLE_MAX_ITEMS
                or any(not isinstance(value, str) or not value for value in raw_ids)
                or len(set(raw_ids)) != len(raw_ids)):
            raise IdentityError("서로 다른 문제를 1~30개 선택해 주세요.", 400, "INVALID_PROBLEM_BUNDLE")
        problem_ids = [_safe_id(value, "문제 ID") for value in raw_ids]
        packages = [self.export_problem_package(actor, problem_id, include_attachments=True)
                    for problem_id in problem_ids]
        if len(packages) == 1:
            package = packages[0]
        else:
            bundle_title = _text(payload.get("title") or f"문제 묶음 ({len(packages)}문항)", "묶음 제목", 200)
            unsigned = {"format": PROBLEM_BUNDLE_FORMAT, "title": bundle_title, "problems": packages}
            package = {**unsigned, "manifest": {
                "sha256": hashlib.sha256(_canonical_json(unsigned).encode("utf-8")).hexdigest(),
                "schema_version": 1,
            }}
        preview = self.preview_problem_package(actor, package)
        if len(_canonical_json(package).encode("utf-8")) > PROBLEM_SHARE_MAX_SNAPSHOT_BYTES:
            raise IdentityError("공유 문제 본문은 512KB까지입니다. 자료를 줄여 주세요.", 413, "SHARED_PROBLEM_TOO_LARGE")

        content_hash = package["manifest"]["sha256"]
        source_key = ":".join(problem_ids)
        share_id = hashlib.sha256((teacher_id + ":" + source_key + ":" + content_hash).encode("utf-8")).hexdigest()
        ref = self.db.collection("problemShares").document(share_id)
        existing_snap = ref.get()
        existing = existing_snap.to_dict() if existing_snap.exists else {}
        if existing and existing.get("owner_id") != teacher_id:
            raise IdentityError("공유 자료 소유자를 확인할 수 없습니다.", 409, "SHARED_PROBLEM_OWNER_MISMATCH")
        if existing and existing.get("content_sha256") != content_hash:
            raise IdentityError("게시된 스냅샷은 수정할 수 없습니다. 새 문제 버전으로 게시해 주세요.", 409, "SHARED_PROBLEM_IMMUTABLE")
        if existing and existing.get("status") == "published":
            return {"id": share_id, "status": "published", "title": existing.get("title", preview["title"]),
                    "version": existing.get("version", "v" + content_hash[:12]), "already_published": True}
        if existing and existing.get("status") != "withdrawn":
            raise IdentityError("기존 공유 자료 상태를 확인할 수 없습니다.", 409, "SHARED_PROBLEM_STATE_INVALID")

        problem_data = [item["problem"] for item in packages]
        refs_by_problem = existing.get("attachment_source_refs", []) if existing else []
        created_snapshot_ids = []
        if not existing:
            refs_by_problem = []
            try:
                for index, (problem_id, item) in enumerate(zip(problem_ids, problem_data)):
                    refs = self._snapshot_problem_attachments(
                        teacher_id, problem_id, share_id, item.get("attachments", []))
                    # Firestore rejects arrays directly containing arrays,
                    # including [[]] for a problem without attachments.
                    refs_by_problem.append({"attachments": [
                        {"id": row["id"], "owner_id": teacher_id,
                         "problem_id": problem_id, "share_id": share_id} for row in refs]})
                    created_snapshot_ids.extend(row["id"] for row in refs)
            except Exception:
                for attachment_id in created_snapshot_ids:
                    self.db.collection("attachments").document(attachment_id).delete()
                    bucket = getattr(self.materials, "bucket", None)
                    if bucket is not None:
                        bucket.blob(f"attachments/{attachment_id}").delete()
                    else:
                        getattr(self.materials, "blobs", {}).pop(attachment_id, None)
                raise
        elif len(refs_by_problem) != len(problem_ids):
            refs_by_problem = [{"attachments": []} for _ in problem_ids]
        now = datetime.now(timezone.utc)
        first_problem = problem_data[0]
        record = {
            "id": share_id,
            "owner_id": teacher_id,
            "source_problem_id": problem_ids[0] if len(problem_ids) == 1 else None,
            "source_problem_ids": problem_ids,
            "problem_count": len(problem_ids),
            "version": "v" + content_hash[:12],
            "status": "published",
            "title": preview["title"],
            "subject": preview["subject"],
            "unit": first_problem.get("unit", "") if len(problem_ids) == 1 else "",
            "grade_band": first_problem.get("grade_band", first_problem.get("grade", "")) if len(problem_ids) == 1 else "",
            "package": package,
            "attachment_source_refs": refs_by_problem,
            "content_sha256": content_hash,
            "reuse_terms_version": PROBLEM_SHARE_REUSE_TERMS_VERSION,
            "rights_confirmed": True,
            "privacy_reviewed": True,
            "rights_confirmed_at": now,
            "privacy_reviewed_at": now,
            "created_at": now,
            "published_at": now,
            "updated_at": now,
        }
        if existing:
            # Re-publication only changes availability metadata; the original
            # package snapshot and content hash remain untouched.
            ref.update({
                "status": "published", "rights_confirmed": True,
                "privacy_reviewed": True, "rights_confirmed_at": now,
                "privacy_reviewed_at": now, "reuse_terms_version": PROBLEM_SHARE_REUSE_TERMS_VERSION,
                "published_at": now, "updated_at": now,
            })
        else:
            try:
                ref.create(record)
            except Exception:
                # Firestore create is atomic. If a concurrent identical publish
                # won the race, treat it as idempotent; never overwrite its snapshot.
                concurrent_snap = ref.get()
                concurrent = concurrent_snap.to_dict() if concurrent_snap.exists else None
                if (concurrent and concurrent.get("owner_id") == teacher_id
                        and concurrent.get("content_sha256") == content_hash
                        and concurrent.get("status") == "published"):
                    for attachment_id in created_snapshot_ids:
                        self.db.collection("attachments").document(attachment_id).delete()
                        bucket = getattr(self.materials, "bucket", None)
                        if bucket is not None:
                            bucket.blob(f"attachments/{attachment_id}").delete()
                        else:
                            getattr(self.materials, "blobs", {}).pop(attachment_id, None)
                    return {"id": share_id, "status": "published", "title": concurrent.get("title", preview["title"]), "already_published": True}
                raise
        self._create_audit(teacher_id, "problem_share_publish", "problem_share", share_id,
                           {"problem_ids": problem_ids, "version": record["version"]})
        return {"id": share_id, "status": "published", "title": preview["title"],
                "version": record["version"], "problem_count": len(problem_ids)}

    def withdraw_problem_share(self, actor, payload):
        teacher_id = self._teacher(actor)
        share_id = _safe_id(payload.get("id"), "공유 자료 ID")
        ref = self.db.collection("problemShares").document(share_id)
        snap = ref.get()
        share = snap.to_dict() if snap.exists else None
        if not share or share.get("owner_id") != teacher_id:
            raise IdentityError("본인이 게시한 공유 자료만 철회할 수 있습니다.", 404, "SHARED_PROBLEM_NOT_FOUND")
        now = datetime.now(timezone.utc)
        ref.update({"status": "withdrawn", "withdrawn_at": now, "updated_at": now})
        self._create_audit(teacher_id, "problem_share_withdraw", "problem_share", share_id)
        return {"id": share_id, "status": "withdrawn"}

    def export_problem_package(self, actor, problem_id, *, include_attachments=False):
        teacher_id = self._teacher(actor)
        problem_id = _safe_id(problem_id, "문제 ID")
        p_snap = self.db.collection("problems").document(problem_id).get()
        if not p_snap.exists:
            raise IdentityError("문제를 찾을 수 없습니다.", 404, "PROBLEM_NOT_FOUND")
        p = p_snap.to_dict() or {}
        if p.get("author_id") != teacher_id:
            raise IdentityError("본인이 작성한 문제만 내보낼 수 있습니다.", 403, "PROBLEM_ACCESS_DENIED")

        q_type = p.get("question_type", "essay") or "essay"
        if q_type not in QUESTION_TYPES:
            q_type = "essay"
        raw_cfg = p.get("question_config") or {}
        if isinstance(raw_cfg, str):
            try:
                raw_cfg = json.loads(raw_cfg)
            except Exception:
                raw_cfg = {}

        package_problem = {
            "title": p.get("title", ""),
            "subject": p.get("subject", ""),
            "unit": p.get("unit", ""),
            "grade_band": p.get("grade_band", p.get("grade", "")),
            "grade": p.get("grade", p.get("grade_band", "")),
            "char_limit": p.get("char_limit"),
            "model_answer": p.get("model_answer", ""),
            "body": p.get("body", ""),
            "hint": p.get("hint", ""),
            "show_hint": bool(p.get("show_hint")),
            "evaluation_mode": p.get("evaluation_mode", "score"),
            "question_type": q_type,
            "question_config": copy.deepcopy(raw_cfg) if q_type != "essay" else {},
        }
        if include_attachments:
            source_rows = p.get("attachments", [])
            if not isinstance(source_rows, list) or len(source_rows) > 5:
                raise IdentityError("문제 첨부 목록이 올바르지 않습니다.", 409, "PROBLEM_ATTACHMENT_INVALID")
            attachment_rows = []
            total_bytes = 0
            for row in source_rows:
                if not isinstance(row, dict):
                    raise IdentityError("문제 첨부 정보를 확인할 수 없습니다.", 409, "PROBLEM_ATTACHMENT_INVALID")
                meta, content = self._read_problem_attachment(teacher_id, problem_id, row.get("id"))
                total_bytes += len(content)
                if total_bytes > PROBLEM_SHARE_MAX_ATTACHMENT_BYTES:
                    raise IdentityError("공유 첨부 전체 용량은 10MB까지입니다.", 413, "SHARED_PROBLEM_TOO_LARGE")
                attachment_rows.append({"name": meta["name"], "mime": meta["mime"],
                                        "sha256": meta["sha256"], "bytes": len(content)})
            package_problem["attachments"] = attachment_rows
        package_rubrics = []
        for r in p.get("rubrics", []):
            guide = r.get("level_guide", {})
            if isinstance(guide, str):
                try:
                    guide = json.loads(guide)
                except Exception:
                    guide = {}
            package_rubrics.append({
                "label": r.get("label", ""),
                "max_score": r.get("max_score", 0),
                "description": r.get("description", ""),
                "level_guide": guide if isinstance(guide, dict) else {},
                "student_description": r.get("student_description", ""),
            })

        # Keep the same problem version byte-for-byte stable so re-publishing an
        # unchanged share is idempotent instead of tripping the immutability guard
        # on a fresh wall-clock timestamp.
        exported_at = p.get("created_at") or p.get("updated_at")
        if hasattr(exported_at, "isoformat"):
            exported_at = exported_at.isoformat()
        elif not isinstance(exported_at, str) or not exported_at:
            exported_at = "1970-01-01T00:00:00+00:00"
        package = {
            "format": "think-grow-package/v1",
            "exported_at": exported_at,
            "problem": package_problem,
            "rubrics": package_rubrics,
            "learning_spec": p.get("learning"),
        }
        digest = hashlib.sha256(_canonical_json(package).encode("utf-8")).hexdigest()
        package["manifest"] = {"sha256": digest, "schema_version": 7}
        return package

    def preview_problem_package(self, actor, package):
        self._teacher(actor)
        if (not isinstance(package, dict)
                or package.get("format") not in {"think-grow-package/v1", PROBLEM_BUNDLE_FORMAT}):
            raise IdentityError("올바른 생각쑥쑥 문제 공유 패키지가 아닙니다.", 400, "INVALID_REQUEST")

        manifest = package.get("manifest")
        if not isinstance(manifest, dict) or not manifest.get("sha256"):
            raise IdentityError("패키지 무결성 검증 정보(manifest.sha256)가 누락되었습니다.", 400, "INVALID_REQUEST")

        schema_ver = manifest.get("schema_version")
        if schema_ver is not None:
            if not isinstance(schema_ver, int) or schema_ver < 1 or schema_ver > 7:
                raise IdentityError("지원하지 않는 패키지 버전입니다.", 400, "UNSUPPORTED_PACKAGE_VERSION")

        copy_pkg = copy.deepcopy(package)
        copy_pkg.pop("manifest", None)
        expected_digest = hashlib.sha256(_canonical_json(copy_pkg).encode("utf-8")).hexdigest()
        if expected_digest.lower() != str(manifest["sha256"]).lower():
            raise IdentityError("패키지 내용이 손상되었거나 위·변조되었습니다. 무결성 검증에 실패했습니다.", 400, "INVALID_REQUEST")

        if package.get("format") == PROBLEM_BUNDLE_FORMAT:
            title = _text(package.get("title"), "묶음 제목", 200)
            items = package.get("problems")
            if not isinstance(items, list) or not 2 <= len(items) <= PROBLEM_BUNDLE_MAX_ITEMS:
                raise IdentityError("문제 묶음은 서로 다른 문제 2~30개여야 합니다.", 400, "INVALID_PROBLEM_BUNDLE")
            previews = [self.preview_problem_package(actor, item) for item in items]
            attachments_bytes = sum(
                attachment.get("bytes", 0)
                for item in items for attachment in item.get("problem", {}).get("attachments", [])
            )
            if attachments_bytes > 20 * 1024 * 1024:
                raise IdentityError("문제 묶음의 첨부 자료는 전체 20MB까지입니다.", 413, "SHARED_PROBLEM_TOO_LARGE")
            return {
                "title": title, "subject": "문제 묶음", "question_count": len(items),
                "attachment_count": sum(p.get("attachment_count", 0) for p in previews),
                "has_learning_spec": any(p.get("has_learning_spec") for p in previews),
                "preview_hash": hashlib.sha256((actor["id"] + _canonical_json(package)).encode("utf-8")).hexdigest(),
                "package": package, "problems": previews,
            }

        problem = package.get("problem")
        rubrics = package.get("rubrics")
        if not isinstance(problem, dict) or not isinstance(rubrics, list):
            raise IdentityError("패키지에 유효한 문제 내용과 루브릭이 포함되어야 합니다.", 400, "INVALID_REQUEST")
        attachments = problem.get("attachments", [])
        if not isinstance(attachments, list) or len(attachments) > 5:
            raise IdentityError("문제 첨부 목록이 올바르지 않습니다.", 400, "PROBLEM_ATTACHMENT_INVALID")
        attachment_total = 0
        for attachment in attachments:
            if (not isinstance(attachment, dict)
                    or not isinstance(attachment.get("name"), str) or not attachment["name"].strip()
                    or any(ch in attachment["name"] for ch in "/\\\r\n\x00")
                    or attachment.get("mime") not in {"image/png", "image/jpeg", "application/pdf", "text/plain"}
                    or not isinstance(attachment.get("sha256"), str)
                    or not re.fullmatch(r"[0-9a-f]{64}", attachment["sha256"])
                    or type(attachment.get("bytes")) is not int
                    or not 1 <= attachment["bytes"] <= 2 * 1024 * 1024):
                raise IdentityError("문제 첨부의 이름·형식·크기·해시를 확인해 주세요.", 400, "PROBLEM_ATTACHMENT_INVALID")
            attachment_total += attachment["bytes"]
        if attachment_total > PROBLEM_SHARE_MAX_ATTACHMENT_BYTES:
            raise IdentityError("공유 첨부 전체 용량은 10MB까지입니다.", 413, "SHARED_PROBLEM_TOO_LARGE")

        title = _text(problem.get("title"), "문제 제목", 200)
        subject = _text(problem.get("subject"), "교과", 100)
        body = _text(problem.get("body"), "문제 내용", 20000)

        for t_val in (title, subject, body):
            if "<script" in t_val.lower() or "javascript:" in t_val.lower():
                raise IdentityError("패키지에 허용되지 않는 스크립트 코드가 포함되어 있습니다.", 400, "INVALID_REQUEST")

        # Validate question_type & question_config
        q_type = problem.get("question_type")
        if q_type is None or q_type == "":
            q_type = "essay"
            clean_q_config = {}
        else:
            if not isinstance(q_type, str) or q_type not in QUESTION_TYPES:
                raise IdentityError(f"지원하지 않는 문항 유형입니다: {q_type}", 400, "UNSUPPORTED_QUESTION_TYPE")
            if q_type == "essay":
                clean_q_config = {}
            else:
                raw_cfg = copy.deepcopy(problem.get("question_config"))
                if not isinstance(raw_cfg, dict):
                    raise IdentityError("문항 세부 설정(question_config)이 올바르지 않습니다.", 400, "INVALID_QUESTION_CONFIG")
                try:
                    clean_q_config = validate_question_config(q_type, raw_cfg, body)
                except QuestionValidationError as e:
                    raise IdentityError(f"문항 설정 검증 실패: {e}", 400, "INVALID_QUESTION_CONFIG")

        if q_type == "essay" and not rubrics:
            raise IdentityError("패키지에 유효한 문제 내용과 루브릭이 포함되어야 합니다.", 400, "INVALID_REQUEST")

        if clean_q_config:
            q_cfg_str = _canonical_json(clean_q_config).lower()
            if "<script" in q_cfg_str or "javascript:" in q_cfg_str:
                raise IdentityError("패키지에 허용되지 않는 스크립트 코드가 포함되어 있습니다.", 400, "INVALID_REQUEST")

        max_score = clean_q_config.get("max_score", sum(int(r.get("max_score", 0)) for r in rubrics)) if q_type != "essay" else sum(int(r.get("max_score", 0)) for r in rubrics)
        q_type_labels = {
            "essay": "서술형 (기본)",
            "true_false": "진위형 (O/X)",
            "multiple_choice": "선다형 (단일 선택)",
            "matching": "연결형",
            "ordering": "배열형",
            "short_answer": "단답형",
            "fill_in_blank": "괄호형 빈칸",
        }

        preview_hash = hashlib.sha256((actor["id"] + _canonical_json(package)).encode("utf-8")).hexdigest()
        return {
            "title": title,
            "subject": subject,
            "question_type": q_type,
            "question_type_label": q_type_labels.get(q_type, q_type),
            "max_score": max_score,
            "rubrics_count": len(rubrics),
            "has_learning_spec": bool(package.get("learning_spec")),
            "attachment_count": len(attachments),
            "preview_hash": preview_hash,
            "package": package,
        }

    @staticmethod
    def _share_attachment_groups(share, count):
        """Read map-wrapped groups and legacy flat/mock-array snapshots losslessly."""
        rows = share.get("attachment_source_refs", [])
        if not isinstance(rows, list):
            raise IdentityError("공유 첨부 목록을 확인할 수 없습니다.", 409, "PROBLEM_ATTACHMENT_MISSING")
        if not rows and count == 1:
            groups = [[]]  # Original attachment-free single problem.
        elif rows and all(isinstance(row, dict) and "attachments" not in row and "id" in row for row in rows):
            groups = [rows]  # Original single-problem flat-reference format.
        else:
            groups = [row.get("attachments") if isinstance(row, dict) else row for row in rows]
        if len(groups) != count or any(not isinstance(group, list) for group in groups):
            raise IdentityError("공유 첨부 목록을 확인할 수 없습니다.", 409, "PROBLEM_ATTACHMENT_MISSING")
        return groups

    def import_problem_package(self, actor, payload):
        teacher_id = self._teacher(actor)
        if payload.get("reviewed") is not True:
            raise IdentityError("공유 패키지 가져오기 전 교사의 내용 검토 확인이 필요합니다.", 400, "INVALID_REQUEST")
        preview = self.preview_problem_package(actor, payload.get("package"))
        if payload.get("preview_hash") != preview["preview_hash"]:
            raise IdentityError("가져오기 미리보기 확인이 필요합니다.", 409, "PREVIEW_HASH_MISMATCH")

        pkg = preview["package"]
        if pkg.get("format") == PROBLEM_BUNDLE_FORMAT:
            share_id = payload.get("share_id")
            if not isinstance(share_id, str) or not share_id:
                raise IdentityError("문제 묶음은 자료실에서 미리 본 뒤 가져와야 합니다.", 400,
                                    "SHARED_PROBLEM_SOURCE_REQUIRED")
            share_snap = self.db.collection("problemShares").document(_safe_id(share_id, "공유 자료 ID")).get()
            share = share_snap.to_dict() if share_snap.exists else None
            if (not share or share.get("status") != "published"
                    or _canonical_json(share.get("package")) != _canonical_json(pkg)):
                raise IdentityError("문제 묶음이 철회되었거나 미리 본 버전과 다릅니다.", 409,
                                    "SHARED_PROBLEM_VERSION_CHANGED")
            imported = []
            self._share_attachment_groups(share, len(pkg["problems"]))
            for index, child in enumerate(pkg["problems"]):
                child_preview = self.preview_problem_package(actor, child)
                imported.append(self.import_problem_package(actor, {
                    "package": child, "preview_hash": child_preview["preview_hash"], "reviewed": True,
                    "share_id": share_id, "problem_index": index,
                }))
            self._create_audit(teacher_id, "problem_bundle_import", "problem_share", share_id,
                               {"problem_count": len(imported)})
            return {"id": share_id, "title": preview["title"], "problem_count": len(imported), "problems": imported}

        prob_data = pkg["problem"]
        rubrics_data = pkg["rubrics"]
        share = None
        attachment_refs = []
        share_id = payload.get("share_id")
        if prob_data.get("attachments") and (not isinstance(share_id, str) or not share_id):
            raise IdentityError("첨부가 포함된 공유 자료는 자료실에서 가져와야 합니다.", 400,
                                "PROBLEM_ATTACHMENT_SOURCE_REQUIRED")
        if share_id:
            share_snap = self.db.collection("problemShares").document(_safe_id(share_id, "공유 자료 ID")).get()
            share = share_snap.to_dict() if share_snap.exists else None
            share_package = share.get("package") if share else None
            problem_index = payload.get("problem_index", 0)
            if type(problem_index) is not int or not 0 <= problem_index < PROBLEM_BUNDLE_MAX_ITEMS:
                raise IdentityError("묶음 문항 위치를 확인해 주세요.", 400, "INVALID_PROBLEM_BUNDLE")
            expected_package = share_package
            if isinstance(share_package, dict) and share_package.get("format") == PROBLEM_BUNDLE_FORMAT:
                bundle_items = share_package.get("problems")
                expected_package = (bundle_items[problem_index]
                                    if isinstance(bundle_items, list) and isinstance(problem_index, int)
                                    and 0 <= problem_index < len(bundle_items) else None)
            if (not share or share.get("status") != "published"
                    or _canonical_json(expected_package) != _canonical_json(pkg)):
                raise IdentityError("공유 자료가 철회되었거나 미리 본 버전과 다릅니다.", 409,
                                    "SHARED_PROBLEM_VERSION_CHANGED")
            group_count = len(share_package["problems"]) if share_package.get("format") == PROBLEM_BUNDLE_FORMAT else 1
            all_refs = self._share_attachment_groups(share, group_count)
            if problem_index >= len(all_refs):
                raise IdentityError("공유 첨부 목록을 확인할 수 없습니다.", 409, "PROBLEM_ATTACHMENT_MISSING")
            attachment_refs = all_refs[problem_index]

        q_type = preview.get("question_type", prob_data.get("question_type", "essay")) or "essay"
        if q_type not in QUESTION_TYPES:
            raise IdentityError(f"지원하지 않는 문항 유형입니다: {q_type}", 400, "UNSUPPORTED_QUESTION_TYPE")

        if q_type != "essay":
            raw_cfg = copy.deepcopy(prob_data.get("question_config") or {})
            try:
                q_config = validate_question_config(q_type, raw_cfg, prob_data.get("body", ""))
            except QuestionValidationError as err:
                raise IdentityError(str(err), 400, "INVALID_QUESTION_CONFIG")
        else:
            q_config = {}

        problem = {k: copy.deepcopy(v) for k, v in prob_data.items() if k not in {"id", "author_id"}}
        problem.setdefault("grade", prob_data.get("grade_band", ""))
        problem["question_type"] = q_type
        problem["question_config"] = q_config

        save_payload = {"problem": problem, "rubrics": copy.deepcopy(rubrics_data)}
        if isinstance(payload.get("_migration_key"), str):
            save_payload["_migration_key"] = payload["_migration_key"]
        spec = pkg.get("learning_spec")
        if spec is not None and not isinstance(spec, dict):
            raise IdentityError("학습 연결 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
        if spec is not None or any(isinstance(r, dict) and r.get("student_description") for r in rubrics_data):
            # Exported standards are snapshots owned by the exporter. The importer
            # must reconnect their own standards and perform a fresh review.
            learning = {"standard_ids": [], "review": {key: False for key in REVIEW_KEYS}}
            if spec and "scaffold" in spec:
                scaffold = copy.deepcopy(spec["scaffold"])
                if not isinstance(scaffold, dict):
                    raise IdentityError("글쓰기 비계 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
                scaffold["approved"] = False
                learning["scaffold"] = scaffold
            save_payload["learning"] = learning
        doc = self.assessment.save_problem(actor, save_payload)
        try:
            if prob_data.get("attachments"):
                self._copy_shared_attachments_to_problem(actor, doc["id"], prob_data, attachment_refs, share)
                doc["attachments"] = self.db.collection("problems").document(doc["id"]).get().to_dict().get("attachments", [])
        except Exception:
            # This problem was created by this import attempt and is safe to
            # compensate; existing teacher work is never touched.
            self.db.collection("problems").document(doc["id"]).delete()
            raise
        self._create_audit(teacher_id, "problem_package_import", "problem", doc["id"], {"title": doc["title"]})
        return doc

    def record_scaffold_view(self, actor, payload):
        student_id = self._student(actor)
        assignment_id = _safe_id(payload.get("assignment_id"), "과제 ID")
        step = _text(payload.get("scaffold_step"), "비계 단계", 50)

        self.assessment._authorize_student_assignment(actor, assignment_id)
        log_id = uuid.uuid4().hex
        now = datetime.now(timezone.utc)

        self.db.collection("scaffoldUsageLogs").document(log_id).set({
            "id": log_id,
            "assignment_id": assignment_id,
            "student_id": student_id,
            "step": step,
            "created_at": now,
        })
        return {"status": "recorded", "step": step}

    def list_lesson_templates(self, actor):
        teacher_id = self._teacher(actor)
        results = [{
            "id": BUILTIN_W32_TEMPLATE["id"],
            "title": BUILTIN_W32_TEMPLATE["title"],
            "grade_band": BUILTIN_W32_TEMPLATE["grade_band"],
            "subject": BUILTIN_W32_TEMPLATE["subject"],
            "overview": BUILTIN_W32_TEMPLATE["overview"],
            "is_builtin": True,
            "created_at": BUILTIN_W32_TEMPLATE["created_at"],
            "created_by": BUILTIN_W32_TEMPLATE["created_by"],
        }]
        stream = self.db.collection("lessonTemplates").where("created_by", "==", teacher_id).stream()
        for snap in stream:
            doc = snap.to_dict() or {}
            results.append({
                "id": snap.id,
                "title": doc.get("title", ""),
                "grade_band": doc.get("grade_band", ""),
                "subject": doc.get("subject", ""),
                "overview": doc.get("overview", ""),
                "is_builtin": bool(doc.get("is_builtin")),
                "created_at": _iso(doc.get("created_at")),
                "created_by": doc.get("created_by", ""),
            })
        return results

    def get_lesson_template(self, actor, template_id):
        self._teacher(actor)
        if not template_id or template_id == BUILTIN_W32_TEMPLATE["id"]:
            return copy.deepcopy(BUILTIN_W32_TEMPLATE)

        snap = self.db.collection("lessonTemplates").document(template_id).get()
        if not snap.exists:
            raise IdentityError("수업 템플릿을 찾을 수 없습니다.", 404, "TEMPLATE_NOT_FOUND")
        doc = snap.to_dict() or {}
        if not doc.get("is_builtin") and doc.get("created_by") != actor.get("id"):
            raise IdentityError("접근 권한이 없습니다.", 403, "TEMPLATE_ACCESS_DENIED")
        doc["id"] = snap.id
        doc["created_at"] = _iso(doc.get("created_at"))
        return doc

    def clone_lesson_template(self, actor, template_id):
        teacher_id = self._teacher(actor)
        tpl = self.get_lesson_template(actor, template_id)
        new_id = uuid.uuid4().hex
        now = datetime.now(timezone.utc)

        doc = {
            "id": new_id,
            "title": tpl.get("title", "") + " (복사본)",
            "grade_band": tpl.get("grade_band", ""),
            "subject": tpl.get("subject", ""),
            "overview": tpl.get("overview", ""),
            "sessions": copy.deepcopy(tpl.get("sessions", [])),
            "ai_promise": copy.deepcopy(tpl.get("ai_promise", {})),
            "created_by": teacher_id,
            "is_builtin": False,
            "created_at": now,
        }
        self.db.collection("lessonTemplates").document(new_id).set(doc)
        self._create_audit(teacher_id, "lesson_template_clone", "lesson_template", new_id, {"original_id": template_id})
        return {"status": "cloned", "id": new_id}

    def get_rubric_templates(self):
        return copy.deepcopy(LEVEL_TEMPLATES)

    def get_reflections_summary(self, actor, assignment_id):
        assignment_id = _safe_id(assignment_id, "과제 ID")
        self.assessment._authorize_teacher_assignment(actor, assignment_id, "read")

        a_snap = self.db.collection("assignments").document(assignment_id).get()
        assignment = a_snap.to_dict() or {}
        class_id = assignment.get("class_id", "")

        total_students = 0
        for m_snap in self.db.collection("classMemberships").where("class_id", "==", class_id).stream():
            m_doc = m_snap.to_dict() or {}
            if m_doc.get("active") is True:
                total_students += 1

        ref_stream = self.db.collection("selfReflections").where("assignment_id", "==", assignment_id).stream()
        student_refs = {}
        for r_snap in ref_stream:
            r_doc = r_snap.to_dict() or {}
            sid = r_doc.get("student_id")
            if not sid:
                continue
            cur = student_refs.get(sid)
            if not cur or str(r_doc.get("created_at") or "") > str(cur.get("created_at") or ""):
                student_refs[sid] = r_doc

        counts = {"confident": 0, "confused": 0, "need_help": 0}
        items = []
        for sid, r in student_refs.items():
            und = r.get("understanding", "")
            if und in counts:
                counts[und] += 1
            st_snap = self.db.collection("students").document(sid).get()
            sname = (st_snap.to_dict() or {}).get("name", "학생") if st_snap.exists else "학생"
            items.append({
                "student_id": sid,
                "student_name": sname,
                "understanding": und,
                "note": r.get("note", ""),
                "created_at": _iso(r.get("created_at")),
            })

        answered = len(student_refs)
        unanswered = max(0, total_students - answered)
        return {
            "total_students": total_students,
            "answered_count": answered,
            "unanswered_count": unanswered,
            "confident_count": counts["confident"],
            "confused_count": counts["confused"],
            "need_help_count": counts["need_help"],
            "items": items,
        }

    def get_learning_analysis(self, actor, class_id):
        class_id = _safe_id(class_id, "학급")
        uid = self._teacher_uid(actor)
        self.identity.authorize_teacher_class(uid, class_id, action="analyze", roster=True)

        candidates = []
        assignments_stream = self.db.collection("assignments").where("class_id", "==", class_id).stream()
        for a_snap in assignments_stream:
            a_doc = a_snap.to_dict() or {}
            aid = a_snap.id
            ptitle = (a_doc.get("snapshot") or {}).get("title", "과제")

            # Check self reflections requesting help
            ref_stream = self.db.collection("selfReflections").where("assignment_id", "==", aid).stream()
            for r_snap in ref_stream:
                r_doc = r_snap.to_dict() or {}
                if r_doc.get("understanding") == "need_help":
                    sid = r_doc.get("student_id")
                    st_snap = self.db.collection("students").document(sid).get()
                    sname = (st_snap.to_dict() or {}).get("name", "학생") if st_snap.exists else "학생"
                    candidates.append({
                        "student_id": sid,
                        "student_name": sname,
                        "reason": "학생 도움 요청 (□)",
                        "assignment_id": aid,
                        "problem_title": ptitle,
                        "note": r_doc.get("note", ""),
                    })

            # Check revisions in progress
            ans_stream = self.db.collection("answers").where("assignment_id", "==", aid).stream()
            for ans_snap in ans_stream:
                ans_doc = ans_snap.to_dict() or {}
                if ans_doc.get("submission_status") in ("revision_allowed", "resubmission_complete"):
                    sid = ans_doc.get("student_id")
                    st_snap = self.db.collection("students").document(sid).get()
                    sname = (st_snap.to_dict() or {}).get("name", "학생") if st_snap.exists else "학생"
                    candidates.append({
                        "student_id": sid,
                        "student_name": sname,
                        "reason": "고쳐 쓰기 진행 중 (▲)",
                        "assignment_id": aid,
                        "problem_title": ptitle,
                        "note": "",
                    })

        # Standards progress owned by actor
        standards_progress = []
        rel_stream = self.db.collection("curriculumReleases").where("owner_id", "==", actor["id"]).stream()
        for rel_snap in rel_stream:
            rel_doc = rel_snap.to_dict() or {}
            if rel_doc.get("archived") is True:
                continue
            std_stream = self.db.collection("standards").where("release_id", "==", rel_snap.id).stream()
            for std_snap in std_stream:
                std_doc = std_snap.to_dict() or {}
                standards_progress.append({
                    "id": std_snap.id,
                    "code": std_doc.get("code", ""),
                    "body": std_doc.get("body", ""),
                    "subject": std_doc.get("subject", ""),
                    "assessed": True,
                    "assignment_count": 1,
                })

        return {
            "today_candidates": candidates[:40],
            "standards_progress": standards_progress[:50],
        }

    def assign_remedial_task(self, actor, payload):
        teacher_id = self._teacher(actor)
        class_id = _safe_id(payload.get("class_id"), "학급")
        problem_id = _safe_id(payload.get("problem_id"), "문제 ID")
        raw_sids = payload.get("student_ids")

        if not isinstance(raw_sids, list) or not raw_sids:
            raise IdentityError("과제를 배정할 학생을 한 명 이상 선택해 주세요.", 400, "INVALID_REQUEST")
        deduped_sids = list(dict.fromkeys([_safe_id(sid, "학생 ID") for sid in raw_sids]))

        p_snap = self.db.collection("problems").document(problem_id).get()
        if not p_snap.exists:
            raise IdentityError("문제를 찾을 수 없습니다.", 404, "PROBLEM_NOT_FOUND")
        problem = p_snap.to_dict() or {}
        if problem.get("author_id") != teacher_id:
            raise IdentityError("작성한 문제만 배포할 수 있습니다.", 403, "PROBLEM_ACCESS_DENIED")
        if not problem.get("rubrics"):
            raise IdentityError("배포 전 평가 기준을 설정해 주세요.", 400, "INVALID_REQUEST")

        uid = self._teacher_uid(actor)
        self.identity.authorize_teacher_class(uid, class_id, action="assign", subject=problem.get("subject"))

        for sid in deduped_sids:
            m_snap = self.db.collection("classMemberships").document(f"{class_id}__{sid}").get()
            if not m_snap.exists or (m_snap.to_dict() or {}).get("active") is not True:
                raise IdentityError("학급에 소속된 활성 학생만 선택해 주세요.", 400, "INVALID_REQUEST")

        first_aid = None
        now = datetime.now(timezone.utc)
        batch = self.db.batch()

        for sid in deduped_sids:
            aid = f"{class_id}__{problem_id}__{sid}"
            a_ref = self.db.collection("assignments").document(aid)
            a_snap = a_ref.get()
            if not a_snap.exists:
                batch.set(a_ref, {
                    "id": aid,
                    "class_id": class_id,
                    "problem_id": problem_id,
                    "student_id": sid,
                    "status": "published",
                    "snapshot": problem,
                    "created_at": now,
                    "updated_at": now,
                })
            if not first_aid:
                first_aid = aid

        batch.create(self.db.collection("auditLogs").document(uuid.uuid4().hex), {
            "actor_id": teacher_id,
            "action": "remedial_task_assign",
            "target_type": "assignment",
            "target_id": first_aid,
            "details": {"problem_id": problem_id, "students_count": len(deduped_sids)},
            "created_at": now,
        })
        batch.commit()
        return {"status": "assigned", "assignment_id": first_aid, "student_count": len(deduped_sids)}

    def log_game_event(self, actor, payload):
        game_id = _text(payload.get("game_id"), "게임 ID", 50)
        class_id = _safe_id(payload.get("class_id"), "학급")
        event_type = _text(payload.get("event_type"), "이벤트 종류", 50)
        details = payload.get("details", {})
        sequence = int(payload.get("sequence", 0))

        if not re.fullmatch(r"^[a-zA-Z0-9_-]{1,50}$", game_id):
            raise IdentityError("올바른 게임 식별자가 아닙니다.", 400, "INVALID_REQUEST")

        if actor.get("role") == "student":
            student_id = actor["id"]
            if payload.get("student_id") and payload["student_id"] != student_id:
                raise IdentityError("본인의 게임 기록만 전송할 수 있습니다.", 403, "GAME_ACCESS_DENIED")
            self.identity.authorize_student_class(student_id, class_id)
        elif actor.get("role") == "teacher":
            uid = self._teacher_uid(actor)
            self.identity.authorize_teacher_class(uid, class_id, action="game")
            student_id = payload.get("student_id", actor["id"])
        else:
            raise IdentityError("게임 기록 권한이 없습니다.", 403, "AUTH_REQUIRED")

        log_id = uuid.uuid4().hex
        now = datetime.now(timezone.utc)
        self.db.collection("gameActivityLogs").document(log_id).set({
            "id": log_id,
            "game_id": game_id,
            "class_id": class_id,
            "student_id": student_id,
            "event_type": event_type,
            "details": details,
            "sequence": sequence,
            "created_at": now,
        })
        return {"status": "logged", "sequence": sequence}

    def assign_game_reflection(self, actor, payload):
        teacher_id = self._teacher(actor)
        class_id = _safe_id(payload.get("class_id"), "학급")
        game_id = _text(payload.get("game_id"), "게임 ID", 50)
        title = _text(payload.get("title", "생각 한 스푼 — 게임에서 배운 점"), "과제 제목", 200)
        prompt = _text(payload.get("prompt", "게임을 하면서 새롭게 알게 된 사실이나 친구와 협동한 경험을 적어 보세요."), "성찰 질문", 2000)

        uid = self._teacher_uid(actor)
        self.identity.authorize_teacher_class(uid, class_id, action="assign")

        prob_id = uuid.uuid4().hex
        now = datetime.now(timezone.utc)
        rubrics = [{
            "id": uuid.uuid4().hex,
            "label": "배움 성찰 및 생각 표현",
            "max_score": 2,
            "description": "게임 속 교과 개념이나 협동 과정을 솔직하게 성찰함",
            "level_guide": {},
            "student_description": "게임에서 배운 점과 느낀 점을 솔직하게 썼나요?",
        }]
        problem_doc = {
            "id": prob_id,
            "author_id": teacher_id,
            "title": title,
            "subject": "학습성찰",
            "unit": "게임연계",
            "body": prompt,
            "evaluation_mode": "score",
            "rubrics": rubrics,
            "active": True,
            "status": "published",
            "created_at": now,
            "updated_at": now,
        }

        assignment_id = uuid.uuid4().hex
        assignment_doc = {
            "id": assignment_id,
            "class_id": class_id,
            "problem_id": prob_id,
            "status": "published",
            "snapshot": problem_doc,
            "created_at": now,
            "updated_at": now,
        }

        batch = self.db.batch()
        batch.set(self.db.collection("problems").document(prob_id), problem_doc)
        batch.set(self.db.collection("assignments").document(assignment_id), assignment_doc)
        batch.create(self.db.collection("auditLogs").document(uuid.uuid4().hex), {
            "actor_id": teacher_id,
            "action": "game_reflection_assign",
            "target_type": "assignment",
            "target_id": assignment_id,
            "details": {"game_id": game_id},
            "created_at": now,
        })
        batch.commit()
        return {"status": "assigned", "assignment_id": assignment_id, "problem_id": prob_id}

    def get_ai_promise(self, actor, class_id):
        class_id = _safe_id(class_id, "학급")
        if actor.get("role") == "student":
            self.identity.authorize_student_class(self._student(actor), class_id)
        else:
            self.identity.authorize_teacher_class(self._teacher_uid(actor), class_id, action="read")
        snap = self.db.collection("classroomAiPromises").document(class_id).get()
        if snap.exists:
            doc = snap.to_dict() or {}
            rules = doc.get("rules", [])
            updated_at = _iso(doc.get("updated_at"))
        else:
            rules = BUILTIN_W32_TEMPLATE["ai_promise"]["rules"]
            updated_at = None

        acknowledged = False
        if actor.get("role") == "student":
            ack_snap = self.db.collection("studentAiAcknowledgments").document(f"{class_id}__{actor['id']}").get()
            acknowledged = ack_snap.exists

        return {
            "class_id": class_id,
            "rules": rules,
            "updated_at": updated_at,
            "acknowledged": acknowledged,
        }

    def save_ai_promise(self, actor, payload):
        teacher_id = self._teacher(actor)
        class_id = _safe_id(payload.get("class_id"), "학급")
        rules = payload.get("rules")
        if not isinstance(rules, list) or not rules:
            raise IdentityError("AI 사용 약속 규칙을 하나 이상 작성해 주세요.", 400, "INVALID_REQUEST")

        clean_rules = [_text(r, "약속 규칙", 300) for r in rules]
        uid = self._teacher_uid(actor)
        self.identity.authorize_teacher_class(uid, class_id, action="assign")

        now = datetime.now(timezone.utc)
        self.db.collection("classroomAiPromises").document(class_id).set({
            "class_id": class_id,
            "rules": clean_rules,
            "updated_at": now,
        })
        self._create_audit(teacher_id, "ai_promise_saved", "class", class_id, {"count": len(clean_rules)})
        return {"status": "saved", "class_id": class_id, "rules": clean_rules}

    def acknowledge_ai_promise(self, actor, payload):
        student_id = self._student(actor)
        class_id = _safe_id(payload.get("class_id"), "학급")
        self.identity.authorize_student_class(student_id, class_id)

        now = datetime.now(timezone.utc)
        doc_id = f"{class_id}__{student_id}"
        self.db.collection("studentAiAcknowledgments").document(doc_id).set({
            "class_id": class_id,
            "student_id": student_id,
            "acknowledged_at": now,
        })
        return {"status": "acknowledged", "class_id": class_id}

    # ==========================================================================
    # D. Student Support & Peer Feedback
    # ==========================================================================
    def save_support_profile(self, actor, payload):
        teacher_id = self._teacher(actor)
        class_id = _safe_id(payload.get("class_id"), "학급")
        student_id = _safe_id(payload.get("student_id"), "학생 ID")

        # Reject diagnostic / medical labels
        combined = " ".join(str(v) for v in payload.values()).lower()
        if any(term in combined for term in FORBIDDEN_CLINICAL_TERMS):
            raise IdentityError("의학적·임상적 진단명은 기록할 수 없습니다. 교수학습 지원 설정만 기록해 주세요.", 400, "CLINICAL_LABEL_FORBIDDEN")

        response_mode = payload.get("preferred_response_mode", "text")
        if response_mode not in ALLOWED_RESPONSE_MODES:
            raise IdentityError("지원되는 응답 방식은 text, drawing, mixed, voice_alternative 중 하나여야 합니다.", 400, "INVALID_REQUEST")

        uid = self._teacher_uid(actor)
        self.identity.authorize_teacher_class(uid, class_id, action="assign")
        self.identity.authorize_student_class(student_id, class_id)

        extended_due = payload.get("extended_due_at")
        approved_hint = _text(payload.get("approved_hint_id", ""), "힌트 ID", 64, required=False)
        tts = bool(payload.get("tts_enabled"))
        dictionary = bool(payload.get("dictionary_enabled"))

        doc_id = f"{class_id}__{student_id}"
        now = datetime.now(timezone.utc)
        self.db.collection("supportProfiles").document(doc_id).set({
            "id": doc_id,
            "class_id": class_id,
            "student_id": student_id,
            "preferred_response_mode": response_mode,
            "extended_due_at": extended_due,
            "approved_hint_id": approved_hint,
            "tts_enabled": tts,
            "dictionary_enabled": dictionary,
            "configured_by": teacher_id,
            "updated_at": now,
        })
        self._create_audit(teacher_id, "support_profile_saved", "user", student_id, {
            "class_id": class_id, "response_mode": response_mode
        })
        return {"status": "saved", "ok": True, "student_id": student_id, "preferred_response_mode": response_mode}

    def get_support_profile(self, actor, student_id=None, class_id=None):
        if actor.get("role") == "student":
            target_sid = actor["id"]
            if student_id and student_id != target_sid:
                raise IdentityError("다른 학생의 지원 프로필은 열람할 수 없습니다.", 403, "SUPPORT_ACCESS_DENIED")
            class_id = _safe_id(class_id, "학급")
            self.identity.authorize_student_class(target_sid, class_id)
            snap = self.db.collection("supportProfiles").document(f"{class_id}__{target_sid}").get()
            if snap.exists:
                d = snap.to_dict() or {}
                if d.get("class_id") != class_id or d.get("student_id") != target_sid:
                    raise IdentityError("지원 프로필 접근 권한이 없습니다.", 403, "SUPPORT_ACCESS_DENIED")
                d["updated_at"] = _iso(d.get("updated_at"))
                return d
            return {"student_id": target_sid, "class_id": class_id, "preferred_response_mode": "text"}

        if actor.get("role") == "teacher":
            if not class_id or not student_id:
                raise IdentityError("학급 ID와 학생 ID가 필요합니다.", 400, "INVALID_REQUEST")
            uid = self._teacher_uid(actor)
            self.identity.authorize_teacher_class(uid, class_id, action="read", roster=True)
            self.identity.authorize_student_class(student_id, class_id)
            snap = self.db.collection("supportProfiles").document(f"{class_id}__{student_id}").get()
            if snap.exists:
                d = snap.to_dict() or {}
                if d.get("class_id") != class_id or d.get("student_id") != student_id:
                    raise IdentityError("지원 프로필 접근 권한이 없습니다.", 403, "SUPPORT_ACCESS_DENIED")
                d["updated_at"] = _iso(d.get("updated_at"))
                return d
            return {"student_id": student_id, "class_id": class_id, "preferred_response_mode": "text"}

        raise IdentityError("권한이 없습니다.", 403, "AUTH_REQUIRED")

    def save_voice_feedback(self, actor, payload):
        teacher_id = self._teacher(actor)
        assignment_id = _safe_id(payload.get("assignment_id"), "과제 ID")
        student_id = _safe_id(payload.get("student_id"), "학생 ID")
        text_alt = _text(payload.get("text_alternative"), "대체 텍스트", 2000)

        assignment, _ = self.assessment._authorize_teacher_assignment(actor, assignment_id, "grade")
        self.assessment._authorize_student_assignment({"id": student_id, "role": "student"}, assignment_id)
        self.identity.authorize_student_class(student_id, assignment["class_id"])
        answer_id = f"{assignment_id}__{student_id}"
        ans_snap = self.db.collection("answers").document(answer_id).get()
        answer = ans_snap.to_dict() if ans_snap.exists else {}
        version = self._current_answer_version(answer, answer_id) if answer else None
        if (answer.get("assignment_id") != assignment_id or answer.get("student_id") != student_id
                or answer.get("submission_status") not in {"submitted", "resubmission_complete"}
                or not version or payload.get("answer_version_id", version["id"]) != version["id"]):
            raise IdentityError("현재 제출된 답안 버전을 확인해 주세요.", 409, "CANNOT_GRADE")

        media_id = payload.get("media_id") or None
        if media_id:
            media_id = self._validate_feedback_media(media_id, assignment_id, student_id, version["id"])
        if payload.get("audio_base64"):
            self._decoded_audio_within_cap(payload["audio_base64"])
            if hasattr(self.materials, "upload_answer_media"):
                res = self.materials.upload_answer_media(actor, {
                    "assignment_id": assignment_id,
                    "student_id": student_id,
                    "media_type": "voice_feedback",
                    "file_name": payload.get("audio_name", "voice_feedback.webm"),
                    "mime_type": payload.get("audio_mime", "audio/webm"),
                    "base64": payload["audio_base64"],
                })
                media_id = res.get("media_id")
                self._validate_feedback_media(media_id, assignment_id, student_id, version["id"])

        fid = uuid.uuid4().hex
        now = datetime.now(timezone.utc)
        self.db.collection("voiceFeedbacks").document(fid).set({
            "id": fid,
            "assignment_id": assignment_id,
            "student_id": student_id,
            "answer_version_id": version["id"],
            "teacher_id": teacher_id,
            "media_id": media_id,
            "text_alternative": text_alt,
            "is_public": True,
            "created_at": now,
        })
        self._create_audit(teacher_id, "voice_feedback_saved", "assignment", assignment_id, {
            "student_id": student_id, "has_audio": bool(media_id)
        })
        return {"status": "saved", "feedback_id": fid, "media_id": media_id, "text_alternative": text_alt}

    def get_voice_feedback(self, actor, assignment_id, student_id=None):
        assignment_id = _safe_id(assignment_id, "과제 ID")
        if actor.get("role") == "student":
            if student_id and student_id != actor["id"]:
                raise IdentityError("다른 학생의 음성 피드백은 열람할 수 없습니다.", 403, "FEEDBACK_ACCESS_DENIED")
            target_sid = actor["id"]
            self.assessment._authorize_student_assignment(actor, assignment_id)
        elif actor.get("role") == "teacher":
            self.assessment._authorize_teacher_assignment(actor, assignment_id, "read")
            target_sid = _safe_id(student_id, "학생 ID")
            self.assessment._authorize_student_assignment({"id": target_sid, "role": "student"}, assignment_id)
        else:
            raise IdentityError("권한이 없습니다.", 403, "AUTH_REQUIRED")

        visible_version_id = None
        if actor.get("role") == "student":
            answer_id = f"{assignment_id}__{target_sid}"
            a_snap = self.db.collection("answers").document(answer_id).get()
            answer = a_snap.to_dict() if a_snap.exists else {}
            version = self._current_answer_version(answer, answer_id) if answer else None
            if (answer.get("assignment_id") != assignment_id or answer.get("student_id") != target_sid
                    or answer.get("submission_status") not in {"submitted", "resubmission_complete"}
                    or not version):
                return {"has_feedback": False}
            grade = self._latest_grade(version["id"])
            if (not grade or grade.get("answer_id") != (answer.get("id") or answer_id)
                    or grade.get("confirmed") is not True or grade.get("public") is not True):
                return {"has_feedback": False}
            visible_version_id = version["id"]

        stream = (self.db.collection("voiceFeedbacks")
                  .where("assignment_id", "==", assignment_id)
                  .where("student_id", "==", target_sid)
                  .stream())
        latest = None
        for s in stream:
            d = s.to_dict() or {}
            if visible_version_id and d.get("answer_version_id") != visible_version_id:
                continue
            if d.get("media_id"):
                self._validate_feedback_media(d["media_id"], assignment_id, target_sid, d.get("answer_version_id"))
            if d.get("is_public") is True:
                if not latest or str(d.get("created_at") or "") > str(latest.get("created_at") or ""):
                    latest = d
        if not latest:
            return {"has_feedback": False}
        return {
            "has_feedback": True,
            "id": latest.get("id"),
            "media_id": latest.get("media_id"),
            "text_alternative": latest.get("text_alternative"),
            "created_at": _iso(latest.get("created_at")),
        }
