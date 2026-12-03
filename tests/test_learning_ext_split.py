"""Guards for splitting LearningExtensionsService into topic mixins (plan 4-2).

Every split module ships in both deploy allow-lists, never imports cloud.learning_extensions,
and is inherited by the service; the service keeps every method name it had before the split, and
module-level names that moved stay importable from cloud.learning_extensions as the same objects.
"""
import ast
import importlib
import unittest
from pathlib import Path

from cloud import learning_extensions
from scripts.firebase_deploy import SOURCE_FILES

ROOT = Path(__file__).resolve().parents[1]

SPLIT = (
    ("cloud/learning_ext_worksheet.py", "WorksheetAnnotationsMixin"),
    ("cloud/learning_ext_video.py", "VideoActivitiesMixin"),
    ("cloud/learning_ext_lesson_flow.py", "LessonFlowMixin"),
    ("cloud/learning_ext_schedule.py", "ClassScheduleMixin"),
    ("cloud/learning_ext_compare.py", "AnonymousCompareMixin"),
    ("cloud/learning_ext_courses.py", "CourseCompositionMixin"),
    ("cloud/learning_ext_cardscan.py", "PaperCardScanMixin"),
    ("cloud/learning_ext_help.py", "HelpRequestsMixin"),
)

MOVED_METHODS = {
    "WorksheetAnnotationsMixin": (
        "_worksheet_context", "_annotation_row", "list_worksheet_annotations", "save_worksheet_annotation",
        "delete_worksheet_annotation",
    ),
    "VideoActivitiesMixin": (
        "_video_link", "_video_seconds", "_normalize_video_prompts", "_video_prompts", "_video_class_role",
        "_video_activity", "_video_summary", "_video_responses", "save_video_activity",
        "list_video_activities", "get_video_activity_detail", "save_video_response",
    ),
    "LessonFlowMixin": (
        "_normalize_lesson_flow", "save_lesson_flow", "list_lesson_flow_runs", "_lesson_flow_stale",
        "_lesson_flow_step_key", "_lesson_flow_run_response", "_lesson_flow_launch_room",
        "_lesson_flow_execute", "_run_lesson_flow_step", "run_lesson_flow", "resume_lesson_flow",
    ),
    "ClassScheduleMixin": (
        "_schedule_clock", "_schedule_timestamp", "_schedule_view", "_schedule_day",
        "_schedule_teacher_classes", "_schedule_student_classes", "list_class_schedules",
        "_schedule_academic_fields", "_schedule_timetable_fields", "_schedule_event_fields",
        "_check_schedule_duplicate", "save_class_schedule", "delete_class_schedule",
    ),
    "AnonymousCompareMixin": (
        "_anonymous_display_card", "_anonymous_client_key", "_anonymous_rate", "_anonymous_redact_terms",
        "_anonymous_redact", "_anonymous_display_public_cards", "_anonymous_display_status",
        "_anonymous_display_session_row", "_anonymous_candidates", "get_anonymous_compare",
        "create_anonymous_display", "list_anonymous_displays", "revoke_anonymous_display",
        "public_anonymous_compare",
    ),
    "CourseCompositionMixin": (
        "_course_item_signature", "_course_artifact_key", "_course_artifact_lookup", "_course_item_step",
        "_course_problem", "_normalize_course_item", "_normalize_course_units", "create_course_plan",
        "_course_artifact_ready", "_course_units_snapshot", "_course_publish_window",
        "_course_offering_stored", "publish_course", "update_course_offering", "_offering_view",
        "_student_course_offering", "list_course_offerings", "get_course_offering",
    ),
    "PaperCardScanMixin": (
        "_paper_card_token_hash", "_paper_card_session_doc", "_paper_card_view", "_paper_card_roster",
        "create_paper_card_session", "get_paper_card_session", "resolve_paper_card", "confirm_paper_card",
    ),
    "HelpRequestsMixin": (
        "_help_request_id", "_help_request_key", "_help_request_identity", "_help_request_ref",
        "_help_stored_request_id", "_help_status_label", "_help_context_title", "_help_public",
        "_help_active_memberships", "_help_latest_reflections", "_help_legacy_doc", "_help_student_name",
        "_help_context_for_student", "get_help_requests", "get_my_help_requests",
        "create_student_help_request", "update_help_request_status",
    ),
}

# (name in cloud.learning_extensions, defining module, name there)
MOVED_NAMES = (
    ("WORKSHEET_ANNOTATION_KINDS", "cloud.learning_ext_worksheet", "WORKSHEET_ANNOTATION_KINDS"),
    ("WORKSHEET_VISIBILITIES", "cloud.learning_ext_worksheet", "WORKSHEET_VISIBILITIES"),
    ("WORKSHEET_ANNOTATION_MAX_BODY", "cloud.learning_ext_worksheet", "WORKSHEET_ANNOTATION_MAX_BODY"),
    ("WORKSHEET_ANNOTATION_MAX_PAGE", "cloud.learning_ext_worksheet", "WORKSHEET_ANNOTATION_MAX_PAGE"),
    ("VIDEO_ACTIVITY_MAX_PROMPTS", "cloud.learning_ext_video", "VIDEO_ACTIVITY_MAX_PROMPTS"),
    ("VIDEO_ACTIVITY_MAX_TITLE", "cloud.learning_ext_video", "VIDEO_ACTIVITY_MAX_TITLE"),
    ("VIDEO_ACTIVITY_MAX_PROMPT", "cloud.learning_ext_video", "VIDEO_ACTIVITY_MAX_PROMPT"),
    ("VIDEO_ACTIVITY_MAX_RESPONSE", "cloud.learning_ext_video", "VIDEO_ACTIVITY_MAX_RESPONSE"),
    ("VIDEO_ACTIVITY_MAX_SECONDS", "cloud.learning_ext_video", "VIDEO_ACTIVITY_MAX_SECONDS"),
    ("VIDEO_PROMPT_PREFIX", "cloud.learning_ext_video", "VIDEO_PROMPT_PREFIX"),
    ("VIDEO_NOTICE", "cloud.learning_ext_video", "VIDEO_NOTICE"),
    ("_created_at_sort_key", "cloud.learning_common", "created_at_sort_key"),
    ("SCHEDULE_KINDS", "cloud.learning_ext_schedule", "SCHEDULE_KINDS"),
    ("SCHEDULE_DATED_KINDS", "cloud.learning_ext_schedule", "SCHEDULE_DATED_KINDS"),
    ("SCHEDULE_ALLDAY_KINDS", "cloud.learning_ext_schedule", "SCHEDULE_ALLDAY_KINDS"),
    ("ACADEMIC_TYPES", "cloud.learning_ext_schedule", "ACADEMIC_TYPES"),
    ("SCHEDULE_ACADEMIC_MAX_DAYS", "cloud.learning_ext_schedule", "SCHEDULE_ACADEMIC_MAX_DAYS"),
    ("SCHEDULE_DATE_PATTERN", "cloud.learning_ext_schedule", "SCHEDULE_DATE_PATTERN"),
    ("SCHEDULE_MAX_PERIOD", "cloud.learning_ext_schedule", "SCHEDULE_MAX_PERIOD"),
    ("SCHEDULE_TITLE_LIMIT", "cloud.learning_ext_schedule", "SCHEDULE_TITLE_LIMIT"),
    ("SCHEDULE_NOTE_LIMIT", "cloud.learning_ext_schedule", "SCHEDULE_NOTE_LIMIT"),
    ("SCHEDULE_TIME_PATTERN", "cloud.learning_ext_schedule", "SCHEDULE_TIME_PATTERN"),
    ("ANONYMOUS_DISPLAY_MIN_MINUTES", "cloud.learning_ext_compare", "ANONYMOUS_DISPLAY_MIN_MINUTES"),
    ("ANONYMOUS_DISPLAY_MAX_MINUTES", "cloud.learning_ext_compare", "ANONYMOUS_DISPLAY_MAX_MINUTES"),
    ("ANONYMOUS_DISPLAY_DEFAULT_MINUTES", "cloud.learning_ext_compare", "ANONYMOUS_DISPLAY_DEFAULT_MINUTES"),
    ("ANONYMOUS_DISPLAY_MAX_CARDS", "cloud.learning_ext_compare", "ANONYMOUS_DISPLAY_MAX_CARDS"),
    ("ANONYMOUS_DISPLAY_BODY_LIMIT", "cloud.learning_ext_compare", "ANONYMOUS_DISPLAY_BODY_LIMIT"),
    ("ANONYMOUS_DISPLAY_NOTICE", "cloud.learning_ext_compare", "ANONYMOUS_DISPLAY_NOTICE"),
    ("ANONYMOUS_DISPLAY_EXPIRY_NOTICE", "cloud.learning_ext_compare", "ANONYMOUS_DISPLAY_EXPIRY_NOTICE"),
    ("ANONYMOUS_DISPLAY_WARNINGS", "cloud.learning_ext_compare", "ANONYMOUS_DISPLAY_WARNINGS"),
    ("ANONYMOUS_DISPLAY_MAX_REDACT_TERMS", "cloud.learning_ext_compare", "ANONYMOUS_DISPLAY_MAX_REDACT_TERMS"),
    ("ANONYMOUS_DISPLAY_REDACT_TERM_LIMIT", "cloud.learning_ext_compare", "ANONYMOUS_DISPLAY_REDACT_TERM_LIMIT"),
    ("ANONYMOUS_RATE_WINDOW_SECONDS", "cloud.learning_ext_compare", "ANONYMOUS_RATE_WINDOW_SECONDS"),
    ("ANONYMOUS_RATE_MAX_REQUESTS", "cloud.learning_ext_compare", "ANONYMOUS_RATE_MAX_REQUESTS"),
    ("ANONYMOUS_RATE_FAILURE_WINDOW_SECONDS", "cloud.learning_ext_compare", "ANONYMOUS_RATE_FAILURE_WINDOW_SECONDS"),
    ("ANONYMOUS_RATE_MAX_FAILURES", "cloud.learning_ext_compare", "ANONYMOUS_RATE_MAX_FAILURES"),
    ("COURSE_MAX_UNITS", "cloud.learning_ext_courses", "COURSE_MAX_UNITS"),
    ("COURSE_MAX_SESSIONS_PER_UNIT", "cloud.learning_ext_courses", "COURSE_MAX_SESSIONS_PER_UNIT"),
    ("COURSE_MAX_ITEMS_PER_SESSION", "cloud.learning_ext_courses", "COURSE_MAX_ITEMS_PER_SESSION"),
    ("COURSE_ITEM_KINDS", "cloud.learning_ext_courses", "COURSE_ITEM_KINDS"),
    ("COURSE_PROGRESS_NOTICE", "cloud.learning_ext_courses", "COURSE_PROGRESS_NOTICE"),
    ("PAPER_CARD_MAX_CARDS", "cloud.learning_ext_cardscan", "PAPER_CARD_MAX_CARDS"),
    ("PAPER_CARD_MAX_ANSWER", "cloud.learning_ext_cardscan", "PAPER_CARD_MAX_ANSWER"),
    ("PAPER_CARD_MAX_TITLE", "cloud.learning_ext_cardscan", "PAPER_CARD_MAX_TITLE"),
    ("PAPER_CARD_TOKEN_BYTES", "cloud.learning_ext_cardscan", "PAPER_CARD_TOKEN_BYTES"),
    ("PAPER_CARD_NOTICE", "cloud.learning_ext_cardscan", "PAPER_CARD_NOTICE"),
)

# LearningExtensionsService methods before the split (commit 51b55b56), in class order.
BASE_METHODS = (
    "__init__", "read", "write", "_teacher", "_student", "_teacher_uid", "_require_class_owner",
    "_create_audit", "_encrypt_bytes", "_decrypt_bytes", "_run_contended_transaction",
    "_current_answer_version", "_latest_grade", "_validate_feedback_media", "_decoded_audio_within_cap",
    "_teacher_school", "get_class_grants", "_validate_grant_scope", "_parse_grant_expires",
    "_resolve_grant_teacher", "save_class_grant", "get_my_class_invites", "respond_class_invite",
    "get_lesson_preflight", "class_signin_link", "open_lesson", "close_lesson", "get_offline_key",
    "get_memberships", "_schedule_clock", "_schedule_timestamp", "_schedule_view", "_schedule_day",
    "_schedule_teacher_classes", "_schedule_student_classes", "list_class_schedules",
    "_schedule_academic_fields", "_schedule_timetable_fields", "_schedule_event_fields",
    "_check_schedule_duplicate", "save_class_schedule", "delete_class_schedule", "get_archived_classes",
    "get_teacher_readiness", "archive_class", "get_audit_logs", "archive_library", "create_privacy_request",
    "get_privacy_requests", "review_privacy_request", "get_compare", "_anonymous_display_card",
    "_anonymous_client_key", "_anonymous_rate", "_anonymous_redact_terms", "_anonymous_redact",
    "_anonymous_display_public_cards", "_anonymous_display_status", "_anonymous_display_session_row",
    "_anonymous_candidates", "get_anonymous_compare", "create_anonymous_display", "list_anonymous_displays",
    "revoke_anonymous_display", "public_anonymous_compare", "save_common_feedback", "_question_config",
    "choice_options", "choice_selection", "response_snapshot", "choice_summary",
    "_validate_statistics_range", "_statistics_active_members", "_finalize_statistics_group",
    "get_statistics", "_read_problem_attachment", "_write_problem_attachment",
    "_snapshot_problem_attachments", "_copy_shared_attachments_to_problem", "list_my_problem_shares",
    "list_problem_shares", "get_problem_share", "_publish_author_metadata", "_share_problem_ids",
    "_share_tags", "_problem_share_record", "_discard_share_snapshot_attachments", "publish_problem_share",
    "withdraw_problem_share", "_owned_problem", "qti_export_info", "export_qti3_package",
    "export_problem_package", "preview_problem_package", "_share_attachment_groups",
    "import_problem_package", "record_scaffold_view", "_video_link", "_video_seconds",
    "_normalize_video_prompts", "_video_prompts", "_video_class_role", "_video_activity", "_video_summary",
    "_video_responses", "save_video_activity", "list_video_activities", "get_video_activity_detail",
    "save_video_response", "_worksheet_context", "_annotation_row", "list_worksheet_annotations",
    "save_worksheet_annotation", "delete_worksheet_annotation", "_paper_card_token_hash",
    "_paper_card_session_doc", "_paper_card_view", "_paper_card_roster", "create_paper_card_session",
    "get_paper_card_session", "resolve_paper_card", "confirm_paper_card", "_lesson_template_access",
    "_lesson_template_editors", "_lesson_template_snapshot", "list_lesson_templates", "get_lesson_template",
    "lesson_template_materials", "_units_from_sessions", "clone_lesson_template", "share_lesson_template",
    "save_lesson_template", "list_lesson_template_revisions", "restore_lesson_template",
    "_normalize_lesson_flow", "save_lesson_flow", "list_lesson_flow_runs", "_lesson_flow_stale",
    "_lesson_flow_step_key", "_lesson_flow_run_response", "_lesson_flow_launch_room", "_lesson_flow_execute",
    "_run_lesson_flow_step", "run_lesson_flow", "resume_lesson_flow", "_course_item_signature",
    "_course_artifact_key", "_course_artifact_lookup", "_course_item_step", "_course_problem",
    "_normalize_course_item", "_normalize_course_units", "create_course_plan", "_course_artifact_ready",
    "_course_units_snapshot", "_course_publish_window", "_course_offering_stored", "publish_course",
    "update_course_offering", "_offering_view", "_student_course_offering", "list_course_offerings",
    "get_course_offering", "get_rubric_templates", "get_reflections_summary", "_help_request_id",
    "_help_request_key", "_help_request_identity", "_help_request_ref", "_help_stored_request_id",
    "_help_status_label", "_help_context_title", "_help_public", "_help_active_memberships",
    "_help_latest_reflections", "_help_legacy_doc", "_help_student_name", "_help_context_for_student",
    "get_help_requests", "get_my_help_requests", "create_student_help_request", "update_help_request_status",
    "_analysis_today_candidates", "_analysis_own_standards", "_analysis_roster",
    "_analysis_student_evidence_row", "_analysis_standards_progress", "get_learning_analysis",
    "assign_remedial_task", "log_game_event", "assign_game_reflection", "get_ai_promise",
    "get_ai_promise_status", "save_ai_promise", "acknowledge_ai_promise", "save_support_profile",
    "_support_profile_stored", "get_support_profile", "save_voice_feedback", "get_voice_feedback",
)


def mixin_class(path, name):
    module = importlib.import_module(path[:-3].replace("/", "."))
    return getattr(module, name)


class LearningExtensionsSplitTests(unittest.TestCase):
    def test_split_modules_are_deploy_listed(self):
        docker_rules = (ROOT / ".dockerignore").read_text(encoding="utf-8-sig").splitlines()
        for path, _ in SPLIT:
            with self.subTest(path=path):
                self.assertTrue((ROOT / path).is_file())
                self.assertIn("!" + path, docker_rules)
                self.assertIn(path, SOURCE_FILES)

    def test_split_modules_do_not_import_learning_extensions(self):
        for path, _ in SPLIT:
            with self.subTest(path=path):
                tree = ast.parse((ROOT / path).read_text(encoding="utf-8"))
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        modules = [alias.name for alias in node.names]
                    elif isinstance(node, ast.ImportFrom):
                        modules = [node.module or ""] + [alias.name for alias in node.names]
                    else:
                        continue
                    for module in modules:
                        self.assertNotEqual(module.split(".")[-1], "learning_extensions", path)

    def test_service_inherits_every_mixin(self):
        mro = learning_extensions.LearningExtensionsService.__mro__
        positions = []
        for path, name in SPLIT:
            mixin = mixin_class(path, name)
            self.assertIn(mixin, mro)
            positions.append(mro.index(mixin))
        self.assertEqual(positions, sorted(positions))

    def test_service_methods_keep_their_names(self):
        self.assertEqual(len(BASE_METHODS), 200)
        service = learning_extensions.LearningExtensionsService
        for name in BASE_METHODS:
            self.assertTrue(callable(getattr(service, name, None)), name)

    def test_moved_methods_live_in_their_mixin(self):
        service = learning_extensions.LearningExtensionsService
        for path, name in SPLIT:
            mixin = mixin_class(path, name)
            for method in MOVED_METHODS[name]:
                with self.subTest(mixin=name, method=method):
                    self.assertNotIn(method, vars(service))
                    self.assertIn(method, vars(mixin))

    def test_moved_names_are_still_exported(self):
        for name, module, original in MOVED_NAMES:
            with self.subTest(name=name):
                home = importlib.import_module(module)
                self.assertIs(getattr(learning_extensions, name), getattr(home, original))


if __name__ == "__main__":
    unittest.main()
