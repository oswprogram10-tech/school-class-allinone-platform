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
import random
import re
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

from .identity import IdentityError, _digest, _email_key, _timestamp
from .marketplace import search_blob_from_fields
from .marketplace_payments import require_marketplace_access
from .assessment_data import REVIEW_KEYS, _compute_state, _date
from .learning_common import iso as _iso, safe_id as _safe_id, text as _text
from .learning_peer_review import DEFAULT_PEER_ALIASES, PeerReviewMixin
from .class_point_store import ClassPointStoreService
from .seating_chart import SeatingChartService
from .wellbeing import WellbeingService
try:
    from .adaptive_diagnostics import AdaptiveDiagnosticsService
except ImportError:
    from adaptive_diagnostics import AdaptiveDiagnosticsService
try:
    from .ai_tutoring import StudentAiTutoringService
except ImportError:
    from ai_tutoring import StudentAiTutoringService
try:
    from .interactive_materials import InteractiveMaterialsService
except ImportError:
    from interactive_materials import InteractiveMaterialsService
try:
    from .class_showcase import ClassShowcaseService
except ImportError:
    from class_showcase import ClassShowcaseService
try:
    from .class_focus_mode import ClassFocusModeService
except ImportError:
    from class_focus_mode import ClassFocusModeService

try:
    from .question_types import QUESTION_TYPES, validate_question_config, QuestionValidationError, normalize_text
    from .qti_export import build_qti3_package
    from .migration import MigrationMixin
except ImportError:
    from question_types import QUESTION_TYPES, validate_question_config, QuestionValidationError, normalize_text
    from qti_export import build_qti3_package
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
    "anonymous-compare",
    "anonymous-displays",
    "video-activities",
    "video-activity-detail",
    "worksheet-annotations",
    "paper-card-session",
    "lesson-template-revisions",
    "statistics",
    "package-export",
    "qti-export-info",
    "problem-shares",
    "problem-share-detail",
    "my-problem-shares",
    "lesson-templates",
    "lesson-template-detail",
    "lesson-template-materials",
    "lesson-flow-runs",
    "course-offerings",
    "course-offering-detail",
    "rubric-templates",
    "schedules",
    "reflections-summary",
    "help-requests",
    "my-help-requests",
    "learning-analysis",
    "ai-promise",
    "support-profile",
    "voice-feedback",
    "peer-review-task",
    "peer-reviews-teacher",
    "peer-reviews-received",
    "processing-permissions",
    "class-points-state",
    "class-points-ledger",
    "seating-state",
    "wellbeing-classes",
    "wellbeing-state",
    "wellbeing-student",
    "adaptive-paths",
    "adaptive-path-detail",
    "adaptive-path-state",
    "ai-tutoring-activities",
    "ai-tutoring-activity-detail",
    "ai-tutoring-session-detail",
    "interactive-materials",
    "interactive-material-detail",
    "interactive-materials-shared",
    "interactive-material-play",
    "showcase-items",
    "showcase-item-detail",
    "showcase-source-preview",
    "focus-session-state",
})

WRITE_ACTIONS: frozenset[str] = frozenset({
    "class-grant-save",
    "lesson-open",
    "lesson-close",
    "class-signin-link",
    "class-archive",
    "library-archive",
    "privacy-request",
    "privacy-review",
    "common-feedback",
    "anonymous-display-create",
    "anonymous-display-revoke",
    "video-activity-save",
    "video-response-save",
    "worksheet-annotation-save",
    "worksheet-annotation-delete",
    "paper-card-session-create",
    "paper-card-resolve",
    "paper-card-confirm",
    "lesson-template-save",
    "lesson-template-share",
    "lesson-template-restore",
    "course-plan-create",
    "course-publish",
    "course-offering-update",
    "package-preview",
    "package-import",
    "migration-preview",
    "migration-import",
    "problem-share-publish",
    "problem-share-withdraw",
    "scaffold-view",
    "help-request",
    "help-request-status",
    "lesson-template-clone",
    "lesson-flow-save",
    "lesson-flow-run",
    "lesson-flow-resume",
    "schedule-save",
    "schedule-delete",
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
    "class-points-settings",
    "class-points-behavior-save",
    "class-points-reward-save",
    "class-points-award",
    "class-points-redeem",
    "class-points-cancel",
    "class-points-decide",
    "class-points-reverse",
    "class-points-reset",
    "seating-save",
    "seating-restore",
    "seating-reset",
    "wellbeing-checkin-save",
    "wellbeing-flag",
    "wellbeing-case-save",
    "wellbeing-grant-save",
    "wellbeing-settings-save",
    "wellbeing-delete",
    "adaptive-path-save",
    "adaptive-path-launch",
    "adaptive-path-sync",
    "adaptive-path-decide",
    "ai-tutoring-activity-save",
    "ai-tutoring-session-start",
    "ai-tutoring-chat",
    "ai-tutoring-reflection-submit",
    "ai-tutoring-session-review",
    "ai-tutoring-session-delete",
    "interactive-material-save",
    "interactive-material-clone",
    "interactive-material-share",
    "interactive-material-assign",
    "interactive-material-step",
    "showcase-item-save",
    "showcase-item-status",
    "showcase-comment-submit",
    "showcase-comment-moderate",
    "focus-session-start",
    "focus-session-end",
})

# Newly introduced collections managed by this service
COLLECTIONS: tuple[str, ...] = (
    "studentOfflineKeys",
    "privacyRequests",
    "commonFeedbackReceipts",
    "scaffoldUsageLogs",
    "lessonTemplates",
    "lessonFlowRuns",
    "classroomAiPromises",
    "studentAiAcknowledgments",
    "gameActivityLogs",
    "supportProfiles",
    "voiceFeedbacks",
    "peerReviewPairs",
    "peerReviews",
    "problemShares",
    "problemShareReports",
    "migrationImports",
    "migrationRecords",
    "helpRequests",
    "anonymousDisplaySessions",
    "videoActivities",
    "videoResponses",
    "worksheetAnnotations",
    "paperCardSessions",
    "paperCardTokens",
    "lessonTemplateEditors",
    "lessonTemplateRevisions",
    "classScheduleEntries",
    "classPointSettings",
    "classPointBehaviors",
    "classPointRewards",
    "classPointAccounts",
    "classPointEntries",
    "classPointRequests",
    "seatingPlans",
    "wellbeingCheckins",
    "wellbeingCases",
    "classWellbeingGrants",
    "wellbeingSettings",
    "guardianWellbeingSummaries",
    "adaptiveDiagnosticPaths",
    "adaptivePathRuns",
    "adaptiveStudentProgress",
    "aiTutoringActivities",
    "aiTutoringSessions",
    "interactiveMaterials",
    "interactiveMaterialRuns",
    "interactiveStudentProgress",
    "classShowcaseItems",
    "classShowcaseComments",
    "classFocusSessions",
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
LESSON_FLOW_MAX_STEPS = 12
# B08 course composition: 수업(lessonTemplates) -> 단원 -> 차시 -> linked items.
COURSE_MAX_UNITS = 20
COURSE_MAX_SESSIONS_PER_UNIT = 20
COURSE_MAX_ITEMS_PER_SESSION = 30
COURSE_ITEM_KINDS = frozenset({"assignment", "inquiry", "game", "material"})
COURSE_PUBLISH_STALE_SECONDS = 600
COURSE_PROGRESS_NOTICE = (
    "과제 제출 기록만 진도로 계산합니다. 탐구 활동·게임 화면을 열어 본 것은 "
    "완료나 성취로 계산하지 않습니다."
)
ANONYMOUS_DISPLAY_MIN_MINUTES = 5
ANONYMOUS_DISPLAY_MAX_MINUTES = 120
ANONYMOUS_DISPLAY_DEFAULT_MINUTES = 45
ANONYMOUS_DISPLAY_MAX_CARDS = 40
ANONYMOUS_DISPLAY_BODY_LIMIT = 4000
ANONYMOUS_DISPLAY_NOTICE = (
    "학생 이름·ID·점수·수준·피드백은 표시하지 않습니다. "
    "답안 내용 자체에 이름이 드러날 수 있으므로 큰 화면에 내보내기 전에 확인해 주세요."
)
ANONYMOUS_DISPLAY_EXPIRY_NOTICE = (
    "만료는 삭제가 아닙니다. 만료·종료는 큰 화면 링크의 공개 접근만 막고, 저장된 익명 답안 "
    "사본은 자동으로 삭제되지 않습니다. 세션이 끝나면 종료하고, 기기에 남은 링크·화면 캡처를 "
    "직접 정리해 주세요."
)
ANONYMOUS_DISPLAY_WARNINGS = (
    "답안 본문에 학생 이름·학급·학교·연락처 등 개인정보가 없는지 내보내기 전에 직접 확인해 주세요.",
    "링크를 아는 사람은 만료 전까지 답안을 볼 수 있습니다. 큰 화면 밖으로 링크를 공유하지 마세요.",
    "만료는 삭제가 아닙니다. 수업이 끝나면 세션을 종료해 주세요.",
)
ANONYMOUS_DISPLAY_MAX_REDACT_TERMS = 20
ANONYMOUS_DISPLAY_REDACT_TERM_LIMIT = 50
ANONYMOUS_RATE_WINDOW_SECONDS = 300
ANONYMOUS_RATE_MAX_REQUESTS = 180
ANONYMOUS_RATE_FAILURE_WINDOW_SECONDS = 600
ANONYMOUS_RATE_MAX_FAILURES = 40
VIDEO_ACTIVITY_MAX_PROMPTS = 20
VIDEO_ACTIVITY_MAX_TITLE = 120
VIDEO_ACTIVITY_MAX_PROMPT = 500
VIDEO_ACTIVITY_MAX_RESPONSE = 2000
VIDEO_ACTIVITY_MAX_SECONDS = 24 * 60 * 60
VIDEO_PROMPT_PREFIX = "vp_"
VIDEO_NOTICE = ("시청 시간은 이해도로 판정하지 않습니다. 학생이 직접 입력한 답변과 "
                "스스로 적은 영상 위치만 기록합니다.")
WORKSHEET_ANNOTATION_KINDS = frozenset({"text", "drawing", "teacher_feedback"})
WORKSHEET_VISIBILITIES = frozenset({"student", "teacher"})
WORKSHEET_ANNOTATION_MAX_BODY = 2000
WORKSHEET_ANNOTATION_MAX_PAGE = 500

# A03 weekly timetable and dated activity schedules.
SCHEDULE_KINDS = frozenset({"timetable", "activity", "game", "inquiry"})
SCHEDULE_DATED_KINDS = frozenset({"activity", "game", "inquiry"})
SCHEDULE_MAX_PERIOD = 12
SCHEDULE_TITLE_LIMIT = 120
SCHEDULE_NOTE_LIMIT = 1000
SCHEDULE_TIME_PATTERN = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")

# A13 paper-card scan. The QR carries only an opaque, single-use student token.
# The session document stores SHA-256 digests; the token index detects a card
# from another class without revealing that class or student to the teacher.
PAPER_CARD_MAX_CARDS = 60
PAPER_CARD_MAX_ANSWER = 40
PAPER_CARD_MAX_TITLE = 120
PAPER_CARD_TOKEN_BYTES = 18
PAPER_CARD_NOTICE = (
    "학생 카드의 QR에는 이름·학번 대신 일회용 불투명 토큰만 들어갑니다. "
    "스캔 결과는 교사가 확인하기 전까지 서버에 저장되지 않으며, 확인 시 토큰이 사용 처리됩니다. "
    "잘못 읽음·중복·다른 학급 카드는 결과에 반영하지 말고 원본 카드와 대조해 주세요."
)

LESSON_TEMPLATE_MAX_EDITORS = 20
PROBLEM_SHARE_MAX_SNAPSHOT_BYTES = 512 * 1024
PROBLEM_SHARE_MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024
FORBIDDEN_CLINICAL_TERMS = ("adhd", "자폐", "장애", "난독", "우울", "진단", "disorder", "syndrome", "deficit")

# A09 help-request queue. One stable request document per student and activity
# context; a resolved request is reopened by the same student's next explicit
# request instead of creating a second list entry.
HELP_CONTEXT_TYPES = frozenset({"assignment", "inquiry", "game"})
HELP_ACTIVE_STATUSES = frozenset({"requested", "acknowledged"})
HELP_STATUS_LABELS = {
    "requested": "도움 요청",
    "acknowledged": "확인함",
    "resolved": "지원 완료",
}
# Request ids are an opaque, collision-free encoding of
# (context_type, context_id, student_id). The old ``type__id__student`` form was
# ambiguous whenever an id itself contained ``__``, so it is never parsed.
HELP_ID_PREFIX = "hr1_"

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
                 game_service_provider=None, server_game_service_provider=None,
                 inquiry_service_provider=None):
        self.identity = identity
        self.db = identity.db
        self.assessment = assessment
        self.materials = materials
        self.curriculum = curriculum
        self.classroom = classroom
        self.backups = backups
        self.game_service_provider = game_service_provider
        self.server_game_service_provider = server_game_service_provider
        self.inquiry_service_provider = inquiry_service_provider
        self.points = ClassPointStoreService(identity)
        self.seating = SeatingChartService(identity)
        self.wellbeing = WellbeingService(identity)
        self.adaptive = AdaptiveDiagnosticsService(identity)
        self.tutoring = StudentAiTutoringService(identity)
        self.interactive = InteractiveMaterialsService(identity)
        self.showcase = ClassShowcaseService(identity)
        self.focus_mode = ClassFocusModeService(identity)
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
        if action == "anonymous-compare":
            return self.get_anonymous_compare(actor, q("assignment_id"))
        if action == "anonymous-displays":
            return self.list_anonymous_displays(actor, q("assignment_id") or None)
        if action == "video-activities":
            return self.list_video_activities(actor)
        if action == "video-activity-detail":
            return self.get_video_activity_detail(actor, q("id"))
        if action == "schedules":
            return self.list_class_schedules(actor, q("class_id") or None)
        if action == "worksheet-annotations":
            return self.list_worksheet_annotations(
                actor, q("attachment_id"), q("problem_id") or None, q("assignment_id") or None)
        if action == "paper-card-session":
            return self.get_paper_card_session(actor, q("id"))
        if action == "lesson-template-revisions":
            return self.list_lesson_template_revisions(actor, q("id"))
        if action == "statistics":
            return self.get_statistics(actor, q("class_id"), q("since") or None, q("until") or None)

        # C. Learning Extensions
        if action == "package-export":
            return self.export_problem_package(actor, q("problem_id"))
        if action == "qti-export-info":
            return self.qti_export_info(actor, q("problem_id"))
        if action == "problem-shares":
            return self.list_problem_shares(actor)
        if action == "my-problem-shares":
            return self.list_my_problem_shares(actor)
        if action == "problem-share-detail":
            return self.get_problem_share(actor, q("id"))
        if action == "lesson-templates":
            return self.list_lesson_templates(actor)
        if action == "lesson-template-detail":
            return self.get_lesson_template(actor, q("id"))
        if action == "lesson-template-materials":
            return self.lesson_template_materials(actor, q("id"))
        if action == "course-offerings":
            return self.list_course_offerings(actor, q("class_id") or None)
        if action == "course-offering-detail":
            return self.get_course_offering(actor, q("id"))
        if action == "lesson-flow-runs":
            return self.list_lesson_flow_runs(actor, q("template_id") or None)
        if action == "rubric-templates":
            return self.get_rubric_templates()
        if action == "reflections-summary":
            return self.get_reflections_summary(actor, q("assignment_id"))
        if action == "help-requests":
            return self.get_help_requests(actor, q("class_id"))
        if action == "my-help-requests":
            return self.get_my_help_requests(
                actor,
                q("class_id") or None,
                q("context_type") or None,
                q("context_id") or None,
            )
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

        # E. Classroom positive-behaviour point store (B11)
        if action == "class-points-state":
            return self.points.get_state(actor, q("class_id"))
        if action == "class-points-ledger":
            return self.points.get_ledger(
                actor, q("class_id"), student_id=q("student_id") or None,
                before=q("before") or None, limit=q("limit") or 100)

        # F. Teacher-controlled seating and groups (B12)
        if action == "seating-state":
            return self.seating.get_state(actor, q("class_id"))

        # G. Emotional check-in and support follow-up (B13)
        if action == "wellbeing-classes":
            return self.wellbeing.classes_for_teacher(actor)
        if action == "wellbeing-state":
            return self.wellbeing.get_state(actor, q("class_id"))
        if action == "wellbeing-student":
            return self.wellbeing.get_student(actor, q("class_id"), q("student_id"))

        # H. Adaptive diagnostics and learning paths (B14)
        if action == "adaptive-paths":
            return self.adaptive.list_paths(actor)
        if action == "adaptive-path-detail":
            return self.adaptive.get_path(actor, q("path_id"))
        if action == "adaptive-path-state":
            return self.adaptive.get_state(actor, q("class_id"), q("path_id"))

        # I. Socratic student AI tutor (B15)
        if action == "ai-tutoring-activities":
            return self.tutoring.list_activities(actor, q("class_id") or None)
        if action == "ai-tutoring-activity-detail":
            return self.tutoring.get_activity_detail(actor, q("activity_id"))
        if action == "ai-tutoring-session-detail":
            return self.tutoring.get_session_detail(actor, q("activity_id"), q("student_id") or None)

        # J. Visual interactive branching materials and quests (B16)
        if action == "interactive-materials":
            return self.interactive.list_materials(actor)
        if action == "interactive-material-detail":
            return self.interactive.get_material(actor, q("material_id"))
        if action == "interactive-materials-shared":
            return self.interactive.list_shared_materials(actor, q("query") or None)
        if action == "interactive-material-play":
            return self.interactive.get_play_state(actor, q("class_id"), q("material_id"))

        # K. Classroom showcase and moderated student comments (B17)
        if action == "showcase-items":
            return self.showcase.list_showcase_items(actor, q("class_id"))
        if action == "showcase-item-detail":
            return self.showcase.get_showcase_item(actor, q("class_id"), q("showcase_id"))
        if action == "showcase-source-preview":
            return self.showcase.preview_portfolio_work(actor, q("class_id"), q("student_id"), q("version_id"))

        # L. In-app classroom focus mode (B19)
        if action == "focus-session-state":
            return self.focus_mode.get_session_state(actor, q("class_id"))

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
        if action == "class-signin-link":
            return self.class_signin_link(actor, payload)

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
        if action == "anonymous-display-create":
            return self.create_anonymous_display(actor, payload)
        if action == "anonymous-display-revoke":
            return self.revoke_anonymous_display(actor, payload)
        if action == "video-activity-save":
            return self.save_video_activity(actor, payload)
        if action == "video-response-save":
            return self.save_video_response(actor, payload)
        if action == "worksheet-annotation-save":
            return self.save_worksheet_annotation(actor, payload)
        if action == "worksheet-annotation-delete":
            return self.delete_worksheet_annotation(actor, payload)
        if action == "paper-card-session-create":
            return self.create_paper_card_session(actor, payload)
        if action == "paper-card-resolve":
            return self.resolve_paper_card(actor, payload)
        if action == "paper-card-confirm":
            return self.confirm_paper_card(actor, payload)
        if action == "schedule-save":
            return self.save_class_schedule(actor, payload)
        if action == "schedule-delete":
            return self.delete_class_schedule(actor, payload)
        if action == "lesson-template-save":
            return self.save_lesson_template(actor, payload)
        if action == "lesson-template-share":
            return self.share_lesson_template(actor, payload)
        if action == "lesson-template-restore":
            return self.restore_lesson_template(actor, payload)
        if action == "course-plan-create":
            return self.create_course_plan(actor, payload)
        if action == "course-publish":
            return self.publish_course(actor, payload)
        if action == "course-offering-update":
            return self.update_course_offering(actor, payload)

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
        if action == "help-request":
            return self.create_student_help_request(actor, payload)
        if action == "help-request-status":
            return self.update_help_request_status(actor, payload)
        if action == "lesson-template-clone":
            return self.clone_lesson_template(actor, payload.get("id"))
        if action == "lesson-flow-save":
            return self.save_lesson_flow(actor, payload)
        if action == "lesson-flow-run":
            return self.run_lesson_flow(actor, payload)
        if action == "lesson-flow-resume":
            return self.resume_lesson_flow(actor, payload)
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

        # E. Classroom positive-behaviour point store (B11)
        if action == "class-points-settings":
            return self.points.save_settings(actor, payload)
        if action == "class-points-behavior-save":
            return self.points.save_behavior(actor, payload)
        if action == "class-points-reward-save":
            return self.points.save_reward(actor, payload)
        if action == "class-points-award":
            return self.points.award(actor, payload)
        if action == "class-points-redeem":
            return self.points.redeem(actor, payload)
        if action == "class-points-cancel":
            return self.points.cancel_request(actor, payload)
        if action == "class-points-decide":
            return self.points.decide_request(actor, payload)
        if action == "class-points-reverse":
            return self.points.reverse_award(actor, payload)
        if action == "class-points-reset":
            return self.points.reset_student_records(actor, payload)

        # F. Teacher-controlled seating and groups (B12)
        if action == "seating-save":
            return self.seating.save_plan(actor, payload)
        if action == "seating-restore":
            return self.seating.restore_plan(actor, payload)
        if action == "seating-reset":
            return self.seating.reset_plan(actor, payload)

        # G. Emotional check-in and support follow-up (B13)
        if action == "wellbeing-checkin-save":
            return self.wellbeing.save_checkin(actor, payload)
        if action == "wellbeing-flag":
            return self.wellbeing.save_flag(actor, payload)
        if action == "wellbeing-case-save":
            return self.wellbeing.save_case(actor, payload)
        if action == "wellbeing-grant-save":
            return self.wellbeing.save_grant(actor, payload)
        if action == "wellbeing-settings-save":
            return self.wellbeing.save_settings(actor, payload)
        if action == "wellbeing-delete":
            return self.wellbeing.delete_records(actor, payload)

        # H. Adaptive diagnostics and learning paths (B14)
        if action == "adaptive-path-save":
            return self.adaptive.save_path(actor, payload)
        if action == "adaptive-path-launch":
            return self.adaptive.launch_run(actor, payload)
        if action == "adaptive-path-sync":
            return self.adaptive.sync_evaluations(actor, payload)
        if action == "adaptive-path-decide":
            return self.adaptive.decide_recommendation(actor, payload)

        # I. Socratic student AI tutor (B15)
        if action == "ai-tutoring-activity-save":
            return self.tutoring.save_activity(actor, payload)
        if action == "ai-tutoring-session-start":
            return self.tutoring.start_session(actor, payload)
        if action == "ai-tutoring-chat":
            return self.tutoring.chat(actor, payload)
        if action == "ai-tutoring-reflection-submit":
            return self.tutoring.submit_reflection(actor, payload)
        if action == "ai-tutoring-session-review":
            return self.tutoring.review_session(actor, payload)
        if action == "ai-tutoring-session-delete":
            return self.tutoring.delete_session(actor, payload)

        # J. Visual interactive branching materials and quests (B16)
        if action == "interactive-material-save":
            return self.interactive.save_material(actor, payload)
        if action == "interactive-material-clone":
            return self.interactive.clone_material(actor, payload)
        if action == "interactive-material-share":
            return self.interactive.share_material(actor, payload)
        if action == "interactive-material-assign":
            return self.interactive.assign_to_class(actor, payload)
        if action == "interactive-material-step":
            return self.interactive.step_play(actor, payload)

        # K. Classroom showcase and moderated student comments (B17)
        if action == "showcase-item-save":
            return self.showcase.save_showcase_item(actor, payload)
        if action == "showcase-item-status":
            return self.showcase.update_showcase_status(actor, payload)
        if action == "showcase-comment-submit":
            return self.showcase.submit_comment(actor, payload)
        if action == "showcase-comment-moderate":
            return self.showcase.moderate_comment(actor, payload)

        # L. In-app classroom focus mode (B19)
        if action == "focus-session-start":
            return self.focus_mode.start_session(actor, payload)
        if action == "focus-session-end":
            return self.focus_mode.end_session(actor, payload)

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

    def class_signin_link(self, actor, payload):
        """Owner-only class sign-in link. One active link per class; reissuing
        stops the old one. The link alone never signs a student in."""
        class_id = _safe_id(payload.get("class_id"), "학급")
        op = payload.get("op", "status")
        if op not in {"status", "issue", "stop"}:
            raise IdentityError("요청 형식이 올바르지 않습니다.", 400, "INVALID_REQUEST")
        self._require_class_owner(actor, class_id)
        class_ref = self.db.collection("classes").document(class_id)
        links = self.db.collection("classSigninLinks")
        now = datetime.now(timezone.utc)

        def state():
            room = class_ref.get().to_dict() or {}
            token = room.get("signin_link_token")
            if isinstance(token, str) and token:
                snap = links.document(_digest(token)).get()
                link = snap.to_dict() if snap.exists else None
                if link and link.get("active") is True and link.get("class_id") == class_id:
                    return {"active": True, "token": token, "created_at": _iso(link.get("created_at"))}
            return {"active": False, "token": None, "created_at": None}

        if op == "status":
            return state()

        @self.identity._transactional
        def change(tx):
            self._require_class_owner(actor, class_id, tx=tx)
            room = class_ref.get(transaction=tx).to_dict() or {}
            old = room.get("signin_link_token")
            old_ref = links.document(_digest(old)) if isinstance(old, str) and old else None
            old_exists = old_ref is not None and old_ref.get(transaction=tx).exists
            token = secrets.token_urlsafe(24) if op == "issue" else None
            if old_exists:
                tx.update(old_ref, {"active": False, "stopped_at": now})
            if token:
                tx.create(links.document(_digest(token)), {
                    "class_id": class_id, "owner_id": actor["id"], "active": True, "created_at": now})
            tx.update(class_ref, {"signin_link_token": token})
            tx.create(self.db.collection("auditLogs").document(uuid.uuid4().hex), {
                "actor_id": actor["id"], "action": "class_signin_link_" + op, "target_type": "class",
                "target_id": class_id, "details": {}, "created_at": now})

        change(self.db.transaction())
        return state()

    def open_lesson(self, actor, payload):
        class_id = _safe_id(payload.get("class_id"), "학급")
        self._require_class_owner(actor, class_id)

        minutes = payload.get("minutes", 30)
        if type(minutes) is not int or not 5 <= minutes <= 120:
            raise IdentityError("입장 유효 시간은 5~120분으로 지정해 주세요.", 400, "INVALID_REQUEST")
        issue_cards = payload.get("issue_cards", True)
        if type(issue_cards) is not bool:
            raise IdentityError("입장 카드 설정을 확인해 주세요.", 400, "INVALID_REQUEST")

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
                    raise IdentityError("열린 수업을 종료한 뒤 새 수업을 시작해 주세요.", 409, "LESSON_ACTIVE")
            cards, tokens = [], []
            if issue_cards:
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
                    "expires_at": expires_dt.isoformat(), "cards": cards, "single_use": issue_cards}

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

    # ------------------------------------------------------------------
    # A03 weekly timetable and dated activity schedules
    # ------------------------------------------------------------------
    def _schedule_clock(self, value, label):
        if value in (None, ""):
            return None
        if not isinstance(value, str) or not SCHEDULE_TIME_PATTERN.match(value):
            raise IdentityError(f"{label}을 HH:MM 형식으로 입력해 주세요.", 400, "INVALID_REQUEST")
        return value

    def _schedule_timestamp(self, value, label, required=False):
        if value in (None, ""):
            if required:
                raise IdentityError(f"{label}을 입력해 주세요.", 400, "INVALID_REQUEST")
            return None
        if isinstance(value, datetime):
            parsed = value
        elif isinstance(value, str) and len(value) <= 40:
            try:
                parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
            except ValueError:
                raise IdentityError(f"{label}을 ISO 8601 형식으로 입력해 주세요.", 400, "INVALID_REQUEST")
        else:
            raise IdentityError(f"{label}을 확인해 주세요.", 400, "INVALID_REQUEST")
        if parsed.tzinfo is None:
            raise IdentityError(f"{label}에는 시간대를 포함해 주세요.", 400, "INVALID_REQUEST")
        return parsed.astimezone(timezone.utc)

    def _schedule_view(self, doc_id, data, class_name=""):
        return {
            "id": doc_id,
            "class_id": data.get("class_id", ""),
            "class_name": class_name,
            "kind": data.get("kind", ""),
            "title": data.get("title", ""),
            "weekday": data.get("weekday"),
            "period": data.get("period"),
            "start_time": data.get("start_time"),
            "end_time": data.get("end_time"),
            "starts_at": _iso(data.get("starts_at")),
            "ends_at": _iso(data.get("ends_at")),
            "activity_id": data.get("activity_id"),
            "notes": data.get("notes", ""),
            "created_at": _iso(data.get("created_at")),
            "updated_at": _iso(data.get("updated_at")),
        }

    def _schedule_teacher_classes(self, actor):
        teacher_id = self._teacher(actor)
        uid = self._teacher_uid(actor)
        found = {}
        for snap in self.db.collection("classes").where("owner_id", "==", teacher_id).stream():
            room = snap.to_dict() or {}
            if room.get("active") is True and room.get("status") != "archived":
                found[snap.id] = room
        for snap in (self.db.collection("classTeacherGrants")
                     .where("teacher_id", "==", teacher_id).stream()):
            grant = snap.to_dict() or {}
            class_id = grant.get("class_id")
            if not class_id or class_id in found or grant.get("revoked") is True:
                continue
            try:
                found[class_id] = self.identity.authorize_teacher_class(
                    uid, class_id, action="read")
            except IdentityError:
                continue
        return found

    def _schedule_student_classes(self, actor):
        student_id = self._student(actor)
        found = {}
        for snap in (self.db.collection("classMemberships")
                     .where("student_id", "==", student_id).stream()):
            member = snap.to_dict() or {}
            if member.get("active") is not True:
                continue
            class_id = member.get("class_id")
            if not class_id or class_id in found:
                continue
            room_snap = self.db.collection("classes").document(class_id).get()
            room = room_snap.to_dict() if room_snap.exists else None
            if room and room.get("active") is True and room.get("status") == "active":
                self.identity.authorize_student_class(student_id, class_id)
                found[class_id] = room
        return found

    def list_class_schedules(self, actor, class_id=None):
        class_id = (class_id or "").strip() or None
        if class_id:
            class_id = _safe_id(class_id, "학급")
        role = actor.get("role") if isinstance(actor, dict) else None
        if role == "teacher":
            rooms = self._schedule_teacher_classes(actor)
            if class_id:
                if class_id not in rooms:
                    self._teacher(actor)
                    self.identity.authorize_teacher_class(
                        self._teacher_uid(actor), class_id, action="read")
                rooms = {class_id: rooms.get(class_id) or self.db.collection("classes").document(class_id).get().to_dict()}
        elif role == "student":
            rooms = self._schedule_student_classes(actor)
            if class_id:
                if class_id not in rooms:
                    raise IdentityError("이 학급의 일정을 볼 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")
                rooms = {class_id: rooms[class_id]}
        else:
            raise IdentityError("로그인이 필요합니다.", 401, "UNAUTHENTICATED")

        entries = []
        for cid, room in rooms.items():
            for snap in (self.db.collection("classScheduleEntries")
                         .where("class_id", "==", cid).stream()):
                entries.append(self._schedule_view(
                    snap.id, snap.to_dict() or {}, (room or {}).get("name", "")))
        entries.sort(key=lambda item: (
            item.get("kind") or "", item.get("weekday") or 0, item.get("period") or 0,
            str(item.get("starts_at") or ""), str(item.get("created_at") or "")))
        return {
            "entries": entries,
            "classes": [{"id": cid, "name": (room or {}).get("name", "")}
                        for cid, room in rooms.items()],
            "limits": {
                "max_period": SCHEDULE_MAX_PERIOD,
                "title_limit": SCHEDULE_TITLE_LIMIT,
                "note_limit": SCHEDULE_NOTE_LIMIT,
                "kinds": sorted(SCHEDULE_KINDS),
                "dated_kinds": sorted(SCHEDULE_DATED_KINDS),
            },
        }

    def save_class_schedule(self, actor, payload):
        teacher_id = self._teacher(actor)
        uid = self._teacher_uid(actor)
        class_id = _safe_id(payload.get("class_id"), "학급")
        self.identity.authorize_teacher_class(uid, class_id, action="assign")
        kind = payload.get("kind")
        if kind not in SCHEDULE_KINDS:
            raise IdentityError("일정 종류를 확인해 주세요.", 400, "INVALID_REQUEST")
        title = _text(payload.get("title"), "일정 제목", SCHEDULE_TITLE_LIMIT)
        notes = payload.get("notes") or ""
        if not isinstance(notes, str) or len(notes) > SCHEDULE_NOTE_LIMIT:
            raise IdentityError("일정 메모를 확인해 주세요.", 400, "INVALID_REQUEST")
        entry_id = (payload.get("id") or "").strip() or None
        if entry_id is not None:
            entry_id = _safe_id(entry_id, "일정")

        weekday = period = None
        start_time = end_time = starts_at = ends_at = activity_id = None
        if kind == "timetable":
            if type(payload.get("weekday")) is not int or not 1 <= payload["weekday"] <= 7:
                raise IdentityError("요일을 월요일부터 일요일 사이에서 선택해 주세요.", 400, "INVALID_REQUEST")
            if type(payload.get("period")) is not int or not 1 <= payload["period"] <= SCHEDULE_MAX_PERIOD:
                raise IdentityError(f"교시를 1~{SCHEDULE_MAX_PERIOD} 사이에서 선택해 주세요.", 400, "INVALID_REQUEST")
            weekday, period = payload["weekday"], payload["period"]
            start_time = self._schedule_clock(payload.get("start_time"), "시작 시각")
            end_time = self._schedule_clock(payload.get("end_time"), "종료 시각")
            if (start_time is None) != (end_time is None):
                raise IdentityError("시간표 시작과 종료 시각을 함께 입력해 주세요.", 400, "INVALID_REQUEST")
            if start_time and end_time <= start_time:
                raise IdentityError("종료 시각은 시작 시각 이후여야 합니다.", 400, "INVALID_REQUEST")
            activity_id = (payload.get("activity_id") or "").strip()[:128] or None
        else:
            starts_at = self._schedule_timestamp(payload.get("starts_at"), "일정 시작 시각", True)
            ends_at = self._schedule_timestamp(payload.get("ends_at"), "일정 종료 시각")
            if ends_at and ends_at <= starts_at:
                raise IdentityError("일정 종료 시각은 시작 시각 이후여야 합니다.", 400, "INVALID_REQUEST")
            raw_activity = payload.get("activity_id")
            if raw_activity is not None and not isinstance(raw_activity, str):
                raise IdentityError("연결 활동 ID를 확인해 주세요.", 400, "INVALID_REQUEST")
            activity_id = (raw_activity or "").strip()[:128] or None

        now = datetime.now(timezone.utc)
        collection = self.db.collection("classScheduleEntries")
        existing = collection.document(entry_id).get() if entry_id else None
        existing_data = existing.to_dict() if existing and existing.exists else None
        if entry_id and not existing_data:
            raise IdentityError("수정할 일정을 찾을 수 없습니다.", 404, "NOT_FOUND")
        if existing_data and existing_data.get("class_id") != class_id:
            raise IdentityError("일정의 학급을 변경할 수 없습니다.", 409, "CONFLICT")
        if kind == "timetable":
            for snap in (collection.where("class_id", "==", class_id)
                         .where("kind", "==", "timetable").stream()):
                data = snap.to_dict() or {}
                if snap.id != entry_id and data.get("weekday") == weekday and data.get("period") == period:
                    raise IdentityError("같은 요일·교시에 이미 일정이 있습니다.", 409, "CONFLICT")
        else:
            for snap in (collection.where("class_id", "==", class_id)
                         .where("kind", "==", kind).stream()):
                data = snap.to_dict() or {}
                if snap.id == entry_id:
                    continue
                if _iso(data.get("starts_at")) != starts_at.isoformat():
                    continue
                if (activity_id and data.get("activity_id") == activity_id) or (
                        not activity_id and data.get("title") == title):
                    raise IdentityError("같은 시각에 동일한 일정이 이미 있습니다.", 409, "CONFLICT")
        saved_id = entry_id or uuid.uuid4().hex
        record = {
            "class_id": class_id,
            "owner_id": (existing_data or {}).get("owner_id") or teacher_id,
            "created_by": (existing_data or {}).get("created_by") or teacher_id,
            "kind": kind,
            "title": title,
            "weekday": weekday,
            "period": period,
            "start_time": start_time,
            "end_time": end_time,
            "starts_at": starts_at,
            "ends_at": ends_at,
            "activity_id": activity_id,
            "notes": notes,
            "created_at": (existing_data or {}).get("created_at") or now,
            "updated_at": now,
        }
        collection.document(saved_id).set(record)
        self._create_audit(teacher_id, "schedule_save", "class", class_id,
                           {"schedule_id": saved_id, "kind": kind})
        room = self.identity.authorize_teacher_class(uid, class_id, action="read")
        return {"id": saved_id, "entry": self._schedule_view(saved_id, record, room.get("name", ""))}

    def delete_class_schedule(self, actor, payload):
        teacher_id = self._teacher(actor)
        uid = self._teacher_uid(actor)
        class_id = _safe_id(payload.get("class_id"), "학급")
        self.identity.authorize_teacher_class(uid, class_id, action="assign")
        entry_id = _safe_id(payload.get("id"), "일정")
        snap = self.db.collection("classScheduleEntries").document(entry_id).get()
        data = snap.to_dict() if snap.exists else None
        if not data or data.get("class_id") != class_id:
            raise IdentityError("삭제할 일정을 찾을 수 없습니다.", 404, "NOT_FOUND")
        snap.reference.delete()
        self._create_audit(teacher_id, "schedule_delete", "class", class_id,
                           {"schedule_id": entry_id, "kind": data.get("kind")})
        return {"id": entry_id, "status": "deleted"}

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

    # ------------------------------------------------------------------
    # A10 anonymous answer comparison and read-only big-screen view
    # ------------------------------------------------------------------
    def _anonymous_display_card(self, body):
        text = body if isinstance(body, str) else ""
        text = text.strip()
        truncated = len(text) > ANONYMOUS_DISPLAY_BODY_LIMIT
        if truncated:
            text = text[:ANONYMOUS_DISPLAY_BODY_LIMIT].rstrip() + "…"
        return {"body": text, "word_count": len(text.split()), "truncated": truncated}

    @staticmethod
    def _anonymous_client_key(client_ip):
        value = client_ip if isinstance(client_ip, str) else ""
        return value.strip()[:64] or "unknown"

    def _anonymous_rate(self, key, window_seconds, max_attempts):
        """Persistent Firestore-backed request/failure counting.

        ``rate_limiter`` keeps a process cache for speed but also writes the
        shared Firestore document, so a Cloud Run restart does not reset it.
        """
        try:
            from .rate_limiter import check_rate_limit, record_failed_attempt
        except ImportError:
            from rate_limiter import check_rate_limit, record_failed_attempt
        message = "익명 화면 요청이 너무 많습니다. 잠시 후 다시 시도해 주세요."
        check_rate_limit(self.db, key, window_seconds=window_seconds,
                         max_attempts=max_attempts, error_message=message)
        record_failed_attempt(self.db, key, window_seconds=window_seconds,
                              max_attempts=max_attempts)

    def _anonymous_redact_terms(self, value):
        if value is None:
            return []
        if not isinstance(value, list) or len(value) > ANONYMOUS_DISPLAY_MAX_REDACT_TERMS:
            raise IdentityError("가릴 낱말은 20개까지 입력할 수 있습니다.", 400, "INVALID_REQUEST")
        terms, seen = [], set()
        for raw in value:
            if not isinstance(raw, str):
                raise IdentityError("가릴 낱말을 확인해 주세요.", 400, "INVALID_REQUEST")
            term = " ".join(raw.split()).strip()
            if not term:
                continue
            if len(term) > ANONYMOUS_DISPLAY_REDACT_TERM_LIMIT:
                raise IdentityError("가릴 낱말은 하나당 50자 이내로 입력해 주세요.",
                                    400, "INVALID_REQUEST")
            key = term.casefold()
            if key in seen:
                continue
            seen.add(key)
            terms.append(term)
        return sorted(terms, key=len, reverse=True)

    @staticmethod
    def _anonymous_redact(text, terms):
        result = text if isinstance(text, str) else ""
        count = 0
        for term in terms:
            result, replaced = re.subn(re.escape(term), "○○", result, flags=re.IGNORECASE)
            count += replaced
        return result, count

    @staticmethod
    def _anonymous_display_public_cards(cards):
        safe = []
        for card in cards if isinstance(cards, list) else []:
            if not isinstance(card, dict):
                continue
            body = card.get("body") if isinstance(card.get("body"), str) else ""
            label = card.get("label") if isinstance(card.get("label"), str) else "답안"
            count = card.get("word_count")
            safe.append({
                "label": label,
                "body": body,
                "word_count": count if type(count) is int else len(body.split()),
                "truncated": card.get("truncated") is True,
            })
        return safe

    def _anonymous_display_status(self, row):
        if row.get("revoked_at"):
            return "revoked"
        expires = _timestamp(row.get("expires_at"))
        return "expired" if expires is None or expires <= time.time() else "active"

    def _anonymous_display_session_row(self, row):
        return {
            "id": row.get("id"),
            "assignment_id": row.get("assignment_id"),
            "title": row.get("title"),
            "status": self._anonymous_display_status(row),
            "card_count": len(row.get("cards") or []),
            "created_at": _iso(row.get("created_at")),
            "expires_at": _iso(row.get("expires_at")),
            "revoked_at": _iso(row.get("revoked_at")),
        }

    def _anonymous_candidates(self, actor, assignment_id):
        assignment, problem = self.assessment._authorize_teacher_assignment(
            actor, assignment_id, "analyze")
        class_id = assignment.get("class_id")
        members = {}
        for member_snap in self.db.collection("classMemberships").where("class_id", "==", class_id).stream():
            member = member_snap.to_dict() or {}
            if member.get("student_id") and (member.get("active") is True or member.get("status") == "active"):
                members[member["student_id"]] = member.get("number") or ""
        candidates = {}
        for answer_snap in self.db.collection("answers").where("assignment_id", "==", assignment_id).stream():
            answer = answer_snap.to_dict() or {}
            sid = answer.get("student_id")
            if sid not in members:
                continue
            if assignment.get("student_id") and assignment["student_id"] != sid:
                continue
            if answer.get("submission_status") not in {"submitted", "resubmission_complete"}:
                continue
            version = self._current_answer_version(answer, answer_snap.id)
            if not version or version.get("submitted_at") is None:
                continue
            body = version.get("body") if isinstance(version.get("body"), str) else ""
            if not body.strip():
                continue
            card = self._anonymous_display_card(body)
            candidates[sid] = {
                "student_id": sid,
                "name": "학생",
                "number": members[sid],
                "version": version.get("version"),
                "submitted_at": _iso(version.get("submitted_at")),
                "body": body,
                "word_count": card["word_count"],
                "truncated": card["truncated"],
            }
        for sid, item in candidates.items():
            student_snap = self.db.collection("students").document(sid).get()
            student = student_snap.to_dict() if student_snap.exists else {}
            item["name"] = (student or {}).get("name") or "학생"
        return assignment, problem, candidates

    def get_anonymous_compare(self, actor, assignment_id):
        """Teacher-only candidate and session list; answer bodies are not returned."""
        assignment_id = _safe_id(assignment_id, "과제 ID")
        assignment, problem, candidates = self._anonymous_candidates(actor, assignment_id)
        sessions = []
        for snap in (self.db.collection("anonymousDisplaySessions")
                     .where("teacher_id", "==", actor.get("id")).stream()):
            row = snap.to_dict() or {}
            if row.get("assignment_id") != assignment_id:
                continue
            row["id"] = snap.id
            sessions.append(self._anonymous_display_session_row(row))
        sessions.sort(key=lambda item: str(item.get("created_at") or ""), reverse=True)
        ordered = sorted(candidates.values(),
                         key=lambda item: (int(item["number"]) if str(item["number"]).isdigit() else 9999,
                                           item["name"]))
        return {
            "assignment": {"id": assignment_id},
            "problem": {"title": problem.get("title") or "과제",
                        "question_type": problem.get("question_type", "essay") or "essay"},
            "candidates": ordered,
            "sessions": sessions[:20],
            "limits": {
                "min_minutes": ANONYMOUS_DISPLAY_MIN_MINUTES,
                "max_minutes": ANONYMOUS_DISPLAY_MAX_MINUTES,
                "default_minutes": ANONYMOUS_DISPLAY_DEFAULT_MINUTES,
                "max_cards": ANONYMOUS_DISPLAY_MAX_CARDS,
            },
            "notice": ANONYMOUS_DISPLAY_NOTICE,
            "expiry_notice": ANONYMOUS_DISPLAY_EXPIRY_NOTICE,
            "warnings": list(ANONYMOUS_DISPLAY_WARNINGS),
            "redaction_note": ("선택한 답안에서 가릴 낱말을 지정하면 저장·표시되는 사본에서 "
                               "○○로 바꿉니다. 원본 답안은 바뀌지 않습니다."),
        }

    def create_anonymous_display(self, actor, payload):
        actor_id = self._teacher(actor)
        assignment_id = _safe_id(payload.get("assignment_id"), "과제 ID")
        raw_ids = payload.get("student_ids")
        if not isinstance(raw_ids, list) or not 1 <= len(raw_ids) <= ANONYMOUS_DISPLAY_MAX_CARDS:
            raise IdentityError("표시할 답안을 1~40개 선택해 주세요.", 400, "INVALID_REQUEST")
        student_ids = []
        for value in raw_ids:
            if not isinstance(value, str) or not value.strip() or value.strip() in student_ids:
                raise IdentityError("표시할 학생 선택을 확인해 주세요.", 400, "INVALID_REQUEST")
            student_ids.append(value.strip())
        title = payload.get("title") or ""
        if not isinstance(title, str) or len(title) > 120:
            raise IdentityError("표시 제목을 120자 이내로 입력해 주세요.", 400, "INVALID_REQUEST")
        raw_minutes = payload.get("expires_minutes", ANONYMOUS_DISPLAY_DEFAULT_MINUTES)
        if isinstance(raw_minutes, bool):
            raw_minutes = -1
        try:
            minutes = int(raw_minutes)
        except (TypeError, ValueError):
            minutes = -1
        if not ANONYMOUS_DISPLAY_MIN_MINUTES <= minutes <= ANONYMOUS_DISPLAY_MAX_MINUTES:
            raise IdentityError("공개 시간은 5~120분 사이에서 선택해 주세요.", 400, "INVALID_REQUEST")
        redact_terms = self._anonymous_redact_terms(payload.get("redact_terms"))

        assignment, problem, candidates = self._anonymous_candidates(actor, assignment_id)
        if any(sid not in candidates for sid in student_ids):
            raise IdentityError("선택한 학생 중 제출한 답안이 없는 학생이 있습니다.", 400, "INVALID_REQUEST")
        cards, redacted_count = [], 0
        for sid in student_ids:
            body, replaced = self._anonymous_redact(candidates[sid]["body"], redact_terms)
            redacted_count += replaced
            cards.append(self._anonymous_display_card(body))
        random.SystemRandom().shuffle(cards)
        for index, card in enumerate(cards, 1):
            card["label"] = f"답안 {index}"
        title = title.strip() or f"{problem.get('title') or '과제'} 익명 답안"
        token = secrets.token_urlsafe(32)
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(minutes=minutes)
        display_id = "ads_" + uuid.uuid4().hex
        self.db.collection("anonymousDisplaySessions").document(display_id).set({
            "id": display_id,
            "teacher_id": actor_id,
            "class_id": assignment.get("class_id"),
            "assignment_id": assignment_id,
            "title": title[:120],
            "token_hash": _digest(token),
            "cards": cards,
            "created_at": now,
            "expires_at": expires_at,
            "revoked_at": None,
        })
        self._create_audit(actor_id, "anonymous_display_create", "assignment", assignment_id,
                           {"display_id": display_id, "card_count": len(cards),
                            "expires_at": expires_at.isoformat(),
                            "redacted_count": redacted_count})
        return {
            "id": display_id,
            "token": token,
            "title": title[:120],
            "expires_at": expires_at.isoformat(),
            "card_count": len(cards),
            "cards": self._anonymous_display_public_cards(cards),
            "notice": ANONYMOUS_DISPLAY_NOTICE,
            "expiry_notice": ANONYMOUS_DISPLAY_EXPIRY_NOTICE,
            "warnings": list(ANONYMOUS_DISPLAY_WARNINGS),
            "redacted_count": redacted_count,
            "redaction_applied": bool(redact_terms),
        }

    def list_anonymous_displays(self, actor, assignment_id=None):
        actor_id = self._teacher(actor)
        if assignment_id:
            assignment_id = _safe_id(assignment_id, "과제 ID")
            self.assessment._authorize_teacher_assignment(actor, assignment_id, "analyze")
        items = []
        for snap in (self.db.collection("anonymousDisplaySessions")
                     .where("teacher_id", "==", actor_id).stream()):
            row = snap.to_dict() or {}
            if assignment_id and row.get("assignment_id") != assignment_id:
                continue
            row["id"] = snap.id
            items.append(self._anonymous_display_session_row(row))
        items.sort(key=lambda item: str(item.get("created_at") or ""), reverse=True)
        return {"items": items[:20],
                "expiry_notice": ANONYMOUS_DISPLAY_EXPIRY_NOTICE,
                "notice": "세션 토큰은 만든 직후 한 번만 표시되며 이 목록에는 다시 나오지 않습니다."}

    def revoke_anonymous_display(self, actor, payload):
        actor_id = self._teacher(actor)
        display_id = _safe_id(payload.get("id"), "표시 ID")
        snap = self.db.collection("anonymousDisplaySessions").document(display_id).get()
        row = snap.to_dict() if snap.exists else None
        if not row:
            raise IdentityError("익명 표시 세션을 찾을 수 없거나 만료되었습니다.", 404,
                                "ANONYMOUS_DISPLAY_NOT_FOUND")
        if row.get("teacher_id") != actor_id:
            raise IdentityError("이 익명 표시 세션을 종료할 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")
        revoked_at = row.get("revoked_at")
        if not revoked_at:
            revoked_at = datetime.now(timezone.utc)
            snap.reference.update({"revoked_at": revoked_at})
            self._create_audit(actor_id, "anonymous_display_revoke", "assignment",
                               row.get("assignment_id"), {"display_id": display_id})
        return {"id": display_id, "status": "revoked", "revoked_at": _iso(revoked_at)}

    def public_anonymous_compare(self, token, client_ip=None):
        """Unauthenticated, read-only presentation payload with no identity fields.

        Request volume and invalid-token failures are counted per client in the
        shared Firestore limiter, so a restart or a second Cloud Run instance
        keeps the same limit.
        """
        client = self._anonymous_client_key(client_ip)
        failure_key = "anonymous-fail:" + client
        self._anonymous_rate("anonymous-request:" + client,
                             ANONYMOUS_RATE_WINDOW_SECONDS,
                             ANONYMOUS_RATE_MAX_REQUESTS)
        if not isinstance(token, str) or not 5 <= len(token) <= 200:
            self._anonymous_rate(failure_key, ANONYMOUS_RATE_FAILURE_WINDOW_SECONDS,
                                 ANONYMOUS_RATE_MAX_FAILURES)
            raise IdentityError("익명 표시 세션을 찾을 수 없거나 만료되었습니다.", 404,
                                "ANONYMOUS_DISPLAY_NOT_FOUND")
        matches = list(self.db.collection("anonymousDisplaySessions")
                       .where("token_hash", "==", _digest(token)).limit(2).stream())
        if len(matches) != 1:
            self._anonymous_rate(failure_key, ANONYMOUS_RATE_FAILURE_WINDOW_SECONDS,
                                 ANONYMOUS_RATE_MAX_FAILURES)
            raise IdentityError("익명 표시 세션을 찾을 수 없거나 만료되었습니다.", 404,
                                "ANONYMOUS_DISPLAY_NOT_FOUND")
        snap = matches[0] if hasattr(matches[0], "to_dict") else matches[0][1]
        row = snap.to_dict() if hasattr(snap, "to_dict") else snap
        if self._anonymous_display_status(row or {}) != "active":
            self._anonymous_rate(failure_key, ANONYMOUS_RATE_FAILURE_WINDOW_SECONDS,
                                 ANONYMOUS_RATE_MAX_FAILURES)
            raise IdentityError("익명 표시 세션을 찾을 수 없거나 만료되었습니다.", 404,
                                "ANONYMOUS_DISPLAY_NOT_FOUND")
        return {
            "title": row.get("title"),
            "created_at": _iso(row.get("created_at")),
            "expires_at": _iso(row.get("expires_at")),
            "cards": self._anonymous_display_public_cards(row.get("cards")),
            "notice": ANONYMOUS_DISPLAY_NOTICE,
        }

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

    def _question_config(self, problem):
        config = problem.get("question_config") or {}
        if isinstance(config, str):
            try:
                config = json.loads(config)
            except Exception:
                config = {}
        return config if isinstance(config, dict) else {}

    def choice_options(self, problem):
        """Return only stored choice metadata; never invent options or an answer key."""
        q_type = problem.get("question_type", "essay") or "essay"
        config = self._question_config(problem)
        if q_type == "multiple_choice":
            correct_id = config.get("correct_option_id")
            correct_id = correct_id if isinstance(correct_id, str) and correct_id.strip() else ""
            options, seen = [], set()
            raw_options = config.get("options")
            for item in raw_options if isinstance(raw_options, list) else []:
                if not isinstance(item, dict):
                    continue
                option_id = item.get("id")
                text = item.get("text")
                if not isinstance(option_id, str) or not option_id.strip() or option_id in seen:
                    continue
                if not isinstance(text, str) or not text.strip():
                    continue
                seen.add(option_id)
                options.append({
                    "id": option_id,
                    "text": text,
                    "correct": option_id == correct_id if correct_id else None,
                })
            if len(options) < 2:
                return q_type, options, "저장된 선택지 정보가 부족해 분포를 만들지 않습니다."
            return q_type, options, ""
        if q_type == "true_false":
            correct = config.get("correct_answer")
            known = isinstance(correct, bool)
            return q_type, [
                {"id": "true", "text": "참", "correct": (correct is True) if known else None},
                {"id": "false", "text": "거짓", "correct": (correct is False) if known else None},
            ], ""
        if q_type == "matching":
            left = config.get("left_items")
            right = config.get("right_items")
            pairs = config.get("pairs")
            if (not isinstance(left, list) or len(left) < 2 or not isinstance(right, list)
                    or len(right) < 2 or not isinstance(pairs, list) or len(pairs) < 2):
                return q_type, [], "연결형 문항의 저장된 항목·정답 쌍이 부족해 집계하지 않습니다."
            return q_type, [], ""
        if q_type == "ordering":
            items = config.get("items")
            if not isinstance(items, list) or len(items) < 2:
                return q_type, [], "배열형 문항의 저장된 항목이 부족해 집계하지 않습니다."
            return q_type, [], ""
        if q_type == "short_answer":
            if not str(config.get("canonical_answer") or "").strip():
                return q_type, [], "단답형 기준 답안이 저장되지 않아 집계하지 않습니다."
            return q_type, [], ""
        if q_type == "fill_in_blank":
            blanks = config.get("blanks")
            if not isinstance(blanks, list) or not blanks:
                return q_type, [], "빈칸형 문항의 저장된 빈칸 정보가 없어 집계하지 않습니다."
            return q_type, [], ""
        if q_type == "essay":
            return q_type, [], ""
        return q_type, [], "이 문항 유형은 응답 분포를 제공하지 않습니다."

    def choice_selection(self, q_type, options, structured_answer):
        """Map one submitted structured answer to a stored option or a non-response."""
        if isinstance(structured_answer, str):
            try:
                structured_answer = json.loads(structured_answer or "{}")
            except Exception:
                structured_answer = {}
        if not isinstance(structured_answer, dict):
            structured_answer = {}
        option_ids = {option["id"] for option in options}
        if q_type == "multiple_choice":
            selected = structured_answer.get("selected_option_id")
            if not isinstance(selected, str) or not selected.strip():
                return None, "non_response"
            selected = selected.strip()
            return (selected, "selected") if selected in option_ids else (None, "unrecognized")
        if q_type == "true_false":
            selected = structured_answer.get("selected")
            if not isinstance(selected, bool):
                return None, "non_response"
            return ("true" if selected else "false", "selected")
        return None, "non_response"

    def response_snapshot(self, problem, structured_answer, body=""):
        """Keep only what is needed to summarize one latest submitted response.

        No answer text is stored for essay responses, and every other value is
        the stored structured answer (already canonicalized on save).
        """
        q_type = problem.get("question_type", "essay") or "essay"
        config = self._question_config(problem)
        if isinstance(structured_answer, str):
            try:
                structured_answer = json.loads(structured_answer or "{}")
            except Exception:
                structured_answer = {}
        if not isinstance(structured_answer, dict):
            structured_answer = {}
        if q_type in ("multiple_choice", "true_false"):
            _q, options, _reason = self.choice_options(problem)
            choice_id, state = self.choice_selection(q_type, options, structured_answer)
            return {"state": state, "choice_id": choice_id}
        if q_type == "matching":
            raw_pairs = structured_answer.get("pairs")
            if not isinstance(raw_pairs, list) or not raw_pairs:
                return {"state": "non_response"}
            valid_left = {str(item.get("id")) for item in config.get("left_items", [])
                          if isinstance(item, dict) and item.get("id")}
            valid_right = {str(item.get("id")) for item in config.get("right_items", [])
                           if isinstance(item, dict) and item.get("id")}
            pairs, seen = [], set()
            for pair in raw_pairs:
                if not isinstance(pair, dict):
                    return {"state": "unrecognized"}
                lid, rid = pair.get("left_id"), pair.get("right_id")
                if not isinstance(lid, str) or not isinstance(rid, str):
                    return {"state": "unrecognized"}
                if lid not in valid_left or rid not in valid_right:
                    return {"state": "unrecognized"}
                if lid in seen:
                    continue
                seen.add(lid)
                pairs.append({"left_id": lid, "right_id": rid})
            return {"state": "responded", "pairs": pairs} if pairs else {"state": "non_response"}
        if q_type == "ordering":
            ordered = structured_answer.get("ordered_ids")
            if not isinstance(ordered, list) or not ordered:
                return {"state": "non_response"}
            valid = [str(item.get("id")) for item in config.get("items", [])
                     if isinstance(item, dict) and item.get("id")]
            ids = [value for value in ordered if isinstance(value, str)]
            if not ids:
                return {"state": "non_response"}
            if any(value not in valid for value in ids) or len(set(ids)) != len(ids):
                return {"state": "unrecognized"}
            return {"state": "responded", "ordered_ids": ids}
        if q_type == "short_answer":
            text = str(structured_answer.get("text") or "").strip()
            if not text:
                text = str(body or "").strip()
            return {"state": "responded", "text": text[:500]} if text else {"state": "non_response"}
        if q_type == "fill_in_blank":
            supplied = structured_answer.get("blanks")
            if not isinstance(supplied, dict):
                return {"state": "non_response"}
            valid = {str(blank.get("id")) for blank in config.get("blanks", [])
                     if isinstance(blank, dict) and blank.get("id")}
            values = {}
            for blank_id, value in supplied.items():
                if blank_id in valid and isinstance(value, str) and value.strip():
                    values[blank_id] = value.strip()[:500]
            return {"state": "responded", "blanks": values} if values else {"state": "non_response"}
        if q_type == "essay":
            text = str(body or "").strip() or str(structured_answer.get("text") or "").strip()
            return {"state": "responded"} if text else {"state": "non_response"}
        return {"state": "non_response"}

    def choice_summary(self, problem, raw, members):
        """Aggregate the latest submitted response for one question version.

        Choice questions keep the option distribution. Other stored formats use
        a format-specific view. No diagnosis labels, no cross-version merging,
        and no essay text or student names are exposed.
        """
        q_type, options, unsupported_reason = self.choice_options(problem)
        config = self._question_config(problem)
        explanation = config.get("explanation")
        unit = problem.get("unit")
        formats = {
            "multiple_choice": "single_choice", "true_false": "single_choice",
            "matching": "matching", "ordering": "ordering",
            "short_answer": "short_answer", "fill_in_blank": "fill_in_blank",
            "essay": "essay",
        }
        summary = {
            "supported": not unsupported_reason,
            "question_type": q_type,
            "format": formats.get(q_type, "unsupported"),
            "options": [],
            "response_count": 0,
            "non_response_count": 0,
            "unrecognized_count": 0,
            "excluded_inactive_count": 0,
            "graded_count": 0,
            "published_count": 0,
            "ungraded_count": 0,
            "records": [],
            "explanation": explanation if isinstance(explanation, str) else "",
            "unit": unit if isinstance(unit, str) else "",
            "note": ("같은 문항 버전의 최신 제출 응답만 집계합니다. 응답하지 않은 제출은 분포에서 제외하고, "
                     "관찰된 응답만 보여 주며 진단명·자동 모둠 배정을 만들지 않습니다."),
        }
        if unsupported_reason:
            summary["reason"] = unsupported_reason
            return summary

        active = {}
        for student_id, item in raw.items():
            if student_id not in members:
                summary["excluded_inactive_count"] += 1
                continue
            active[student_id] = item

        def count_state(item):
            if item.get("state") == "unrecognized":
                summary["unrecognized_count"] += 1
                return False
            if item.get("state") not in ("responded", "selected"):
                summary["non_response_count"] += 1
                return False
            summary["response_count"] += 1
            if item.get("graded"):
                summary["graded_count"] += 1
                if item.get("published"):
                    summary["published_count"] += 1
            else:
                summary["ungraded_count"] += 1
            return True

        if q_type in ("multiple_choice", "true_false"):
            counts = {option["id"]: 0 for option in options}
            records = []
            for student_id, item in active.items():
                if item.get("state") == "selected":
                    counts[item["choice_id"]] += 1
                    summary["response_count"] += 1
                    if item.get("graded"):
                        summary["graded_count"] += 1
                        if item.get("published"):
                            summary["published_count"] += 1
                    else:
                        summary["ungraded_count"] += 1
                    records.append({
                        "student_id": student_id,
                        "student": item["student"],
                        "choice_id": item["choice_id"],
                        "at": item["at"],
                        "version": item["version"],
                    })
                elif item.get("state") == "unrecognized":
                    summary["unrecognized_count"] += 1
                else:
                    summary["non_response_count"] += 1
            total = sum(counts.values())
            summary["response_count"] = total
            summary["options"] = [{
                **option,
                "selected_count": counts[option["id"]],
                "share": (counts[option["id"]] / total) if total else 0,
            } for option in options]
            records.sort(key=lambda row: (str(row["student"]), row["student_id"]))
            summary["records"] = records
            return summary

        responded = {sid: item for sid, item in active.items() if count_state(item)}

        if q_type == "matching":
            left_items = [item for item in config.get("left_items", [])
                          if isinstance(item, dict) and isinstance(item.get("id"), str)]
            right_items = [item for item in config.get("right_items", [])
                           if isinstance(item, dict) and isinstance(item.get("id"), str)]
            left_text = {item["id"]: str(item.get("text") or item["id"]) for item in left_items}
            right_text = {item["id"]: str(item.get("text") or item["id"]) for item in right_items}
            expected = {pair["left_id"]: pair["right_id"] for pair in config.get("pairs", [])
                        if isinstance(pair, dict) and pair.get("left_id") and pair.get("right_id")}
            per_left = {lid: {"counts": {}, "answered": 0, "correct": 0} for lid in left_text}
            exact = 0
            for item in responded.values():
                pairs = {pair["left_id"]: pair["right_id"] for pair in item.get("pairs", [])
                         if isinstance(pair, dict)}
                all_ok = bool(expected) and len(pairs) == len(left_text)
                for lid in left_text:
                    rid = pairs.get(lid)
                    if not isinstance(rid, str):
                        all_ok = False
                        continue
                    per_left[lid]["answered"] += 1
                    per_left[lid]["counts"][rid] = per_left[lid]["counts"].get(rid, 0) + 1
                    if expected.get(lid) == rid:
                        per_left[lid]["correct"] += 1
                    else:
                        all_ok = False
                if all_ok:
                    exact += 1
            matching = []
            for lid, text in left_text.items():
                answered = per_left[lid]["answered"]
                choices = [{
                    "right_id": rid,
                    "text": right_text.get(rid, rid),
                    "count": count,
                    "share": (count / answered) if answered else 0,
                    "correct": (expected.get(lid) == rid) if lid in expected else None,
                } for rid, count in sorted(per_left[lid]["counts"].items(),
                                           key=lambda pair: (-pair[1], right_text.get(pair[0], pair[0])))]
                matching.append({
                    "left_id": lid,
                    "left_text": text,
                    "answered_count": answered,
                    "correct_count": per_left[lid]["correct"] if lid in expected else None,
                    "choices": choices,
                })
            summary["matching"] = matching
            summary["exact_match_count"] = exact
            summary["key_available"] = bool(expected)
            return summary

        if q_type == "ordering":
            items = [item for item in config.get("items", [])
                     if isinstance(item, dict) and isinstance(item.get("id"), str)]
            item_text = {item["id"]: str(item.get("text") or item["id"]) for item in items}
            expected = [item["id"] for item in items]
            sequences = {}
            positions = [{} for _ in expected]
            exact = 0
            for item in responded.values():
                ids = tuple(item.get("ordered_ids") or [])
                if not ids:
                    continue
                sequences[ids] = sequences.get(ids, 0) + 1
                for index, item_id in enumerate(ids):
                    if index < len(positions) and item_id in item_text:
                        positions[index][item_id] = positions[index].get(item_id, 0) + 1
                if list(ids) == expected:
                    exact += 1
            total = sum(sequences.values())
            rows = [{
                "ids": list(ids),
                "texts": [item_text.get(item_id, item_id) for item_id in ids],
                "count": count,
                "share": (count / total) if total else 0,
                "correct": list(ids) == expected if expected else None,
            } for ids, count in sequences.items()]
            rows.sort(key=lambda row: (-row["count"], [str(value) for value in row["ids"]]))
            summary["sequences"] = rows
            summary["correct_sequence"] = [{"id": item_id, "text": item_text[item_id]} for item_id in expected]
            summary["position_rows"] = [{
                "position": index + 1,
                "choices": [{
                    "item_id": item_id,
                    "text": item_text[item_id],
                    "count": count,
                    "share": (count / total) if total else 0,
                } for item_id, count in sorted(values.items(),
                                               key=lambda pair: (-pair[1], item_text.get(pair[0], pair[0])))]
            } for index, values in enumerate(positions)]
            summary["exact_match_count"] = exact
            summary["key_available"] = bool(expected)
            return summary

        if q_type == "short_answer":
            case_sensitive = bool(config.get("case_sensitive", False))
            canonical = str(config.get("canonical_answer") or "").strip()
            acceptable = [canonical] + [str(value) for value in config.get("acceptable_answers", [])]
            accepted_norm = {normalize_text(value, case_sensitive=case_sensitive)
                             for value in acceptable if value.strip()}
            groups = {}
            for item in responded.values():
                text = str(item.get("text") or "").strip()
                norm = normalize_text(text, case_sensitive=case_sensitive)
                group = groups.setdefault(norm, {"text": text, "count": 0,
                                                 "accepted": norm in accepted_norm})
                group["count"] += 1
            total = sum(group["count"] for group in groups.values())
            answers = [{**group, "share": (group["count"] / total) if total else 0}
                       for group in groups.values()]
            answers.sort(key=lambda row: (-row["count"], row["text"]))
            summary["answers"] = answers
            summary["accepted_count"] = sum(row["count"] for row in answers if row["accepted"])
            summary["review_count"] = total - summary["accepted_count"]
            summary["key_available"] = bool(accepted_norm)
            return summary

        if q_type == "fill_in_blank":
            blanks = [blank for blank in config.get("blanks", [])
                      if isinstance(blank, dict) and isinstance(blank.get("id"), str)]
            per_blank = {blank["id"]: {} for blank in blanks}
            answered_students = {blank["id"]: 0 for blank in blanks}
            review_students = set()
            exact = 0
            for student_id, item in responded.items():
                supplied = item.get("blanks") or {}
                all_ok = bool(blanks)
                for blank in blanks:
                    blank_id = blank["id"]
                    value = str(supplied.get(blank_id) or "").strip()
                    if not value:
                        all_ok = False
                        continue
                    answered_students[blank_id] += 1
                    acceptable = [str(blank.get("canonical_answer") or "")] + [
                        str(entry) for entry in blank.get("acceptable_answers", [])]
                    accepted_norm = {normalize_text(entry) for entry in acceptable if entry.strip()}
                    norm = normalize_text(value)
                    matched = norm in accepted_norm
                    group = per_blank[blank_id].setdefault(
                        norm, {"text": value, "count": 0, "accepted": matched})
                    group["count"] += 1
                    if not matched:
                        all_ok = False
                        review_students.add(student_id)
                if all_ok:
                    exact += 1
            summary["blanks"] = [{
                "id": blank["id"],
                "answered_count": answered_students[blank["id"]],
                "choices": [{
                    **group,
                    "share": (group["count"] / answered_students[blank["id"]])
                    if answered_students[blank["id"]] else 0,
                } for group in sorted(per_blank[blank["id"]].values(),
                                      key=lambda row: (-row["count"], row["text"]))],
            } for blank in blanks]
            summary["exact_match_count"] = exact
            summary["review_count"] = len(review_students)
            summary["key_available"] = bool(blanks)
            return summary

        # essay: only counts and review state, never the response text.
        summary["review_count"] = summary["ungraded_count"]
        return summary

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
        members = set()
        for member_snap in self.db.collection("classMemberships").where("class_id", "==", class_id).stream():
            member = member_snap.to_dict() or {}
            if member.get("student_id") and (member.get("active") is True or member.get("status") == "active"):
                members.add(member["student_id"])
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
                "question_type": p.get("question_type", "essay") or "essay",
                "question_config": p.get("question_config") or {},
                "response_schema_version": p.get("response_schema_version", 1),
                "body": p.get("body", ""),
            }).encode("utf-8")).hexdigest()

            group = groups.setdefault(sig, {
                "problem": p.get("title", "과제"),
                "mode": mode,
                "rubrics": rubrics,
                "records": [],
                "version_key": sig[:12],
                "_problem": p,
                "_choices": {},
            })
            q_type, q_options, q_reason = self.choice_options(p)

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

                    version_number = v_doc.get("version", 1)
                    if not q_reason:
                        # A07: snapshot every stored response format, not only
                        # choice questions, so non-choice summaries can count
                        # the latest submitted answer per student.
                        snapshot = self.response_snapshot(
                            p, v_doc.get("structured_answer"), v_doc.get("body", ""))
                        previous = group["_choices"].get(sid)
                        if previous is None or (sub_iso, version_number) > (previous["at"], previous["version"]):
                            group["_choices"][sid] = {
                                "student": st_name,
                                "at": sub_iso,
                                "version": version_number,
                                **snapshot,
                            }

                    # Grading check
                    g_stream = self.db.collection("gradingResults").where("answer_version_id", "==", v_snap.id).stream()
                    g_conf = None
                    for g_snap in g_stream:
                        g_doc = g_snap.to_dict() or {}
                        if g_doc.get("confirmed") is True:
                            g_conf = g_doc
                    snapshot_item = group["_choices"].get(sid)
                    if (snapshot_item and snapshot_item["at"] == sub_iso
                            and snapshot_item["version"] == version_number):
                        snapshot_item["graded"] = bool(g_conf)
                        snapshot_item["published"] = bool(g_conf and g_conf.get("public"))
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
            problem = g.pop("_problem")
            raw = g.pop("_choices")
            g["choices"] = self.choice_summary(problem, raw, members)
            g["choices"]["version_key"] = g["version_key"]

        return {
            "groups": list(groups.values()),
            "students": students,
            "comparison_rule": "동일 문제 버전·평가 방식·루브릭 그룹, 기간 내 학생별 최신 확정 평가만 평균; 전체 버전은 성장 이력에 보존. 점수·수준·피드백형 혼합 평균 없음. 응답 분포는 같은 문항 버전의 최신 제출 응답만 형식에 맞게 집계하고 응답하지 않은 제출은 제외",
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

    def list_my_problem_shares(self, actor):
        """The publisher's own problem listings, including withdrawn snapshots."""
        teacher_id = self._teacher(actor)
        rows = []
        for snap in (self.db.collection("problemShares")
                     .where("owner_id", "==", teacher_id)
                     .order_by("published_at", direction="DESCENDING")
                     .limit(200).stream()):
            share = snap.to_dict() or {}
            rows.append({
                "id": snap.id,
                "title": share.get("title", ""),
                "subject": share.get("subject", ""),
                "problem_count": share.get("problem_count", 1),
                "version": share.get("version", "1"),
                "status": share.get("status", "published"),
                "published_at": share.get("published_at"),
                "updated_at": share.get("updated_at"),
            })
        def _sort_key(row):
            value = row.get("updated_at") or row.get("published_at")
            return value.isoformat() if hasattr(value, "isoformat") else str(value or "")
        rows.sort(key=_sort_key, reverse=True)
        return rows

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
        require_marketplace_access(self.db, teacher_id, "problem", share_id, share)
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

    def _publish_author_metadata(self, payload, teacher_id, now):
        """Validates publisher-entered classroom-fit metadata.

        Omitted fields stay unrecorded (``None``). An explicit empty list means
        the publisher recorded "none required", so the two states never merge.
        Reviewer-confirmed metadata is never accepted from this payload.
        """
        author = {}
        raw_minutes = payload.get("estimated_minutes")
        if raw_minutes not in (None, ""):
            if isinstance(raw_minutes, bool):
                raise IdentityError("예상 소요 시간은 1~600분의 정수로 입력해 주세요.",
                                    400, "INVALID_REQUEST")
            try:
                minutes = int(str(raw_minutes).strip())
            except (TypeError, ValueError):
                raise IdentityError("예상 소요 시간은 1~600분의 정수로 입력해 주세요.",
                                    400, "INVALID_REQUEST")
            if not 1 <= minutes <= 600:
                raise IdentityError("예상 소요 시간은 1~600분의 정수로 입력해 주세요.",
                                    400, "INVALID_REQUEST")
            author["estimated_minutes"] = minutes

        raw_standards = payload.get("standard_ids")
        if raw_standards is not None:
            if not isinstance(raw_standards, list) or len(raw_standards) > 50:
                raise IdentityError("성취기준 ID는 50개까지 입력할 수 있습니다.",
                                    400, "INVALID_REQUEST")
            standards, seen = [], set()
            for value in raw_standards:
                if not isinstance(value, str) or not value.strip():
                    raise IdentityError("성취기준 ID를 확인해 주세요.", 400, "INVALID_REQUEST")
                value = " ".join(value.split()).strip()
                if len(value) > 100:
                    raise IdentityError("성취기준 ID는 100자 이내로 입력해 주세요.",
                                        400, "INVALID_REQUEST")
                key = value.casefold()
                if key in seen:
                    continue
                seen.add(key)
                standards.append(value)
            author["standard_ids"] = standards

        for field, label, limit in (("required_devices", "필요 기기", 30),
                                    ("required_materials", "준비물", 30)):
            raw = payload.get(field)
            if raw is None:
                continue
            if not isinstance(raw, list) or len(raw) > limit:
                raise IdentityError(f"{label}은 {limit}개까지 입력할 수 있습니다.",
                                    400, "INVALID_REQUEST")
            cleaned, seen = [], set()
            for value in raw:
                if not isinstance(value, str) or not value.strip():
                    raise IdentityError(f"{label} 항목을 확인해 주세요.", 400, "INVALID_REQUEST")
                value = " ".join(value.split()).strip()
                if len(value) > 100:
                    raise IdentityError(f"{label} 항목은 100자 이내로 입력해 주세요.",
                                        400, "INVALID_REQUEST")
                key = value.casefold()
                if key in seen:
                    continue
                seen.add(key)
                cleaned.append(value)
            author[field] = cleaned

        if author:
            author["submitted_at"] = now
            author["submitted_by"] = teacher_id
        return author

    def publish_problem_share(self, actor, payload):
        teacher_id = self._teacher(actor)
        if payload.get("rights_confirmed") is not True or payload.get("privacy_reviewed") is not True:
            raise IdentityError("공유 권리와 개인정보가 없음을 각각 확인해야 게시할 수 있습니다.", 400, "SHARE_REVIEW_REQUIRED")

        if any(payload.get(key) is not None for key in
               ("confirmed_metadata", "reviewer_id", "reviewed_by")):
            raise IdentityError("검토자 확인 정보는 게시자가 입력할 수 없습니다.",
                                403, "REVIEWER_METADATA_FORBIDDEN")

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
        if existing and existing.get("status") not in {"published", "withdrawn"}:
            raise IdentityError("기존 공유 자료 상태를 확인할 수 없습니다.", 409, "SHARED_PROBLEM_STATE_INVALID")

        share_description = _text(payload.get("description"), "공유 설명", 500) if payload.get("description") else ""
        raw_tags = payload.get("tags")
        if raw_tags is None:
            raw_tags = []
        if (not isinstance(raw_tags, list) or len(raw_tags) > 10
                or any(not isinstance(tag, str) or not tag.strip() or len(tag.strip()) > 30 for tag in raw_tags)):
            raise IdentityError("태그는 30자 이하 문자열 10개까지 입력할 수 있습니다.", 400, "INVALID_REQUEST")
        share_tags = [_text(tag, "태그", 30) for tag in raw_tags]
        author_metadata = self._publish_author_metadata(payload, teacher_id, datetime.now(timezone.utc))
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
            "question_type": ("bundle-mixed" if len(problem_ids) > 1
                              else (first_problem.get("question_type") or "essay")),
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
            "description": share_description,
            "tags": share_tags,
            "author_metadata": author_metadata,
            "confirmed_metadata": (existing.get("confirmed_metadata")
                                   if isinstance(existing.get("confirmed_metadata"), dict) else {}),
            "estimated_minutes": author_metadata.get("estimated_minutes"),
            "standard_ids": author_metadata.get("standard_ids", []),
            "required_devices": author_metadata.get("required_devices"),
            "required_materials": author_metadata.get("required_materials"),
            "search_blob": search_blob_from_fields(
                preview.get("title", ""), share_description,
                preview.get("subject", ""), first_problem.get("grade_band", first_problem.get("grade", "")),
                first_problem.get("unit", ""), share_tags),
        }
        if existing:
            # Re-publication refreshes availability and the share metadata the
            # publisher just confirmed; the package snapshot and content hash
            # remain untouched.
            ref.update({
                "status": "published", "rights_confirmed": True,
                "privacy_reviewed": True, "rights_confirmed_at": now,
                "privacy_reviewed_at": now, "reuse_terms_version": PROBLEM_SHARE_REUSE_TERMS_VERSION,
                "published_at": now, "updated_at": now,
                "description": share_description, "tags": share_tags,
                "author_metadata": author_metadata,
                "estimated_minutes": author_metadata.get("estimated_minutes"),
                "standard_ids": author_metadata.get("standard_ids", []),
                "required_devices": author_metadata.get("required_devices"),
                "required_materials": author_metadata.get("required_materials"),
                "search_blob": search_blob_from_fields(
                    preview.get("title", ""), share_description,
                    preview.get("subject", ""),
                    first_problem.get("grade_band", first_problem.get("grade", "")),
                    first_problem.get("unit", ""), share_tags),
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
                "version": record["version"], "problem_count": len(problem_ids),
                "author_metadata": author_metadata,
                "already_published": bool(existing and existing.get("status") == "published")}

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

    def _owned_problem(self, actor, problem_id):
        teacher_id = self._teacher(actor)
        problem_id = _safe_id(problem_id, "문제 ID")
        p_snap = self.db.collection("problems").document(problem_id).get()
        if not p_snap.exists:
            raise IdentityError("문제를 찾을 수 없습니다.", 404, "PROBLEM_NOT_FOUND")
        p = p_snap.to_dict() or {}
        if p.get("author_id") != teacher_id:
            raise IdentityError("본인이 작성한 문제만 내보낼 수 있습니다.", 403, "PROBLEM_ACCESS_DENIED")
        return teacher_id, problem_id, p

    def qti_export_info(self, actor, problem_id):
        """Return non-secret export metadata without sending the package itself."""
        _teacher_id, problem_id, p = self._owned_problem(actor, problem_id)
        result = build_qti3_package(p, p.get("rubrics", []), problem_id=problem_id)
        return {
            "format": result["format"],
            "format_version": result["format_version"],
            "lms_import_verified": False,
            "item_count": result["item_count"],
            "source_question_type": result["source_question_type"],
            "exported_question_type": result["exported_question_type"],
            "filename": result["filename"],
            "sha256": result["sha256"],
            "warnings": result["warnings"],
        }

    def export_qti3_package(self, actor, problem_id):
        """Build a teacher-authorized QTI 3.0 ZIP package."""
        teacher_id, problem_id, p = self._owned_problem(actor, problem_id)
        result = build_qti3_package(p, p.get("rubrics", []), problem_id=problem_id)
        self._create_audit(
            teacher_id, "problem_qti_export", "problem", problem_id,
            {"format": "qti3", "lms_import_verified": False, "sha256": result["sha256"]},
        )
        return result

    def export_problem_package(self, actor, problem_id, *, include_attachments=False):
        teacher_id, problem_id, p = self._owned_problem(actor, problem_id)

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
            if share:
                require_marketplace_access(self.db, teacher_id, "problem", share_id, share)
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
            if share:
                require_marketplace_access(self.db, teacher_id, "problem", share_id, share)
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

    # ------------------------------------------------------------------
    # A11 Video timestamp prompts and per-student responses
    # ------------------------------------------------------------------
    @staticmethod
    def _video_link(value):
        if not isinstance(value, str) or len(value) > 2000 or any(ch in value for ch in " \t\r\n"):
            raise IdentityError("영상 주소를 확인해 주세요.", 400, "INVALID_VIDEO_URL")
        value = value.strip()
        parts = urlsplit(value)
        if (parts.scheme.lower() != "https" or not parts.hostname
                or parts.username is not None or parts.password is not None):
            raise IdentityError("HTTPS 영상 주소만 사용할 수 있습니다.", 400, "INVALID_VIDEO_URL")
        return value

    @staticmethod
    def _video_seconds(value, label, required=False):
        if value in (None, "") and not required:
            return None
        if isinstance(value, bool):
            raise IdentityError(f"{label}을 0~86400초 사이로 입력해 주세요.", 400, "INVALID_VIDEO_PROMPT")
        try:
            seconds = int(value)
        except (TypeError, ValueError):
            raise IdentityError(f"{label}을 0~86400초 사이로 입력해 주세요.", 400, "INVALID_VIDEO_PROMPT")
        if not 0 <= seconds <= VIDEO_ACTIVITY_MAX_SECONDS:
            raise IdentityError(f"{label}을 0~86400초 사이로 입력해 주세요.", 400, "INVALID_VIDEO_PROMPT")
        return seconds

    def _normalize_video_prompts(self, raw):
        if not isinstance(raw, list) or not 1 <= len(raw) <= VIDEO_ACTIVITY_MAX_PROMPTS:
            raise IdentityError("영상 질문을 1~20개 입력해 주세요.", 400, "INVALID_VIDEO_PROMPT")
        prompts, seen = [], set()
        for index, item in enumerate(raw, 1):
            if not isinstance(item, dict):
                raise IdentityError(f"{index}번째 질문 형식을 확인해 주세요.", 400, "INVALID_VIDEO_PROMPT")
            prompt = _text(item.get("prompt"), f"{index}번째 질문", VIDEO_ACTIVITY_MAX_PROMPT)
            position = self._video_seconds(item.get("position_seconds"), f"{index}번째 질문 위치", True)
            prompt_id = item.get("id")
            if prompt_id is not None:
                if (not isinstance(prompt_id, str) or not re.fullmatch(r"vp_[0-9a-f]{32}", prompt_id)
                        or prompt_id in seen):
                    raise IdentityError(f"{index}번째 질문 ID를 확인해 주세요.", 400, "INVALID_VIDEO_PROMPT")
            else:
                prompt_id = VIDEO_PROMPT_PREFIX + uuid.uuid4().hex
            seen.add(prompt_id)
            prompts.append({"id": prompt_id, "position_seconds": position, "prompt": prompt})
        prompts.sort(key=lambda item: item["position_seconds"])
        return prompts

    @staticmethod
    def _video_prompts(doc):
        raw = doc.get("prompts") if isinstance(doc.get("prompts"), list) else []
        return [{"id": item.get("id"), "position_seconds": item.get("position_seconds"),
                 "prompt": item.get("prompt")} for item in raw if isinstance(item, dict)]

    def _video_class_role(self, actor, class_id):
        if actor.get("role") == "teacher":
            self.identity.authorize_teacher_class(self._teacher_uid(actor), class_id, action="read")
            return "teacher"
        student_id = self._student(actor)
        found = None
        for snap in self.db.collection("classMemberships").where("student_id", "==", student_id).stream():
            doc = snap.to_dict() or {}
            if doc.get("class_id") == class_id and doc.get("active") is True:
                found = doc
                break
        if not found:
            raise IdentityError("이 학급의 활동을 열람할 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")
        room = self.db.collection("classes").document(class_id).get()
        room_doc = room.to_dict() if room.exists else {}
        if room_doc.get("active") is not True or room_doc.get("status") == "archived":
            raise IdentityError("이 학급의 활동을 열람할 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")
        return "student"

    def _video_activity(self, activity_id):
        activity_id = _text(activity_id, "영상 활동 ID", 128)
        snap = self.db.collection("videoActivities").document(activity_id).get()
        if not snap.exists:
            raise IdentityError("영상 활동을 찾을 수 없습니다.", 404, "VIDEO_ACTIVITY_NOT_FOUND")
        doc = snap.to_dict() or {}
        doc["id"] = snap.id
        return doc

    def _video_summary(self, doc, role, response_count=None, answered=None):
        prompts = self._video_prompts(doc)
        item = {"id": doc["id"], "class_id": doc.get("class_id"), "title": doc.get("title", ""),
                "created_at": _iso(doc.get("created_at")), "updated_at": _iso(doc.get("updated_at")),
                "prompt_version": doc.get("prompt_version", 1), "prompt_count": len(prompts)}
        if role == "teacher":
            item["video_url"] = doc.get("video_url")
        if response_count is not None:
            item["response_count"] = response_count
        if answered is not None:
            item["answered_prompts"] = answered
        return item

    def _video_responses(self, activity_id, student_id=None):
        responses = []
        for snap in self.db.collection("videoResponses").where("activity_id", "==", activity_id).stream():
            doc = snap.to_dict() or {}
            if student_id and doc.get("student_id") != student_id:
                continue
            student = self.db.collection("students").document(doc.get("student_id", "")).get()
            student_doc = student.to_dict() if student.exists else {}
            doc["student_name"] = student_doc.get("name", "")
            doc["submitted_at"] = _iso(doc.get("submitted_at"))
            doc["updated_at"] = _iso(doc.get("updated_at"))
            responses.append(doc)
        responses.sort(key=lambda item: (item.get("position_seconds", 0), item.get("student_name", ""),
                                        str(item.get("submitted_at", ""))))
        return responses

    def save_video_activity(self, actor, payload):
        teacher_id = self._teacher(actor)
        title = _text(payload.get("title"), "활동 제목", VIDEO_ACTIVITY_MAX_TITLE)
        class_id = _text(payload.get("class_id"), "학급 ID", 128)
        video_url = self._video_link(payload.get("video_url"))
        if payload.get("rights_confirmed") is not True:
            raise IdentityError("영상 사용 권한을 확인해 주세요.", 400, "VIDEO_RIGHTS_REQUIRED")
        prompts = self._normalize_video_prompts(payload.get("prompts"))
        self.identity.authorize_teacher_class(self._teacher_uid(actor), class_id, action="assign")
        activity_id = str(payload.get("id") or "").strip()
        now = datetime.now(timezone.utc)
        if activity_id:
            doc = self._video_activity(activity_id)
            if doc.get("owner_id") != teacher_id:
                raise IdentityError("내가 만든 영상 활동만 편집할 수 있습니다.", 403, "VIDEO_ACTIVITY_DENIED")
            if doc.get("class_id") != class_id:
                raise IdentityError("활동의 학급은 바꿀 수 없습니다.", 400, "INVALID_REQUEST")
            version = int(doc.get("prompt_version", 1)) + 1
            self.db.collection("videoActivities").document(activity_id).update({
                "title": title, "video_url": video_url, "rights_confirmed": True,
                "prompts": prompts, "prompt_version": version, "updated_at": now})
            self._create_audit(teacher_id, "video_activity_update", "video_activity", activity_id,
                               {"prompt_version": version, "prompt_count": len(prompts)})
        else:
            activity_id = uuid.uuid4().hex
            version = 1
            self.db.collection("videoActivities").document(activity_id).set({
                "id": activity_id, "owner_id": teacher_id, "class_id": class_id, "title": title,
                "video_url": video_url, "rights_confirmed": True, "prompts": prompts,
                "prompt_version": version, "created_at": now, "updated_at": now})
            self._create_audit(teacher_id, "video_activity_create", "video_activity", activity_id,
                               {"prompt_count": len(prompts), "class_id": class_id})
        doc = self._video_activity(activity_id)
        return {"activity": self._video_summary(doc, "teacher"), "prompts": prompts,
                "notice": VIDEO_NOTICE}

    def list_video_activities(self, actor):
        if actor.get("role") == "teacher":
            teacher_id = self._teacher(actor)
            activities = []
            query = (self.db.collection("videoActivities")
                     .where("owner_id", "==", teacher_id)
                     .order_by("created_at", direction="DESCENDING").limit(50))
            for snap in query.stream():
                doc = snap.to_dict() or {}
                doc["id"] = snap.id
                count = sum(1 for _ in self.db.collection("videoResponses")
                            .where("activity_id", "==", snap.id).stream())
                activities.append(self._video_summary(doc, "teacher", response_count=count))
            return {"role": "teacher", "activities": activities}
        student_id = self._student(actor)
        class_ids = []
        for snap in self.db.collection("classMemberships").where("student_id", "==", student_id).stream():
            doc = snap.to_dict() or {}
            if doc.get("active") is True and doc.get("class_id"):
                room = self.db.collection("classes").document(doc["class_id"]).get()
                room_doc = room.to_dict() if room.exists else {}
                if room_doc.get("active") is True and room_doc.get("status") == "active":
                    class_ids.append(doc["class_id"])
        activities = []
        for snap in self.db.collection("videoActivities").stream():
            doc = snap.to_dict() or {}
            if doc.get("class_id") not in class_ids:
                continue
            doc["id"] = snap.id
            answered = len({item.get("prompt_id") for item in self._video_responses(snap.id, student_id)
                            if item.get("prompt_version") == doc.get("prompt_version")})
            activities.append(self._video_summary(doc, "student", answered=answered))
        activities.sort(key=lambda item: str(item.get("created_at") or ""), reverse=True)
        return {"role": "student", "activities": activities[:50]}

    def get_video_activity_detail(self, actor, activity_id):
        doc = self._video_activity(activity_id)
        role = self._video_class_role(actor, doc.get("class_id"))
        if role == "teacher":
            return {"role": "teacher", "activity": self._video_summary(doc, "teacher"),
                    "prompts": self._video_prompts(doc), "responses": self._video_responses(doc["id"]),
                    "notice": VIDEO_NOTICE}
        student_id = self._student(actor)
        student_activity = self._video_summary(doc, "student")
        # The class needs the teacher-supplied link to open the video; the list
        # endpoint still omits it so browsing does not leak it.
        student_activity["video_url"] = doc.get("video_url")
        return {"role": "student", "activity": student_activity,
                "prompts": self._video_prompts(doc),
                "responses": self._video_responses(doc["id"], student_id),
                "notice": ("영상은 새 창에서 열립니다. 질문 위치로 이동한 뒤 직접 답을 적어 주세요. "
                           "영상 시청 시간은 이해도 평가에 사용하지 않습니다.")}

    def save_video_response(self, actor, payload):
        student_id = self._student(actor)
        activity_id = _text(payload.get("activity_id"), "영상 활동 ID", 128)
        prompt_id = _text(payload.get("prompt_id"), "질문 ID", 64)
        response = _text(payload.get("response"), "답변", VIDEO_ACTIVITY_MAX_RESPONSE)
        try:
            prompt_version = int(payload.get("prompt_version"))
        except (TypeError, ValueError):
            raise IdentityError("질문 버전을 확인해 주세요.", 400, "INVALID_VIDEO_PROMPT")
        video_position = self._video_seconds(payload.get("video_position_seconds"), "영상 위치")
        doc = self._video_activity(activity_id)
        if self._video_class_role(actor, doc.get("class_id")) != "student":
            raise IdentityError("학생만 답변을 저장할 수 있습니다.", 403, "CLASS_ACCESS_DENIED")
        if prompt_version != doc.get("prompt_version", 1):
            raise IdentityError("질문이 수정되었습니다. 새 질문을 확인한 뒤 다시 답해 주세요.", 409,
                                "VIDEO_PROMPT_CHANGED")
        prompt = next((item for item in self._video_prompts(doc) if item["id"] == prompt_id), None)
        if not prompt:
            raise IdentityError("영상 질문을 찾을 수 없습니다.", 404, "VIDEO_PROMPT_NOT_FOUND")
        response_id = "vr_" + _digest(f"{activity_id}|{prompt_id}|{student_id}|{prompt_version}")[:40]
        now = datetime.now(timezone.utc)
        self.db.collection("videoResponses").document(response_id).set({
            "id": response_id, "activity_id": activity_id, "prompt_id": prompt_id,
            "student_id": student_id, "prompt_version": prompt_version,
            "position_seconds": prompt["position_seconds"], "prompt_text": prompt["prompt"],
            "response": response, "video_position_seconds": video_position,
            "submitted_at": now, "updated_at": now})
        self._create_audit(student_id, "video_response_save", "video_activity", activity_id,
                           {"prompt_id": prompt_id, "prompt_version": prompt_version})
        return {"response": {"id": response_id, "activity_id": activity_id, "prompt_id": prompt_id,
                             "student_id": student_id, "prompt_version": prompt_version,
                             "position_seconds": prompt["position_seconds"], "prompt_text": prompt["prompt"],
                             "response": response, "video_position_seconds": video_position,
                             "submitted_at": _iso(now), "updated_at": _iso(now)},
                "notice": "답변을 저장했습니다. 시청 시간은 이해도 판정에 사용하지 않습니다."}

    # ------------------------------------------------------------------
    # A12 Worksheet annotations
    # ------------------------------------------------------------------
    def _worksheet_context(self, actor, attachment_id, assignment_id=None):
        attachment_id = _text(attachment_id, "활동지 파일 ID", 128)
        att_snap = self.db.collection("attachments").document(attachment_id).get()
        if not att_snap.exists:
            raise IdentityError("활동지 파일을 찾을 수 없습니다.", 404, "NOT_FOUND")
        att = att_snap.to_dict() or {}
        problem_snap = self.db.collection("problems").document(att.get("problem_id", "")).get()
        if not problem_snap.exists:
            raise IdentityError("활동지의 문제를 찾을 수 없습니다.", 404, "NOT_FOUND")
        problem = problem_snap.to_dict() or {}
        problem["id"] = problem_snap.id
        if actor.get("role") == "teacher":
            authorized = att.get("owner_id") == actor.get("id")
            if not authorized and assignment_id and self.assessment:
                assignment, _ = self.assessment._authorize_teacher_assignment(
                    actor, assignment_id, action="read")
                ids = {item.get("id") for item in assignment.get("snapshot", {}).get("attachments", [])}
                authorized = attachment_id in ids
            if not authorized:
                raise IdentityError("이 활동지에 주석을 달 권한이 없습니다.", 403, "ACCESS_DENIED")
        else:
            if not assignment_id or not self.assessment:
                raise IdentityError("과제 ID가 필요합니다.", 400, "INVALID_REQUEST")
            assignment, _ = self.assessment._authorize_student_assignment(actor, assignment_id)
            ids = {item.get("id") for item in assignment.get("snapshot", {}).get("attachments", [])}
            if attachment_id not in ids:
                raise IdentityError("이 과제의 활동지가 아닙니다.", 403, "ACCESS_DENIED")
        return attachment_id, att, problem

    @staticmethod
    def _annotation_row(doc, actor_id):
        return {"id": doc.get("id"), "attachment_id": doc.get("attachment_id"),
                "problem_id": doc.get("problem_id"), "page": doc.get("page"),
                "x": doc.get("x"), "y": doc.get("y"), "width": doc.get("width"),
                "height": doc.get("height"), "kind": doc.get("kind"), "body": doc.get("body"),
                "visibility": doc.get("visibility"), "created_at": _iso(doc.get("created_at")),
                "updated_at": _iso(doc.get("updated_at")),
                "author_role": doc.get("author_role", "student"),
                "mine": doc.get("author_id") == actor_id}

    def list_worksheet_annotations(self, actor, attachment_id, problem_id=None, assignment_id=None):
        attachment_id, att, problem = self._worksheet_context(actor, attachment_id, assignment_id)
        if problem_id and problem_id != problem.get("id"):
            raise IdentityError("활동지와 문제가 일치하지 않습니다.", 400, "INVALID_REQUEST")
        anns = []
        for snap in (self.db.collection("worksheetAnnotations")
                     .where("attachment_id", "==", attachment_id).stream()):
            doc = snap.to_dict() or {}
            doc["id"] = snap.id
            if actor.get("role") == "student":
                if doc.get("author_id") != actor.get("id"):
                    if doc.get("visibility") != "student" or doc.get("author_role") != "teacher":
                        continue
            anns.append(doc)
        anns.sort(key=lambda item: (item.get("page", 1), str(item.get("created_at", ""))))
        return {"role": actor.get("role"), "attachment": {"id": attachment_id, "name": att.get("name", ""),
                "mime": att.get("mime", "")}, "problem": {"id": problem.get("id"),
                "title": problem.get("title", "")},
                "annotations": [self._annotation_row(doc, actor.get("id")) for doc in anns],
                "notice": ("좌표는 페이지 기준 0~1 비율입니다. 학생 공개 주석과 교사 전용 주석을 구분합니다."
                           if actor.get("role") == "teacher" else
                           "선생님이 공개한 주석과 내가 남긴 주석만 보입니다. 다른 학생의 주석은 보이지 않습니다.")}

    def save_worksheet_annotation(self, actor, payload):
        attachment_id, att, problem = self._worksheet_context(
            actor, payload.get("attachment_id"), payload.get("assignment_id"))
        kind = payload.get("kind") or "text"
        if kind not in WORKSHEET_ANNOTATION_KINDS:
            raise IdentityError("주석 종류를 확인해 주세요.", 400, "INVALID_REQUEST")
        visibility = payload.get("visibility") or "teacher"
        if visibility not in WORKSHEET_VISIBILITIES:
            raise IdentityError("공개 범위를 확인해 주세요.", 400, "INVALID_REQUEST")
        if actor.get("role") == "student" and kind == "teacher_feedback":
            raise IdentityError("교사 피드백 종류는 교사만 만들 수 있습니다.", 403, "ACCESS_DENIED")
        body = _text(payload.get("body"), "주석 내용", WORKSHEET_ANNOTATION_MAX_BODY)
        try:
            page = int(payload.get("page", 1))
            x, y = float(payload.get("x")), float(payload.get("y"))
        except (TypeError, ValueError):
            raise IdentityError("주석 위치를 확인해 주세요.", 400, "INVALID_REQUEST")
        if not 1 <= page <= WORKSHEET_ANNOTATION_MAX_PAGE or not (0 <= x <= 1 and 0 <= y <= 1):
            raise IdentityError("주석 위치를 확인해 주세요.", 400, "INVALID_REQUEST")
        try:
            width = None if payload.get("width") in (None, "") else float(payload.get("width"))
            height = None if payload.get("height") in (None, "") else float(payload.get("height"))
        except (TypeError, ValueError):
            raise IdentityError("주석 크기를 확인해 주세요.", 400, "INVALID_REQUEST")
        if width is not None and not 0 < width <= 1:
            raise IdentityError("주석 크기를 확인해 주세요.", 400, "INVALID_REQUEST")
        if height is not None and not 0 < height <= 1:
            raise IdentityError("주석 크기를 확인해 주세요.", 400, "INVALID_REQUEST")
        annotation_id = str(payload.get("id") or "").strip()
        now = datetime.now(timezone.utc)
        data = {"attachment_id": attachment_id, "problem_id": problem["id"], "page": page,
                "x": x, "y": y, "width": width, "height": height, "kind": kind, "body": body,
                "visibility": visibility, "author_id": actor.get("id"),
                "author_role": actor.get("role"), "updated_at": now}
        if annotation_id:
            snap = self.db.collection("worksheetAnnotations").document(annotation_id).get()
            if not snap.exists:
                raise IdentityError("주석을 찾을 수 없습니다.", 404, "NOT_FOUND")
            existing = snap.to_dict() or {}
            if existing.get("author_id") != actor.get("id") and actor.get("role") != "teacher":
                raise IdentityError("내 주석만 수정할 수 있습니다.", 403, "ACCESS_DENIED")
            if existing.get("attachment_id") != attachment_id:
                raise IdentityError("주석의 활동지를 바꿀 수 없습니다.", 400, "INVALID_REQUEST")
            self.db.collection("worksheetAnnotations").document(annotation_id).update(data)
        else:
            annotation_id = uuid.uuid4().hex
            data.update({"id": annotation_id, "created_at": now})
            self.db.collection("worksheetAnnotations").document(annotation_id).set(data)
        self._create_audit(actor.get("id"), "worksheet_annotation_save", "problem", problem["id"],
                           {"annotation_id": annotation_id, "kind": kind, "visibility": visibility})
        saved = self.db.collection("worksheetAnnotations").document(annotation_id).get().to_dict() or {}
        saved["id"] = annotation_id
        return {"annotation": self._annotation_row(saved, actor.get("id"))}

    def delete_worksheet_annotation(self, actor, payload):
        annotation_id = _text(payload.get("id"), "주석 ID", 128)
        snap = self.db.collection("worksheetAnnotations").document(annotation_id).get()
        if not snap.exists:
            raise IdentityError("주석을 찾을 수 없습니다.", 404, "NOT_FOUND")
        doc = snap.to_dict() or {}
        if doc.get("author_id") != actor.get("id") and actor.get("role") != "teacher":
            raise IdentityError("내 주석만 삭제할 수 있습니다.", 403, "ACCESS_DENIED")
        if actor.get("role") == "teacher" and doc.get("author_id") != actor.get("id"):
            self._worksheet_context(actor, doc.get("attachment_id"), payload.get("assignment_id"))
        self.db.collection("worksheetAnnotations").document(annotation_id).delete()
        self._create_audit(actor.get("id"), "worksheet_annotation_delete", "problem",
                           doc.get("problem_id", ""), {"annotation_id": annotation_id})
        return {"id": annotation_id, "status": "deleted"}

    # ------------------------------------------------------------------
    # A13 paper-card scan: opaque tokens, class authorization, confirmation
    # ------------------------------------------------------------------
    @staticmethod
    def _paper_card_token_hash(token):
        return hashlib.sha256(str(token).encode("utf-8")).hexdigest()

    def _paper_card_session_doc(self, actor, session_id):
        self._teacher(actor)
        session_id = _text(session_id, "수업 세션 ID", 128)
        snap = self.db.collection("paperCardSessions").document(session_id).get()
        if not snap.exists:
            raise IdentityError("종이 카드 수업 세션을 찾을 수 없습니다.", 404,
                                "PAPER_CARD_SESSION_NOT_FOUND")
        doc = snap.to_dict() or {}
        doc["id"] = snap.id
        self.identity.authorize_teacher_class(
            self._teacher_uid(actor), doc.get("class_id"), action="grade")
        return snap.reference, doc

    @staticmethod
    def _paper_card_view(doc, include_cards=False):
        cards = doc.get("cards") if isinstance(doc.get("cards"), list) else []
        responses = doc.get("responses") if isinstance(doc.get("responses"), list) else []
        safe_responses = [{
            "id": row.get("id"), "student_id": row.get("student_id"),
            "student_name": row.get("student_name"), "answer": row.get("answer"),
            "confirmed_at": _iso(row.get("confirmed_at")),
        } for row in responses]
        counts = {}
        for row in safe_responses:
            answer = row.get("answer")
            if isinstance(answer, str) and answer:
                counts[answer] = counts.get(answer, 0) + 1
        view = {
            "id": doc.get("id"), "class_id": doc.get("class_id"),
            "assignment_id": doc.get("assignment_id"), "title": doc.get("title"),
            "created_at": _iso(doc.get("created_at")), "updated_at": _iso(doc.get("updated_at")),
            "card_count": len(cards),
            "used_count": sum(1 for card in cards if card.get("used_at")),
            "confirmed_count": len(safe_responses), "responses": safe_responses,
            "counts": counts, "notice": PAPER_CARD_NOTICE,
        }
        if include_cards:
            view["cards"] = [{
                "student_id": card.get("student_id"), "student_name": card.get("student_name"),
                "used": bool(card.get("used_at")),
            } for card in cards]
        return view

    def _paper_card_roster(self, class_id):
        roster = []
        for snap in self.db.collection("classMemberships").where(
                "class_id", "==", class_id).stream():
            member = snap.to_dict() or {}
            if member.get("active") is not True:
                continue
            student_id = member.get("student_id")
            if not isinstance(student_id, str) or not student_id:
                continue
            student_snap = self.db.collection("students").document(student_id).get()
            student = student_snap.to_dict() if student_snap.exists else {}
            if student.get("active") is not True:
                continue
            roster.append({"student_id": student_id,
                           "student_name": student.get("name") or "학생"})
        roster.sort(key=lambda row: (row["student_name"], row["student_id"]))
        return roster

    def create_paper_card_session(self, actor, payload):
        teacher_id = self._teacher(actor)
        uid = self._teacher_uid(actor)
        class_id = _safe_id(payload.get("class_id"), "학급")
        room = self.identity.authorize_teacher_class(uid, class_id, action="grade", roster=True)
        assignment_id = payload.get("assignment_id")
        title = ""
        if assignment_id:
            assignment_id = _text(assignment_id, "활동 ID", 128)
            a_snap = self.db.collection("assignments").document(assignment_id).get()
            assignment = a_snap.to_dict() if a_snap.exists else {}
            if not a_snap.exists or assignment.get("class_id") != class_id:
                raise IdentityError("선택한 학급의 활동만 연결할 수 있습니다.", 404,
                                    "PAPER_CARD_ACTIVITY_NOT_FOUND")
            snapshot = assignment.get("snapshot") or {}
            title = ((snapshot.get("problem") or {}).get("title")
                     or assignment.get("title") or "")
        else:
            assignment_id = None
        title = _text(payload.get("title") or title or "종이 카드 응답",
                      "수업 이름", PAPER_CARD_MAX_TITLE)
        roster = self._paper_card_roster(class_id)
        if not roster:
            raise IdentityError("이 학급에 활성 학생이 없습니다.", 409, "PAPER_CARD_EMPTY_ROSTER")
        if len(roster) > PAPER_CARD_MAX_CARDS:
            raise IdentityError(
                f"학생 카드는 한 수업에 {PAPER_CARD_MAX_CARDS}장까지 만들 수 있습니다.",
                409, "PAPER_CARD_TOO_MANY_CARDS")
        session_id = "pcs_" + uuid.uuid4().hex
        now = datetime.now(timezone.utc)
        cards, printable = [], []
        for student in roster:
            while True:
                token = secrets.token_urlsafe(PAPER_CARD_TOKEN_BYTES)
                token_hash = self._paper_card_token_hash(token)
                if not self.db.collection("paperCardTokens").document(token_hash).get().exists:
                    break
            cards.append({"token_hash": token_hash, "student_id": student["student_id"],
                          "student_name": student["student_name"], "used_at": None,
                          "response_id": None})
            printable.append({"student_id": student["student_id"],
                              "student_name": student["student_name"], "token": token,
                              "payload": {"v": 2, "kind": "student", "t": token}})
        doc = {
            "id": session_id, "teacher_id": teacher_id, "class_id": class_id,
            "assignment_id": assignment_id, "title": title,
            "cards": cards, "responses": [], "created_at": now, "updated_at": now,
        }
        self.db.collection("paperCardSessions").document(session_id).set(doc)
        for card in cards:
            self.db.collection("paperCardTokens").document(card["token_hash"]).set({
                "session_id": session_id, "class_id": class_id,
                "student_id": card["student_id"], "used_at": None,
                "created_at": now,
            })
        self._create_audit(teacher_id, "paper_card_session_create", "class", class_id,
                           {"session_id": session_id, "card_count": len(cards)})
        view = self._paper_card_view(doc)
        return {"session": view, "class_name": room.get("name") or "학급",
                "cards": printable, "notice": PAPER_CARD_NOTICE,
                "token_notice": ("토큰은 이 응답에서 한 번만 표시됩니다. "
                                 "카드를 인쇄하거나 저장한 뒤 창을 닫으세요.")}

    def get_paper_card_session(self, actor, session_id):
        _, doc = self._paper_card_session_doc(actor, session_id)
        return self._paper_card_view(doc, include_cards=True)

    def resolve_paper_card(self, actor, payload):
        _, doc = self._paper_card_session_doc(actor, payload.get("session_id"))
        token = _text(payload.get("token"), "카드 토큰", 200)
        token_hash = self._paper_card_token_hash(token)
        index_snap = self.db.collection("paperCardTokens").document(token_hash).get()
        if not index_snap.exists:
            raise IdentityError(
                "카드를 다시 읽거나 수동 입력을 확인해 주세요. 알 수 없는 카드입니다.",
                409, "PAPER_CARD_TOKEN_UNKNOWN")
        index = index_snap.to_dict() or {}
        if index.get("session_id") != doc.get("id"):
            raise IdentityError(
                "다른 학급·수업의 카드입니다. 이 수업 카드인지 확인해 주세요.",
                409, "PAPER_CARD_OTHER_CLASS")
        card = next((row for row in (doc.get("cards") or [])
                     if row.get("token_hash") == token_hash), None)
        if not card:
            raise IdentityError("이 수업의 학생 카드가 아닙니다.", 409,
                                "PAPER_CARD_TOKEN_UNKNOWN")
        member = self.db.collection("classMemberships").document(
            f"{doc.get('class_id')}__{card.get('student_id')}").get()
        if not member.exists or (member.to_dict() or {}).get("active") is not True:
            raise IdentityError("이 학급 학생이 아닌 카드입니다.", 409,
                                "PAPER_CARD_OTHER_CLASS")
        if card.get("used_at"):
            raise IdentityError(
                "이미 사용한 학생 카드입니다. 같은 카드로 다시 답할 수 없습니다.",
                409, "PAPER_CARD_TOKEN_USED")
        return {"session_id": doc.get("id"), "student_id": card.get("student_id"),
                "student_name": card.get("student_name"), "used": False,
                "notice": ("학생 카드를 읽었습니다. 답 카드를 읽은 뒤 "
                           "교사 확인을 눌러 주세요.")}

    def confirm_paper_card(self, actor, payload):
        teacher_id = self._teacher(actor)
        _, session = self._paper_card_session_doc(actor, payload.get("session_id"))
        session_ref = self.db.collection("paperCardSessions").document(session["id"])
        token = _text(payload.get("token"), "카드 토큰", 200)
        answer = _text(payload.get("answer"), "답", PAPER_CARD_MAX_ANSWER)
        key = payload.get("idempotency_key")
        key = _text(key, "요청 키", 128) if key is not None else uuid.uuid4().hex
        token_hash = self._paper_card_token_hash(token)
        index_ref = self.db.collection("paperCardTokens").document(token_hash)
        now = datetime.now(timezone.utc)
        holder = {}

        @self.identity._transactional
        def commit(t):
            session_snap = session_ref.get(transaction=t)
            if not session_snap.exists:
                raise IdentityError("종이 카드 수업 세션을 찾을 수 없습니다.", 404,
                                    "PAPER_CARD_SESSION_NOT_FOUND")
            current = session_snap.to_dict() or {}
            if current.get("id") != session["id"]:
                raise IdentityError("종이 카드 수업 세션을 찾을 수 없습니다.", 404,
                                    "PAPER_CARD_SESSION_NOT_FOUND")
            self.db.collection("classes").document(current.get("class_id")).get(transaction=t)
            index_snap = index_ref.get(transaction=t)
            index = index_snap.to_dict() if index_snap.exists else {}
            if not index:
                raise IdentityError("알 수 없는 카드입니다. 다시 읽어 주세요.", 409,
                                    "PAPER_CARD_TOKEN_UNKNOWN")
            if index.get("session_id") != session["id"]:
                raise IdentityError(
                    "다른 학급·수업의 카드입니다. 이 수업 카드인지 확인해 주세요.",
                    409, "PAPER_CARD_OTHER_CLASS")
            cards = list(current.get("cards") or [])
            responses = list(current.get("responses") or [])
            card = next((row for row in cards if row.get("token_hash") == token_hash), None)
            if not card:
                raise IdentityError("이 수업의 학생 카드가 아닙니다.", 409,
                                    "PAPER_CARD_TOKEN_UNKNOWN")
            if card.get("used_at"):
                existing = next((row for row in responses
                                 if row.get("token_hash") == token_hash), None)
                if (existing and existing.get("idempotency_key") == key
                        and existing.get("answer") == answer):
                    holder["result"] = {"duplicate": True, "response": {
                        "id": existing.get("id"), "student_id": existing.get("student_id"),
                        "student_name": existing.get("student_name"),
                        "answer": existing.get("answer"),
                        "confirmed_at": _iso(existing.get("confirmed_at"))}}
                    return
                raise IdentityError(
                    "이미 사용한 학생 카드입니다. 같은 카드로 다시 답할 수 없습니다.",
                    409, "PAPER_CARD_TOKEN_USED")
            member_snap = self.db.collection("classMemberships").document(
                f"{current.get('class_id')}__{card.get('student_id')}").get(transaction=t)
            if not member_snap.exists or (member_snap.to_dict() or {}).get("active") is not True:
                raise IdentityError("이 학급 학생이 아닌 카드입니다.", 409,
                                    "PAPER_CARD_OTHER_CLASS")
            response = {"id": "pcr_" + uuid.uuid4().hex,
                        "student_id": card.get("student_id"),
                        "student_name": card.get("student_name"), "answer": answer,
                        "idempotency_key": key, "token_hash": token_hash,
                        "confirmed_at": now}
            for row in cards:
                if row.get("token_hash") == token_hash:
                    row["used_at"] = now
                    row["response_id"] = response["id"]
            responses.append(response)
            t.update(session_ref, {"cards": cards, "responses": responses,
                                   "updated_at": now})
            t.update(index_ref, {"used_at": now, "response_id": response["id"]})
            holder["result"] = {
                "duplicate": False,
                "response": {"id": response["id"], "student_id": response["student_id"],
                             "student_name": response["student_name"],
                             "answer": response["answer"], "confirmed_at": _iso(now)},
                "session": self._paper_card_view({**current, "cards": cards,
                                                  "responses": responses,
                                                  "updated_at": now}),
            }

        tx = self.db.transaction()
        commit(tx)
        self._create_audit(teacher_id, "paper_card_confirm", "class", session.get("class_id"),
                           {"session_id": session["id"]})
        return holder["result"]

    def _lesson_template_access(self, actor, template_id, edit=False):
        teacher_id = self._teacher(actor)
        if not template_id or template_id == BUILTIN_W32_TEMPLATE["id"]:
            if edit:
                raise IdentityError("기본 템플릿은 복제한 뒤 편집해 주세요.", 403, "TEMPLATE_ACCESS_DENIED")
            return None, "builtin", teacher_id
        snap = self.db.collection("lessonTemplates").document(template_id).get()
        if not snap.exists:
            raise IdentityError("수업 템플릿을 찾을 수 없습니다.", 404, "TEMPLATE_NOT_FOUND")
        doc = snap.to_dict() or {}
        doc["id"] = snap.id
        if doc.get("is_builtin"):
            if edit:
                raise IdentityError("기본 템플릿은 복제한 뒤 편집해 주세요.", 403, "TEMPLATE_ACCESS_DENIED")
            return doc, "builtin", teacher_id
        if doc.get("created_by") == teacher_id:
            return doc, "owner", teacher_id
        grant = self.db.collection("lessonTemplateEditors").document(
            f"{template_id}__{teacher_id}").get()
        if not grant.exists or (grant.to_dict() or {}).get("active") is not True:
            raise IdentityError("이 수업자료에 접근할 권한이 없습니다.", 403, "TEMPLATE_ACCESS_DENIED")
        return doc, "editor", teacher_id

    def _lesson_template_editors(self, template_id):
        editors = []
        prefix = f"{template_id}__"
        for snap in self.db.collection("lessonTemplateEditors").stream():
            doc = snap.to_dict() or {}
            if not snap.id.startswith(prefix) or doc.get("active") is not True:
                continue
            teacher = self.db.collection("teachers").document(doc.get("teacher_id", "")).get()
            profile = teacher.to_dict() if teacher.exists else {}
            if profile.get("active") is True:
                editors.append({"id": doc.get("teacher_id"), "name": profile.get("name", "교사"),
                                "created_at": _iso(doc.get("created_at"))})
        editors.sort(key=lambda item: item["name"])
        return editors

    def _lesson_template_snapshot(self, template_id, revision, doc, edited_by, now):
        snapshot_id = "ltr_" + _digest(f"{template_id}|{revision}")[:40]
        self.db.collection("lessonTemplateRevisions").document(snapshot_id).set({
            "id": snapshot_id, "template_id": template_id, "revision": revision,
            "title": doc.get("title", ""), "grade_band": doc.get("grade_band", ""),
            "subject": doc.get("subject", ""), "overview": doc.get("overview", ""),
            "sessions": copy.deepcopy(doc.get("sessions", [])),
            "units": copy.deepcopy(doc.get("units", [])),
            "ai_promise": copy.deepcopy(doc.get("ai_promise", {})),
            "flow": copy.deepcopy(doc.get("flow") or {"version": 1, "steps": []}),
            "edited_by": edited_by, "created_at": now})
        return snapshot_id

    def list_lesson_templates(self, actor):
        teacher_id = self._teacher(actor)
        results = [{
            "id": BUILTIN_W32_TEMPLATE["id"],
            "title": BUILTIN_W32_TEMPLATE["title"],
            "grade_band": BUILTIN_W32_TEMPLATE["grade_band"],
            "subject": BUILTIN_W32_TEMPLATE["subject"],
            "overview": BUILTIN_W32_TEMPLATE["overview"],
            "is_builtin": True,
            "has_flow": False,
            "created_at": BUILTIN_W32_TEMPLATE["created_at"],
            "created_by": BUILTIN_W32_TEMPLATE["created_by"],
            "revision": 1,
            "role": "builtin",
        }]
        docs = {}
        for snap in self.db.collection("lessonTemplates").where("created_by", "==", teacher_id).stream():
            docs[snap.id] = (snap.to_dict() or {}, "owner")
        for snap in (self.db.collection("lessonTemplateEditors")
                     .where("teacher_id", "==", teacher_id).stream()):
            grant = snap.to_dict() or {}
            if grant.get("active") is not True:
                continue
            template_id = grant.get("template_id")
            template = self.db.collection("lessonTemplates").document(template_id or "").get()
            if template.exists and template_id not in docs:
                docs[template_id] = (template.to_dict() or {}, "editor")
        for template_id, (doc, role) in docs.items():
            flow = doc.get("flow") if isinstance(doc.get("flow"), dict) else {}
            owner_name = ""
            if role == "editor":
                owner = self.db.collection("teachers").document(doc.get("created_by", "")).get()
                owner_name = (owner.to_dict() or {}).get("name", "") if owner.exists else ""
            results.append({
                "id": template_id,
                "title": doc.get("title", ""),
                "grade_band": doc.get("grade_band", ""),
                "subject": doc.get("subject", ""),
                "overview": doc.get("overview", ""),
                "is_builtin": bool(doc.get("is_builtin")),
                "has_flow": bool(flow.get("steps")),
                "has_course": bool(doc.get("units")),
                "unit_count": len(doc.get("units") or []),
                "session_count": sum(len(unit.get("sessions") or [])
                                     for unit in (doc.get("units") or [])
                                     if isinstance(unit, dict)),
                "created_at": _iso(doc.get("created_at")),
                "created_by": doc.get("created_by", ""),
                "revision": int(doc.get("revision") or 1),
                "role": role,
                "owner_name": owner_name,
            })
        return results

    def get_lesson_template(self, actor, template_id):
        doc, role, teacher_id = self._lesson_template_access(actor, template_id)
        if doc is None:
            builtin = copy.deepcopy(BUILTIN_W32_TEMPLATE)
            builtin.setdefault("flow", {"version": 1, "steps": []})
            builtin.setdefault("units", [])
            builtin["role"] = "builtin"
            builtin["revision"] = 1
            builtin["editors"] = []
            return builtin
        doc["created_at"] = _iso(doc.get("created_at"))
        doc["updated_at"] = _iso(doc.get("updated_at"))
        flow = doc.get("flow") if isinstance(doc.get("flow"), dict) else {}
        doc["flow"] = {
            "version": 1,
            "steps": flow.get("steps") if isinstance(flow.get("steps"), list) else [],
        }
        doc["units"] = copy.deepcopy(doc.get("units") or [])
        doc["role"] = role
        doc["revision"] = int(doc.get("revision") or 1)
        doc["editors"] = self._lesson_template_editors(doc["id"])
        return doc

    def lesson_template_materials(self, actor, template_id):
        """A17: own materials plus the lesson owner's granted materials only."""
        teacher_id = self._teacher(actor)
        template_id = _text(template_id, "수업 템플릿 ID", 128)
        doc, role, _ = self._lesson_template_access(actor, template_id)
        owner_id = (doc or {}).get("created_by")
        authors = [teacher_id]
        if role == "editor" and owner_id and owner_id != teacher_id:
            authors.append(owner_id)
        problems = []
        seen = set()
        for author in authors:
            for snap in (self.db.collection("problems")
                         .where("author_id", "==", author).stream()):
                if snap.id in seen:
                    continue
                item = snap.to_dict() or {}
                if item.get("status") == "archived":
                    continue
                seen.add(snap.id)
                problems.append({
                    "id": snap.id,
                    "title": item.get("title", ""),
                    "subject": item.get("subject", ""),
                    "unit": item.get("unit", ""),
                    "grade_band": item.get("grade_band", item.get("grade", "")),
                    "owner_material": author == owner_id,
                })
        problems.sort(key=lambda item: (item.get("title", ""), item["id"]))
        activities = []
        seen.clear()
        for author in authors:
            for snap in (self.db.collection("inquiryActivities")
                         .where("teacher_id", "==", author).stream()):
                if snap.id in seen:
                    continue
                item = snap.to_dict() or {}
                seen.add(snap.id)
                activities.append({
                    "id": snap.id,
                    "title": item.get("title", ""),
                    "class_id": item.get("class_id", ""),
                    "owner_material": author == owner_id,
                })
        activities.sort(key=lambda item: (item.get("title", ""), item["id"]))
        return {
            "template_id": template_id,
            "role": role,
            "owner_id": owner_id if role == "editor" else None,
            "problems": problems,
            "activities": activities,
            "notice": ("공동 편집자는 자신의 자료와 이 수업자료 소유자가 만든 자료만 사용할 수 있습니다. "
                       "다른 교사의 자료는 목록에 나오지 않습니다."),
        }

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
            "units": copy.deepcopy(tpl.get("units", [])),
            "ai_promise": copy.deepcopy(tpl.get("ai_promise", {})),
            "flow": copy.deepcopy(tpl.get("flow") or {"version": 1, "steps": []}),
            "created_by": teacher_id,
            "is_builtin": False,
            "created_at": now,
            "revision": 1,
            "updated_at": now,
            "updated_by": teacher_id,
        }
        self.db.collection("lessonTemplates").document(new_id).set(doc)
        self._lesson_template_snapshot(new_id, 1, doc, teacher_id, now)
        self._create_audit(teacher_id, "lesson_template_clone", "lesson_template", new_id, {"original_id": template_id})
        return {"status": "cloned", "id": new_id}

    def share_lesson_template(self, actor, payload):
        teacher_id = self._teacher(actor)
        template_id = _text(payload.get("id"), "수업 템플릿 ID", 128)
        doc, role, _ = self._lesson_template_access(actor, template_id)
        if doc is None or doc.get("is_builtin") or doc.get("created_by") != teacher_id:
            raise IdentityError("내가 만든 수업자료만 공동 편집자를 관리할 수 있습니다.", 403,
                                "TEMPLATE_ACCESS_DENIED")
        raw = payload.get("teacher_ids")
        if payload.get("teacher_logins") is not None:
            logins = payload.get("teacher_logins")
            if not isinstance(logins, list) or len(logins) > LESSON_TEMPLATE_MAX_EDITORS:
                raise IdentityError("공동 편집자는 20명까지 지정할 수 있습니다.", 400, "INVALID_REQUEST")
            resolved = []
            for value in logins:
                if not isinstance(value, str) or not value.strip():
                    raise IdentityError("공동 편집자 로그인 ID를 확인해 주세요.", 400, "INVALID_REQUEST")
                login = value.strip()
                target_id = None
                email_snap = self.db.collection("teacherEmails").document(_email_key(login)).get()
                if email_snap.exists:
                    email_doc = email_snap.to_dict() or {}
                    if email_doc.get("active") is True:
                        uid = email_doc.get("uid")
                        for t_snap in self.db.collection("teachers").where("uid", "==", uid).stream():
                            t_doc = t_snap.to_dict() or {}
                            if t_doc.get("active") is True:
                                target_id = t_snap.id
                                break
                if not target_id:
                    for t_snap in self.db.collection("teachers").where("email", "==", login).stream():
                        t_doc = t_snap.to_dict() or {}
                        if t_doc.get("active") is True:
                            target_id = t_snap.id
                            break
                if not target_id:
                    raise IdentityError("로그인 ID와 일치하는 활성 교사 계정을 찾을 수 없습니다.",
                                        400, "INVALID_REQUEST")
                if target_id != teacher_id and target_id not in resolved:
                    resolved.append(target_id)
            raw = resolved
        if raw is None:
            raw = []
        if not isinstance(raw, list) or len(raw) > LESSON_TEMPLATE_MAX_EDITORS:
            raise IdentityError("공동 편집자는 20명까지 지정할 수 있습니다.", 400, "INVALID_REQUEST")
        teacher_ids = []
        for value in raw:
            if not isinstance(value, str) or not value.strip():
                raise IdentityError("공동 편집자 선택을 확인해 주세요.", 400, "INVALID_REQUEST")
            value = value.strip()
            if value == teacher_id:
                continue
            if value in teacher_ids:
                raise IdentityError("같은 교사를 두 번 선택했습니다.", 400, "INVALID_REQUEST")
            profile_snap = self.db.collection("teachers").document(value).get()
            profile = profile_snap.to_dict() if profile_snap.exists else {}
            if profile.get("active") is not True:
                raise IdentityError("활성 교사 계정만 공동 편집자로 지정할 수 있습니다.", 400, "INVALID_REQUEST")
            teacher_ids.append(value)
        for snap in list(self.db.collection("lessonTemplateEditors").stream()):
            grant = snap.to_dict() or {}
            if grant.get("template_id") == template_id:
                self.db.collection("lessonTemplateEditors").document(snap.id).delete()
        now = datetime.now(timezone.utc)
        for editor_id in teacher_ids:
            grant_id = f"{template_id}__{editor_id}"
            self.db.collection("lessonTemplateEditors").document(grant_id).set({
                "id": grant_id, "template_id": template_id, "teacher_id": editor_id,
                "granted_by": teacher_id, "active": True, "created_at": now})
        self._create_audit(teacher_id, "lesson_template_share", "lesson_template", template_id,
                           {"editors": teacher_ids})
        return {"id": template_id, "editors": self._lesson_template_editors(template_id),
                "notice": ("공동 편집자는 같은 수업자료를 편집할 수 있지만 공유 권한은 소유 교사만 바꿀 수 있습니다. "
                           "편집 내용은 버전 기록에 남습니다.")}

    def save_lesson_template(self, actor, payload):
        teacher_id = self._teacher(actor)
        template_id = _text(payload.get("id"), "수업 템플릿 ID", 128)
        try:
            expected = int(payload.get("expected_revision"))
        except (TypeError, ValueError):
            raise IdentityError("수업자료 버전을 확인해 주세요.", 400, "INVALID_REQUEST")
        doc, role, _ = self._lesson_template_access(actor, template_id, edit=True)
        if int(doc.get("revision") or 1) != expected:
            raise IdentityError("다른 교사가 먼저 저장했습니다. 최신 내용을 다시 불러온 뒤 편집해 주세요.", 409,
                                "TEMPLATE_REVISION_CONFLICT")
        updated_doc = copy.deepcopy(doc)
        if payload.get("title") is not None:
            updated_doc["title"] = _text(payload.get("title"), "수업자료 제목", 200)
        updated_doc["overview"] = (str(payload.get("overview")).strip()
                                   if payload.get("overview") is not None else doc.get("overview", ""))
        if len(updated_doc["overview"]) > 5000:
            raise IdentityError("수업 개요를 5000자 이내로 입력해 주세요.", 400, "INVALID_REQUEST")
        if payload.get("sessions") is not None:
            sessions = payload.get("sessions")
            if not isinstance(sessions, list) or len(sessions) > 20:
                raise IdentityError("차시 계획을 확인해 주세요.", 400, "INVALID_REQUEST")
            updated_doc["sessions"] = copy.deepcopy(sessions)
        if payload.get("units") is not None:
            updated_doc["units"] = self._normalize_course_units(
                teacher_id, payload.get("units"), owner_id=doc.get("created_by"))
        if payload.get("ai_promise") is not None:
            if not isinstance(payload.get("ai_promise"), dict):
                raise IdentityError("AI 약속 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
            updated_doc["ai_promise"] = copy.deepcopy(payload.get("ai_promise"))
        if payload.get("flow") is not None:
            updated_doc["flow"] = self._normalize_lesson_flow(
                teacher_id, payload.get("flow"), owner_id=doc.get("created_by"))
        revision = int(doc.get("revision") or 1) + 1
        now = datetime.now(timezone.utc)
        update = {
            "title": updated_doc.get("title", ""),
            "overview": updated_doc.get("overview", ""),
            "sessions": updated_doc.get("sessions", []),
            "units": updated_doc.get("units", []),
            "ai_promise": updated_doc.get("ai_promise", {}),
            "flow": updated_doc.get("flow") or {"version": 1, "steps": []},
            "revision": revision,
            "updated_at": now,
            "updated_by": teacher_id,
        }
        self.db.collection("lessonTemplates").document(template_id).update(update)
        updated_doc.update(update)
        self._lesson_template_snapshot(template_id, revision, updated_doc, teacher_id, now)
        self._create_audit(teacher_id, "lesson_template_save", "lesson_template", template_id,
                           {"revision": revision, "role": role})
        result = self.get_lesson_template(actor, template_id)
        return {"status": "saved", "template": result}

    def list_lesson_template_revisions(self, actor, template_id):
        template_id = _text(template_id, "수업 템플릿 ID", 128)
        doc, role, _ = self._lesson_template_access(actor, template_id)
        current = int((doc or {}).get("revision") or 1)
        revisions = []
        query = (self.db.collection("lessonTemplateRevisions")
                 .where("template_id", "==", template_id)
                 .order_by("revision", direction="DESCENDING").limit(50))
        for snap in query.stream():
            item = snap.to_dict() or {}
            teacher = self.db.collection("teachers").document(item.get("edited_by", "")).get()
            item["editor_name"] = (teacher.to_dict() or {}).get("name", "") if teacher.exists else ""
            item["created_at"] = _iso(item.get("created_at"))
            item["current"] = item.get("revision") == current
            revisions.append({key: item.get(key) for key in
                              ("id", "template_id", "revision", "title", "overview",
                               "edited_by", "editor_name", "created_at", "current")})
        return {"template_id": template_id, "role": role, "current_revision": current,
                "items": revisions}

    def restore_lesson_template(self, actor, payload):
        teacher_id = self._teacher(actor)
        template_id = _text(payload.get("id"), "수업 템플릿 ID", 128)
        revision_id = _text(payload.get("revision_id"), "버전 ID", 128)
        try:
            expected = int(payload.get("expected_revision"))
        except (TypeError, ValueError):
            raise IdentityError("수업자료 버전을 확인해 주세요.", 400, "INVALID_REQUEST")
        doc, role, _ = self._lesson_template_access(actor, template_id, edit=True)
        if int(doc.get("revision") or 1) != expected:
            raise IdentityError("다른 교사가 먼저 저장했습니다. 최신 내용을 다시 불러온 뒤 복원해 주세요.", 409,
                                "TEMPLATE_REVISION_CONFLICT")
        snap = self.db.collection("lessonTemplateRevisions").document(revision_id).get()
        if not snap.exists or (snap.to_dict() or {}).get("template_id") != template_id:
            raise IdentityError("복원할 버전을 찾을 수 없습니다.", 404, "TEMPLATE_REVISION_NOT_FOUND")
        snapshot = snap.to_dict() or {}
        revision = int(doc.get("revision") or 1) + 1
        now = datetime.now(timezone.utc)
        restored = {
            "title": snapshot.get("title", ""),
            "grade_band": snapshot.get("grade_band", ""),
            "subject": snapshot.get("subject", ""),
            "overview": snapshot.get("overview", ""),
            "sessions": copy.deepcopy(snapshot.get("sessions", [])),
            "units": copy.deepcopy(snapshot.get("units", [])),
            "ai_promise": copy.deepcopy(snapshot.get("ai_promise", {})),
            "flow": copy.deepcopy(snapshot.get("flow") or {"version": 1, "steps": []}),
            "revision": revision,
            "updated_at": now,
            "updated_by": teacher_id,
        }
        self.db.collection("lessonTemplates").document(template_id).update(restored)
        merged = copy.deepcopy(doc)
        merged.update(restored)
        self._lesson_template_snapshot(template_id, revision, merged, teacher_id, now)
        self._create_audit(teacher_id, "lesson_template_restore", "lesson_template", template_id,
                           {"restored_from": snapshot.get("revision"), "revision": revision})
        return {"status": "restored", "id": template_id, "revision": revision,
                "restored_from": snapshot.get("revision")}

    # ------------------------------------------------------------------
    # A04 Multi-Activity Lesson Flow (save + re-run in another class)
    # ------------------------------------------------------------------
    def _normalize_lesson_flow(self, teacher_id, raw, owner_id=None):
        """Validates teacher-owned references without modifying any source."""
        allowed_authors = {teacher_id, owner_id or teacher_id}
        if raw is None:
            raw = {}
        if not isinstance(raw, dict):
            raise IdentityError("수업 흐름 형식을 확인해 주세요.", 400, "INVALID_LESSON_FLOW")
        raw_steps = raw.get("steps")
        if raw_steps is None:
            raw_steps = []
        if not isinstance(raw_steps, list):
            raise IdentityError("수업 흐름 단계 목록을 확인해 주세요.", 400, "INVALID_LESSON_FLOW")
        if len(raw_steps) > LESSON_FLOW_MAX_STEPS:
            raise IdentityError(
                f"수업 흐름은 {LESSON_FLOW_MAX_STEPS}단계까지 저장할 수 있습니다.",
                400, "INVALID_LESSON_FLOW")

        steps = []
        seen = set()
        for index, raw_step in enumerate(raw_steps):
            if not isinstance(raw_step, dict):
                raise IdentityError(f"{index + 1}번째 단계 형식을 확인해 주세요.",
                                    400, "INVALID_LESSON_FLOW")
            kind = str(raw_step.get("kind") or "").strip()
            if kind not in {"assignment", "inquiry", "game"}:
                raise IdentityError(f"{index + 1}번째 단계 종류를 확인해 주세요.",
                                    400, "INVALID_LESSON_FLOW")
            label = str(raw_step.get("label") or "").strip()
            if len(label) > 100:
                raise IdentityError("단계 이름은 100자 이내로 입력해 주세요.",
                                    400, "INVALID_LESSON_FLOW")

            if kind == "assignment":
                problem_id = _text(raw_step.get("problem_id"), "문제 ID", 128)
                problem_snap = self.db.collection("problems").document(problem_id).get()
                problem = problem_snap.to_dict() if problem_snap.exists else None
                if (not problem or problem.get("author_id") not in allowed_authors
                        or problem.get("status") == "archived"):
                    raise IdentityError(
                        f"{index + 1}번째 단계의 문제는 이 수업자료의 교사가 만든 문제만 사용할 수 있습니다.",
                        403, "LESSON_FLOW_SOURCE_DENIED")
                step = {"kind": kind, "problem_id": problem_id}
                signature = (kind, problem_id)
            elif kind == "inquiry":
                activity_id = _text(raw_step.get("activity_id"), "탐구 활동 ID", 128)
                activity_snap = self.db.collection("inquiryActivities").document(activity_id).get()
                activity = activity_snap.to_dict() if activity_snap.exists else None
                if not activity or activity.get("teacher_id") not in allowed_authors:
                    raise IdentityError(
                        f"{index + 1}번째 단계의 탐구 활동은 이 수업자료의 교사가 만든 활동만 사용할 수 있습니다.",
                        403, "LESSON_FLOW_SOURCE_DENIED")
                step = {"kind": kind, "activity_id": activity_id}
                signature = (kind, activity_id)
            else:
                game_id = _text(raw_step.get("game_id"), "게임 ID", 128)
                reflection_problem_id = str(
                    raw_step.get("reflection_problem_id") or "").strip() or None
                if reflection_problem_id:
                    reflection_problem_id = _text(
                        reflection_problem_id, "성찰 문제 ID", 128)
                    problem_snap = self.db.collection("problems").document(
                        reflection_problem_id).get()
                    problem = problem_snap.to_dict() if problem_snap.exists else None
                    if (not problem or problem.get("author_id") not in allowed_authors
                            or problem.get("status") == "archived"):
                        raise IdentityError(
                            f"{index + 1}번째 단계의 성찰 문제는 이 수업자료의 교사가 만든 문제만 사용할 수 있습니다.",
                            403, "LESSON_FLOW_SOURCE_DENIED")
                step = {"kind": kind, "game_id": game_id}
                if reflection_problem_id:
                    step["reflection_problem_id"] = reflection_problem_id
                if raw_step.get("launch_room") is True:
                    step["launch_room"] = True
                signature = (kind, game_id, reflection_problem_id)

            if signature in seen:
                raise IdentityError("같은 자료를 두 번 넣은 단계가 있습니다. 한 번만 넣어 주세요.",
                                    400, "INVALID_LESSON_FLOW")
            seen.add(signature)
            if label:
                step["label"] = label
            steps.append(step)
        return {"version": 1, "steps": steps}

    def save_lesson_flow(self, actor, payload):
        teacher_id = self._teacher(actor)
        template_id = _text(payload.get("id"), "수업 템플릿 ID", 128)
        template, role, _ = self._lesson_template_access(actor, template_id, edit=True)
        flow = self._normalize_lesson_flow(teacher_id, payload.get("flow"),
                                           owner_id=template.get("created_by"))
        revision = int(template.get("revision") or 1) + 1
        now = datetime.now(timezone.utc)
        update = {"flow": flow, "revision": revision, "updated_at": now, "updated_by": teacher_id}
        self.db.collection("lessonTemplates").document(template_id).update(update)
        merged = copy.deepcopy(template)
        merged.update(update)
        self._lesson_template_snapshot(template_id, revision, merged, teacher_id, now)
        self._create_audit(teacher_id, "lesson_flow_save", "lesson_template", template_id,
                           {"steps": len(flow["steps"]), "revision": revision, "role": role})
        return {"status": "saved", "id": template_id, "flow": flow, "revision": revision}

    def list_lesson_flow_runs(self, actor, template_id=None):
        teacher_id = self._teacher(actor)
        query = self.db.collection("lessonFlowRuns").where("teacher_id", "==", teacher_id)
        if template_id:
            template_id = _text(template_id, "수업 템플릿 ID", 128)
            query = query.where("template_id", "==", template_id)
        runs = []
        for snap in query.order_by("created_at", direction="DESCENDING").limit(20).stream():
            run = snap.to_dict() or {}
            run["id"] = snap.id
            run["created_at"] = _iso(run.get("created_at"))
            run["updated_at"] = _iso(run.get("updated_at"))
            interrupted = run.get("status") == "running" and self._lesson_flow_stale(
                run.get("updated_at"))
            run["interrupted"] = interrupted
            run["can_resume"] = interrupted or run.get("status") in {"failed", "partial"}
            if interrupted:
                run["status"] = "interrupted"
            runs.append(run)
        return {"runs": runs}

    def _lesson_flow_stale(self, value):
        if isinstance(value, datetime):
            updated = value
        else:
            try:
                updated = datetime.fromisoformat(str(value or "").replace("Z", "+00:00"))
            except ValueError:
                return False
        if updated.tzinfo is None:
            updated = updated.replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - updated) > timedelta(minutes=10)

    def _lesson_flow_step_key(self, run_id, position):
        return hashlib.sha256(f"{run_id}:{position}".encode("utf-8")).hexdigest()[:24]

    def _lesson_flow_run_response(self, run, replayed):
        status = run.get("status", "running")
        interrupted = status == "running" and self._lesson_flow_stale(run.get("updated_at"))
        in_progress = status == "running" and not interrupted
        return {
            "status": "interrupted" if interrupted else status,
            "run_id": run.get("id", ""),
            "template_id": run.get("template_id", ""),
            "class_id": run.get("class_id", ""),
            "draft": bool(run.get("draft")),
            "steps": run.get("steps", []),
            "error": run.get("error"),
            "replayed": replayed,
            "interrupted": interrupted,
            "in_progress": in_progress,
            "can_resume": interrupted or status in {"failed", "partial"},
        }

    def _lesson_flow_launch_room(self, actor, class_id, step):
        """A04: opens a room only through the approved/installed game contract."""
        if not self.game_service_provider:
            raise IdentityError("게임 실행 서비스를 사용할 수 없습니다.", 503,
                                "GAME_SERVICE_UNAVAILABLE")
        started = self.game_service_provider().start_game(
            actor, step["game_id"], {"class_id": class_id})
        room_code = (started or {}).get("room_code") or (started or {}).get("code")
        if not room_code:
            raise IdentityError("게임 방 코드를 확인하지 못했습니다.", 502,
                                "GAME_ROOM_UNAVAILABLE")
        return {
            "game_id": step["game_id"],
            "room_code": room_code,
            "game_run_id": (started or {}).get("run_id"),
        }

    def _lesson_flow_execute(self, actor, run_ref, run_id, class_id, steps, context, prior=()):
        """Executes only steps that were not already created; persists each step."""
        by_position = {}
        for item in prior if isinstance(prior, (list, tuple)) else []:
            if isinstance(item, dict) and type(item.get("position")) is int:
                by_position[item["position"]] = item
        draft = bool(context.get("draft"))
        starts_at = context.get("starts_at")
        due_at = context.get("due_at")
        results = []
        for position, step in enumerate(steps):
            previous = by_position.get(position) or {}
            if previous.get("status") == "created":
                previous["step_key"] = (previous.get("step_key")
                                        or self._lesson_flow_step_key(run_id, position))
                results.append(previous)
                continue
            step_key = self._lesson_flow_step_key(run_id, position)
            step_result = None
            room = {}
            if previous.get("room_code"):
                room = {"game_id": previous.get("game_id"),
                        "room_code": previous.get("room_code"),
                        "game_run_id": previous.get("game_run_id")}
            blocked = None
            if step.get("launch_room") and step.get("kind") == "game" and not room:
                try:
                    room = self._lesson_flow_launch_room(actor, class_id, step)
                except IdentityError as error:
                    blocked = str(error) or "승인·설치된 게임 방을 열 수 없습니다."
                    step_result = {
                        "kind": step.get("kind", ""),
                        "status": "blocked",
                        "error": blocked,
                    }
                except Exception as error:
                    step_result = {
                        "kind": step.get("kind", ""),
                        "status": "failed",
                        "error": str(error) or "게임 방을 열지 못했습니다.",
                    }
                else:
                    # Persist the room immediately so a retry cannot open a second room
                    # merely because the reflection assignment failed afterwards.
                    interim = {
                        "kind": step.get("kind", ""),
                        "status": "partial",
                        "position": position,
                        "step_key": step_key,
                        **room,
                    }
                    if step.get("label"):
                        interim["label"] = step["label"]
                    results.append(interim)
                    run_ref.update({"steps": results, "status": "running",
                                    "updated_at": datetime.now(timezone.utc)})
                    step_result = None
                if step_result is not None:
                    step_result["position"] = position
                    step_result["step_key"] = step_key
                    if step.get("label"):
                        step_result["label"] = step["label"]
                    results.append(step_result)
                    run_ref.update({"steps": results, "status": "running",
                                    "updated_at": datetime.now(timezone.utc)})
                    continue
            if step_result is None:
                try:
                    step_result = self._run_lesson_flow_step(
                        actor, class_id, step, draft, starts_at, due_at)
                    step_result["status"] = "created"
                except Exception as error:  # Record per-step failure, do not hide it.
                    step_result = {
                        "kind": step.get("kind", ""),
                        "status": "failed",
                        "error": str(error) or "단계를 실행하지 못했습니다.",
                    }
                step_result.update(room)
                step_result["position"] = position
                step_result["step_key"] = step_key
                if step.get("label"):
                    step_result["label"] = step["label"]
                if (results and results[-1].get("position") == position
                        and results[-1].get("status") == "partial"):
                    results[-1] = step_result
                else:
                    results.append(step_result)
                run_ref.update({"steps": results, "status": "running",
                                "updated_at": datetime.now(timezone.utc)})
        if all(item["status"] == "created" for item in results):
            status = "completed"
        elif any(item["status"] == "created" for item in results):
            status = "partial"
        else:
            status = "failed"
        run_ref.update({"status": status, "steps": results,
                        "updated_at": datetime.now(timezone.utc)})
        return status, results

    def _run_lesson_flow_step(self, actor, class_id, step, draft, starts_at, due_at):
        kind = step["kind"]
        if kind == "assignment":
            created = self.assessment.create_assignment(actor, {
                "problem_id": step["problem_id"],
                "class_id": class_id,
                "starts_at": starts_at,
                "due_at": due_at,
                "draft": draft,
            })
            return {"kind": kind, "assignment_id": created["id"],
                    "problem_id": step["problem_id"]}
        if kind == "inquiry":
            if not self.inquiry_service_provider:
                raise IdentityError("탐구 활동 복제 서비스를 사용할 수 없습니다.", 503,
                                    "INQUIRY_SERVICE_UNAVAILABLE")
            cloned = self.inquiry_service_provider().clone_activity(
                actor, step["activity_id"], target_class_id=class_id)
            return {
                "kind": kind,
                "activity_id": cloned.get("id"),
                "source_activity_id": step["activity_id"],
                "entry_code": cloned.get("entry_code"),
                "class_id": cloned.get("class_id", class_id),
            }
        if step.get("reflection_problem_id"):
            created = self.assessment.create_assignment(actor, {
                "problem_id": step["reflection_problem_id"],
                "class_id": class_id,
                "starts_at": starts_at,
                "due_at": due_at,
                "draft": draft,
            })
            return {
                "kind": kind,
                "game_id": step["game_id"],
                "assignment_id": created["id"],
                "problem_id": step["reflection_problem_id"],
            }
        created = self.assign_game_reflection(actor, {
            "class_id": class_id,
            "game_id": step["game_id"],
            "starts_at": starts_at,
            "due_at": due_at,
            "draft": draft,
        })
        return {
            "kind": kind,
            "game_id": step["game_id"],
            "assignment_id": created["assignment_id"],
            "problem_id": created["problem_id"],
        }

    def run_lesson_flow(self, actor, payload):
        """Run a saved flow in a target class; a repeated run key is idempotent."""
        teacher_id = self._teacher(actor)
        template_id = _text(payload.get("id"), "수업 템플릿 ID", 128)
        class_id = _text(payload.get("class_id"), "학급 ID", 128)
        run_key = str(payload.get("run_key") or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", run_key):
            raise IdentityError("재실행 키를 확인해 주세요.", 400, "INVALID_RUN_KEY")
        starts_at = _date(payload.get("starts_at"), "시작 시간")
        due_at = _date(payload.get("due_at"), "마감 시간")
        if starts_at and due_at and starts_at >= due_at:
            raise IdentityError("마감은 시작 시간 이후여야 합니다.", 400, "INVALID_REQUEST")
        draft = payload.get("draft") is True

        template = self.get_lesson_template(actor, template_id)
        steps = copy.deepcopy((template.get("flow") or {}).get("steps") or [])
        if not steps:
            raise IdentityError("저장된 수업 흐름이 없습니다. 먼저 흐름을 저장해 주세요.",
                                400, "LESSON_FLOW_EMPTY")

        uid = self._teacher_uid(actor)
        self.identity.authorize_teacher_class(uid, class_id, action="assign")

        digest = hashlib.sha256(f"{teacher_id}\n{run_key}".encode("utf-8")).hexdigest()[:40]
        run_id = f"lfr_{digest}"
        run_ref = self.db.collection("lessonFlowRuns").document(run_id)
        now = datetime.now(timezone.utc)
        run_doc = {
            "id": run_id,
            "teacher_id": teacher_id,
            "run_key": run_key,
            "template_id": template_id,
            "class_id": class_id,
            "status": "running",
            "draft": draft,
            "steps": [],
            "flow": {"version": 1, "steps": steps},
            "starts_at": starts_at,
            "due_at": due_at,
            "created_at": now,
            "updated_at": now,
        }
        try:
            run_ref.create(run_doc)
        except Exception:
            existing = run_ref.get()
            if existing.exists:
                return self._lesson_flow_run_response(existing.to_dict() or {}, True)
            raise

        context = {"draft": draft, "starts_at": starts_at, "due_at": due_at}
        try:
            status, results = self._lesson_flow_execute(
                actor, run_ref, run_id, class_id, steps, context)
        except Exception as error:
            run_ref.update({"status": "failed", "error": str(error) or "수업 흐름을 실행하지 못했습니다.",
                            "updated_at": datetime.now(timezone.utc)})
            raise

        self._create_audit(teacher_id, "lesson_flow_run", "lesson_template", template_id,
                           {"run_id": run_id, "class_id": class_id, "status": status,
                            "steps": len(results)})
        final = run_ref.get().to_dict() or {}
        final["id"] = run_id
        return self._lesson_flow_run_response(final, False)

    def resume_lesson_flow(self, actor, payload):
        """Retries only failed/interrupted steps; concurrent resumes cannot both execute."""
        teacher_id = self._teacher(actor)
        run_id = _text(payload.get("run_id"), "실행 ID", 128)
        run_ref = self.db.collection("lessonFlowRuns").document(run_id)
        snap = run_ref.get()
        if not snap.exists:
            raise IdentityError("실행 기록을 찾을 수 없습니다.", 404, "LESSON_FLOW_RUN_NOT_FOUND")
        run = snap.to_dict() or {}
        if run.get("teacher_id") != teacher_id:
            raise IdentityError("실행 기록을 찾을 수 없습니다.", 404, "LESSON_FLOW_RUN_NOT_FOUND")
        class_id = run.get("class_id")
        uid = self._teacher_uid(actor)
        self.identity.authorize_teacher_class(uid, class_id, action="assign")

        claimed = {}

        @self.identity._transactional
        def claim(t):
            current_snap = run_ref.get(transaction=t)
            if not current_snap.exists:
                raise IdentityError("실행 기록을 찾을 수 없습니다.", 404,
                                    "LESSON_FLOW_RUN_NOT_FOUND")
            current = current_snap.to_dict() or {}
            if current.get("teacher_id") != teacher_id:
                raise IdentityError("실행 기록을 찾을 수 없습니다.", 404,
                                    "LESSON_FLOW_RUN_NOT_FOUND")
            self.db.collection("classes").document(class_id).get(transaction=t)
            status = current.get("status")
            if status == "completed":
                claimed["run"] = current
                return
            if status == "running" and not self._lesson_flow_stale(current.get("updated_at")):
                claimed["run"] = current
                return
            claimed["run"] = current
            claimed["owned"] = True
            t.update(run_ref, {"status": "running", "updated_at": datetime.now(timezone.utc),
                               "error": None})

        tx = self.db.transaction()
        claim(tx)
        current = claimed.get("run") or {}
        if not claimed.get("owned"):
            current["id"] = run_id
            return self._lesson_flow_run_response(current, False)

        steps = (current.get("flow") or {}).get("steps") or []
        if not steps:
            message = ("이 실행은 이전 버전에서 시작되어 단계 원본이 저장되지 않았습니다. "
                       "중복 배정을 피하기 위해 자동으로 이어서 실행하지 않습니다. "
                       "새 재실행 키로 처음부터 다시 실행해 주세요.")
            run_ref.update({"status": "failed", "error": message,
                            "updated_at": datetime.now(timezone.utc)})
            failed = run_ref.get().to_dict() or {}
            failed["id"] = run_id
            response = self._lesson_flow_run_response(failed, False)
            response["error"] = message
            return response

        context = {
            "draft": bool(current.get("draft")),
            "starts_at": current.get("starts_at"),
            "due_at": current.get("due_at"),
        }
        prior = current.get("steps") or []
        try:
            status, results = self._lesson_flow_execute(
                actor, run_ref, run_id, class_id, steps, context, prior)
        except Exception as error:
            run_ref.update({"status": "failed", "error": str(error) or "수업 흐름을 이어서 실행하지 못했습니다.",
                            "updated_at": datetime.now(timezone.utc)})
            raise

        self._create_audit(teacher_id, "lesson_flow_resume", "lesson_template",
                           current.get("template_id", ""),
                           {"run_id": run_id, "class_id": class_id, "status": status,
                            "steps": len(results)})
        final = run_ref.get().to_dict() or {}
        final["id"] = run_id
        return self._lesson_flow_run_response(final, False)

    # ------------------------------------------------------------------
    # B08 Course composition and class publication
    # 수업(lessonTemplates) -> 단원 -> 차시 -> 기존 문제·탐구·게임·교육과정 기준
    # ------------------------------------------------------------------
    def _course_item_signature(self, item):
        kind = item.get("kind")
        if kind == "assignment":
            return "assignment|" + str(item.get("problem_id") or "")
        if kind == "inquiry":
            return "inquiry|" + str(item.get("activity_id") or "")
        if kind == "game":
            return "game|" + str(item.get("game_id") or "") + "|" + str(
                item.get("reflection_problem_id") or "")
        return "material|" + str(item.get("standard_id") or "")

    def _course_artifact_key(self, signature, unit_id, session_id):
        """Order-independent key for one referenced source inside a session.

        The same source may be used by several sessions, so the unit and session
        remain part of the key. Reordering items within a session must not create
        a second class assignment or inquiry.
        """
        return f"{signature}@{unit_id}/{session_id}"

    def _course_artifact_lookup(self, artifacts, signature, unit_id, session_id, index):
        """Find an artifact by the current key, then by a legacy indexed key.

        Older publications stored ``.../<index>``. This fallback keeps those
        assignments and submitted answers attached when an item is reordered.
        """
        key = self._course_artifact_key(signature, unit_id, session_id)
        if key in artifacts:
            return key, artifacts[key]
        legacy_exact = f"{key}/{index}"
        if legacy_exact in artifacts:
            return legacy_exact, artifacts[legacy_exact]
        legacy_prefix = key + "/"
        for candidate in sorted(artifacts):
            if candidate.startswith(legacy_prefix):
                return candidate, artifacts[candidate]
        return key, None

    def _course_item_step(self, item):
        if item.get("kind") == "assignment":
            return {"kind": "assignment", "problem_id": item["problem_id"]}
        if item.get("kind") == "inquiry":
            return {"kind": "inquiry", "activity_id": item["activity_id"]}
        if item.get("kind") == "game":
            step = {"kind": "game", "game_id": item["game_id"]}
            if item.get("reflection_problem_id"):
                step["reflection_problem_id"] = item["reflection_problem_id"]
            return step
        raise IdentityError("공개할 수 없는 자료 종류입니다.", 400, "INVALID_COURSE_ITEM")

    def _course_problem(self, problem_id, allowed_authors, position):
        problem_snap = self.db.collection("problems").document(problem_id).get()
        problem = problem_snap.to_dict() if problem_snap.exists else None
        if (not problem or problem.get("author_id") not in allowed_authors
                or problem.get("status") == "archived"):
            raise IdentityError(
                f"{position}의 문제는 이 수업을 만든 교사의 문제만 사용할 수 있습니다.",
                403, "COURSE_SOURCE_DENIED")
        return problem

    def _normalize_course_item(self, teacher_id, raw, allowed_authors, position):
        if not isinstance(raw, dict):
            raise IdentityError(f"{position}의 자료 형식을 확인해 주세요.",
                                400, "INVALID_COURSE_ITEM")
        kind = str(raw.get("kind") or "").strip()
        if kind not in COURSE_ITEM_KINDS:
            raise IdentityError(f"{position}의 자료 종류를 확인해 주세요.",
                                400, "INVALID_COURSE_ITEM")
        label = str(raw.get("label") or "").strip()
        if len(label) > 100:
            raise IdentityError("자료 이름은 100자 이내로 입력해 주세요.",
                                400, "INVALID_COURSE_ITEM")
        item = {"kind": kind}
        if label:
            item["label"] = label

        if kind == "assignment":
            problem_id = _text(raw.get("problem_id"), "문제 ID", 128)
            self._course_problem(problem_id, allowed_authors, position)
            item["problem_id"] = problem_id
            return item, self._course_item_signature(item)

        if kind == "inquiry":
            activity_id = _text(raw.get("activity_id"), "탐구 활동 ID", 128)
            activity_snap = self.db.collection("inquiryActivities").document(activity_id).get()
            activity = activity_snap.to_dict() if activity_snap.exists else None
            if not activity or activity.get("teacher_id") not in allowed_authors:
                raise IdentityError(
                    f"{position}의 탐구 활동은 이 수업을 만든 교사의 활동만 사용할 수 있습니다.",
                    403, "COURSE_SOURCE_DENIED")
            item["activity_id"] = activity_id
            return item, self._course_item_signature(item)

        if kind == "game":
            game_id = _text(raw.get("game_id"), "게임 ID", 128)
            reflection_problem_id = str(raw.get("reflection_problem_id") or "").strip() or None
            if reflection_problem_id:
                self._course_problem(reflection_problem_id, allowed_authors, position)
                item["reflection_problem_id"] = reflection_problem_id
            item["game_id"] = game_id
            return item, self._course_item_signature(item)

        standard_id = _text(raw.get("standard_id"), "교육과정 기준 ID", 128)
        standard_snap = self.db.collection("curriculumStandards").document(standard_id).get()
        standard = standard_snap.to_dict() if standard_snap.exists else None
        if not standard or standard.get("owner_id") != teacher_id:
            raise IdentityError(
                f"{position}의 교육과정 기준은 내가 가져온 자료만 연결할 수 있습니다.",
                403, "COURSE_SOURCE_DENIED")
        item.update({
            "standard_id": standard_id,
            "code": str(standard.get("code") or ""),
            "title": str(standard.get("code") or standard.get("body") or "")[:200],
            "body": str(standard.get("body") or "")[:2000],
            "subject": str(standard.get("subject") or ""),
            "grade_band": str(standard.get("grade_band") or ""),
        })
        return item, self._course_item_signature(item)

    def _normalize_course_units(self, teacher_id, raw, owner_id=None):
        """Validate the ordered 수업 -> 단원 -> 차시 -> 자료 structure.

        Only references are stored. Problems, inquiry activities, games and
        curriculum standards remain owned by their existing collections.
        """
        allowed_authors = {teacher_id, owner_id or teacher_id}
        if raw is None:
            raw = []
        if not isinstance(raw, list):
            raise IdentityError("단원 목록을 확인해 주세요.", 400, "INVALID_COURSE")
        if len(raw) > COURSE_MAX_UNITS:
            raise IdentityError(f"단원은 {COURSE_MAX_UNITS}개까지 만들 수 있습니다.",
                                400, "INVALID_COURSE")

        units = []
        unit_ids = set()
        for unit_index, raw_unit in enumerate(raw):
            if not isinstance(raw_unit, dict):
                raise IdentityError(f"{unit_index + 1}번째 단원 형식을 확인해 주세요.",
                                    400, "INVALID_COURSE")
            unit_id = str(raw_unit.get("id") or "").strip()
            if not unit_id:
                unit_id = "u_" + uuid.uuid4().hex[:12]
            if (not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", unit_id)
                    or unit_id in unit_ids):
                raise IdentityError("단원 ID를 확인해 주세요.", 400, "INVALID_COURSE")
            unit_ids.add(unit_id)
            title = _text(raw_unit.get("title"), f"{unit_index + 1}번째 단원 이름", 200)

            raw_sessions = raw_unit.get("sessions")
            if raw_sessions is None:
                raw_sessions = []
            if (not isinstance(raw_sessions, list)
                    or len(raw_sessions) > COURSE_MAX_SESSIONS_PER_UNIT):
                raise IdentityError(
                    f"단원마다 차시는 {COURSE_MAX_SESSIONS_PER_UNIT}개까지 만들 수 있습니다.",
                    400, "INVALID_COURSE")
            sessions = []
            session_ids = set()
            for session_index, raw_session in enumerate(raw_sessions):
                if not isinstance(raw_session, dict):
                    raise IdentityError(
                        f"{unit_index + 1}단원 {session_index + 1}번째 차시 형식을 확인해 주세요.",
                        400, "INVALID_COURSE")
                session_id = str(raw_session.get("id") or "").strip()
                if not session_id:
                    session_id = "s_" + uuid.uuid4().hex[:12]
                if (not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", session_id)
                        or session_id in session_ids):
                    raise IdentityError("차시 ID를 확인해 주세요.", 400, "INVALID_COURSE")
                session_ids.add(session_id)
                session_title = _text(
                    raw_session.get("title"),
                    f"{unit_index + 1}단원 {session_index + 1}번째 차시 이름", 200)
                goal = str(raw_session.get("goal") or "").strip()
                if len(goal) > 2000:
                    raise IdentityError("차시 목표는 2000자 이내로 입력해 주세요.",
                                        400, "INVALID_COURSE")

                raw_items = raw_session.get("items")
                if raw_items is None:
                    raw_items = []
                if (not isinstance(raw_items, list)
                        or len(raw_items) > COURSE_MAX_ITEMS_PER_SESSION):
                    raise IdentityError(
                        f"차시마다 자료는 {COURSE_MAX_ITEMS_PER_SESSION}개까지 연결할 수 있습니다.",
                        400, "INVALID_COURSE")
                items = []
                signatures = set()
                for item_index, raw_item in enumerate(raw_items):
                    position = (f"{unit_index + 1}단원 {session_index + 1}차시 "
                                f"{item_index + 1}번째 자료")
                    item, signature = self._normalize_course_item(
                        teacher_id, raw_item, allowed_authors, position)
                    if signature in signatures:
                        raise IdentityError("같은 자료를 한 차시에 두 번 연결했습니다.",
                                            400, "INVALID_COURSE")
                    signatures.add(signature)
                    items.append(item)
                session = {"id": session_id, "title": session_title, "items": items}
                if goal:
                    session["goal"] = goal
                sessions.append(session)
            units.append({"id": unit_id, "title": title, "sessions": sessions})
        return units

    def create_course_plan(self, actor, payload):
        teacher_id = self._teacher(actor)
        title = _text(payload.get("title"), "수업 이름", 200)
        subject = _text(payload.get("subject") or "", "교과", 100, False)
        grade_band = _text(payload.get("grade_band") or "", "학년군", 100, False)
        overview = str(payload.get("overview") or "").strip()
        if len(overview) > 5000:
            raise IdentityError("수업 개요를 5000자 이내로 입력해 주세요.",
                                400, "INVALID_REQUEST")
        now = datetime.now(timezone.utc)
        plan_id = uuid.uuid4().hex
        doc = {
            "id": plan_id,
            "title": title,
            "grade_band": grade_band,
            "subject": subject,
            "overview": overview,
            "sessions": [],
            "units": [],
            "flow": {"version": 1, "steps": []},
            "created_by": teacher_id,
            "is_builtin": False,
            "created_at": now,
            "revision": 1,
            "updated_at": now,
            "updated_by": teacher_id,
        }
        self.db.collection("lessonTemplates").document(plan_id).set(doc)
        self._lesson_template_snapshot(plan_id, 1, doc, teacher_id, now)
        self._create_audit(teacher_id, "course_plan_create", "lesson_template", plan_id,
                           {"title": title})
        return {"status": "created", "id": plan_id,
                "template": self.get_lesson_template(actor, plan_id)}

    def _course_artifact_ready(self, artifact, class_id, kind):
        if not isinstance(artifact, dict):
            return False
        if kind in {"assignment", "game"} and artifact.get("assignment_id"):
            snap = self.db.collection("assignments").document(
                artifact["assignment_id"]).get()
            assignment = snap.to_dict() if snap.exists else None
            if (not assignment or assignment.get("class_id") != class_id
                    or assignment.get("status") == "archived"):
                return False
        if kind == "inquiry":
            snap = self.db.collection("inquiryActivities").document(
                artifact.get("activity_id") or "").get()
            activity = snap.to_dict() if snap.exists else None
            if not activity or activity.get("class_id") != class_id:
                return False
        return True

    def _course_units_snapshot(self, actor, template, class_id, artifacts):
        """Materialize only missing class artifacts and build the student snapshot."""
        units = []
        errors = []
        for unit in template.get("units") or []:
            out_unit = {"id": unit.get("id", ""), "title": unit.get("title", ""),
                        "sessions": []}
            for session in unit.get("sessions") or []:
                out_session = {"id": session.get("id", ""),
                               "title": session.get("title", ""), "items": []}
                if session.get("goal"):
                    out_session["goal"] = session["goal"]
                for item_index, item in enumerate(session.get("items") or []):
                    resolved = copy.deepcopy(item)
                    signature = self._course_item_signature(item)
                    artifact_key = self._course_artifact_key(
                        signature, unit.get("id", ""), session.get("id", ""))
                    if item.get("kind") == "material":
                        resolved["artifact_status"] = "ready"
                        out_session["items"].append(resolved)
                        continue
                    found_key, artifact = self._course_artifact_lookup(
                        artifacts, signature, unit.get("id", ""), session.get("id", ""),
                        item_index)
                    if self._course_artifact_ready(artifact, class_id, item.get("kind")):
                        resolved.update({key: artifact[key] for key in artifact
                                         if key not in {"kind", "class_id"}})
                        resolved["artifact_status"] = "ready"
                        if found_key != artifact_key:
                            artifacts[artifact_key] = artifacts.pop(found_key, artifact)
                    else:
                        try:
                            result = self._run_lesson_flow_step(
                                actor, class_id, self._course_item_step(item),
                                False, None, None)
                            result["class_id"] = class_id
                            if found_key != artifact_key:
                                artifacts.pop(found_key, None)
                            artifacts[artifact_key] = result
                            resolved.update({key: result[key] for key in result
                                             if key not in {"kind", "class_id"}})
                            resolved["artifact_status"] = "ready"
                        except Exception as error:
                            message = str(error) or "자료를 학급에 준비하지 못했습니다."
                            resolved["artifact_status"] = "error"
                            resolved["error"] = message
                            errors.append({
                                "unit_id": unit.get("id", ""),
                                "session_id": session.get("id", ""),
                                "kind": item.get("kind", ""),
                                "error": message,
                            })
                    out_session["items"].append(resolved)
                out_unit["sessions"].append(out_session)
            units.append(out_unit)
        return units, errors

    def publish_course(self, actor, payload):
        """Publish a lesson plan to one class, reusing already-created artifacts.

        The offering keeps references only. Assignments, inquiry clones and game
        reflections are created through the existing services, and a repeated
        request with the same ``run_key`` returns the stored result.
        """
        teacher_id = self._teacher(actor)
        template_id = _text(payload.get("id"), "수업 ID", 128)
        class_id = _text(payload.get("class_id"), "학급 ID", 128)
        run_key = str(payload.get("run_key") or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", run_key):
            raise IdentityError("공개 요청 키를 확인해 주세요.", 400, "INVALID_RUN_KEY")

        template = self.get_lesson_template(actor, template_id)
        if not template.get("units"):
            raise IdentityError("단원과 차시를 먼저 구성한 뒤 공개해 주세요.",
                                400, "COURSE_EMPTY")
        uid = self._teacher_uid(actor)
        self.identity.authorize_teacher_class(uid, class_id, action="assign")

        offering_id = "co_" + hashlib.sha256(
            f"{teacher_id}|{template_id}|{class_id}".encode("utf-8")).hexdigest()[:40]
        offering_ref = self.db.collection("courseOfferings").document(offering_id)
        now = datetime.now(timezone.utc)
        claimed = {}

        @self.identity._transactional
        def claim(tx):
            snap = offering_ref.get(transaction=tx)
            current = snap.to_dict() if snap.exists else {}
            if (current.get("last_run_key") == run_key
                    and current.get("status") in {"published", "partial"}):
                claimed["replay"] = current
                return
            if (current.get("status") == "publishing"
                    and not self._lesson_flow_stale(current.get("updated_at"))):
                claimed["busy"] = True
                return
            claimed["artifacts"] = copy.deepcopy(current.get("artifacts") or {})
            claimed["publish_revision"] = int(current.get("publish_revision") or 0) + 1
            claimed["created_at"] = current.get("created_at") or now
            self.db.collection("classes").document(class_id).get(transaction=tx)
            tx.set(offering_ref, {
                "id": offering_id,
                "teacher_id": teacher_id,
                "template_id": template_id,
                "class_id": class_id,
                "status": "publishing",
                "last_run_key": run_key,
                "publish_revision": claimed["publish_revision"],
                "created_at": claimed["created_at"],
                "updated_at": now,
            }, merge=True)

        tx = self.db.transaction()
        claim(tx)
        if claimed.get("replay"):
            return {"status": claimed["replay"].get("status", "published"),
                    "offering": self.get_course_offering(actor, offering_id),
                    "replayed": True}
        if claimed.get("busy"):
            raise IdentityError("이 수업을 다른 요청이 공개하고 있습니다. 잠시 후 다시 확인해 주세요.",
                                409, "COURSE_PUBLISH_BUSY")

        artifacts = claimed.get("artifacts") or {}
        try:
            units, errors = self._course_units_snapshot(actor, template, class_id, artifacts)
        except Exception as error:
            offering_ref.update({
                "status": "failed",
                "error": str(error) or "수업을 공개하지 못했습니다.",
                "updated_at": datetime.now(timezone.utc),
            })
            raise

        status = "published" if not errors else "partial"
        stored = {
            "title": template.get("title", ""),
            "subject": template.get("subject", ""),
            "grade_band": template.get("grade_band", ""),
            "overview": template.get("overview", ""),
            "template_revision": int(template.get("revision") or 1),
            "units": units,
            "artifacts": artifacts,
            "status": status,
            "errors": errors,
            "published_at": now,
            "updated_at": datetime.now(timezone.utc),
        }
        offering_ref.update(stored)
        self._create_audit(teacher_id, "course_publish", "lesson_template", template_id,
                           {"offering_id": offering_id, "class_id": class_id,
                            "status": status, "publish_revision": claimed["publish_revision"],
                            "errors": len(errors)})
        return {"status": status, "offering": self.get_course_offering(actor, offering_id),
                "replayed": False}

    def update_course_offering(self, actor, payload):
        teacher_id = self._teacher(actor)
        offering_id = _text(payload.get("id"), "공개 ID", 128)
        action = str(payload.get("action") or "").strip()
        if action not in {"archive", "restore"}:
            raise IdentityError("공개 상태 변경을 확인해 주세요.",
                                400, "INVALID_COURSE_ACTION")
        snap = self.db.collection("courseOfferings").document(offering_id).get()
        offering = snap.to_dict() if snap.exists else None
        if not offering or offering.get("teacher_id") != teacher_id:
            raise IdentityError("공개한 수업을 찾을 수 없습니다.",
                                404, "COURSE_OFFERING_NOT_FOUND")
        self.identity.authorize_teacher_class(
            self._teacher_uid(actor), offering.get("class_id", ""), action="assign")
        status = "archived" if action == "archive" else (
            "partial" if offering.get("errors") else "published")
        now = datetime.now(timezone.utc)
        self.db.collection("courseOfferings").document(offering_id).update({
            "status": status, "updated_at": now,
        })
        self._create_audit(teacher_id, "course_offering_" + action,
                           "course_offering", offering_id,
                           {"class_id": offering.get("class_id", ""), "status": status})
        return {"id": offering_id, "status": status}

    def _offering_view(self, offering):
        view = copy.deepcopy(offering)
        view["published_at"] = _iso(view.get("published_at"))
        view["updated_at"] = _iso(view.get("updated_at"))
        view["created_at"] = _iso(view.get("created_at"))
        return view

    def _student_course_offering(self, offering, student_id):
        units = []
        assignment_total = 0
        assignment_submitted = 0
        for unit in offering.get("units") or []:
            out_unit = {"id": unit.get("id", ""), "title": unit.get("title", ""),
                        "sessions": []}
            for session in unit.get("sessions") or []:
                out_session = {"id": session.get("id", ""),
                               "title": session.get("title", ""), "items": []}
                if session.get("goal"):
                    out_session["goal"] = session["goal"]
                for item in session.get("items") or []:
                    if item.get("artifact_status") != "ready":
                        continue
                    resolved = copy.deepcopy(item)
                    kind = item.get("kind")
                    if kind == "assignment":
                        assignment_id = item.get("assignment_id")
                        a_snap = self.db.collection("assignments").document(
                            assignment_id or "").get()
                        assignment = a_snap.to_dict() if a_snap.exists else None
                        if (not assignment
                                or assignment.get("status") in {"draft", "archived"}
                                or (assignment.get("student_id")
                                    and assignment["student_id"] != student_id)):
                            continue
                        answer_snap = self.db.collection("answers").document(
                            f"{assignment_id}__{student_id}").get()
                        answer = answer_snap.to_dict() if answer_snap.exists else None
                        submission = (answer or {}).get("submission_status") or "not_started"
                        resolved["assignment_status"] = {
                            "state": _compute_state(assignment),
                            "submission_status": submission,
                            "grading_status": (answer or {}).get("grading_status") or "ungraded",
                            "due_at": _iso(assignment.get("due_at")),
                            "title": (assignment.get("snapshot") or {}).get("title", ""),
                        }
                        assignment_total += 1
                        if submission in {"submitted", "resubmission_complete"}:
                            assignment_submitted += 1
                    elif kind == "inquiry":
                        a_snap = self.db.collection("inquiryActivities").document(
                            item.get("activity_id") or "").get()
                        activity = a_snap.to_dict() if a_snap.exists else None
                        if not activity or activity.get("class_id") != offering.get("class_id"):
                            continue
                        resolved["inquiry_status"] = activity.get("status", "")
                        resolved["title"] = activity.get("title", item.get("label", ""))
                    elif kind == "game":
                        resolved["game_status"] = "linked"
                    out_session["items"].append(resolved)
                out_unit["sessions"].append(out_session)
            units.append(out_unit)
        return {
            "id": offering.get("id", ""),
            "title": offering.get("title", ""),
            "subject": offering.get("subject", ""),
            "grade_band": offering.get("grade_band", ""),
            "overview": offering.get("overview", ""),
            "class_id": offering.get("class_id", ""),
            "template_revision": offering.get("template_revision"),
            "published_at": _iso(offering.get("published_at")),
            "units": units,
            "progress": {
                "assignment_total": assignment_total,
                "assignment_submitted": assignment_submitted,
                "notice": COURSE_PROGRESS_NOTICE,
            },
        }

    def list_course_offerings(self, actor, class_id=None):
        role = actor.get("role") if isinstance(actor, dict) else None
        result = []
        if role == "teacher":
            teacher_id = self._teacher(actor)
            query = self.db.collection("courseOfferings").where(
                "teacher_id", "==", teacher_id)
            if class_id:
                query = query.where("class_id", "==", class_id)
            for snap in query.stream():
                offering = snap.to_dict() or {}
                offering["id"] = snap.id
                result.append(self._offering_view(offering))
            result.sort(key=lambda item: str(item.get("updated_at") or ""), reverse=True)
            return {"offerings": result}

        student_id = self._student(actor)
        class_ids = []
        for member_snap in self.db.collection("classMemberships").where(
                "student_id", "==", student_id).stream():
            member = member_snap.to_dict() or {}
            if member.get("active") is not True:
                continue
            cid = member.get("class_id")
            if not cid or cid in class_ids:
                continue
            room_snap = self.db.collection("classes").document(cid).get()
            room = room_snap.to_dict() if room_snap.exists else None
            if room and room.get("active") is True:
                class_ids.append(cid)
        for cid in class_ids:
            for snap in self.db.collection("courseOfferings").where(
                    "class_id", "==", cid).stream():
                offering = snap.to_dict() or {}
                if offering.get("status") not in {"published", "partial"}:
                    continue
                offering["id"] = snap.id
                result.append(self._student_course_offering(offering, student_id))
        result.sort(key=lambda item: str(item.get("published_at") or ""), reverse=True)
        return {"offerings": result}

    def get_course_offering(self, actor, offering_id):
        offering_id = _text(offering_id, "공개 ID", 128)
        snap = self.db.collection("courseOfferings").document(offering_id).get()
        offering = snap.to_dict() if snap.exists else None
        if not offering:
            raise IdentityError("공개한 수업을 찾을 수 없습니다.",
                                404, "COURSE_OFFERING_NOT_FOUND")
        role = actor.get("role") if isinstance(actor, dict) else None
        if role == "teacher":
            self._teacher(actor)
            if offering.get("teacher_id") != actor.get("id"):
                self.identity.authorize_teacher_class(
                    self._teacher_uid(actor), offering.get("class_id", ""), action="read")
            offering["id"] = snap.id
            return self._offering_view(offering)
        student_id = self._student(actor)
        self.identity.authorize_student_class(student_id, offering.get("class_id", ""))
        if offering.get("status") not in {"published", "partial"}:
            raise IdentityError("공개한 수업을 찾을 수 없습니다.",
                                404, "COURSE_OFFERING_NOT_FOUND")
        return self._student_course_offering(offering, student_id)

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

    # --------------------------------------------------------------------------
    # A09 Help-request queue
    # --------------------------------------------------------------------------
    @staticmethod
    def _help_request_id(context_type, context_id, student_id):
        """Opaque, collision-free id; no component may be recovered by splitting."""
        raw = json.dumps(
            [context_type, context_id, student_id],
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
        return HELP_ID_PREFIX + base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")

    @staticmethod
    def _help_request_key(request_id):
        """Decode a new-format id back to its exact components, or return None.

        Stored legacy-format ids are always read by exact document id, never by
        splitting on a delimiter; this decoder is only used to materialize a
        synthesized reflection request that has no stored document yet.
        """
        if not isinstance(request_id, str) or not request_id.startswith(HELP_ID_PREFIX):
            return None
        body = request_id[len(HELP_ID_PREFIX):]
        try:
            raw = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))
            values = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return None
        if not isinstance(values, list) or len(values) != 3:
            return None
        if not all(isinstance(value, str) and value for value in values):
            return None
        context_type, context_id, student_id = values
        if context_type not in HELP_CONTEXT_TYPES:
            return None
        return context_type, context_id, student_id

    @staticmethod
    def _help_request_identity(doc):
        """Logical request key read from stored fields, never parsed from the id."""
        context_type = doc.get("context_type")
        context_id = doc.get("context_id")
        student_id = doc.get("student_id")
        if context_type not in HELP_CONTEXT_TYPES:
            return None
        if not isinstance(context_id, str) or not context_id:
            return None
        if not isinstance(student_id, str) or not student_id:
            return None
        return context_type, context_id, student_id

    @staticmethod
    def _help_request_ref(value):
        """Validate an opaque request document id; components are never parsed."""
        request_id = _text(value, "도움 요청 ID", 512)
        if any(char not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for char in request_id):
            raise IdentityError("도움 요청 ID을(를) 확인해 주세요.", 400, "INVALID_REQUEST")
        return request_id

    def _help_stored_request_id(self, student_id, context_type, context_id, class_id):
        """Exact stored document id for a logical request, whatever its id format."""
        found = []
        for snap in self.db.collection("helpRequests").where("student_id", "==", student_id).stream():
            doc = snap.to_dict() or {}
            if (doc.get("class_id") == class_id
                    and doc.get("context_type") == context_type
                    and doc.get("context_id") == context_id):
                found.append(snap.id)
        return sorted(found)[0] if found else None

    @staticmethod
    def _help_status_label(status):
        return HELP_STATUS_LABELS.get(status, "도움 요청")

    def _help_context_title(self, context_type, context_id, class_id=None):
        if context_type == "assignment":
            snap = self.db.collection("assignments").document(context_id).get()
            doc = snap.to_dict() if snap.exists else {}
            return ((doc.get("snapshot") or {}).get("title") or "과제")
        if context_type == "inquiry":
            snap = self.db.collection("inquiryActivities").document(context_id).get()
            doc = snap.to_dict() if snap.exists else {}
            return doc.get("title") or "탐구 활동"
        if context_type == "game":
            try:
                from .game_service import _game_report_label
                return _game_report_label(context_id)[0]
            except Exception:
                return context_id
        return context_id

    def _help_public(self, doc, *, class_name=None, student_name=None):
        status = doc.get("status")
        history = []
        for entry in doc.get("history") or []:
            if not isinstance(entry, dict):
                continue
            history.append({
                "status": entry.get("status"),
                "status_label": self._help_status_label(entry.get("status")),
                "at": _iso(entry.get("at")),
                "by": entry.get("by"),
                "by_id": entry.get("by_id"),
                "source": entry.get("source"),
            })
        return {
            "id": doc.get("id"),
            "class_id": doc.get("class_id"),
            "class_name": class_name,
            "student_id": doc.get("student_id"),
            "student_name": student_name or doc.get("student_name") or "학생",
            "context_type": doc.get("context_type"),
            "context_id": doc.get("context_id"),
            "context_title": doc.get("context_title") or "활동",
            "status": status,
            "status_label": self._help_status_label(status),
            "active": status in HELP_ACTIVE_STATUSES,
            "source": doc.get("source") or "request",
            "requested_at": _iso(doc.get("requested_at")),
            "updated_at": _iso(doc.get("updated_at")),
            "request_count": int(doc.get("request_count") or 1),
            "acknowledged_at": _iso(doc.get("acknowledged_at")),
            "acknowledged_by": doc.get("acknowledged_by"),
            "resolved_at": _iso(doc.get("resolved_at")),
            "resolved_by": doc.get("resolved_by"),
            "history": history,
        }

    def _help_active_memberships(self, student_id):
        class_ids = []
        for snap in self.db.collection("classMemberships").where("student_id", "==", student_id).stream():
            doc = snap.to_dict() or {}
            if doc.get("active") is not True or not isinstance(doc.get("class_id"), str):
                continue
            room = self.db.collection("classes").document(doc["class_id"]).get()
            if room.exists and (room.to_dict() or {}).get("active") is True:
                class_ids.append(doc["class_id"])
        return class_ids

    def _help_latest_reflections(self, assignment_id):
        """Latest reflection per student, retained only when that latest choice is need_help.

        A later ``confident``/``confused`` reflection supersedes an earlier explicit help
        request, matching the local backend. Notes never leave here.
        """
        latest = {}
        for snap in self.db.collection("selfReflections").where("assignment_id", "==", assignment_id).stream():
            doc = snap.to_dict() or {}
            student_id = doc.get("student_id")
            if not student_id:
                continue
            key = (str(doc.get("created_at") or ""), snap.id)
            current = latest.get(student_id)
            if not current or key > current[0]:
                latest[student_id] = (key, doc)
        return {
            student_id: entry[1]
            for student_id, entry in latest.items()
            if entry[1].get("understanding") == "need_help"
        }

    def _help_legacy_doc(self, assignment_id, student_id, class_id):
        """Synthesize a read-only request from an explicit legacy need_help reflection.

        Nothing is written while reading. The stable document is materialized only
        when a teacher changes status, and the reflection record is never modified.
        The caller already knows the exact components, so no id parsing is needed.
        """
        request_id = self._help_request_id("assignment", assignment_id, student_id)
        a_snap = self.db.collection("assignments").document(assignment_id).get()
        assignment = a_snap.to_dict() if a_snap.exists else None
        if not assignment or assignment.get("class_id") != class_id or assignment.get("status") == "draft":
            return None
        reflection = self._help_latest_reflections(assignment_id).get(student_id)
        if not reflection:
            return None
        requested_at = reflection.get("created_at") or datetime.now(timezone.utc)
        return {
            "id": request_id,
            "class_id": class_id,
            "student_id": student_id,
            "student_name": self._help_student_name(student_id),
            "context_type": "assignment",
            "context_id": assignment_id,
            "context_title": ((assignment.get("snapshot") or {}).get("title") or "과제"),
            "status": "requested",
            "source": "reflection",
            "requested_at": requested_at,
            "updated_at": requested_at,
            "request_count": 1,
            "acknowledged_at": None,
            "acknowledged_by": None,
            "acknowledged_by_id": None,
            "resolved_at": None,
            "resolved_by": None,
            "resolved_by_id": None,
            "history": [{
                "status": "requested",
                "at": requested_at,
                "by": self._help_student_name(student_id),
                "by_id": student_id,
                "source": "reflection",
            }],
        }

    def _help_student_name(self, student_id):
        snap = self.db.collection("students").document(student_id).get()
        return (snap.to_dict() or {}).get("name", "학생") if snap.exists else "학생"

    def _help_context_for_student(self, actor, payload):
        student_id = self._student(actor)
        context_type = str(payload.get("context_type") or "").strip()
        if context_type not in HELP_CONTEXT_TYPES:
            raise IdentityError("도움 요청 활동 종류를 확인해 주세요.", 400, "INVALID_REQUEST")
        context_id = _safe_id(payload.get("context_id"), "활동 ID")
        requested_class = payload.get("class_id")
        requested_class = _safe_id(requested_class, "학급 ID") if requested_class else None

        if context_type == "assignment":
            assignment, problem = self.assessment._authorize_student_assignment(actor, context_id)
            class_id = assignment.get("class_id", "")
            title = problem.get("title") or "과제"
        elif context_type == "inquiry":
            snap = self.db.collection("inquiryActivities").document(context_id).get()
            activity = snap.to_dict() if snap.exists else None
            if not activity or activity.get("status") in {"deleted", "archived"}:
                raise IdentityError("탐구 활동을 찾을 수 없습니다.", 404, "ACTIVITY_NOT_FOUND")
            class_id = activity.get("class_id", "")
            self.identity.authorize_student_class(student_id, class_id)
            title = activity.get("title") or "탐구 활동"
        else:
            if not requested_class:
                raise IdentityError("게임 도움 요청에는 학급 정보가 필요합니다.", 400, "INVALID_REQUEST")
            class_id = requested_class
            self.identity.authorize_student_class(student_id, class_id)
            running = False
            for snap in (self.db.collection("gameRooms")
                         .where("class_id", "==", class_id)
                         .where("status", "==", "running")
                         .stream()):
                if (snap.to_dict() or {}).get("game_id") == context_id:
                    running = True
                    break
            if not running:
                raise IdentityError("이 학급에서 진행 중인 게임이 아닙니다.", 409, "GAME_NOT_RUNNING")
            title = self._help_context_title("game", context_id, class_id)

        if requested_class and requested_class != class_id:
            raise IdentityError("활동의 학급 정보가 일치하지 않습니다.", 403, "CLASS_ACCESS_DENIED")
        return {
            "student_id": student_id,
            "class_id": class_id,
            "context_type": context_type,
            "context_id": context_id,
            "context_title": title,
        }

    def get_help_requests(self, actor, class_id):
        """Teacher view of one class's help queue; never a class-wide public list."""
        class_id = _safe_id(class_id, "학급")
        uid = self._teacher_uid(actor)
        room = self.identity.authorize_teacher_class(uid, class_id, action="read", roster=True)
        class_name = room.get("name") or "학급"

        student_names = {}
        for snap in self.db.collection("classMemberships").where("class_id", "==", class_id).stream():
            doc = snap.to_dict() or {}
            if doc.get("active") is not True:
                continue
            sid = doc.get("student_id")
            if sid:
                student_names[sid] = self._help_student_name(sid)

        docs = {}
        identities = set()
        for snap in self.db.collection("helpRequests").where("class_id", "==", class_id).stream():
            doc = snap.to_dict() or {}
            if doc.get("class_id") != class_id:
                continue
            doc["id"] = snap.id
            identity = self._help_request_identity(doc)
            if identity:
                if identity in identities:
                    continue
                identities.add(identity)
            docs[doc["id"]] = doc

        for a_snap in self.db.collection("assignments").where("class_id", "==", class_id).stream():
            assignment_id = a_snap.id
            for student_id in self._help_latest_reflections(assignment_id):
                identity = ("assignment", assignment_id, student_id)
                if identity in identities:
                    continue
                legacy = self._help_legacy_doc(assignment_id, student_id, class_id)
                if legacy:
                    legacy["student_name"] = student_names.get(student_id) or legacy["student_name"]
                    docs[legacy["id"]] = legacy
                    identities.add(identity)

        items = [
            self._help_public(doc, class_name=class_name, student_name=student_names.get(doc.get("student_id")))
            for doc in docs.values()
        ]
        items.sort(key=lambda item: (
            0 if item.get("active") else 1,
            str(item.get("requested_at") or ""),
            str(item.get("id") or ""),
        ))
        counts = {status: 0 for status in HELP_STATUS_LABELS}
        for item in items:
            if item.get("status") in counts:
                counts[item["status"]] += 1
        return {
            "class_id": class_id,
            "class_name": class_name,
            "items": items,
            "counts": counts,
            "active_count": counts["requested"] + counts["acknowledged"],
        }

    def get_my_help_requests(self, actor, class_id=None, context_type=None, context_id=None):
        """Student view of only that student's own requests."""
        student_id = self._student(actor)
        if class_id:
            class_id = _safe_id(class_id, "학급")
            self.identity.authorize_student_class(student_id, class_id)
            allowed = [class_id]
        else:
            allowed = self._help_active_memberships(student_id)
        allowed_set = set(allowed)

        if context_type:
            context_type = str(context_type).strip()
            if context_type not in HELP_CONTEXT_TYPES:
                raise IdentityError("도움 요청 활동 종류를 확인해 주세요.", 400, "INVALID_REQUEST")
        if context_id:
            context_id = _safe_id(context_id, "활동 ID")

        docs = {}
        identities = set()
        for snap in self.db.collection("helpRequests").where("student_id", "==", student_id).stream():
            doc = snap.to_dict() or {}
            if doc.get("class_id") not in allowed_set:
                continue
            if context_type and doc.get("context_type") != context_type:
                continue
            if context_id and doc.get("context_id") != context_id:
                continue
            doc["id"] = snap.id
            identity = self._help_request_identity(doc)
            if identity:
                if identity in identities:
                    continue
                identities.add(identity)
            docs[doc["id"]] = doc

        for cid in allowed:
            for a_snap in self.db.collection("assignments").where("class_id", "==", cid).stream():
                if a_snap.to_dict().get("status") == "draft":
                    continue
                assignment_id = a_snap.id
                if context_type and context_type != "assignment":
                    continue
                if context_id and context_id != assignment_id:
                    continue
                if not self._help_latest_reflections(assignment_id).get(student_id):
                    continue
                identity = ("assignment", assignment_id, student_id)
                if identity in identities:
                    continue
                legacy = self._help_legacy_doc(assignment_id, student_id, cid)
                if legacy:
                    docs[legacy["id"]] = legacy
                    identities.add(identity)

        items = [self._help_public(doc) for doc in docs.values()]
        items.sort(key=lambda item: (
            0 if item.get("active") else 1,
            str(item.get("requested_at") or ""),
            str(item.get("id") or ""),
        ))
        counts = {status: 0 for status in HELP_STATUS_LABELS}
        for item in items:
            if item.get("status") in counts:
                counts[item["status"]] += 1
        return {
            "items": items,
            "counts": counts,
            "active_count": counts["requested"] + counts["acknowledged"],
        }

    def create_student_help_request(self, actor, payload):
        context = self._help_context_for_student(actor, payload)
        student_id = context["student_id"]
        request_id = (
            self._help_stored_request_id(
                student_id, context["context_type"], context["context_id"], context["class_id"]
            )
            or self._help_request_id(context["context_type"], context["context_id"], student_id)
        )
        now = datetime.now(timezone.utc)
        student_name = self._help_student_name(student_id)
        holder = {}

        tx = self.db.transaction()

        @self.identity._transactional
        def persist(t):
            ref = self.db.collection("helpRequests").document(request_id)
            snap = ref.get(transaction=t)
            existing = snap.to_dict() if snap.exists else None
            if existing:
                existing["id"] = request_id
                if existing.get("class_id") != context["class_id"]:
                    raise IdentityError("도움 요청의 학급 정보가 일치하지 않습니다.", 403, "CLASS_ACCESS_DENIED")
                status = existing.get("status")
                if status in HELP_ACTIVE_STATUSES:
                    holder["response"] = {
                        "created": False,
                        "reopened": False,
                        "message": "이미 접수된 도움 요청이 있습니다. 선생님이 확인하면 알려드릴게요.",
                        "request": self._help_public(existing),
                    }
                    return
                if status != "resolved":
                    raise IdentityError("도움 요청 상태를 확인할 수 없습니다.", 409, "HELP_STATUS_INVALID")
                doc = dict(existing)
                doc["status"] = "requested"
                doc["requested_at"] = now
                doc["updated_at"] = now
                doc["request_count"] = int(doc.get("request_count") or 1) + 1
                doc["source"] = "request"
                doc["acknowledged_at"] = None
                doc["acknowledged_by"] = None
                doc["acknowledged_by_id"] = None
                doc["resolved_at"] = None
                doc["resolved_by"] = None
                doc["resolved_by_id"] = None
                history = list(doc.get("history") or [])
                history.append({"status": "requested", "at": now, "by": student_name,
                                "by_id": student_id, "source": "request"})
                doc["history"] = history
                t.set(ref, doc)
                holder["response"] = {
                    "created": False,
                    "reopened": True,
                    "message": "도움 요청을 다시 보냈습니다. 선생님이 확인하면 알려드릴게요.",
                    "request": self._help_public(doc),
                }
                return

            doc = {
                "id": request_id,
                **context,
                "student_name": student_name,
                "status": "requested",
                "source": "request",
                "requested_at": now,
                "updated_at": now,
                "request_count": 1,
                "acknowledged_at": None,
                "acknowledged_by": None,
                "acknowledged_by_id": None,
                "resolved_at": None,
                "resolved_by": None,
                "resolved_by_id": None,
                "history": [{"status": "requested", "at": now, "by": student_name,
                             "by_id": student_id, "source": "request"}],
            }
            t.set(ref, doc)
            holder["response"] = {
                "created": True,
                "reopened": False,
                "message": "도움 요청을 보냈습니다. 선생님이 확인하면 알려드릴게요.",
                "request": self._help_public(doc),
            }

        persist(tx)
        response = holder["response"]
        if response["created"] or response["reopened"]:
            self._create_audit(
                student_id,
                "help_request_reopen" if response["reopened"] else "help_request_create",
                "help_request",
                request_id,
                {
                    "class_id": context["class_id"],
                    "context_type": context["context_type"],
                    "context_id": context["context_id"],
                    "created": response["created"],
                    "reopened": response["reopened"],
                },
            )
        return response

    def update_help_request_status(self, actor, payload):
        teacher_id = self._teacher(actor)
        uid = self._teacher_uid(actor)
        class_id = _safe_id(payload.get("class_id"), "학급 ID")
        request_id = self._help_request_ref(payload.get("request_id"))
        target = str(payload.get("status") or "").strip()
        if target not in {"acknowledged", "resolved"}:
            raise IdentityError("도움 요청 상태는 확인 또는 지원 완료만 선택할 수 있습니다.", 400, "INVALID_REQUEST")
        room = self.identity.authorize_teacher_class(uid, class_id, action="read", roster=True)
        teacher_name = self.identity._teacher_profile(uid).get("name") or "교사"

        legacy = None
        snap = self.db.collection("helpRequests").document(request_id).get()
        if not snap.exists:
            identity = self._help_request_key(request_id)
            if identity:
                context_type, context_id, student_id = identity
                stored_id = self._help_stored_request_id(
                    student_id, context_type, context_id, class_id
                )
                if stored_id and stored_id != request_id:
                    request_id = stored_id
                    snap = self.db.collection("helpRequests").document(request_id).get()
                if not snap.exists and context_type == "assignment":
                    legacy = self._help_legacy_doc(context_id, student_id, class_id)
            if not snap.exists and legacy is None:
                raise IdentityError("도움 요청을 찾을 수 없습니다.", 404, "HELP_REQUEST_NOT_FOUND")
        now = datetime.now(timezone.utc)
        holder = {}

        tx = self.db.transaction()

        @self.identity._transactional
        def persist(t):
            ref = self.db.collection("helpRequests").document(request_id)
            current_snap = ref.get(transaction=t)
            if current_snap.exists:
                doc = current_snap.to_dict()
            elif legacy is not None:
                doc = dict(legacy)
            else:
                raise IdentityError("도움 요청을 찾을 수 없습니다.", 404, "HELP_REQUEST_NOT_FOUND")
            if doc.get("class_id") != class_id:
                raise IdentityError("이 학급의 도움 요청이 아닙니다.", 403, "CLASS_ACCESS_DENIED")
            current = doc.get("status")
            if current == target:
                holder["response"] = self._help_public(doc, class_name=room.get("name") or "학급")
                holder["changed"] = False
                return
            expected = "requested" if target == "acknowledged" else "acknowledged"
            if current != expected:
                raise IdentityError(
                    "도움 요청은 '확인' 후 '지원 완료' 순서로 처리해 주세요.",
                    409,
                    "HELP_STATUS_ORDER",
                )
            doc = dict(doc)
            doc["id"] = request_id
            doc["status"] = target
            doc["updated_at"] = now
            history = list(doc.get("history") or [])
            entry = {"status": target, "at": now, "by": teacher_name,
                     "by_id": teacher_id, "source": "teacher"}
            history.append(entry)
            doc["history"] = history
            if target == "acknowledged":
                doc["acknowledged_at"] = now
                doc["acknowledged_by"] = teacher_name
                doc["acknowledged_by_id"] = teacher_id
            else:
                doc["resolved_at"] = now
                doc["resolved_by"] = teacher_name
                doc["resolved_by_id"] = teacher_id
            t.set(ref, doc)
            holder["response"] = self._help_public(doc, class_name=room.get("name") or "학급")
            holder["changed"] = True

        persist(tx)
        response = holder["response"]
        if holder.get("changed"):
            self._create_audit(
                teacher_id,
                "help_request_acknowledged" if target == "acknowledged" else "help_request_resolved",
                "help_request",
                request_id,
                {
                    "class_id": class_id,
                    "student_id": response.get("student_id"),
                    "context_type": response.get("context_type"),
                    "context_id": response.get("context_id"),
                    "status": target,
                },
            )
        return response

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

        # Achievement-standard evidence. Linkage comes from each assignment's saved
        # standard snapshot (never the live catalog by guesswork), and only the
        # analyzing teacher's own non-archived standards/releases are counted.
        # Draft and archived assignments are not evidence. Class-level aggregates
        # never include answer bodies, student names, or self-reflection notes.
        own_standards = {}
        for s_snap in self.db.collection("curriculumStandards").where("owner_id", "==", actor["id"]).stream():
            s_doc = s_snap.to_dict() or {}
            if s_doc.get("archived") is True:
                continue
            release_id = s_doc.get("release_id")
            if not release_id:
                continue
            own_standards[s_snap.id] = (release_id, s_doc)

        release_cache = {}

        def release_is_active(release_id):
            if release_id not in release_cache:
                r_snap = self.db.collection("curriculumReleases").document(release_id).get()
                r_doc = r_snap.to_dict() if r_snap.exists else None
                release_cache[release_id] = bool(
                    r_doc and r_doc.get("owner_id") == actor["id"] and r_doc.get("archived") is not True
                    and (r_doc.get("document") or {}).get("review_status") != "unverified")
            return release_cache[release_id]

        membership_cache = {}

        def is_active_member(student_id):
            if student_id not in membership_cache:
                m_snap = self.db.collection("classMemberships").document(f"{class_id}__{student_id}").get()
                membership_cache[student_id] = bool(
                    m_snap.exists and (m_snap.to_dict() or {}).get("active") is True)
            return membership_cache[student_id]

        # Per-student evidence is only returned to a teacher who passed the
        # analyze+roster gate above. Names/numbers stay inside this payload and
        # are never added to the class aggregate fields.
        roster = {}
        for m_snap in self.db.collection("classMemberships").where("class_id", "==", class_id).stream():
            m_doc = m_snap.to_dict() or {}
            if m_doc.get("active") is not True:
                continue
            sid = m_doc.get("student_id")
            if not sid:
                continue
            st_snap = self.db.collection("students").document(sid).get()
            st_doc = (st_snap.to_dict() or {}) if st_snap.exists else {}
            roster[sid] = {
                "name": st_doc.get("name") or "학생",
                "number": str(m_doc.get("number") or st_doc.get("number") or ""),
            }

        evidence = {}
        referenced = set()
        snapshot_meta = {}
        student_evidence = []
        student_evidence_seen = set()

        def bucket(standard_id):
            return evidence.setdefault(standard_id, {
                "assignment_count": 0,
                "submitted_students": set(),
                "evaluated_students": set(),
                "published_students": set(),
                "latest_submitted_at": None,
                "latest_evaluated_at": None,
            })

        for a_snap in self.db.collection("assignments").where("class_id", "==", class_id).stream():
            a_doc = a_snap.to_dict() or {}
            a_status = a_doc.get("status", "published")
            if a_status == "archived":
                continue
            learning = (a_doc.get("snapshot") or {}).get("learning") or {}
            raw_standards = learning.get("standards")
            if not isinstance(raw_standards, list):
                continue
            linked_ids = []
            for standard in raw_standards:
                if not isinstance(standard, dict):
                    continue
                standard_id = standard.get("id")
                if standard_id not in own_standards:
                    continue
                release_id, _live = own_standards[standard_id]
                if not release_is_active(release_id):
                    continue
                linked_ids.append(standard_id)
                referenced.add(standard_id)
                snapshot_meta.setdefault(standard_id, standard)
            if not linked_ids or a_status == "draft":
                continue
            for standard_id in linked_ids:
                bucket(standard_id)["assignment_count"] += 1

            assignment_student = a_doc.get("student_id")
            for ans_snap in self.db.collection("answers").where("assignment_id", "==", a_snap.id).stream():
                ans_doc = ans_snap.to_dict() or {}
                student_id = ans_doc.get("student_id")
                if not student_id:
                    continue
                if assignment_student and assignment_student != student_id:
                    continue
                if not is_active_member(student_id):
                    continue
                if ans_doc.get("submission_status") not in ("submitted", "resubmission_complete"):
                    continue
                current_version = ans_doc.get("current_version")
                if type(current_version) is not int or current_version < 1:
                    continue
                ans_ids = {ans_snap.id}
                if ans_doc.get("id"):
                    ans_ids.add(ans_doc["id"])
                version_doc = None
                for ans_id in ans_ids:
                    for v_snap in (self.db.collection("answerVersions")
                                   .where("answer_id", "==", ans_id)
                                   .where("version", "==", current_version)
                                   .stream()):
                        v_doc = v_snap.to_dict() or {}
                        if v_doc.get("submitted_at"):
                            version_doc = v_doc
                            break
                    if version_doc:
                        break
                if not version_doc:
                    continue
                submitted_at = _iso(version_doc.get("submitted_at"))
                confirmed = []
                for g_snap in self.db.collection("gradingResults").where(
                        "answer_version_id", "==", version_doc.get("id")).stream():
                    g_doc = g_snap.to_dict() or {}
                    if g_doc.get("confirmed") is True:
                        confirmed.append(g_doc)
                latest_confirmed = None
                if confirmed:
                    latest_confirmed = max(confirmed, key=lambda g: str(_iso(g.get("created_at")) or ""))
                for standard_id in linked_ids:
                    item = bucket(standard_id)
                    item["submitted_students"].add(student_id)
                    if submitted_at and (item["latest_submitted_at"] is None or submitted_at > item["latest_submitted_at"]):
                        item["latest_submitted_at"] = submitted_at
                    if latest_confirmed is not None:
                        item["evaluated_students"].add(student_id)
                        evaluated_at = _iso(latest_confirmed.get("created_at"))
                        if evaluated_at and (item["latest_evaluated_at"] is None or evaluated_at > item["latest_evaluated_at"]):
                            item["latest_evaluated_at"] = evaluated_at
                        if latest_confirmed.get("public") is True:
                            item["published_students"].add(student_id)
                    row_key = (standard_id, student_id, a_snap.id)
                    if row_key in student_evidence_seen:
                        continue
                    student_evidence_seen.add(row_key)
                    confirmed_at = _iso(latest_confirmed.get("created_at")) if latest_confirmed is not None else None
                    is_published = bool(latest_confirmed is not None and latest_confirmed.get("public") is True)
                    if is_published:
                        row_status, row_label = "published", "공개된 평가"
                    elif latest_confirmed is not None:
                        row_status, row_label = "teacher_confirmed", "교사 확인"
                    else:
                        row_status, row_label = "submitted", "제출"
                    person = roster.get(student_id) or {"name": "학생", "number": ""}
                    student_evidence.append({
                        "standard_id": standard_id,
                        "student_id": student_id,
                        "student_name": person["name"],
                        "student_number": person["number"],
                        "assignment_id": a_snap.id,
                        "assignment_title": (a_doc.get("snapshot") or {}).get("title") or "과제",
                        "answer_version": current_version,
                        "submitted_at": submitted_at,
                        "teacher_confirmed_at": confirmed_at,
                        "published_at": confirmed_at if is_published else None,
                        "status": row_status,
                        "status_label": row_label,
                    })

        standards_progress = []
        for standard_id in referenced:
            _release_id, live = own_standards[standard_id]
            meta = snapshot_meta.get(standard_id) or {}
            item = evidence.get(standard_id) or {
                "assignment_count": 0, "submitted_students": set(),
                "evaluated_students": set(), "published_students": set(),
                "latest_submitted_at": None, "latest_evaluated_at": None,
            }
            assignment_count = item["assignment_count"]
            submitted_count = len(item["submitted_students"])
            evaluated_count = len(item["evaluated_students"])
            published_count = len(item["published_students"])
            if assignment_count <= 0:
                progress_status, status_label = "unlinked", "미연결·미평가"
            elif submitted_count <= 0:
                progress_status, status_label = "awaiting_response", "과제 배정·응답 대기"
            elif evaluated_count <= 0:
                progress_status, status_label = "pending_review", "응답 제출·교사 확인 전"
            else:
                progress_status, status_label = "evaluated", "교사 평가 기록 있음"
            standards_progress.append({
                "id": standard_id,
                "code": meta.get("code") or live.get("code", ""),
                "body": meta.get("body") or live.get("body", ""),
                "subject": meta.get("subject") or live.get("subject", ""),
                "grade_band": meta.get("grade_band") or live.get("grade_band", ""),
                "content_area": meta.get("content_area") or live.get("content_area", ""),
                "assignment_count": assignment_count,
                "submitted_count": submitted_count,
                "evaluated_count": evaluated_count,
                "published_count": published_count,
                "latest_submitted_at": item["latest_submitted_at"],
                "latest_evaluated_at": item["latest_evaluated_at"],
                "status": progress_status,
                "status_label": status_label,
            })
        standards_progress.sort(key=lambda s: (s["code"], s["id"]))
        student_evidence.sort(key=lambda r: (
            str(r.get("student_number") or ""), str(r.get("student_name") or ""),
            str(r.get("standard_id") or ""), str(r.get("submitted_at") or ""),
            str(r.get("assignment_id") or "")))
        evidence_cap = 600

        return {
            "today_candidates": candidates[:40],
            "standards_progress": standards_progress[:200],
            "student_evidence": student_evidence[:evidence_cap],
            "student_evidence_truncated": len(student_evidence) > evidence_cap,
            "student_evidence_scope_note": "학생별 근거는 이 학급의 분석·명부 권한을 통과한 교사에게만 표시하며, 제출·교사 확인·공개된 평가를 구분합니다. 이름·번호는 학급 집계 수치에 포함하지 않습니다.",
            "standards_scope_note": "성취기준 집계는 이 학급의 배포된 평가 과제·현재 제출 답안·확정 채점 기록만 세며, 기간·학생 필터와 무관한 학급 전체 누적입니다.",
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
        starts_at = _date(payload.get("starts_at"), "시작 시간")
        due_at = _date(payload.get("due_at"), "마감 시간")
        if starts_at and due_at and starts_at >= due_at:
            raise IdentityError("마감은 시작 시간 이후여야 합니다.", 400, "INVALID_REQUEST")
        student_id = payload.get("student_id") or None
        if student_id is not None:
            if not isinstance(student_id, str) or not student_id.strip():
                raise IdentityError("학생 ID를 확인해 주세요.", 400, "INVALID_REQUEST")
            student_id = student_id.strip()
            m_snap = self.db.collection("classMemberships").document(
                f"{class_id}__{student_id}").get()
            if not m_snap.exists or (m_snap.to_dict() or {}).get("active") is not True:
                raise IdentityError("담당 학급의 학생만 배정할 수 있습니다.", 403,
                                    "CLASS_ACCESS_DENIED")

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
        assignment_status = "draft" if payload.get("draft") is True else "published"
        assignment_doc = {
            "id": assignment_id,
            "class_id": class_id,
            "problem_id": prob_id,
            "student_id": student_id,
            "starts_at": starts_at,
            "due_at": due_at,
            "allow_late": payload.get("allow_late") is True,
            "status": assignment_status,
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
            "details": {"game_id": game_id, "class_id": class_id,
                        "student_id": student_id, "starts_at": starts_at,
                        "due_at": due_at, "assignment_status": assignment_status},
            "created_at": now,
        })
        batch.commit()
        return {"status": "assigned", "assignment_id": assignment_id,
                "assignment_status": assignment_status,
                "problem_id": prob_id, "class_id": class_id,
                "starts_at": starts_at, "due_at": due_at,
                "student_id": student_id, "assignment_status": "published"}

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
