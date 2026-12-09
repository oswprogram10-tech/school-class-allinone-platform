"""B20 class external lesson link tests with synthetic in-memory data."""
import copy
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

from cloud import backup_scope
from cloud.backup_service import RESTORE_COLLECTIONS
from cloud.external_links import (
    CLASS_LINKS,
    LINK_TOMBSTONES,
    SCHOOL_HOSTS,
    ExternalLinkService,
    _school_host_key,
    normalize_host,
    parse_https_url,
)
from cloud.identity import IdentityError, IdentityService


class Snapshot:
    def __init__(self, doc_id, data, exists, collection):
        self.id = doc_id
        self._data = copy.deepcopy(data)
        self.exists = exists
        self._collection = collection

    def to_dict(self):
        return copy.deepcopy(self._data) if self._data is not None else None


class Document:
    def __init__(self, collection, doc_id):
        self.collection = collection
        self.id = doc_id

    def get(self):
        data = self.collection._docs.get(self.id)
        return Snapshot(self.id, data, data is not None, self.collection)

    def set(self, data):
        self.collection._docs[self.id] = copy.deepcopy(data)

    def create(self, data):
        if self.id in self.collection._docs:
            raise AssertionError("create must not overwrite")
        self.set(data)

    def update(self, data):
        if self.id not in self.collection._docs:
            raise AssertionError("update on missing document")
        self.collection._docs[self.id].update(copy.deepcopy(data))

    def delete(self):
        self.collection._docs.pop(self.id, None)


class Query:
    def __init__(self, collection, filters=None, max_results=None):
        self.collection = collection
        self.filters = filters or []
        self.max_results = max_results

    def where(self, field, op, value):
        return Query(self.collection, self.filters + [(field, op, value)], self.max_results)

    def limit(self, count):
        return Query(self.collection, self.filters, count)

    def stream(self):
        rows = []
        for doc_id, data in list(self.collection._docs.items()):
            if all(data.get(field) == value for field, _op, value in self.filters):
                rows.append(Snapshot(doc_id, data, True, self.collection))
        if self.max_results is not None:
            rows = rows[:self.max_results]
        return iter(rows)


class Collection:
    def __init__(self, db, name):
        self.db = db
        self.name = name

    @property
    def _docs(self):
        return self.db._data.setdefault(self.name, {})

    def document(self, doc_id=None):
        return Document(self, doc_id or uuid.uuid4().hex)

    def where(self, field, op, value):
        return Query(self, [(field, op, value)])

    def stream(self):
        return Query(self).stream()


class Db:
    def __init__(self):
        self._data = {}

    def collection(self, name):
        return Collection(self, name)


class FakeIdentity:
    def __init__(self):
        self.db = Db()
        self.settings = SimpleNamespace(mode="emulator")
        self.teacher_grants = {}
        self.student_classes = {}

    def authorize_teacher_class(self, uid, class_id, action="read", subject=None, roster=False):
        if action not in self.teacher_grants.get((uid, class_id), set()):
            raise IdentityError("학급 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")
        snapshot = self.db.collection("classes").document(class_id).get()
        if not snapshot.exists:
            raise IdentityError("학급을 찾을 수 없습니다.", 403, "CLASS_ACCESS_DENIED")
        return snapshot.to_dict()

    def authorize_student_class(self, student_id, class_id):
        if class_id not in self.student_classes.get(student_id, set()):
            raise IdentityError("학급 구성원이 아닙니다.", 403, "CLASS_ACCESS_DENIED")
        return {"id": student_id}


NOW = datetime(2026, 10, 28, 9, 0, tzinfo=timezone.utc)


def teacher(uid="t1", school="school-a", name="김교사"):
    return {"id": uid, "role": "teacher", "name": name, "school_id": school,
            "membership_status": "active"}


def student(uid="s1"):
    return {"id": uid, "role": "student", "name": "이학생"}


def admin(uid="a1", school="school-a"):
    return {"id": uid, "role": "school_admin", "name": "박관리", "school_id": school}


class Base(unittest.TestCase):
    def setUp(self):
        self.identity = FakeIdentity()
        self.service = ExternalLinkService(self.identity)
        self.db = self.identity.db
        self._seed()

    def _seed(self):
        self.db.collection("schools").document("school-a").set(
            {"name": "가 학교", "status": "active"})
        self.db.collection("schools").document("school-b").set(
            {"name": "나 학교", "status": "active"})
        self.db.collection("schoolAdminMemberships").document("a1").set(
            {"school_id": "school-a", "state": "active", "display_name": "박관리"})
        self.db.collection("schoolAdminMemberships").document("a2").set(
            {"school_id": "school-b", "state": "active", "display_name": "최관리"})
        self.db.collection("classes").document("c1").set(
            {"id": "c1", "owner_id": "t1", "active": True, "school_id": "school-a"})
        self.db.collection("classes").document("c2").set(
            {"id": "c2", "owner_id": "t2", "active": True, "school_id": "school-b"})
        self.db.collection("classes").document("c3").set(
            {"id": "c3", "owner_id": "t2", "active": True, "school_id": "school-a"})
        # Teacher app IDs (t1, t2) differ from their Firebase UIDs, as in production:
        # the class gate is keyed by UID, never by the app ID on the session actor.
        self.db.collection("teachers").document("t1").set(
            {"uid": "uid-t1", "name": "김교사", "email": "t1@example.test", "active": True})
        self.db.collection("teachers").document("t2").set(
            {"uid": "uid-t2", "name": "이교사", "email": "t2@example.test", "active": True})
        self.identity.teacher_grants[("uid-t1", "c1")] = {"assign", "read"}
        self.identity.teacher_grants[("uid-t2", "c2")] = {"assign", "read"}
        self.identity.teacher_grants[("uid-t2", "c3")] = {"assign", "read"}
        self.identity.student_classes["s1"] = {"c1"}
        self.identity.student_classes["s2"] = {"c2"}

    def approve_host(self, host="classroom.google.com", school="school-a", admin_id="a1"):
        requested = self.service.request_host(
            teacher("t1" if school == "school-a" else "t2", school),
            {"class_id": "c1" if school == "school-a" else "c2", "host": host,
             "purpose": "수업 자료와 화상 수업 링크 안내"})
        self.service.admin_decide(admin(admin_id, school),
                                  {"host_id": self._host_id(school, host), "decision": "approve"})
        return requested

    @staticmethod
    def _host_id(school_id, host):
        from cloud.external_links import _host_id
        return _host_id(school_id, host)


class ValidationTests(unittest.TestCase):
    def test_exact_host_normalisation(self):
        self.assertEqual(normalize_host(" Classroom.Google.COM. "), "classroom.google.com")
        self.assertEqual(normalize_host("한글.example.com"), "xn--bj0bj06e.example.com")

    def test_rejects_unsafe_hosts_and_urls(self):
        for host in ("localhost", "*.example.com", "192.168.0.1", "10.0.0.5",
                     "printer.local", "single-label", "user@example.com"):
            with self.assertRaises(IdentityError, msg=host):
                normalize_host(host)
        for url in ("http://example.com/a", "https://user:pass@example.com/",
                    "https://localhost/", "https://127.0.0.1/", "https://10.1.2.3/",
                    "https://example.com:8443/", "https://[::1]/",
                    "https://example.com\\@evil.test/"):
            with self.assertRaises(IdentityError, msg=url):
                parse_https_url(url)
        url, host = parse_https_url("https://example.com:443/lesson?token=abc")
        self.assertEqual(host, "example.com")
        self.assertIn("token=abc", url)


class Flows(Base):
    def _create_link(self, *, title="과학 탐구", url="https://classroom.google.com/c/abc",
                     notice="선생님이 안내한 과학 탐구 사이트입니다.", days=1):
        return self.service.create_link(teacher(), {
            "class_id": "c1", "title": title, "url": url, "notice": notice,
            "expires_in_days": days})

    def test_teacher_cannot_publish_unapproved_or_cross_school_host(self):
        with self.assertRaises(IdentityError) as error:
            self._create_link()
        self.assertEqual(error.exception.code, "EXTERNAL_HOST_NOT_APPROVED")
        # A host approved for another school is not visible to school A.
        self.approve_host(host="classroom.google.com", school="school-b", admin_id="a2")
        with self.assertRaises(IdentityError):
            self._create_link()

    def test_teacher_create_requires_class_authority_and_school(self):
        with self.assertRaises(IdentityError):
            self.service.create_link(teacher("t2"), {
                "class_id": "c1", "title": "제목", "url": "https://classroom.google.com/c/abc",
                "notice": "안내문입니다.", "expires_in_days": 1})
        legacy = teacher()
        legacy["membership_status"] = "legacy_unassigned"
        legacy["school_id"] = None
        with self.assertRaises(IdentityError) as error:
            self.service.teacher_state(legacy, "c1")
        self.assertEqual(error.exception.code, "SCHOOL_MEMBERSHIP_REQUIRED")

    def test_link_requires_full_fields_and_bounded_expiry(self):
        self.approve_host()
        for days in (0, 366):
            with self.assertRaises(IdentityError):
                self._create_link(days=days)
        self.assertEqual(self._create_link(days=365)["host"], "classroom.google.com")
        with self.assertRaises(IdentityError):
            self._create_link(notice="짧음")
        with self.assertRaises(IdentityError):
            self._create_link(title="")
        with self.assertRaises(IdentityError):
            self._create_link(url="http://classroom.google.com/c/abc")

    def test_student_list_hides_url_and_open_is_audited_without_url(self):
        self.approve_host()
        link = self._create_link()
        listed = self.service.student_links(student(), "c1")
        self.assertEqual(len(listed["links"]), 1)
        self.assertNotIn("url", listed["links"][0])
        self.assertNotIn("token", str(listed))
        opened = self.service.open_link(student(), {"class_id": "c1", "link_id": link["id"]})
        self.assertTrue(opened["url"].startswith("https://classroom.google.com/"))
        audits = list(self.db.collection("auditLogs").stream())
        serialized = str([snapshot.to_dict() for snapshot in audits])
        self.assertIn("external_link.open", serialized)
        self.assertNotIn("classroom.google.com/c/abc", serialized)
        self.assertNotIn("token=", serialized)

    def test_other_class_student_is_denied(self):
        self.approve_host()
        link = self._create_link()
        self.identity.student_classes["s2"] = {"c2"}
        with self.assertRaises(IdentityError):
            self.service.student_links(student("s2"), "c1")
        with self.assertRaises(IdentityError):
            self.service.open_link(student("s2"), {"class_id": "c1", "link_id": link["id"]})

    def test_expired_link_is_blocked_purged_and_tombstoned(self):
        self.approve_host()
        # Create and validate under the same injected clock so the fixed NOW is
        # the reference for both expiry computation and expiry checks.
        with patch("cloud.external_links._now", return_value=NOW):
            link = self._create_link(days=1)
        later = NOW + timedelta(days=2)
        with patch("cloud.external_links._now", return_value=later):
            listed = self.service.student_links(student(), "c1")
            self.assertEqual(listed["links"], [])
            with self.assertRaises(IdentityError) as error:
                self.service.open_link(student(), {"class_id": "c1", "link_id": link["id"]})
            self.assertEqual(error.exception.code, "LINK_UNAVAILABLE")
        self.assertNotIn(link["id"], self.db.collection(CLASS_LINKS)._docs)
        tombstone = self.db.collection(LINK_TOMBSTONES).document(link["id"]).get().to_dict()
        self.assertEqual(tombstone["reason"], "expired")
        self.assertNotIn("url", tombstone)
        self.assertNotIn("title", tombstone)

    def test_teacher_revoke_removes_url_immediately(self):
        self.approve_host()
        link = self._create_link()
        self.service.revoke_link(teacher(), {"class_id": "c1", "link_id": link["id"],
                                             "reason": "수업 종료"})
        self.assertNotIn(link["id"], self.db.collection(CLASS_LINKS)._docs)
        with self.assertRaises(IdentityError):
            self.service.open_link(student(), {"class_id": "c1", "link_id": link["id"]})

    def test_update_cannot_switch_to_unapproved_host(self):
        self.approve_host()
        link = self._create_link()
        with self.assertRaises(IdentityError):
            self.service.update_link(teacher(), {
                "class_id": "c1", "link_id": link["id"], "title": "수정",
                "url": "https://evil.example.org/x", "notice": "수정된 안내문입니다.",
                "expires_in_days": 1})

    def test_teacher_cannot_revive_expired_link_by_editing(self):
        self.approve_host()
        with patch("cloud.external_links._now", return_value=NOW):
            link = self._create_link(days=1)
        later = NOW + timedelta(days=2)
        with patch("cloud.external_links._now", return_value=later):
            with self.assertRaises(IdentityError) as error:
                self.service.update_link(teacher(), {
                    "class_id": "c1", "link_id": link["id"], "title": "연장",
                    "url": "https://classroom.google.com/c/abc",
                    "notice": "연장된 안내문입니다.", "expires_in_days": 30})
            self.assertEqual(error.exception.code, "LINK_UNAVAILABLE")
        self.assertNotIn(link["id"], self.db.collection(CLASS_LINKS)._docs)

    def test_school_wide_approval_does_not_auto_publish_links(self):
        self.approve_host()
        self.assertEqual(self.service.teacher_state(teacher(), "c1")["links"], [])
        other = self.service.create_link(teacher("t2"), {
            "class_id": "c3", "title": "같은 학교 다른 학급",
            "url": "https://classroom.google.com/c/other",
            "notice": "같은 학교 승인 호스트를 씁니다.", "expires_in_days": 1})
        self.assertEqual(other["host"], "classroom.google.com")

    def test_teacher_state_includes_url_for_managers_only(self):
        self.approve_host()
        link = self._create_link()
        state = self.service.teacher_state(teacher(), "c1")
        self.assertEqual(state["links"][0]["url"], link["url"])

    def test_expiry_boundary_blocks_and_purges_exactly_at_expiry(self):
        self.approve_host()
        expires = NOW + timedelta(hours=1)
        with patch("cloud.external_links._now", return_value=NOW):
            link = self.service.create_link(teacher(), {
                "class_id": "c1", "title": "경계 시각", "url": "https://classroom.google.com/c/boundary",
                "notice": "만료 경계 시각을 확인하는 링크입니다.", "expires_at": expires.isoformat()})
        with patch("cloud.external_links._now", return_value=expires - timedelta(microseconds=1)):
            self.assertEqual(len(self.service.student_links(student(), "c1")["links"]), 1)
            opened = self.service.open_link(student(), {"class_id": "c1", "link_id": link["id"]})
            self.assertIn("/c/boundary", opened["url"])
        with patch("cloud.external_links._now", return_value=expires):
            self.assertEqual(self.service.student_links(student(), "c1")["links"], [])
            with self.assertRaises(IdentityError) as error:
                self.service.open_link(student(), {"class_id": "c1", "link_id": link["id"]})
            self.assertEqual(error.exception.code, "LINK_UNAVAILABLE")
        self.assertNotIn(link["id"], self.db.collection(CLASS_LINKS)._docs)
        tombstone = self.db.collection(LINK_TOMBSTONES).document(link["id"]).get().to_dict()
        self.assertEqual(tombstone["reason"], "expired")
        self.assertNotIn("url", tombstone)

    def test_extension_uses_the_same_clock_and_moves_the_boundary(self):
        self.approve_host()
        with patch("cloud.external_links._now", return_value=NOW):
            link = self._create_link(days=1)
        self.assertEqual(link["expires_at"].replace("Z", "+00:00"),
                         (NOW + timedelta(days=1)).isoformat())
        mid = NOW + timedelta(hours=12)
        with patch("cloud.external_links._now", return_value=mid):
            updated = self.service.update_link(teacher(), {
                "class_id": "c1", "link_id": link["id"], "title": "연장된 탐구",
                "url": "https://classroom.google.com/c/abc",
                "notice": "만료 전에 연장한 합성 안내문입니다.", "expires_in_days": 30})
            self.assertEqual(updated["expires_at"].replace("Z", "+00:00"),
                             (mid + timedelta(days=30)).isoformat())
        # The original boundary has passed, but the extended link is still open.
        with patch("cloud.external_links._now", return_value=NOW + timedelta(days=2)):
            self.assertEqual(len(self.service.student_links(student(), "c1")["links"]), 1)
            self.service.open_link(student(), {"class_id": "c1", "link_id": link["id"]})
        # The extension itself cannot exceed 365 days from the controlling clock.
        with patch("cloud.external_links._now", return_value=mid):
            with self.assertRaises(IdentityError):
                self.service.update_link(teacher(), {
                    "class_id": "c1", "link_id": link["id"], "title": "너무 긴 연장",
                    "url": "https://classroom.google.com/c/abc",
                    "notice": "최대 기간을 넘기는 합성 안내문입니다.", "expires_in_days": 366})
        with patch("cloud.external_links._now", return_value=mid + timedelta(days=30)):
            self.assertEqual(self.service.student_links(student(), "c1")["links"], [])
            with self.assertRaises(IdentityError) as error:
                self.service.open_link(student(), {"class_id": "c1", "link_id": link["id"]})
            self.assertEqual(error.exception.code, "LINK_UNAVAILABLE")

    def test_other_teacher_and_student_cannot_manage_a_link(self):
        self.approve_host()
        with patch("cloud.external_links._now", return_value=NOW):
            link = self._create_link()
            with self.assertRaises(IdentityError):
                self.service.update_link(teacher("t2"), {
                    "class_id": "c1", "link_id": link["id"], "title": "남의 링크",
                    "url": "https://classroom.google.com/c/abc",
                    "notice": "권한 없는 수정을 확인하는 안내문입니다.", "expires_in_days": 5})
            with self.assertRaises(IdentityError):
                self.service.revoke_link(teacher("t2"), {
                    "class_id": "c1", "link_id": link["id"], "reason": "권한 없음"})
            with self.assertRaises(IdentityError):
                self.service.create_link(student(), {
                    "class_id": "c1", "title": "학생 생성", "url": "https://classroom.google.com/c/abc",
                    "notice": "학생은 링크를 만들 수 없습니다.", "expires_in_days": 1})
        self.assertIn(link["id"], self.db.collection(CLASS_LINKS)._docs)

    def test_teacher_state_purges_revoked_host_and_hides_its_url(self):
        self.approve_host()
        link = self._create_link(url="https://classroom.google.com/c/revoked-secret")
        self.db.collection(SCHOOL_HOSTS).document(
            self._host_id("school-a", "classroom.google.com")).update({"status": "revoked"})
        state = self.service.teacher_state(teacher(), "c1")
        self.assertEqual(state["links"], [])
        self.assertNotIn("revoked-secret", str(state))
        self.assertNotIn(link["id"], self.db.collection(CLASS_LINKS)._docs)
        tombstone = self.db.collection(LINK_TOMBSTONES).document(link["id"]).get().to_dict()
        self.assertEqual(tombstone["reason"], "school_host_revoked")

    def test_revoked_host_blocks_open_before_cleanup_finishes(self):
        self.approve_host()
        link = self._create_link(url="https://classroom.google.com/c/interrupted-secret")
        # Simulate an interrupted school-admin purge: the host is already
        # inactive but the active link document still exists.
        self.db.collection(SCHOOL_HOSTS).document(
            self._host_id("school-a", "classroom.google.com")).update({"status": "revoked"})
        with self.assertRaises(IdentityError) as error:
            self.service.open_link(student(), {"class_id": "c1", "link_id": link["id"]})
        self.assertEqual(error.exception.code, "LINK_UNAVAILABLE")
        self.assertNotIn(link["id"], self.db.collection(CLASS_LINKS)._docs)
        tombstone = self.db.collection(LINK_TOMBSTONES).document(link["id"]).get().to_dict()
        self.assertEqual(tombstone["reason"], "school_host_revoked")

    def test_update_can_move_revoked_link_to_another_approved_host(self):
        self.approve_host()
        self.approve_host(host="meet.google.com")
        link = self._create_link(url="https://classroom.google.com/c/old-secret")
        self.db.collection(SCHOOL_HOSTS).document(
            self._host_id("school-a", "classroom.google.com")).update({"status": "revoked"})
        updated = self.service.update_link(teacher(), {
            "class_id": "c1", "link_id": link["id"], "title": "새 승인 사이트",
            "url": "https://meet.google.com/new-room",
            "notice": "새로 승인된 사이트로 바꾼 안내문입니다.", "expires_in_days": 1})
        self.assertEqual(updated["host"], "meet.google.com")
        self.assertEqual(updated["url"], "https://meet.google.com/new-room")
        active = self.db.collection(CLASS_LINKS).document(link["id"]).get().to_dict()
        self.assertNotIn("old-secret", str(active))
        state = self.service.teacher_state(teacher(), "c1")
        self.assertEqual(state["links"][0]["url"], "https://meet.google.com/new-room")
        self.assertNotIn("old-secret", str(state))

    def test_update_cannot_return_or_revive_link_after_host_revocation(self):
        self.approve_host()
        link = self._create_link(url="https://classroom.google.com/c/revoked-secret")
        self.db.collection(SCHOOL_HOSTS).document(
            self._host_id("school-a", "classroom.google.com")).update({"status": "revoked"})
        with self.assertRaises(IdentityError) as error:
            self.service.update_link(teacher(), {
                "class_id": "c1", "link_id": link["id"], "title": "수정 시도",
                "url": "https://classroom.google.com/c/revoked-secret",
                "notice": "수정된 안내문입니다.", "expires_in_days": 1})
        self.assertEqual(error.exception.code, "LINK_UNAVAILABLE")
        self.assertNotIn(link["id"], self.db.collection(CLASS_LINKS)._docs)
        serialized = str([snapshot.to_dict() for snapshot in
                          self.db.collection("auditLogs").stream()])
        self.assertNotIn("revoked-secret", serialized)


class AdminTests(Base):
    def test_admin_approval_is_school_scoped(self):
        self.service.request_host(teacher(), {"class_id": "c1",
                                              "host": "classroom.google.com",
                                              "purpose": "수업 자료 안내를 위한 사이트"})
        host_id = self._host_id("school-a", "classroom.google.com")
        with self.assertRaises(IdentityError):
            self.service.admin_decide(admin("a2", "school-b"),
                                      {"host_id": host_id, "decision": "approve"})
        self.service.admin_decide(admin(), {"host_id": host_id, "decision": "approve"})
        hosts = self.service.admin_hosts(admin())["hosts"]
        self.assertEqual(hosts[0]["status"], "active")

    def test_admin_host_revoke_purges_class_links_and_audits_minimal_metadata(self):
        self.approve_host()
        link = self.service.create_link(teacher(), {
            "class_id": "c1", "title": "수업 링크", "url": "https://classroom.google.com/c/secret",
            "notice": "수업 시간에만 여는 링크입니다.", "expires_in_days": 5})
        self.service.admin_revoke(admin(), {
            "host_id": self._host_id("school-a", "classroom.google.com"),
            "reason": "학교 정책 변경"})
        self.assertNotIn(link["id"], self.db.collection(CLASS_LINKS)._docs)
        tombstone = self.db.collection(LINK_TOMBSTONES).document(link["id"]).get().to_dict()
        self.assertEqual(tombstone["reason"], "school_host_revoked")
        self.assertNotIn("url", tombstone)
        serialized = str([snapshot.to_dict() for snapshot in
                          self.db.collection("auditLogs").stream()])
        self.assertNotIn("/c/secret", serialized)

    def test_host_revoke_purges_every_page_beyond_request_limit(self):
        self.approve_host()
        host = "classroom.google.com"
        count = 205
        for index in range(count):
            self.db.collection(CLASS_LINKS).document("bulk" + str(index)).set({
                "class_id": "c1", "school_id": "school-a",
                "school_host_key": _school_host_key("school-a", host),
                "host": host, "title": "대량 링크 " + str(index),
                "url": "https://" + host + "/c/bulk-" + str(index),
                "notice": "페이지 단위 정리를 확인하는 합성 링크입니다.",
                "status": "active", "created_by": "t1", "created_by_name": "김교사",
                "created_at": NOW, "updated_at": NOW,
                "expires_at": NOW + timedelta(days=5),
            })
        result = self.service.admin_revoke(admin(), {
            "host_id": self._host_id("school-a", host), "reason": "대량 정리 시험"})
        self.assertEqual(result["purged_links"], count)
        self.assertEqual(self.db.collection(CLASS_LINKS)._docs, {})
        tombstones = self.db.collection(LINK_TOMBSTONES)._docs
        self.assertEqual(len(tombstones), count)
        for tombstone in tombstones.values():
            self.assertEqual(tombstone["reason"], "school_host_revoked")
            self.assertNotIn("url", tombstone)
            self.assertNotIn("title", tombstone)

    def test_teacher_or_operator_cannot_use_school_admin_authority(self):
        for actor in (teacher(), {"id": "op1", "role": "operator", "school_id": "school-a"}):
            with self.assertRaises(IdentityError) as error:
                self.service.admin_hosts(actor)
            self.assertEqual(error.exception.code, "SCHOOL_ADMIN_REQUIRED")

    def test_rejected_request_can_be_requested_again(self):
        self.service.request_host(teacher(), {"class_id": "c1",
                                              "host": "classroom.google.com",
                                              "purpose": "수업 자료 안내를 위한 사이트"})
        host_id = self._host_id("school-a", "classroom.google.com")
        self.service.admin_decide(admin(), {"host_id": host_id, "decision": "reject",
                                            "note": "목적 보완 필요"})
        result = self.service.request_host(teacher(), {
            "class_id": "c1", "host": "classroom.google.com",
            "purpose": "과학 탐구 자료와 수업 안내를 위한 사이트"})
        self.assertEqual(result["status"], "pending")
        self.service.admin_decide(admin(), {"host_id": host_id, "decision": "approve"})
        self.assertEqual(
            self.db.collection(SCHOOL_HOSTS).document(host_id).get().to_dict()["status"], "active")


class RealGateIdentity(FakeIdentity):
    """FakeIdentity whose teacher class gate is the production IdentityService code."""

    authorize_teacher_class = IdentityService.authorize_teacher_class
    _teacher_profile = IdentityService._teacher_profile
    _require_school_decision = IdentityService._require_school_decision

    def __init__(self):
        super().__init__()
        self.settings = SimpleNamespace(mode="emulator", onboarding_required=False)


class RealTeacherGateTests(Base):
    """Synthetic data through the real uidMappings -> teachers -> class gate."""

    def setUp(self):
        self.identity = RealGateIdentity()
        self.service = ExternalLinkService(self.identity)
        self.db = self.identity.db
        self._seed()
        self._seed_teacher("t1", "uid-t1", "school-a")
        self._seed_teacher("t2", "uid-t2", "school-b")
        self._seed_teacher("t3", "uid-t3", "school-a", mapping_active=False)
        self.db.collection("classes").document("c4").set(
            {"id": "c4", "owner_id": "t3", "active": True, "school_id": "school-a"})

    def _seed_teacher(self, teacher_id, uid, school, mapping_active=True):
        self.db.collection("uidMappings").document(uid).set(
            {"role": "teacher", "active": mapping_active, "app_user_id": teacher_id})
        self.db.collection("teachers").document(teacher_id).set(
            {"uid": uid, "name": teacher_id + " 교사", "email": teacher_id + "@example.test",
             "active": True})
        self.db.collection("schoolMemberships").document(teacher_id).set(
            {"state": "active", "school_id": school})

    def test_active_teacher_lists_and_adds_class_links(self):
        state = self.service.teacher_state(teacher("t1"), "c1")
        self.assertEqual(state["links"], [])
        self.approve_host()
        link = self.service.create_link(teacher("t1"), {
            "class_id": "c1", "title": "과학 탐구", "url": "https://classroom.google.com/c/abc",
            "notice": "선생님이 안내한 과학 탐구 사이트입니다.", "expires_in_days": 1})
        self.assertEqual(link["host"], "classroom.google.com")
        listed = self.service.teacher_state(teacher("t1"), "c1")
        self.assertEqual([row["id"] for row in listed["links"]], [link["id"]])
        created = self.db.collection(CLASS_LINKS).document(link["id"]).get().to_dict()
        self.assertEqual(created["created_by"], "t1")

    def test_other_school_teacher_is_denied(self):
        with self.assertRaises(IdentityError) as error:
            self.service.teacher_state(teacher("t2", "school-b"), "c1")
        self.assertEqual(error.exception.code, "CLASS_ACCESS_DENIED")
        # Even the class owner is refused when the class sits in another school.
        with self.assertRaises(IdentityError) as error:
            self.service.teacher_state(teacher("t2", "school-b"), "c3")
        self.assertEqual(error.exception.code, "CLASS_ACCESS_DENIED")

    def test_inactive_teacher_is_denied(self):
        with self.assertRaises(IdentityError) as error:
            self.service.teacher_state(teacher("t3"), "c4")
        self.assertEqual(error.exception.code, "ACCOUNT_INACTIVE")
        self.db.collection("teachers").document("t1").update({"active": False})
        with self.assertRaises(IdentityError) as error:
            self.service.teacher_state(teacher("t1"), "c1")
        self.assertEqual(error.exception.code, "ACCOUNT_INACTIVE")

    def test_teacher_without_uid_link_is_denied(self):
        self.db.collection("teachers").document("t1").update({"uid": None})
        with self.assertRaises(IdentityError) as error:
            self.service.teacher_state(teacher("t1"), "c1")
        self.assertEqual(error.exception.code, "ACCOUNT_INACTIVE")


class BackupTests(unittest.TestCase):
    def test_external_link_collections_are_excluded_from_backup_and_restore(self):
        for name in (SCHOOL_HOSTS, CLASS_LINKS, LINK_TOMBSTONES):
            rule = backup_scope.rule_for(name)
            self.assertEqual(rule.links, (), name)
            self.assertNotIn(name, RESTORE_COLLECTIONS)
        self.assertTrue(backup_scope.validate_coverage())


if __name__ == "__main__":
    unittest.main()
