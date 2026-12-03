"""Shared guard/audit mixins of the online services (cloud/service_guards.py).

Seven services carried identical copies of the same permission guards and the
audit-log writer. The copies now live in cloud/service_guards.py as mixins.
These checks pin which service gets which mixin, which methods stay in the
service because their bodies differ, that no service picks up a method it did
not have before, and that the guards still raise the same errors. Synthetic
data only.
"""
import ast
import inspect
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
TESTS_DIR = ROOT / "tests"
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from cloud import service_guards
from cloud.ai_tutoring import StudentAiTutoringService
from cloud.class_focus_mode import ClassFocusModeService
from cloud.class_point_store import ClassPointStoreService
from cloud.class_showcase import ClassShowcaseService
from cloud.identity import IdentityError
from cloud.interactive_materials import InteractiveMaterialsService
from cloud.seating_chart import SeatingChartService
from cloud.wellbeing import WellbeingService
from test_firebase_learning_extensions import MockFirestore, MockIdentityService


# service class -> (mixin name, methods resolved from service_guards,
#                   methods kept in the service module because their bodies differ)
SERVICES = {
    StudentAiTutoringService: (
        "TeacherStudentGuardMixin",
        {"_audit", "_teacher_id", "_teacher_uid", "_require_teacher_class", "_require_student_class"},
        set(),
    ),
    InteractiveMaterialsService: (
        "TeacherStudentGuardMixin",
        {"_audit", "_teacher_id", "_teacher_uid", "_require_teacher_class", "_require_student_class"},
        set(),
    ),
    ClassFocusModeService: (
        "TeacherStudentGuardMixin",
        {"_audit", "_teacher_id", "_teacher_uid", "_require_student_class"},
        {"_require_teacher_class"},
    ),
    ClassShowcaseService: (
        "TeacherStudentGuardMixin",
        {"_audit", "_teacher_id", "_teacher_uid", "_require_student_class"},
        {"_require_teacher_class"},
    ),
    ClassPointStoreService: (
        "ClassRosterGuardMixin",
        {"_audit", "_student_class", "_member_ok", "_teacher_uid", "_teacher_class", "_class_name"},
        set(),
    ),
    SeatingChartService: (
        "ClassRosterGuardMixin",
        {"_audit", "_student_class", "_member_ok", "_teacher_uid", "_teacher_class", "_class_name"},
        set(),
    ),
    WellbeingService: (
        "ClassMemberGuardMixin",
        {"_audit", "_student_class", "_member_ok"},
        {"_teacher_uid"},
    ),
}

# Every name any mixin in the service's MRO defines. Each was already a method of
# that service before the move, so the service gains nothing new.
MIXIN_NAMES = {
    StudentAiTutoringService: {"_audit", "_teacher_id", "_teacher_uid", "_require_teacher_class", "_require_student_class"},
    InteractiveMaterialsService: {"_audit", "_teacher_id", "_teacher_uid", "_require_teacher_class", "_require_student_class"},
    ClassFocusModeService: {"_audit", "_teacher_id", "_teacher_uid", "_require_teacher_class", "_require_student_class"},
    ClassShowcaseService: {"_audit", "_teacher_id", "_teacher_uid", "_require_teacher_class", "_require_student_class"},
    ClassPointStoreService: {"_audit", "_student_class", "_member_ok", "_teacher_uid", "_teacher_class", "_class_name"},
    SeatingChartService: {"_audit", "_student_class", "_member_ok", "_teacher_uid", "_teacher_class", "_class_name"},
    WellbeingService: {"_audit", "_student_class", "_member_ok"},
}

SERVICE_MODULES = {
    "ai_tutoring", "class_focus_mode", "class_showcase", "interactive_materials",
    "class_point_store", "seating_chart", "wellbeing",
}


def mixin_names(cls):
    names = set()
    for base in cls.__mro__[1:]:
        if base.__module__ == "cloud.service_guards":
            names |= {k for k, v in vars(base).items() if inspect.isfunction(v)}
    return names


class MixinLayoutTests(unittest.TestCase):
    def test_each_service_inherits_its_mixin(self):
        for cls, (mixin, _, _) in SERVICES.items():
            with self.subTest(service=cls.__name__):
                self.assertTrue(issubclass(cls, getattr(service_guards, mixin)))

    def test_moved_methods_resolve_to_service_guards(self):
        for cls, (_, moved, _) in SERVICES.items():
            for name in sorted(moved):
                with self.subTest(service=cls.__name__, method=name):
                    self.assertNotIn(name, vars(cls))
                    self.assertEqual(inspect.getattr_static(cls, name).__module__, "cloud.service_guards")

    def test_differing_methods_stay_in_the_service_module(self):
        for cls, (_, _, kept) in SERVICES.items():
            for name in sorted(kept):
                with self.subTest(service=cls.__name__, method=name):
                    self.assertIn(name, vars(cls))
                    self.assertEqual(inspect.getattr_static(cls, name).__module__, cls.__module__)

    def test_kept_defaults_are_unchanged(self):
        def default(cls):
            return inspect.signature(cls._require_teacher_class).parameters["action"].default
        self.assertEqual(default(ClassFocusModeService), "publish")
        self.assertEqual(default(ClassShowcaseService), "read")
        self.assertEqual(default(StudentAiTutoringService), "assign")
        self.assertEqual(default(InteractiveMaterialsService), "assign")

    def test_services_gain_no_method_they_did_not_have(self):
        for cls, expected in MIXIN_NAMES.items():
            with self.subTest(service=cls.__name__):
                self.assertEqual(mixin_names(cls), expected)
        for name in ("_teacher_class", "_class_name", "_teacher_id", "_require_teacher_class", "_require_student_class"):
            self.assertFalse(hasattr(WellbeingService, name), name)

    def test_mixins_have_no_init_and_module_has_no_all(self):
        for name in ("ServiceAuditMixin", "TeacherStudentGuardMixin", "ClassMemberGuardMixin", "ClassRosterGuardMixin"):
            self.assertNotIn("__init__", vars(getattr(service_guards, name)), name)
        self.assertFalse(hasattr(service_guards, "__all__"))

    def test_service_guards_imports_no_service_module(self):
        tree = ast.parse((ROOT / "cloud" / "service_guards.py").read_text(encoding="utf-8"))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported |= {alias.name.split(".")[-1] for alias in node.names}
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    imported.add(node.module.split(".")[-1])
                imported |= {alias.name for alias in node.names}
        self.assertEqual(imported & SERVICE_MODULES, set())

    def test_new_module_is_in_both_deploy_allow_lists(self):
        from scripts.firebase_deploy import SOURCE_FILES
        self.assertIn("cloud/service_guards.py", SOURCE_FILES)
        rules = (ROOT / ".dockerignore").read_text(encoding="utf-8-sig").splitlines()
        self.assertIn("!cloud/service_guards.py", rules)


class GuardBehaviourTests(unittest.TestCase):
    def setUp(self):
        self.db = MockFirestore()
        self.identity = MockIdentityService(self.db)
        put = lambda col, doc, data: self.db.collection(col).document(doc).set(data)
        put("teachers", "t1", {"uid": "uid_t1", "name": "교사", "email": "t@example.test", "active": True})
        put("classes", "class_a", {"id": "class_a", "name": "가반", "owner_id": "t1", "active": True, "status": "active"})
        put("classes", "class_b", {"id": "class_b", "name": "나반", "owner_id": "t1", "active": True, "status": "active"})
        put("students", "s1", {"id": "s1", "name": "학생", "active": True})
        put("classMemberships", "class_a__s1", {"class_id": "class_a", "student_id": "s1", "active": True})
        self.teacher = {"id": "t1", "role": "teacher"}
        self.student = {"id": "s1", "role": "student"}

    def assertIdentityError(self, call, message, status, code):
        with self.assertRaises(IdentityError) as ctx:
            call()
        self.assertEqual((str(ctx.exception), ctx.exception.status, ctx.exception.code), (message, status, code))

    def test_require_teacher_class_refuses_non_teacher(self):
        for cls in (StudentAiTutoringService, InteractiveMaterialsService, ClassFocusModeService, ClassShowcaseService):
            with self.subTest(service=cls.__name__):
                service = cls(self.identity)
                self.assertIdentityError(lambda: service._require_teacher_class(self.student, "class_a"),
                                         "교사 권한이 필요합니다.", 403, "TEACHER_REQUIRED")
                self.assertEqual(service._require_teacher_class(self.teacher, "class_a"), "class_a")

    def test_require_student_class_refuses_non_student(self):
        for cls in (StudentAiTutoringService, InteractiveMaterialsService, ClassFocusModeService, ClassShowcaseService):
            with self.subTest(service=cls.__name__):
                service = cls(self.identity)
                self.assertIdentityError(lambda: service._require_student_class(self.teacher, "class_a"),
                                         "학생 권한이 필요합니다.", 403, "STUDENT_REQUIRED")
                self.assertEqual(service._require_student_class(self.student, "class_a"), "class_a")

    def test_student_class_refuses_non_student_and_other_class(self):
        for cls in (ClassPointStoreService, SeatingChartService, WellbeingService):
            with self.subTest(service=cls.__name__):
                service = cls(self.identity)
                self.assertIdentityError(lambda: service._student_class(self.teacher, "class_a"),
                                         "학생 권한이 필요합니다.", 403, "CLASS_ACCESS_DENIED")
                # The other-class refusal comes from MockIdentityService.authorize_student_class.
                self.assertIdentityError(lambda: service._student_class(self.student, "class_b"),
                                         "학급 접근 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")
                self.assertEqual(service._student_class(self.student, "class_a"), "class_a")
                self.assertTrue(service._member_ok("class_a", "s1"))
                self.assertFalse(service._member_ok("class_b", "s1"))

    def test_roster_teacher_guard_keeps_class_access_denied(self):
        for cls in (ClassPointStoreService, SeatingChartService):
            with self.subTest(service=cls.__name__):
                service = cls(self.identity)
                self.assertIdentityError(lambda: service._teacher_class(self.student, "class_a"),
                                         "교사 권한이 필요합니다.", 403, "CLASS_ACCESS_DENIED")
                self.assertIdentityError(lambda: service._teacher_uid({"id": "ghost", "role": "teacher"}),
                                         "활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")
                class_id, room = service._teacher_class(self.teacher, "class_a")
                self.assertEqual((class_id, room["name"]), ("class_a", "가반"))
                self.assertEqual(service._class_name("class_a"), "가반")
                self.assertEqual(service._class_name("missing"), "")

    def test_audit_document_shape_is_unchanged(self):
        for cls in SERVICES:
            with self.subTest(service=cls.__name__):
                db = MockFirestore()
                service = cls(MockIdentityService(db))
                service._audit("t1", "synthetic_action", "class", "class_a", {"k": 1})
                service._audit("t1", "synthetic_action", "class", "class_a")
                rows = [snap.to_dict() for snap in db.collection("auditLogs").stream()]
                self.assertEqual(len(rows), 2)
                for row in rows:
                    self.assertEqual(set(row), {"actor_id", "action", "target_type", "target_id", "details", "created_at"})
                self.assertEqual(sorted(str(row["details"]) for row in rows), ["{'k': 1}", "{}"])


if __name__ == "__main__":
    unittest.main()
