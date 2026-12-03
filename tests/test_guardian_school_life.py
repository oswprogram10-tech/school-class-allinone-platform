"""Synthetic tests for Z7: guardian attendance/class-note views and absence notices.

Everything is in memory (the in-memory Firestore stand-in from the B02-B04 test module). No real
project, account or student data is touched.
"""
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from cloud.attendance import today_kst
from cloud.attendance_routes import dispatch_attendance_route
from cloud.backup_scope import included_rules, rule_for, validate_coverage
from cloud.backup_service import RESTORE_COLLECTIONS
from cloud.evaluation_materials import _expired_guardian_engagement
from cloud.guardian_routes import dispatch_guardian_route
from cloud.guardian_school_life import GuardianSchoolLifeService

from test_guardian_engagement_attendance import (
    FakeGuardianPortal, FakeSettings, MockFirestore, MockHandler, SyntheticBase)


def day(offset=0):
    return (today_kst() + timedelta(days=offset)).isoformat()


class SchoolLifeBase(SyntheticBase):
    def setUp(self):
        super().setUp()
        self.life = GuardianSchoolLifeService(self.identity, self.service, self.attendance)

    def put_attendance(self, date_text, student_id, status, class_id="class_1", teacher_id="teacher_1", revision=1):
        record_id = f"{class_id}__{date_text}__{student_id}"
        self.db.collection("attendanceRecords").document(record_id).set({
            "id": record_id, "class_id": class_id, "teacher_id": teacher_id, "date": date_text,
            "student_id": student_id, "student_name": "x", "status": status, "revision": revision,
            "updated_by": teacher_id, "reason": "private", "reference_only": True})

    def notice(self, **fields):
        payload = {"link_id": "link_active", "kind": "absent", "date": day(1)}
        payload.update(fields)
        return self.life.create_notice(self.guardian_1, payload)

    def doc(self, collection, doc_id):
        return self.db.collection(collection).document(doc_id).get().to_dict()


class GuardianAttendanceViewTests(SchoolLifeBase):
    def test_only_my_child_in_my_class_and_no_reason(self):
        month = day(0)[:7]
        first = month + "-01"
        self.put_attendance(first, "student_1", "absent")
        self.put_attendance(month + "-02", "student_1", "present")
        self.put_attendance(first, "student_2", "late")                        # a sibling of the same class
        self.put_attendance(first, "student_1", "late", class_id="class_2", teacher_id="teacher_2")
        self.put_attendance(month + "-03", "student_1", "late", teacher_id="teacher_2")  # wrong teacher on the document
        result = self.life.guardian_attendance(self.guardian_1, "link_active", month)
        self.assertEqual([(d["date"], d["status"], d["status_label"]) for d in result["days"]],
                         [(first, "absent", "결석"), (month + "-02", "present", "출석")])
        self.assertEqual(result["counts"], {"absent": 1, "late": 0, "early_leave": 0, "present": 1})
        self.assertEqual(result["month"], month)
        self.assertIn("공식 출결 기록이 아닙니다", result["disclaimer"])
        text = repr(result)
        for forbidden in ("student_2", "reason", "private", "teacher_1", "updated_by", "revision"):
            self.assertNotIn(forbidden, text)

    def test_pending_revoked_and_foreign_links_are_rejected(self):
        self.assertEqual(self.assert_error("ACTIVE_LINK_REQUIRED", self.life.guardian_attendance,
                                           self.guardian_2, "link_pending").status, 403)
        self.db.collection("guardianLinks").document("link_active").update({"status": "revoked"})
        self.assert_error("ACTIVE_LINK_REQUIRED", self.life.guardian_attendance, self.guardian_1, "link_active")
        self.assert_error("ACTIVE_LINK_REQUIRED", self.life.guardian_class_notes, self.guardian_1, "link_active")
        self.assert_error("ACTIVE_LINK_REQUIRED", self.life.guardian_notices, self.guardian_1, "link_active")
        self.assert_error("NOT_FOUND", self.life.guardian_attendance, self.guardian_2, "link_other")

    def test_month_window_is_this_month_to_six_months_back(self):
        today = today_kst()

        def month_back(n):
            index = today.year * 12 + today.month - 1 - n
            return f"{index // 12:04d}-{index % 12 + 1:02d}"

        self.assertEqual(self.life.guardian_attendance(self.guardian_1, "link_active")["month"], month_back(0))
        self.assertEqual(self.life.guardian_attendance(self.guardian_1, "link_active", month_back(6))["days"], [])
        for bad in (month_back(7), month_back(-1), "2026-13", "2026-1", "abc"):
            self.assertEqual(self.assert_error("INVALID_MONTH", self.life.guardian_attendance,
                                               self.guardian_1, "link_active", bad).status, 400)


class GuardianClassNotesTests(SchoolLifeBase):
    def setUp(self):
        super().setUp()
        # Whole seconds: the tests below look for stray digits (a score such as "95") in repr(notes),
        # and a microsecond part such as ".695147" in due_at would match by accident.
        self.now = datetime.now(timezone.utc).replace(microsecond=0)

    def announce(self, ann_id, status="published", days_ago=1, class_id="class_1"):
        self.db.collection("announcements").document(ann_id).set({
            "id": ann_id, "class_id": class_id, "author_id": "teacher_1", "title": "제목 " + ann_id,
            "content": "본문" * 1500, "status": status, "version": 2, "require_recheck": False,
            "published_at": self.now - timedelta(days=days_ago), "updated_at": self.now})

    def task(self, task_id, *, status="published", target="all", targets=(), due_days=3, class_id="class_1", record=None):
        due = None if due_days is None else (self.now + timedelta(days=due_days)).isoformat()
        self.db.collection("generalTasks").document(task_id).set({
            "id": task_id, "class_id": class_id, "author_id": "teacher_1", "title": "과제 " + task_id,
            "description": "설명" * 800, "due_at": due,
            "target_type": target, "target_student_ids": list(targets), "status": status,
            "created_at": self.now})
        if record:
            self.db.collection("generalTaskRecords").document(f"{task_id}__student_1").set({
                "id": f"{task_id}__student_1", "task_id": task_id, "student_id": "student_1",
                "status": record, "score": 95, "teacher_feedback": "비공개 피드백", "revision_note": "고쳐 쓰기",
                "exemption_reason": "사유"})

    def test_only_recent_published_announcements_newest_first_and_trimmed(self):
        self.announce("a_new", days_ago=1)
        self.announce("a_old", days_ago=2)
        self.announce("a_stale", days_ago=31)
        self.announce("a_draft", status="draft")
        self.announce("a_archived", status="archived")
        self.announce("a_other", class_id="class_2")
        notes = self.life.guardian_class_notes(self.guardian_1, "link_active")
        self.assertEqual([item["id"] for item in notes["announcements"]], ["a_new", "a_old"])
        first = notes["announcements"][0]
        self.assertEqual(set(first), {"id", "title", "body", "published_at"})
        self.assertEqual(len(first["body"]), 2000)

    def test_announcements_are_capped_at_thirty(self):
        for index in range(35):
            self.announce(f"a{index:02d}", days_ago=1 + index / 100)
        self.assertEqual(len(self.life.guardian_class_notes(self.guardian_1, "link_active")["announcements"]), 30)

    def test_tasks_target_due_window_state_and_no_scores(self):
        self.task("t_all", due_days=5)
        self.task("t_selected_me", target="selected", targets=["student_1"], due_days=1, record="needs_revision")
        self.task("t_selected_other", target="selected", targets=["student_2"])
        self.task("t_draft", status="draft")
        self.task("t_far_past", due_days=-15)
        self.task("t_recent_past", due_days=-13, record="verified")
        self.task("t_no_due", due_days=None, record="exempted")
        self.task("t_other_class", class_id="class_2")
        notes = self.life.guardian_class_notes(self.guardian_1, "link_active")
        self.assertEqual([item["id"] for item in notes["tasks"]],
                         ["t_recent_past", "t_selected_me", "t_all", "t_no_due"])
        states = {item["id"]: item["student_state"] for item in notes["tasks"]}
        self.assertEqual(states, {"t_recent_past": "완료", "t_selected_me": "다시 하기",
                                  "t_all": "해야 함", "t_no_due": "면제"})
        self.assertEqual(set(notes["tasks"][0]), {"id", "title", "description", "due_at", "student_state"})
        self.assertEqual(len(notes["tasks"][1]["description"]), 1000)
        text = repr(notes)
        for forbidden in ("score", "feedback", "95", "비공개", "고쳐", "사유", "student_2", "target"):
            self.assertNotIn(forbidden, text)


class GuardianNoticeTests(SchoolLifeBase):
    def test_create_list_and_message(self):
        result = self.notice(kind="late", time="09:30", note="버스가 늦어요")
        self.assertEqual(result["status"], "submitted")
        self.assertIn("선생님께 알렸습니다", result["message"])
        row = self.doc("guardianAbsenceNotices", result["notice"]["id"])
        self.assertEqual((row["link_id"], row["link_revision"], row["guardian_uid"], row["class_id"],
                          row["student_id"], row["teacher_id"], row["status"], row["revision"],
                          row["time"], row["note"]),
                         ("link_active", 3, "guardian_1", "class_1", "student_1", "teacher_1",
                          "submitted", 1, "09:30", "버스가 늦어요"))
        listed = self.life.guardian_notices(self.guardian_1, "link_active")["notices"]
        self.assertEqual([(n["kind_label"], n["status_label"], n["can_cancel"]) for n in listed],
                         [("지각", "보냄", True)])
        self.assertNotIn("teacher", repr(listed))

    def test_pending_link_cannot_send(self):
        self.assert_error("ACTIVE_LINK_REQUIRED", self.life.create_notice, self.guardian_2,
                          {"link_id": "link_pending", "kind": "absent", "date": day(1)})

    def test_date_window_and_format(self):
        self.notice(date=day(-7))
        self.notice(date=day(30), kind="late")
        for bad in (day(-8), day(31), "2026-02-30", "2026-1-1", "", None, 20260101):
            self.assertEqual(self.assert_error("INVALID_DATE", self.life.create_notice, self.guardian_1,
                                               {"link_id": "link_active", "kind": "absent", "date": bad}).status, 400)

    def test_time_only_for_late_and_early_leave(self):
        self.assertIsNone(self.doc("guardianAbsenceNotices",
                                   self.notice(kind="absent", time="09:30")["notice"]["id"])["time"])
        self.assertIsNone(self.doc("guardianAbsenceNotices",
                                   self.notice(kind="late", date=day(2))["notice"]["id"])["time"])
        self.assertEqual(self.doc("guardianAbsenceNotices", self.notice(
            kind="early_leave", date=day(3), time="13:05")["notice"]["id"])["time"], "13:05")
        for bad in ("24:00", "9:30", "09:60", "09:30:00", "ab", 930):
            self.assert_error("INVALID_REQUEST", self.life.create_notice, self.guardian_1,
                              {"link_id": "link_active", "kind": "late", "date": day(4), "time": bad})

    def test_note_length_and_control_characters(self):
        self.notice(note="가" * 200)
        for bad in ("가" * 201, "줄\n바꿈", "탭\t", "널\x00", ["x"]):
            self.assertEqual(self.assert_error("INVALID_REQUEST", self.life.create_notice, self.guardian_1, {
                "link_id": "link_active", "kind": "absent", "date": day(2), "note": bad}).status, 400)
        self.assert_error("INVALID_REQUEST", self.life.create_notice, self.guardian_1,
                          {"link_id": "link_active", "kind": "sick", "date": day(2)})

    def test_daily_limit_five_then_429(self):
        for offset in range(1, 6):
            self.notice(date=day(offset))
        error = self.assert_error("NOTICE_RATE_LIMIT", self.notice, date=day(6))
        self.assertEqual(error.status, 429)
        self.assertEqual(len(list(self.db.collection("guardianAbsenceNotices").stream())), 5)

    def test_cancelled_notices_still_count_toward_the_daily_limit(self):
        ids = [self.notice(date=day(offset))["notice"]["id"] for offset in range(1, 6)]
        self.life.cancel_notice(self.guardian_1, {"id": ids[0], "revision": 1})
        self.assert_error("NOTICE_RATE_LIMIT", self.notice, date=day(7))

    def test_yesterdays_notices_do_not_count(self):
        for offset in range(1, 6):
            self.notice(date=day(offset))
        yesterday = datetime.now(timezone.utc) - timedelta(days=1)
        for snap in list(self.db.collection("guardianAbsenceNotices").stream()):
            self.db.collection("guardianAbsenceNotices").document(snap.id).update({"created_at": yesterday})
        self.notice(date=day(8))

    def test_duplicate_same_day_same_kind_is_409_until_cancelled(self):
        first = self.notice(date=day(2))["notice"]["id"]
        error = self.assert_error("NOTICE_DUPLICATE", self.notice, date=day(2))
        self.assertEqual(error.status, 409)
        self.assertIn("같은 날 같은 알림이 이미 있습니다.", str(error))
        self.notice(date=day(2), kind="late")                      # another kind is fine
        self.life.cancel_notice(self.guardian_1, {"id": first, "revision": 1})
        self.notice(date=day(2))                                   # after cancelling it is allowed again

    def test_cancel_and_applied_cannot_be_cancelled(self):
        created = self.notice(date=day(2))["notice"]
        cancelled = self.life.cancel_notice(self.guardian_1, {"id": created["id"], "revision": 1})
        self.assertEqual(cancelled["notice"]["status_label"], "취소함")
        self.assertFalse(cancelled["notice"]["can_cancel"])
        self.assert_error("NOTICE_STATE_CHANGED", self.life.cancel_notice, self.guardian_1,
                          {"id": created["id"], "revision": 2})

        applied = self.notice(date=day(-1))["notice"]
        self.life.acknowledge(self.teacher_1, {"id": applied["id"], "revision": 1})
        self.life.apply(self.teacher_1, {"id": applied["id"], "revision": 2, "attendance_revision": 0})
        error = self.assert_error("NOTICE_ALREADY_APPLIED", self.life.cancel_notice, self.guardian_1,
                                  {"id": applied["id"], "revision": 3})
        self.assertEqual(error.status, 409)
        self.assertIn("선생님이 이미 출결에 반영했습니다. 메시지로 알려 주세요.", str(error))

    def test_cancel_needs_current_revision_and_own_notice(self):
        created = self.notice(date=day(2))["notice"]
        self.assert_error("NOTICE_REVISION_CONFLICT", self.life.cancel_notice, self.guardian_1,
                          {"id": created["id"], "revision": 5})
        self.assert_error("EXPECTED_REVISION_REQUIRED", self.life.cancel_notice, self.guardian_1,
                          {"id": created["id"]})
        self.assert_error("NOT_FOUND", self.life.cancel_notice, self.guardian_2,
                          {"id": created["id"], "revision": 1})
        self.assertEqual(self.doc("guardianAbsenceNotices", created["id"])["status"], "submitted")

    def test_old_link_revision_notices_are_hidden(self):
        self.notice(date=day(2))
        self.db.collection("guardianLinks").document("link_active").update({"link_revision": 4})
        self.assertEqual(self.life.guardian_notices(self.guardian_1, "link_active")["notices"], [])


class TeacherNoticeTests(SchoolLifeBase):
    def test_only_the_class_owner_lists_and_acts(self):
        created = self.notice(date=day(1))["notice"]
        listed = self.life.teacher_notices(self.teacher_1, "class_1")["notices"]
        self.assertEqual([(n["student_name"], n["kind_label"], n["status"], n["revision"]) for n in listed],
                         [("김하나", "결석", "submitted", 1)])
        self.assertEqual(set(listed[0]), {"id", "student_id", "student_name", "kind", "kind_label", "date",
                                          "time", "note", "status", "status_label", "created_at", "revision"})
        self.assert_error("CLASS_ACCESS_DENIED", self.life.teacher_notices, self.teacher_2, "class_1")
        self.assert_error("TEACHER_REQUIRED", self.life.teacher_notices, self.guardian_1, "class_1")
        self.assert_error("CLASS_ACCESS_DENIED", self.life.acknowledge, self.teacher_2,
                          {"id": created["id"], "revision": 1})
        self.assert_error("CLASS_ACCESS_DENIED", self.life.apply, self.teacher_2,
                          {"id": created["id"], "revision": 1, "attendance_revision": 0})
        self.assertEqual(self.doc("guardianAbsenceNotices", created["id"])["status"], "submitted")

    def test_co_teacher_is_forbidden(self):
        created = self.notice(date=day(1))["notice"]
        room = self.db.collection("classes").document("class_1").get().to_dict()
        calls = (lambda: self.life.teacher_notices(self.teacher_2, "class_1"),
                 lambda: self.life.acknowledge(self.teacher_2, {"id": created["id"], "revision": 1}),
                 lambda: self.life.apply(self.teacher_2, {"id": created["id"], "revision": 1,
                                                          "attendance_revision": 0}))
        # A co-teacher passes the class read check but is not the class owner.
        with patch.object(self.identity, "authorize_teacher_class", return_value=room):
            for call in calls:
                self.assert_error("ROSTER_OWNER_REQUIRED", call)
        self.assertEqual(self.doc("guardianAbsenceNotices", created["id"])["status"], "submitted")

    def test_range_defaults_cancelled_and_revoked_links(self):
        near = self.notice(date=day(1))["notice"]
        far = self.notice(date=day(25), kind="late")["notice"]
        gone = self.notice(date=day(2), kind="early_leave")["notice"]
        self.life.cancel_notice(self.guardian_1, {"id": gone["id"], "revision": 1})

        def ids(*args):
            return [n["id"] for n in self.life.teacher_notices(self.teacher_1, "class_1", *args)["notices"]]

        self.assertEqual(ids(), [near["id"], far["id"]])
        self.assertEqual(ids(day(20), day(30)), [far["id"]])
        for bad in ((day(0), day(63)), (day(5), day(1)), ("2026-1-1", None)):
            self.assert_error("INVALID_DATE", self.life.teacher_notices, self.teacher_1, "class_1", *bad)
        self.db.collection("guardianLinks").document("link_active").update({"status": "revoked"})
        self.assertEqual(ids(), [])

    def test_ack_moves_submitted_to_acknowledged_once(self):
        created = self.notice(date=day(1))["notice"]
        self.assertEqual(self.life.acknowledge(self.teacher_1, {"id": created["id"], "revision": 1})["revision"], 2)
        row = self.doc("guardianAbsenceNotices", created["id"])
        self.assertEqual((row["status"], row["acknowledged_by"], row["revision"]), ("acknowledged", "teacher_1", 2))
        self.assert_error("NOTICE_REVISION_CONFLICT", self.life.acknowledge, self.teacher_1,
                          {"id": created["id"], "revision": 1})
        self.assert_error("NOTICE_REVISION_CONFLICT", self.life.acknowledge, self.teacher_1,
                          {"id": created["id"], "revision": 2})
        guardian_view = self.life.guardian_notices(self.guardian_1, "link_active")["notices"][0]
        self.assertEqual((guardian_view["status_label"], guardian_view["can_cancel"]), ("선생님 확인", True))

    def test_apply_future_date_is_409_and_changes_nothing(self):
        created = self.notice(date=day(1))["notice"]
        error = self.assert_error("NOTICE_DATE_NOT_REACHED", self.life.apply, self.teacher_1,
                                  {"id": created["id"], "revision": 1, "attendance_revision": 0})
        self.assertEqual(error.status, 409)
        self.assertIn("알림 날짜가 지나야 출결에 반영할 수 있습니다.", str(error))
        self.assertEqual(list(self.db.collection("attendanceRecords").stream()), [])
        self.assertEqual(self.doc("guardianAbsenceNotices", created["id"])["status"], "submitted")

    def test_apply_writes_attendance_change_row_and_audit(self):
        today = day(0)
        self.put_attendance(today, "student_1", "present", revision=2)
        created = self.notice(date=today, kind="late")["notice"]
        result = self.life.apply(self.teacher_1, {"id": created["id"], "revision": 1, "attendance_revision": 2})
        self.assertEqual((result["status"], result["attendance_changed"], result["attendance_revision"]),
                         ("applied", True, 3))
        record = self.doc("attendanceRecords", f"class_1__{today}__student_1")
        self.assertEqual((record["status"], record["revision"], record["updated_by"], record["student_name"],
                          record["reference_only"]), ("late", 3, "teacher_1", "김하나", True))
        changes = [row.to_dict() for row in self.db.collection("attendanceChanges").stream()]
        self.assertEqual(len(changes), 1)
        self.assertEqual((changes[0]["previous_status"], changes[0]["new_status"], changes[0]["changed_by"],
                          changes[0]["date"]), ("present", "late", "teacher_1", today))
        notice = self.doc("guardianAbsenceNotices", created["id"])
        self.assertEqual((notice["status"], notice["applied_by"], notice["revision"]), ("applied", "teacher_1", 2))
        audits = [row.to_dict() for row in self.db.collection("auditLogs").stream()]
        self.assertEqual([a["action"] for a in audits], ["absence_notice_applied"])
        self.assertNotIn("note", audits[0]["details"])
        # same document shape as a teacher save: the normal attendance screen reads it back
        shown = self.attendance.day(self.teacher_1, "class_1", today)
        self.assertEqual(next(s for s in shown["students"] if s["student_id"] == "student_1")["status"], "late")
        # the guardian sees the new state and cannot cancel
        self.assertFalse(self.life.guardian_notices(self.guardian_1, "link_active")["notices"][0]["can_cancel"])

    def test_apply_creates_missing_record_from_revision_zero_and_works_after_ack(self):
        past = day(-3)
        created = self.notice(date=past)["notice"]
        self.life.acknowledge(self.teacher_1, {"id": created["id"], "revision": 1})
        self.life.apply(self.teacher_1, {"id": created["id"], "revision": 2, "attendance_revision": 0})
        record = self.doc("attendanceRecords", f"class_1__{past}__student_1")
        self.assertEqual((record["status"], record["revision"]), ("absent", 1))
        self.assertEqual(len(list(self.db.collection("attendanceChanges").stream())), 1)

    def test_apply_same_status_marks_applied_without_attendance_change(self):
        today = day(0)
        self.put_attendance(today, "student_1", "absent", revision=4)
        created = self.notice(date=today)["notice"]
        result = self.life.apply(self.teacher_1, {"id": created["id"], "revision": 1, "attendance_revision": 4})
        self.assertFalse(result["attendance_changed"])
        self.assertEqual(self.doc("attendanceRecords", f"class_1__{today}__student_1")["revision"], 4)
        self.assertEqual(list(self.db.collection("attendanceChanges").stream()), [])
        self.assertEqual(self.doc("guardianAbsenceNotices", created["id"])["status"], "applied")

    def snapshot(self):
        return {name: dict(col._docs) for name, col in self.db._cols.items() if col._docs}

    def test_wrong_attendance_revision_is_409_and_nothing_changes(self):
        today = day(0)
        self.put_attendance(today, "student_1", "present", revision=2)
        created = self.notice(date=today)["notice"]
        before = self.snapshot()
        for stale in (1, 3, 0):
            error = self.assert_error("ATTENDANCE_REVISION_CONFLICT", self.life.apply, self.teacher_1,
                                      {"id": created["id"], "revision": 1, "attendance_revision": stale})
            self.assertEqual(error.status, 409)
        self.assertEqual(before, self.snapshot())
        self.assertEqual(self.doc("attendanceRecords", f"class_1__{today}__student_1")["status"], "present")
        self.assertEqual(self.doc("guardianAbsenceNotices", created["id"])["status"], "submitted")
        self.assertEqual(list(self.db.collection("attendanceChanges").stream()), [])
        self.assert_error("EXPECTED_REVISION_REQUIRED", self.life.apply, self.teacher_1,
                          {"id": created["id"], "revision": 1})

    def test_stale_notice_revision_applied_twice_or_cancelled_is_409(self):
        created = self.notice(date=day(0))["notice"]
        self.assert_error("NOTICE_REVISION_CONFLICT", self.life.apply, self.teacher_1,
                          {"id": created["id"], "revision": 9, "attendance_revision": 0})
        self.life.apply(self.teacher_1, {"id": created["id"], "revision": 1, "attendance_revision": 0})
        self.assert_error("NOTICE_REVISION_CONFLICT", self.life.apply, self.teacher_1,
                          {"id": created["id"], "revision": 2, "attendance_revision": 1})
        self.assertEqual(len(list(self.db.collection("attendanceChanges").stream())), 1)
        other = self.notice(date=day(-1), kind="late")["notice"]
        self.life.cancel_notice(self.guardian_1, {"id": other["id"], "revision": 1})
        self.assert_error("NOTICE_REVISION_CONFLICT", self.life.apply, self.teacher_1,
                          {"id": other["id"], "revision": 2, "attendance_revision": 0})

    def test_apply_is_blocked_when_link_is_revoked_or_student_left(self):
        created = self.notice(date=day(0))["notice"]
        payload = {"id": created["id"], "revision": 1, "attendance_revision": 0}
        self.db.collection("guardianLinks").document("link_active").update({"status": "revoked"})
        self.assert_error("LINK_STATE_CHANGED", self.life.apply, self.teacher_1, payload)
        self.db.collection("guardianLinks").document("link_active").update({"status": "active"})
        self.db.collection("classMemberships").document("class_1__student_1").update({"active": False})
        self.assert_error("CLASS_ACCESS_DENIED", self.life.apply, self.teacher_1, payload)
        self.assertEqual(list(self.db.collection("attendanceRecords").stream()), [])

    def test_a_teacher_save_after_reading_makes_the_apply_stale(self):
        today = day(0)
        created = self.notice(date=today)["notice"]
        view = self.attendance.day(self.teacher_1, "class_1", today)
        revision = next(s for s in view["students"] if s["student_id"] == "student_1")["revision"]
        self.attendance.save(self.teacher_1, {"class_id": "class_1", "date": today, "items": [
            {"student_id": "student_1", "status": "present", "revision": revision}]})
        self.assert_error("ATTENDANCE_REVISION_CONFLICT", self.life.apply, self.teacher_1,
                          {"id": created["id"], "revision": 1, "attendance_revision": revision})


class SchoolLifeRouteTests(SchoolLifeBase):
    def setUp(self):
        super().setUp()
        self.settings = FakeSettings()

    def guardian_route(self, handler, with_service=True):
        return dispatch_guardian_route(
            handler, handler.path.split("?")[0], settings=self.settings, identity_provider=lambda: self.identity,
            service_provider=lambda: FakeGuardianPortal(self.identity), account_setup_provider=lambda: None,
            engagement_provider=lambda: self.service,
            school_life_provider=(lambda: self.life) if with_service else None)

    def teacher_route(self, handler):
        return dispatch_attendance_route(
            handler, handler.path.split("?")[0], settings=self.settings, identity_provider=lambda: self.identity,
            service_provider=lambda: self.attendance, school_life_provider=lambda: self.life)

    def test_guardian_routes_end_to_end(self):
        ok = {"Origin": "https://example.test"}
        post = MockHandler("POST", "/api/essay/guardian/absence-notice", headers=ok, cookie="guardian_1_cookie",
                           body={"link_id": "link_active", "kind": "absent", "date": day(1)})
        self.assertTrue(self.guardian_route(post))
        self.assertEqual(post.status, 200, post.response)
        bad_origin = MockHandler("POST", "/api/essay/guardian/absence-notice", headers={"Origin": "https://x.test"},
                                 cookie="guardian_1_cookie", body={})
        self.guardian_route(bad_origin)
        self.assertEqual((bad_origin.status, bad_origin.response["code"]), (403, "ORIGIN_REJECTED"))
        for path, key in (("/api/essay/guardian/absence-notices?link_id=link_active", "notices"),
                          ("/api/essay/guardian/attendance?link_id=link_active", "days"),
                          ("/api/essay/guardian/class-notes?link_id=link_active", "announcements")):
            handler = MockHandler("GET", path, cookie="guardian_1_cookie")
            self.assertTrue(self.guardian_route(handler))
            self.assertEqual(handler.status, 200, handler.response)
            self.assertIn(key, handler.response)
        listed = MockHandler("GET", "/api/essay/guardian/absence-notices?link_id=link_active",
                             cookie="guardian_1_cookie")
        self.guardian_route(listed)
        cancel = MockHandler("POST", "/api/essay/guardian/absence-notice-cancel", headers=ok,
                             cookie="guardian_1_cookie", body={"id": listed.response["notices"][0]["id"], "revision": 1})
        self.guardian_route(cancel)
        self.assertEqual(cancel.status, 200, cancel.response)
        # a teacher session is not a guardian session
        wrong = MockHandler("GET", "/api/essay/guardian/attendance?link_id=link_active", cookie="teacher_1_cookie")
        self.guardian_route(wrong)
        self.assertEqual(wrong.status, 401)
        # a guardian cannot read another guardian's link
        foreign = MockHandler("GET", "/api/essay/guardian/attendance?link_id=link_other", cookie="guardian_1_cookie")
        self.guardian_route(foreign)
        self.assertEqual(foreign.status, 404)
        bad_month = MockHandler("GET", "/api/essay/guardian/attendance?link_id=link_active&month=2000-01",
                                cookie="guardian_1_cookie")
        self.guardian_route(bad_month)
        self.assertEqual(bad_month.status, 400)

    def test_missing_service_is_503(self):
        handler = MockHandler("GET", "/api/essay/guardian/attendance?link_id=link_active", cookie="guardian_1_cookie")
        self.guardian_route(handler, with_service=False)
        self.assertEqual((handler.status, handler.response["code"]), (503, "SERVICE_UNAVAILABLE"))

    def test_teacher_routes(self):
        created = self.notice(date=day(0))["notice"]
        ok = {"Origin": "https://example.test"}
        listing = MockHandler("GET", f"/api/essay/absence-notices?class_id=class_1&from={day(-1)}&to={day(2)}",
                              cookie="teacher_1_cookie")
        self.assertTrue(self.teacher_route(listing))
        self.assertEqual(listing.status, 200, listing.response)
        self.assertEqual(listing.response["notices"][0]["id"], created["id"])
        wrong_method = MockHandler("POST", "/api/essay/absence-notices", headers=ok, cookie="teacher_1_cookie", body={})
        self.teacher_route(wrong_method)
        self.assertEqual(wrong_method.status, 405)
        bad_origin = MockHandler("POST", "/api/essay/absence-notice-ack", headers={"Origin": "https://x.test"},
                                 cookie="teacher_1_cookie", body={})
        self.teacher_route(bad_origin)
        self.assertEqual((bad_origin.status, bad_origin.response["code"]), (403, "ORIGIN_REJECTED"))
        guardian = MockHandler("GET", "/api/essay/absence-notices?class_id=class_1", cookie="guardian_1_cookie")
        self.teacher_route(guardian)
        self.assertEqual((guardian.status, guardian.response["code"]), (403, "TEACHER_REQUIRED"))
        other = MockHandler("GET", "/api/essay/absence-notices?class_id=class_1", cookie="teacher_2_cookie")
        self.teacher_route(other)
        self.assertEqual(other.status, 403)
        ack = MockHandler("POST", "/api/essay/absence-notice-ack", headers=ok, cookie="teacher_1_cookie",
                          body={"id": created["id"], "revision": 1})
        self.teacher_route(ack)
        self.assertEqual(ack.status, 200, ack.response)
        apply = MockHandler("POST", "/api/essay/absence-notice-apply", headers=ok, cookie="teacher_1_cookie",
                            body={"id": created["id"], "revision": 2, "attendance_revision": 0})
        self.teacher_route(apply)
        self.assertEqual(apply.status, 200, apply.response)
        self.assertEqual(self.doc("attendanceRecords", f"class_1__{day(0)}__student_1")["status"], "absent")
        # existing attendance routes still work and unknown ones are still refused
        unknown = MockHandler("GET", "/api/essay/attendance-nope", cookie="teacher_1_cookie")
        self.assertTrue(self.teacher_route(unknown))
        self.assertEqual(unknown.status, 404)


class SchoolLifeScopeTests(unittest.TestCase):
    def test_backup_scope_covers_the_new_collection_and_restore_skips_it(self):
        self.assertTrue(validate_coverage())
        rule = rule_for("guardianAbsenceNotices")
        self.assertEqual((rule.privacy, rule.links[0][1]), ("student_work", "class_id"))
        self.assertIn("excluded from active restore", rule.note)
        self.assertIn("guardianAbsenceNotices", {r.collection for r in included_rules()})
        self.assertNotIn("guardianAbsenceNotices", RESTORE_COLLECTIONS)
        self.assertNotIn("guardianMessages", RESTORE_COLLECTIONS)

    def test_retention_collects_expired_notices_of_the_class_only(self):
        db = MockFirestore()
        now = datetime.now(timezone.utc)
        for doc_id, class_id, stamp in (("old", "class_1", now - timedelta(days=400)),
                                        ("new", "class_1", now - timedelta(days=5)),
                                        ("other", "class_2", now - timedelta(days=400))):
            db.collection("guardianAbsenceNotices").document(doc_id).set(
                {"id": doc_id, "class_id": class_id, "created_at": stamp, "updated_at": stamp})
        result = _expired_guardian_engagement(db, "class_1", (now - timedelta(days=365)).isoformat())
        self.assertEqual([row["id"] for row in result["guardianAbsenceNotices"]], ["old"])


if __name__ == "__main__":
    unittest.main()
