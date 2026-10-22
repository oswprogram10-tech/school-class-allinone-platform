"""Stage 4 Membership Affiliation & Backward Compatibility Tests.

Verifies:
1. Teacher session/profile returns server-verified school_id, school_name, and membership_status.
2. Unassigned existing teachers are identified as legacy_unassigned without arbitrary school assignment.
3. First-run account setup prioritizes server-verified school name for active members while preserving custom display names for unassigned teachers.
4. Class creation automatically attaches server-verified school_id for active members and rejects forged school_id.
5. Unassigned teachers can create and access classes without school_id.
6. School membership alone NEVER grants access to another teacher's class (co-teacher grants required).
7. Existing classes, teacher credentials, UID, students, and submissions remain 100% intact.
"""
import copy
import unittest
import uuid
from datetime import datetime, timezone

from cloud.account_setup import AccountSetupService, defaults
from cloud.classroom_data import ClassroomDataService
from cloud.identity import IdentityError, IdentityService


# In-Memory Firestore Mock for isolated testing
class MockSnapshot:
    def __init__(self, doc_id, data, exists=True, col_ref=None):
        self.id = doc_id
        self._data = copy.deepcopy(data) if data is not None else None
        self.exists = exists
        self.reference = MockDocRef(col_ref, doc_id) if col_ref else None

    def to_dict(self):
        return copy.deepcopy(self._data) if self._data is not None else None


class MockDocRef:
    def __init__(self, col_ref, doc_id):
        self.col_ref = col_ref
        self.id = doc_id

    def get(self, transaction=None):
        return self.col_ref._get(self.id)

    def set(self, data, merge=False):
        self.col_ref._set(self.id, data, merge=merge)

    def update(self, data):
        self.col_ref._update(self.id, data)

    def delete(self):
        self.col_ref._delete(self.id)


class MockQuery:
    def __init__(self, col_ref, filters=None):
        self.col_ref = col_ref
        self.filters = filters or []

    def where(self, field, op, val):
        q = MockQuery(self.col_ref, list(self.filters))
        q.filters.append((field, op, val))
        return q

    def stream(self):
        for doc_id, data in self.col_ref._docs.items():
            match = True
            for f, op, v in self.filters:
                val = data.get(f)
                if op == "==" and val != v:
                    match = False
                    break
            if match:
                yield MockSnapshot(doc_id, data, True, self.col_ref)


class MockCollection:
    def __init__(self, name, db):
        self.name = name
        self.db = db
        self._docs = {}

    def document(self, doc_id=None):
        if not doc_id:
            doc_id = uuid.uuid4().hex
        return MockDocRef(self, doc_id)

    def _get(self, doc_id):
        if doc_id in self._docs:
            return MockSnapshot(doc_id, self._docs[doc_id], True, self)
        return MockSnapshot(doc_id, None, False, self)

    def _set(self, doc_id, data, merge=False):
        if merge and doc_id in self._docs:
            self._docs[doc_id].update(copy.deepcopy(data))
        else:
            self._docs[doc_id] = copy.deepcopy(data)

    def _update(self, doc_id, data):
        if doc_id not in self._docs:
            raise KeyError(f"Doc {doc_id} not found")
        self._docs[doc_id].update(copy.deepcopy(data))

    def _delete(self, doc_id):
        self._docs.pop(doc_id, None)

    def where(self, field, op, val):
        return MockQuery(self).where(field, op, val)


class MockBatch:
    def __init__(self):
        self.ops = []

    def create(self, ref, data):
        self.ops.append(("set", ref, data))

    def set(self, ref, data):
        self.ops.append(("set", ref, data))

    def update(self, ref, data):
        self.ops.append(("update", ref, data))

    def delete(self, ref):
        self.ops.append(("delete", ref, None))

    def commit(self):
        for op, ref, data in self.ops:
            if op == "set":
                ref.set(data)
            elif op == "update":
                ref.update(data)
            elif op == "delete":
                ref.delete()


class MockDb:
    def __init__(self):
        self._cols = {}

    def collection(self, name):
        if name not in self._cols:
            self._cols[name] = MockCollection(name, self)
        return self._cols[name]

    def batch(self):
        return MockBatch()

    def transaction(self):
        db = self
        class Txn:
            def get(self, ref):
                return ref.get()
            def set(self, ref, data):
                ref.set(data)
            def update(self, ref, data):
                ref.update(data)
            def delete(self, ref):
                ref.delete()
        return Txn()


class MockSettings:
    onboarding_required = False
    teacher_signup_mode = "school_approval"
    mode = "cloud"
    student_qr_login_required = False


class Stage04MembershipCompatibilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._orig_txn = IdentityService._transactional
        IdentityService._transactional = property(lambda self: (lambda fn: fn))

    @classmethod
    def tearDownClass(cls):
        IdentityService._transactional = cls._orig_txn

    def setUp(self):
        import threading
        self.db = MockDb()
        self.settings = MockSettings()
        self.identity = object.__new__(IdentityService)
        self.identity.db = self.db
        self.identity.settings = self.settings
        self.identity.auth = None
        self.identity._attempt_lock = threading.Lock()
        self.identity._attempts = {}

        # Seed School A
        self.db.collection("schools").document("sch_dongma_001").set({
            "school_id": "sch_dongma_001",
            "name": "서울동마중학교",
            "status": "active",
        })

    def test_unassigned_teacher_session_and_profile(self):
        """AT10: Existing legacy teacher without schoolMemberships returns legacy_unassigned."""
        t_id = "teacher_legacy_01"
        uid = "uid_teacher_legacy_01"
        self.db.collection("uidMappings").document(uid).set({
            "app_user_id": t_id,
            "role": "teacher",
            "active": True,
        })
        self.db.collection("teachers").document(t_id).set({
            "uid": uid,
            "name": "김선생",
            "email": "teacher.kim@dongma.ms.kr",
            "active": True,
            # Legacy custom typed school name without official membership
            "school_name": "임의로입력한학교",
            "school_id": None,
        })

        profile = self.identity._teacher_profile(uid)
        self.assertEqual(profile["id"], t_id)
        self.assertEqual(profile["name"], "김선생")
        self.assertIsNone(profile["school_id"])
        self.assertIsNone(profile["school_name"])
        self.assertEqual(profile["membership_status"], "legacy_unassigned")

    def test_legacy_teacher_with_profile_school_id_without_membership_doc_is_unassigned(self):
        """Defect 3 Verification: schoolMemberships is strict single source of truth.
        Even if teachers profile document has legacy school_id, without active schoolMemberships
        document it must be treated as legacy_unassigned with school_id=None."""
        t_id = "teacher_legacy_profile_has_school_id"
        uid = "uid_teacher_legacy_profile_has_school_id"
        self.db.collection("uidMappings").document(uid).set({
            "app_user_id": t_id,
            "role": "teacher",
            "active": True,
        })
        self.db.collection("teachers").document(t_id).set({
            "uid": uid,
            "name": "최선생",
            "email": "teacher.choi@dongma.ms.kr",
            "active": True,
            "school_id": "sch_unverified_legacy_id",
            "school_name": "검증되지않은과거기록",
        })

        profile = self.identity._teacher_profile(uid)
        self.assertEqual(profile["id"], t_id)
        self.assertIsNone(profile["school_id"])
        self.assertIsNone(profile["school_name"])
        self.assertEqual(profile["membership_status"], "legacy_unassigned")

    def test_active_membership_teacher_session_and_profile(self):
        """Server-verified active membership returns authoritative school_id and school_name."""
        t_id = "teacher_active_01"
        uid = "uid_teacher_active_01"
        self.db.collection("uidMappings").document(uid).set({
            "app_user_id": t_id,
            "role": "teacher",
            "active": True,
        })
        self.db.collection("teachers").document(t_id).set({
            "uid": uid,
            "name": "이선생",
            "email": "teacher.lee@dongma.ms.kr",
            "active": True,
        })
        self.db.collection("schoolMemberships").document(t_id).set({
            "schema_version": 1,
            "teacher_id": t_id,
            "uid": uid,
            "school_id": "sch_dongma_001",
            "state": "active",
            "joined_at": "2026-10-22T05:00:00Z",
            "display_name": "이선생",
            "masked_email": "te***@dongma.ms.kr",
            "revision": 1,
        })

        profile = self.identity._teacher_profile(uid)
        self.assertEqual(profile["id"], t_id)
        self.assertEqual(profile["school_id"], "sch_dongma_001")
        self.assertEqual(profile["school_name"], "서울동마중학교")
        self.assertEqual(profile["membership_status"], "active")

    def test_active_membership_with_missing_school_fails_closed(self):
        """An active reference to a missing school must never fall back to a teacher name."""
        t_id = "teacher_active_missing_school"
        uid = "uid_teacher_active_missing_school"
        self.db.collection("uidMappings").document(uid).set({
            "app_user_id": t_id, "role": "teacher", "active": True,
        })
        self.db.collection("teachers").document(t_id).set({
            "uid": uid, "name": "홍교사", "email": "hong@example.invalid",
            "active": True, "school_name": "교사 프로필에 남은 옛 이름",
        })
        self.db.collection("schoolMemberships").document(t_id).set({
            "school_id": "sch_missing_school", "state": "active",
        })

        with self.assertRaises(IdentityError) as ctx:
            self.identity._teacher_profile(uid)
        self.assertEqual(ctx.exception.status, 503)
        self.assertEqual(ctx.exception.code, "SCHOOL_MEMBERSHIP_UNAVAILABLE")

    def test_account_setup_preservation_for_unassigned_vs_active(self):
        """Initial account setup prioritizes server-verified school for active members, preserves custom string for unassigned."""
        # 1. Unassigned teacher
        uid_un = "uid_unassigned"
        tid_un = "teacher_unassigned"
        self.db.collection("uidMappings").document(uid_un).set({"app_user_id": tid_un, "role": "teacher", "active": True})
        self.db.collection("teachers").document(tid_un).set({"uid": uid_un, "name": "박선생", "email": "park@test.kr", "active": True})
        self.db.collection("teacherSetups").document(tid_un).set({
            "document": {**defaults(), "school": "내가직접적은학교", "acknowledged": True},
            "revision": 1,
        })

        actor_un = self.identity._teacher_profile(uid_un)
        setup_service = AccountSetupService(self.identity)
        res_un = setup_service.get(actor_un)
        self.assertEqual(res_un["document"]["school"], "내가직접적은학교")

        # 2. Active teacher
        uid_act = "uid_active"
        tid_act = "teacher_active"
        self.db.collection("uidMappings").document(uid_act).set({"app_user_id": tid_act, "role": "teacher", "active": True})
        self.db.collection("teachers").document(tid_act).set({"uid": uid_act, "name": "최선생", "email": "choi@dongma.ms.kr", "active": True})
        self.db.collection("schoolMemberships").document(tid_act).set({
            "schema_version": 1, "teacher_id": tid_act, "uid": uid_act,
            "school_id": "sch_dongma_001", "state": "active", "revision": 1,
        })
        self.db.collection("teacherSetups").document(tid_act).set({
            "document": {**defaults(), "school": "옛날이름", "acknowledged": True},
            "revision": 1,
        })

        actor_act = self.identity._teacher_profile(uid_act)
        res_act = setup_service.get(actor_act)
        # Authoritative server school name must override '옛날이름'
        self.assertEqual(res_act["document"]["school"], "서울동마중학교")

    def test_class_creation_for_active_member(self):
        """Active member creating a class attaches server-verified school_id and rejects forged school_id."""
        t_id = "teacher_class_active"
        uid = "uid_class_active"
        self.db.collection("uidMappings").document(uid).set({"app_user_id": t_id, "role": "teacher", "active": True})
        self.db.collection("teachers").document(t_id).set({"uid": uid, "name": "강선생", "email": "kang@dongma.ms.kr", "active": True})
        self.db.collection("schoolMemberships").document(t_id).set({
            "schema_version": 1, "teacher_id": t_id, "uid": uid,
            "school_id": "sch_dongma_001", "state": "active", "revision": 1,
        })

        actor = self.identity._teacher_profile(uid)
        classroom_service = ClassroomDataService(self.identity)

        # Normal class creation
        new_class = classroom_service.create_class(actor, {"name": "3학년 1반", "grade": "3", "section": "1"})
        self.assertEqual(new_class["name"], "3학년 1반")
        class_doc = self.db.collection("classes").document(new_class["id"]).get().to_dict()
        self.assertEqual(class_doc["school_id"], "sch_dongma_001")

        # Forged client school_id in body must be rejected
        with self.assertRaises(IdentityError) as ctx:
            classroom_service.create_class(actor, {
                "name": "위조학급",
                "school_id": "sch_forged_other_school",
            })
        self.assertEqual(ctx.exception.code, "INVALID_SCHOOL_ID")

    def test_class_creation_for_unassigned_teacher(self):
        """Unassigned teacher creates class without school_id; attempting to inject school_id is rejected."""
        t_id = "teacher_class_unassigned"
        uid = "uid_class_unassigned"
        self.db.collection("uidMappings").document(uid).set({"app_user_id": t_id, "role": "teacher", "active": True})
        self.db.collection("teachers").document(t_id).set({"uid": uid, "name": "정선생", "email": "jung@test.kr", "active": True})

        actor = self.identity._teacher_profile(uid)
        classroom_service = ClassroomDataService(self.identity)

        # Normal class creation without school_id
        new_class = classroom_service.create_class(actor, {"name": "미소속 학급", "grade": "1", "section": "2"})
        class_doc = self.db.collection("classes").document(new_class["id"]).get().to_dict()
        self.assertNotIn("school_id", class_doc)

        # Unassigned teacher trying to forge a school_id is rejected
        with self.assertRaises(IdentityError) as ctx:
            classroom_service.create_class(actor, {
                "name": "위조학급",
                "school_id": "sch_dongma_001",
            })
        self.assertEqual(ctx.exception.code, "MEMBERSHIP_REQUIRED")

        # Can list class successfully
        classes = classroom_service.list_classes(actor)
        self.assertIn(new_class["id"], [c["id"] for c in classes])

    def test_school_membership_does_not_grant_cross_teacher_class_access(self):
        """AT11: Two teachers in the same school CANNOT access each other's classes without explicit classTeacherGrants."""
        # Teacher A
        t_a = "teacher_a"
        uid_a = "uid_a"
        self.db.collection("uidMappings").document(uid_a).set({"app_user_id": t_a, "role": "teacher", "active": True})
        self.db.collection("teachers").document(t_a).set({"uid": uid_a, "name": "선생A", "email": "a@dongma.ms.kr", "active": True})
        self.db.collection("schoolMemberships").document(t_a).set({
            "schema_version": 1, "teacher_id": t_a, "uid": uid_a, "school_id": "sch_dongma_001", "state": "active", "revision": 1,
        })

        # Teacher B (same school!)
        t_b = "teacher_b"
        uid_b = "uid_b"
        self.db.collection("uidMappings").document(uid_b).set({"app_user_id": t_b, "role": "teacher", "active": True})
        self.db.collection("teachers").document(t_b).set({"uid": uid_b, "name": "선생B", "email": "b@dongma.ms.kr", "active": True})
        self.db.collection("schoolMemberships").document(t_b).set({
            "schema_version": 1, "teacher_id": t_b, "uid": uid_b, "school_id": "sch_dongma_001", "state": "active", "revision": 1,
        })

        # Teacher A creates Class A
        actor_a = self.identity._teacher_profile(uid_a)
        classroom_service = ClassroomDataService(self.identity)
        class_a = classroom_service.create_class(actor_a, {"name": "선생A의 2학년 3반"})

        # Teacher B attempts to access Teacher A's class -> MUST BE DENIED!
        with self.assertRaises(IdentityError) as ctx:
            self.identity.authorize_teacher_class(uid_b, class_a["id"], "read")
        self.assertEqual(ctx.exception.code, "CLASS_ACCESS_DENIED")

        # Now Teacher A explicitly grants Teacher B co-teacher permission
        self.db.collection("classTeacherGrants").document(class_a["id"] + "__" + t_b).set({
            "class_id": class_a["id"],
            "teacher_id": t_b,
            "actions": ["read", "grade"],
            "subjects": [],
            "revoked": False,
        })

        # Now Teacher B can access with granted permissions
        authorized_room = self.identity.authorize_teacher_class(uid_b, class_a["id"], "read")
        self.assertEqual(authorized_room["id"], class_a["id"])

    def test_preservation_of_teacher_credentials_and_existing_classes(self):
        """AT10: Linking existing teacher preserves UID, credentials, and does NOT retroactively mutate existing classes."""
        t_id = "teacher_preservation"
        uid = "uid_preservation"
        self.db.collection("uidMappings").document(uid).set({"app_user_id": t_id, "role": "teacher", "active": True})
        self.db.collection("teachers").document(t_id).set({
            "uid": uid,
            "name": "보존선생",
            "email": "preserve@test.kr",
            "active": True,
            "custom_metadata_field": "do_not_delete",
        })

        # Teacher created class BEFORE school membership
        actor_before = self.identity._teacher_profile(uid)
        classroom_service = ClassroomDataService(self.identity)
        old_class = classroom_service.create_class(actor_before, {"name": "기존 학급"})
        self.assertNotIn("school_id", self.db.collection("classes").document(old_class["id"]).get().to_dict())

        # Now Admin links teacher to School A
        self.db.collection("schoolMemberships").document(t_id).set({
            "schema_version": 1,
            "teacher_id": t_id,
            "uid": uid,
            "school_id": "sch_dongma_001",
            "state": "active",
            "revision": 1,
        })

        # Verify teacher record is 100% preserved
        teacher_after = self.db.collection("teachers").document(t_id).get().to_dict()
        self.assertEqual(teacher_after["uid"], uid)
        self.assertEqual(teacher_after["custom_metadata_field"], "do_not_delete")

        # Verify old class school_id was NOT retroactively modified
        old_class_after = self.db.collection("classes").document(old_class["id"]).get().to_dict()
        self.assertNotIn("school_id", old_class_after)

        # Teacher can still access their existing class
        authorized = self.identity.authorize_teacher_class(uid, old_class["id"], "read")
        self.assertEqual(authorized["id"], old_class["id"])


if __name__ == "__main__":
    unittest.main()
