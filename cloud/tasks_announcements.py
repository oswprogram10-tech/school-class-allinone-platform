"""Firestore-backed domain service for General Tasks and Announcements.

Implements Step 1A requirements with separate collections:
- generalTasks
- generalTaskRecords
- announcements
- announcementReads

Provides strict class and student isolation, idempotency on student actions,
optimistic concurrency revision checks, and full audit logging.
"""
import copy
import json
import uuid
from datetime import datetime, timezone

from .identity import IdentityError, _timestamp


def _task_uuid():
    return uuid.uuid4().hex


def _now():
    return datetime.now(timezone.utc)


def _text(value, label, limit=10000, required=True):
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise IdentityError(f"{label}을(를) 확인해 주세요.", 400, "INVALID_REQUEST")
    return value.strip()


def _iso(value):
    if isinstance(value, datetime):
        return value.isoformat()
    return value


def _parse_iso_date(value):
    if not value:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            raise IdentityError("시간대가 포함된 날짜가 필요합니다.", 400, "INVALID_REQUEST")
        return value.astimezone(timezone.utc).isoformat()
    if not isinstance(value, str):
        raise IdentityError("시간대가 포함된 날짜가 필요합니다.", 400, "INVALID_REQUEST")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            raise IdentityError("시간대가 포함된 날짜가 필요합니다.", 400, "INVALID_REQUEST")
        return parsed.astimezone(timezone.utc).isoformat()
    except Exception:
        raise IdentityError("시간대가 포함된 날짜가 필요합니다.", 400, "INVALID_REQUEST")


class TasksAnnouncementsService:
    """Manages General Tasks (일반 과제) and Announcements (알림장) in Cloud Firestore."""

    def __init__(self, identity_service, classroom_data_service, notification_provider=None):
        self.identity = identity_service
        self.classroom = classroom_data_service
        self.db = identity_service.db
        self._notification_provider = notification_provider

    def _teacher_check(self, actor, class_id, action="read"):
        if not isinstance(actor, dict) or actor.get("role") != "teacher" or not actor.get("id"):
            raise IdentityError("교사 권한이 필요합니다.", 403, "CLASS_ACCESS_DENIED")
        teacher_doc = self.db.collection("teachers").document(actor["id"]).get()
        if not teacher_doc.exists:
            raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        uid = (teacher_doc.to_dict() or {}).get("uid") or actor["id"]
        return self.identity.authorize_teacher_class(uid, class_id, action=action)

    def _student_check(self, actor, class_id=None):
        if not isinstance(actor, dict) or actor.get("role") != "student" or not actor.get("id"):
            raise IdentityError("학생 권한이 필요합니다.", 403, "CLASS_ACCESS_DENIED")
        if class_id:
            self.identity.authorize_student_class(actor["id"], class_id)
            return [class_id]
        # Find active class memberships
        class_ids = []
        for snap in self.db.collection("classMemberships").where("student_id", "==", actor["id"]).stream():
            data = snap.to_dict() or {}
            if data.get("active") is True:
                cid = data.get("class_id")
                if cid:
                    class_ids.append(cid)
        return class_ids

    def _audit(self, actor_id, action, target_type, target_id, details=None):
        log_id = uuid.uuid4().hex
        self.db.collection("auditLogs").document(log_id).set({
            "actor_id": actor_id,
            "action": action,
            "target_type": target_type,
            "target_id": target_id,
            "details": details or {},
            "created_at": _now(),
        })

    # --------------------------------------------------------------------------
    # General Tasks (일반 과제) - Teacher
    # --------------------------------------------------------------------------

    def save_general_task(self, actor, payload):
        if not isinstance(payload, dict):
            raise IdentityError("입력 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
        class_id = payload.get("class_id")
        if not class_id or not isinstance(class_id, str):
            raise IdentityError("학급을 확인해 주세요.", 400, "INVALID_REQUEST")

        self._teacher_check(actor, class_id, "assign")

        title = _text(payload.get("title"), "과제 제목", 200, True)
        description = _text(payload.get("description", ""), "과제 안내", 10000, False)
        due_at = _parse_iso_date(payload.get("due_at"))

        target_type = payload.get("target_type", "all")
        if target_type not in {"all", "selected"}:
            raise IdentityError("배정 대상 유형을 확인해 주세요.", 400, "INVALID_REQUEST")

        raw_targets = payload.get("target_student_ids", [])
        if target_type == "selected":
            if not isinstance(raw_targets, list) or not raw_targets:
                raise IdentityError("선택 배정할 학생을 지정해 주세요.", 400, "INVALID_REQUEST")
            target_student_ids = [str(sid).strip() for sid in raw_targets if str(sid).strip()]
            for sid in target_student_ids:
                mem = self.db.collection("classMemberships").document(f"{class_id}__{sid}").get()
                if not mem.exists or (mem.to_dict() or {}).get("active") is not True:
                    raise IdentityError("해당 학급에 소속된 학생만 선택할 수 있습니다.", 403, "CLASS_ACCESS_DENIED")
        else:
            target_student_ids = []

        status = payload.get("status", "draft")
        if status not in {"draft", "published", "archived"}:
            raise IdentityError("과제 상태를 확인해 주세요.", 400, "INVALID_REQUEST")

        task_id = payload.get("id")
        previous_status = None
        previous_due_at = None
        now_dt = _now()
        task_ref = self.db.collection("generalTasks").document(task_id if task_id else _task_uuid())

        if task_id:
            snap = task_ref.get()
            if not snap.exists:
                raise IdentityError("과제를 찾을 수 없습니다.", 404, "TASK_NOT_FOUND")
            existing = snap.to_dict() or {}
            previous_status = existing.get("status")
            previous_due_at = existing.get("due_at")
            if existing.get("class_id") != class_id:
                raise IdentityError("학급 정보가 일치하지 않습니다.", 403, "CLASS_ACCESS_DENIED")
            doc_data = {
                "title": title,
                "description": description,
                "due_at": due_at,
                "target_type": target_type,
                "target_student_ids": target_student_ids,
                "status": status,
                "updated_at": now_dt,
            }
            task_ref.update(doc_data)
            self._audit(actor["id"], "update_general_task", "general_task", task_id, {"status": status})
        else:
            task_id = task_ref.id
            doc_data = {
                "id": task_id,
                "class_id": class_id,
                "author_id": actor["id"],
                "title": title,
                "description": description,
                "due_at": due_at,
                "target_type": target_type,
                "target_student_ids": target_student_ids,
                "status": status,
                "created_at": now_dt,
                "updated_at": now_dt,
            }
            task_ref.set(doc_data)
            self._audit(actor["id"], "create_general_task", "general_task", task_id, {"status": status})

        if status == "published":
            self._ensure_task_records(task_id, class_id, target_type, target_student_ids)

        if status == "published" and self._notification_provider and (
                previous_status != "published" or (due_at and due_at != previous_due_at)):
            try:
                self._notification_provider().notify_class_event(
                    "assignment", class_id, f"general-task:{task_id}:published:{now_dt.isoformat()}",
                    student_ids=target_student_ids if target_type == "selected" else None,
                    due_at=due_at, entity_type="general_task", entity_id=task_id,
                    notify_now=previous_status != "published")
            except Exception:
                pass

        return self._format_task(task_ref.get().to_dict() or doc_data)

    def _ensure_task_records(self, task_id, class_id, target_type, target_student_ids):
        if target_type == "selected":
            student_ids = target_student_ids
        else:
            student_ids = []
            for snap in self.db.collection("classMemberships").where("class_id", "==", class_id).stream():
                data = snap.to_dict() or {}
                if data.get("active") is True and data.get("student_id"):
                    student_ids.append(data["student_id"])

        now_dt = _now()
        for sid in student_ids:
            record_id = f"{task_id}__{sid}"
            rec_ref = self.db.collection("generalTaskRecords").document(record_id)
            @self.identity._transactional
            def initialize(tx):
                if rec_ref.get(transaction=tx).exists:
                    return
                tx.create(rec_ref, {
                    "id": record_id,
                    "task_id": task_id,
                    "class_id": class_id,
                    "student_id": sid,
                    "status": "assigned",
                    "revision": 1,
                    "completed_at": None,
                    "verified_at": None,
                    "revision_requested_at": None,
                    "revision_note": "",
                    "exemption_reason": "",
                    "created_at": now_dt,
                    "updated_at": now_dt,
                })
            initialize(self.db.transaction())

    def _format_task(self, data):
        data = dict(data)
        if "created_at" in data:
            data["created_at"] = _iso(data["created_at"])
        if "updated_at" in data:
            data["updated_at"] = _iso(data["updated_at"])
        return data

    def _format_record(self, data):
        data = dict(data)
        for key in ("created_at", "updated_at", "completed_at", "verified_at", "revision_requested_at"):
            if key in data and data[key]:
                data[key] = _iso(data[key])
        return data

    def set_general_task_status(self, actor, payload):
        if not isinstance(payload, dict):
            raise IdentityError("입력 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
        task_id = payload.get("id")
        status = payload.get("status")
        if not task_id or status not in {"draft", "published", "archived"}:
            raise IdentityError("과제 식별자와 변경할 상태를 확인해 주세요.", 400, "INVALID_REQUEST")

        task_ref = self.db.collection("generalTasks").document(task_id)
        snap = task_ref.get()
        if not snap.exists:
            raise IdentityError("과제를 찾을 수 없습니다.", 404, "TASK_NOT_FOUND")
        task = snap.to_dict() or {}
        self._teacher_check(actor, task.get("class_id"), "assign")
        previous_status = task.get("status")

        now_dt = _now()
        task_ref.update({"status": status, "updated_at": now_dt})
        if status == "published":
            self._ensure_task_records(
                task_id, task.get("class_id"), task.get("target_type", "all"),
                task.get("target_student_ids", [])
            )
        self._audit(actor["id"], "set_general_task_status", "general_task", task_id, {"status": status})
        updated = task_ref.get().to_dict() or {}
        if status == "published" and previous_status != "published" and self._notification_provider:
            try:
                selected_ids = (task.get("target_student_ids", [])
                                if task.get("target_type") == "selected" else None)
                self._notification_provider().notify_class_event(
                    "assignment", task.get("class_id"),
                    f"general-task:{task_id}:published:{now_dt.isoformat()}",
                    student_ids=selected_ids, due_at=task.get("due_at"),
                    entity_type="general_task", entity_id=task_id)
            except Exception:
                pass
        return self._format_task(updated)

    def get_general_tasks(self, actor, class_id=None, status=None):
        if not isinstance(actor, dict) or not actor.get("role"):
            raise IdentityError("인증 정보가 필요합니다.", 401, "UNAUTHORIZED")

        if actor["role"] == "teacher":
            if not class_id:
                raise IdentityError("학급을 선택해 주세요.", 400, "INVALID_REQUEST")
            self._teacher_check(actor, class_id, "read")
            query = self.db.collection("generalTasks").where("class_id", "==", class_id)
            if status:
                query = query.where("status", "==", status)

            tasks = []
            for snap in query.stream():
                t = self._format_task(snap.to_dict() or {})
                t["stats"] = self._compute_task_stats(t["id"])
                tasks.append(t)
            tasks.sort(key=lambda x: str(x.get("created_at") or ""), reverse=True)
            return tasks

        elif actor["role"] == "student":
            class_ids = self._student_check(actor, class_id)
            if not class_ids:
                return []

            student_tasks = []
            for cid in class_ids:
                for snap in self.db.collection("generalTasks").where("class_id", "==", cid).where("status", "==", "published").stream():
                    raw_task = snap.to_dict() or {}
                    targets = raw_task.get("target_student_ids") or []
                    if raw_task.get("target_type") == "selected" and actor["id"] not in targets:
                        continue

                    # Fetch student's record
                    rec_ref = self.db.collection("generalTaskRecords").document(f"{raw_task['id']}__{actor['id']}")
                    rec_snap = rec_ref.get()
                    if rec_snap.exists:
                        student_rec = self._format_record(rec_snap.to_dict() or {})
                    else:
                        student_rec = {
                            "id": f"{raw_task['id']}__{actor['id']}",
                            "task_id": raw_task["id"],
                            "class_id": raw_task["class_id"],
                            "student_id": actor["id"],
                            "status": "assigned",
                            "completed_at": None,
                            "verified_at": None,
                            "revision_requested_at": None,
                            "revision_note": "",
                            "exemption_reason": "",
                            "revision": 1,
                        }

                    # Sanitize task fields: do NOT expose target_student_ids, target_type, or author_id
                    student_tasks.append({
                        "id": raw_task["id"],
                        "class_id": raw_task["class_id"],
                        "title": raw_task["title"],
                        "description": raw_task.get("description", ""),
                        "due_at": _iso(raw_task.get("due_at")),
                        "status": raw_task.get("status"),
                        "created_at": _iso(raw_task.get("created_at")),
                        "record": student_rec,
                    })
            student_tasks.sort(key=lambda x: str(x.get("created_at") or ""), reverse=True)
            return student_tasks

        raise IdentityError("접근 권한이 없습니다.", 403, "ACCESS_DENIED")

    def _compute_task_stats(self, task_id):
        counts = {"assigned": 0, "completed": 0, "verified": 0, "needs_revision": 0, "exempted": 0, "cancelled": 0}
        total = 0
        for snap in self.db.collection("generalTaskRecords").where("task_id", "==", task_id).stream():
            data = snap.to_dict() or {}
            st = data.get("status", "assigned")
            if st in counts:
                counts[st] += 1
            total += 1
        return {**counts, "total_records": total}

    def get_general_task_records(self, actor, task_id):
        if not task_id:
            raise IdentityError("과제 식별자를 확인해 주세요.", 400, "INVALID_REQUEST")
        task_ref = self.db.collection("generalTasks").document(task_id)
        snap = task_ref.get()
        if not snap.exists:
            raise IdentityError("과제를 찾을 수 없습니다.", 404, "TASK_NOT_FOUND")
        task = snap.to_dict() or {}
        self._teacher_check(actor, task.get("class_id"), "read")

        records = []
        for r_snap in self.db.collection("generalTaskRecords").where("task_id", "==", task_id).stream():
            rec = self._format_record(r_snap.to_dict() or {})
            sid = rec.get("student_id")
            # Enhance with student info
            mem_snap = self.db.collection("classMemberships").document(f"{task.get('class_id')}__{sid}").get()
            mem_data = mem_snap.to_dict() or {} if mem_snap.exists else {}
            rec["student_name"] = mem_data.get("name") or mem_data.get("display_name") or sid
            rec["student_number"] = mem_data.get("number", "")
            records.append(rec)

        def sort_key(x):
            try:
                num = int(x.get("student_number") or 9999)
            except ValueError:
                num = 9999
            return (num, str(x.get("student_name") or ""))

        records.sort(key=sort_key)
        return {
            "task": {
                "id": task["id"],
                "class_id": task["class_id"],
                "title": task["title"],
                "due_at": task.get("due_at"),
                "status": task["status"],
            },
            "records": records,
            "summary": self._compute_task_stats(task_id),
        }

    # --------------------------------------------------------------------------
    # General Tasks (일반 과제) - Student Completion
    # --------------------------------------------------------------------------

    def complete_general_task(self, actor, payload):
        if not isinstance(payload, dict):
            raise IdentityError("입력 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
        task_id = payload.get("task_id")
        if not task_id:
            raise IdentityError("과제 식별자를 확인해 주세요.", 400, "INVALID_REQUEST")
        expected_revision = payload.get("expected_revision")

        if not isinstance(actor, dict) or actor.get("role") != "student":
            raise IdentityError("학생 권한이 필요합니다.", 403, "ACCESS_DENIED")

        task_ref = self.db.collection("generalTasks").document(task_id)
        task_snap = task_ref.get()
        if not task_snap.exists:
            raise IdentityError("과제를 찾을 수 없습니다.", 404, "TASK_NOT_FOUND")
        task = task_snap.to_dict() or {}
        if task.get("status") != "published":
            raise IdentityError("진행 중인 과제만 완료 처리할 수 있습니다.", 404, "TASK_NOT_ACTIVE")

        self.identity.authorize_student_class(actor["id"], task.get("class_id"))

        targets = task.get("target_student_ids") or []
        if task.get("target_type") == "selected" and actor["id"] not in targets:
            raise IdentityError("본인에게 배정된 과제만 완료할 수 있습니다.", 403, "CLASS_ACCESS_DENIED")

        record_id = f"{task_id}__{actor['id']}"
        rec_ref = self.db.collection("generalTaskRecords").document(record_id)
        now_dt = _now()
        transaction = self.db.transaction()

        @self.identity._transactional
        def run_complete(tx):
            rec_snap = rec_ref.get(transaction=tx)
            if not rec_snap.exists:
                doc_data = {
                    "id": record_id,
                    "task_id": task_id,
                    "class_id": task.get("class_id"),
                    "student_id": actor["id"],
                    "status": "completed",
                    "completed_at": now_dt,
                    "verified_at": None,
                    "revision_requested_at": None,
                    "revision_note": "",
                    "exemption_reason": "",
                    "revision": 2,
                    "created_at": now_dt,
                    "updated_at": now_dt,
                }
                tx.set(rec_ref, doc_data)
                return {
                    "id": record_id,
                    "task_id": task_id,
                    "status": "completed",
                    "completed_at": _iso(now_dt),
                    "revision": 2,
                    "already_completed": False,
                    "_audit": True,
                }

            rec = rec_snap.to_dict() or {}
            current_rev = rec.get("revision", 1)
            if expected_revision is not None and int(expected_revision) != current_rev:
                raise IdentityError("과제 상태가 변경되었습니다. 새로고침 후 다시 시도해 주세요.", 409, "CONCURRENCY_CONFLICT")

            if rec.get("status") in {"completed", "verified"}:
                return {
                    "id": record_id,
                    "task_id": task_id,
                    "status": rec.get("status"),
                    "completed_at": _iso(rec.get("completed_at")),
                    "verified_at": _iso(rec.get("verified_at")),
                    "revision": current_rev,
                    "already_completed": True,
                    "_audit": False,
                }

            if rec.get("status") in {"exempted", "cancelled"}:
                raise IdentityError("면제되거나 취소된 과제는 완료 처리할 수 없습니다.", 400, "INVALID_STATE")

            new_rev = current_rev + 1
            tx.update(rec_ref, {
                "status": "completed",
                "completed_at": now_dt,
                "revision": new_rev,
                "updated_at": now_dt,
            })
            return {
                "id": record_id,
                "task_id": task_id,
                "status": "completed",
                "completed_at": _iso(now_dt),
                "revision": new_rev,
                "already_completed": False,
                "_audit": True,
            }

        res = run_complete(transaction)
        if res.pop("_audit", False):
            self._audit(actor["id"], "complete_general_task", "general_task_record", record_id)
        return res

    # --------------------------------------------------------------------------
    # General Tasks (일반 과제) - Teacher Verification & Exemption
    # --------------------------------------------------------------------------

    def verify_general_task_record(self, actor, payload):
        if not isinstance(actor, dict) or actor.get("role") != "teacher":
            raise IdentityError("교사 권한이 필요합니다.", 403, "CLASS_ACCESS_DENIED")
        if not isinstance(payload, dict):
            raise IdentityError("입력 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
        task_id = payload.get("task_id")
        student_id = payload.get("student_id")
        expected_revision = payload.get("expected_revision")
        if not task_id or not student_id:
            raise IdentityError("과제 및 학생 식별자를 확인해 주세요.", 400, "INVALID_REQUEST")

        task_ref = self.db.collection("generalTasks").document(task_id)
        task_snap = task_ref.get()
        if not task_snap.exists:
            raise IdentityError("과제를 찾을 수 없습니다.", 404, "TASK_NOT_FOUND")
        task = task_snap.to_dict() or {}
        self._teacher_check(actor, task.get("class_id"), "grade")

        record_id = f"{task_id}__{student_id}"
        rec_ref = self.db.collection("generalTaskRecords").document(record_id)
        now_dt = _now()
        transaction = self.db.transaction()

        @self.identity._transactional
        def run_verify(tx):
            rec_snap = rec_ref.get(transaction=tx)
            if not rec_snap.exists:
                raise IdentityError("해당 학생의 과제 기록을 찾을 수 없습니다.", 404, "RECORD_NOT_FOUND")

            rec = rec_snap.to_dict() or {}
            current_rev = rec.get("revision", 1)
            if expected_revision is not None and int(expected_revision) != current_rev:
                raise IdentityError("과제 상태가 변경되었습니다. 새로고침 후 다시 시도해 주세요.", 409, "CONCURRENCY_CONFLICT")

            if rec.get("status") == "verified":
                return {**self._format_record(rec), "_audit": False}

            if rec.get("status") != "completed":
                if rec.get("status") == "assigned":
                    raise IdentityError("학생이 완료한 과제만 확인할 수 있습니다.", 400, "INVALID_STATE")
                if rec.get("status") == "needs_revision":
                    raise IdentityError("보완 후 학생이 재완료한 과제만 확인할 수 있습니다.", 400, "INVALID_STATE")
                raise IdentityError("완료 상태인 과제만 확인할 수 있습니다.", 400, "INVALID_STATE")

            new_rev = current_rev + 1
            tx.update(rec_ref, {
                "status": "verified",
                "verified_at": now_dt,
                "revision": new_rev,
                "updated_at": now_dt,
            })
            updated = dict(rec)
            updated.update({"status": "verified", "verified_at": now_dt, "revision": new_rev, "updated_at": now_dt})
            return {**self._format_record(updated), "_audit": True}

        res = run_verify(transaction)
        if res.pop("_audit", False):
            self._audit(actor["id"], "verify_general_task", "general_task_record", record_id,
                        {"student_id": student_id, "task_id": task_id})
        return res

    def request_general_task_revision(self, actor, payload):
        if not isinstance(actor, dict) or actor.get("role") != "teacher":
            raise IdentityError("교사 권한이 필요합니다.", 403, "CLASS_ACCESS_DENIED")
        if not isinstance(payload, dict):
            raise IdentityError("입력 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
        task_id = payload.get("task_id")
        student_id = payload.get("student_id")
        expected_revision = payload.get("expected_revision")
        note = _text(payload.get("revision_note", ""), "재확인 안내 문구", 2000, True)

        if not task_id or not student_id:
            raise IdentityError("과제 및 학생 식별자를 확인해 주세요.", 400, "INVALID_REQUEST")

        task_ref = self.db.collection("generalTasks").document(task_id)
        task_snap = task_ref.get()
        if not task_snap.exists:
            raise IdentityError("과제를 찾을 수 없습니다.", 404, "TASK_NOT_FOUND")
        task = task_snap.to_dict() or {}
        self._teacher_check(actor, task.get("class_id"), "grade")

        record_id = f"{task_id}__{student_id}"
        rec_ref = self.db.collection("generalTaskRecords").document(record_id)
        now_dt = _now()
        transaction = self.db.transaction()

        @self.identity._transactional
        def run_revision(tx):
            rec_snap = rec_ref.get(transaction=tx)
            if not rec_snap.exists:
                raise IdentityError("해당 학생의 과제 기록을 찾을 수 없습니다.", 404, "RECORD_NOT_FOUND")

            rec = rec_snap.to_dict() or {}
            current_rev = rec.get("revision", 1)
            if expected_revision is not None and int(expected_revision) != current_rev:
                raise IdentityError("과제 상태가 변경되었습니다. 새로고침 후 다시 시도해 주세요.", 409, "CONCURRENCY_CONFLICT")

            if rec.get("status") != "completed":
                if rec.get("status") == "assigned":
                    raise IdentityError("학생이 완료한 과제에만 보완을 요청할 수 있습니다.", 400, "INVALID_STATE")
                if rec.get("status") == "needs_revision":
                    raise IdentityError("이미 보완 요청 중인 과제입니다.", 400, "INVALID_STATE")
                if rec.get("status") == "verified":
                    raise IdentityError("확인 완료된 과제는 확인 취소 후 보완을 요청해 주세요.", 400, "INVALID_STATE")
                raise IdentityError("완료 상태인 과제에만 보완을 요청할 수 있습니다.", 400, "INVALID_STATE")

            new_rev = current_rev + 1
            tx.update(rec_ref, {
                "status": "needs_revision",
                "revision_note": note,
                "revision_requested_at": now_dt,
                "revision": new_rev,
                "updated_at": now_dt,
            })
            updated = dict(rec)
            updated.update({"status": "needs_revision", "revision_note": note, "revision_requested_at": now_dt, "revision": new_rev, "updated_at": now_dt})
            return {**self._format_record(updated), "_audit": True}

        res = run_revision(transaction)
        if res.pop("_audit", False):
            self._audit(actor["id"], "request_task_revision", "general_task_record", record_id,
                        {"student_id": student_id, "revision_note": note})
        return res

    def exempt_general_task_record(self, actor, payload):
        if not isinstance(actor, dict) or actor.get("role") != "teacher":
            raise IdentityError("교사 권한이 필요합니다.", 403, "CLASS_ACCESS_DENIED")
        if not isinstance(payload, dict):
            raise IdentityError("입력 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
        task_id = payload.get("task_id")
        student_id = payload.get("student_id")
        target_status = payload.get("status", "exempted")
        expected_revision = payload.get("expected_revision")
        reason = _text(payload.get("reason", ""), "사유", 1000, True)

        if not task_id or not student_id:
            raise IdentityError("과제 및 학생 식별자를 확인해 주세요.", 400, "INVALID_REQUEST")
        if target_status not in {"exempted", "cancelled"}:
            raise IdentityError("면제 또는 취소 상태를 지정해 주세요.", 400, "INVALID_REQUEST")

        task_ref = self.db.collection("generalTasks").document(task_id)
        task_snap = task_ref.get()
        if not task_snap.exists:
            raise IdentityError("과제를 찾을 수 없습니다.", 404, "TASK_NOT_FOUND")
        task = task_snap.to_dict() or {}
        self._teacher_check(actor, task.get("class_id"), "assign")

        record_id = f"{task_id}__{student_id}"
        rec_ref = self.db.collection("generalTaskRecords").document(record_id)
        now_dt = _now()
        transaction = self.db.transaction()

        @self.identity._transactional
        def run_exempt(tx):
            rec_snap = rec_ref.get(transaction=tx)
            if not rec_snap.exists:
                raise IdentityError("해당 학생의 과제 기록을 찾을 수 없습니다.", 404, "RECORD_NOT_FOUND")

            rec = rec_snap.to_dict() or {}
            current_rev = rec.get("revision", 1)
            if expected_revision is not None and int(expected_revision) != current_rev:
                raise IdentityError("과제 상태가 변경되었습니다. 새로고침 후 다시 시도해 주세요.", 409, "CONCURRENCY_CONFLICT")

            new_rev = current_rev + 1
            tx.update(rec_ref, {
                "status": target_status,
                "exemption_reason": reason,
                "revision": new_rev,
                "updated_at": now_dt,
            })
            updated = dict(rec)
            updated.update({"status": target_status, "exemption_reason": reason, "revision": new_rev, "updated_at": now_dt})
            return {**self._format_record(updated), "_audit": True}

        res = run_exempt(transaction)
        if res.pop("_audit", False):
            self._audit(actor["id"], "exempt_general_task", "general_task_record", record_id,
                        {"student_id": student_id, "status": target_status, "reason": reason})
        return res

    def reopen_general_task_record(self, actor, payload):
        if not isinstance(actor, dict) or actor.get("role") != "teacher":
            raise IdentityError("교사 권한이 필요합니다.", 403, "CLASS_ACCESS_DENIED")
        if not isinstance(payload, dict):
            raise IdentityError("입력 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
        task_id = payload.get("task_id")
        student_id = payload.get("student_id")
        expected_revision = payload.get("expected_revision")
        reason = _text(payload.get("reason", ""), "사유", 1000, True)
        target_status = payload.get("status", "completed")
        revision_note = payload.get("revision_note", "")

        if not task_id or not student_id:
            raise IdentityError("과제 및 학생 식별자를 확인해 주세요.", 400, "INVALID_REQUEST")
        if target_status not in {"completed", "needs_revision", "assigned"}:
            raise IdentityError("재개할 상태를 확인해 주세요.", 400, "INVALID_REQUEST")

        task_ref = self.db.collection("generalTasks").document(task_id)
        task_snap = task_ref.get()
        if not task_snap.exists:
            raise IdentityError("과제를 찾을 수 없습니다.", 404, "TASK_NOT_FOUND")
        task = task_snap.to_dict() or {}
        self._teacher_check(actor, task.get("class_id"), "grade")

        record_id = f"{task_id}__{student_id}"
        rec_ref = self.db.collection("generalTaskRecords").document(record_id)
        now_dt = _now()
        transaction = self.db.transaction()

        @self.identity._transactional
        def run_reopen(tx):
            rec_snap = rec_ref.get(transaction=tx)
            if not rec_snap.exists:
                raise IdentityError("해당 학생의 과제 기록을 찾을 수 없습니다.", 404, "RECORD_NOT_FOUND")

            rec = rec_snap.to_dict() or {}
            current_rev = rec.get("revision", 1)
            if expected_revision is not None and int(expected_revision) != current_rev:
                raise IdentityError("과제 상태가 변경되었습니다. 새로고침 후 다시 시도해 주세요.", 409, "CONCURRENCY_CONFLICT")

            if rec.get("status") not in {"verified", "exempted", "cancelled"}:
                raise IdentityError("확인 완료 또는 면제/취소된 과제만 재개할 수 있습니다.", 400, "INVALID_STATE")

            new_rev = current_rev + 1
            note_to_save = revision_note.strip() if revision_note else rec.get("revision_note", "")
            tx.update(rec_ref, {
                "status": target_status,
                "verified_at": None,
                "revision_note": note_to_save,
                "revision_requested_at": now_dt if target_status == "needs_revision" else rec.get("revision_requested_at"),
                "exemption_reason": "",
                "revision": new_rev,
                "updated_at": now_dt,
            })
            updated = dict(rec)
            updated.update({
                "status": target_status,
                "verified_at": None,
                "revision_note": note_to_save,
                "revision_requested_at": now_dt if target_status == "needs_revision" else rec.get("revision_requested_at"),
                "exemption_reason": "",
                "revision": new_rev,
                "updated_at": now_dt,
            })
            return {**self._format_record(updated), "_audit": True}

        res = run_reopen(transaction)
        if res.pop("_audit", False):
            self._audit(actor["id"], "reopen_general_task", "general_task_record", record_id,
                        {"student_id": student_id, "task_id": task_id, "reason": reason, "target_status": target_status})
        return res

    # --------------------------------------------------------------------------
    # Announcements (알림장) - Teacher & Student
    # --------------------------------------------------------------------------

    def save_announcement(self, actor, payload):
        if not isinstance(payload, dict):
            raise IdentityError("입력 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
        class_id = payload.get("class_id")
        if not class_id or not isinstance(class_id, str):
            raise IdentityError("학급을 확인해 주세요.", 400, "INVALID_REQUEST")

        self._teacher_check(actor, class_id, "publish")

        title = _text(payload.get("title"), "공지 제목", 200, True)
        content = _text(payload.get("content", ""), "공지 내용", 20000, False)
        status = payload.get("status", "draft")
        if status not in {"draft", "published", "archived"}:
            raise IdentityError("공지 상태를 확인해 주세요.", 400, "INVALID_REQUEST")

        require_recheck = bool(payload.get("require_recheck") is True)
        announcement_id = payload.get("id")
        was_published = False
        previous_version = None
        now_dt = _now()
        ann_ref = self.db.collection("announcements").document(announcement_id if announcement_id else _task_uuid())

        if announcement_id:
            snap = ann_ref.get()
            if not snap.exists:
                raise IdentityError("공지를 찾을 수 없습니다.", 404, "ANNOUNCEMENT_NOT_FOUND")
            existing = snap.to_dict() or {}
            was_published = existing.get("status") == "published"
            if existing.get("class_id") != class_id:
                raise IdentityError("학급 정보가 일치하지 않습니다.", 403, "CLASS_ACCESS_DENIED")

            new_version = existing.get("version", 1)
            if existing.get("status") == "published" or status == "published":
                if existing.get("title") != title or existing.get("content") != content or existing.get("require_recheck") != require_recheck:
                    new_version += 1
            previous_version = existing.get("version", 1)

            published_at = existing.get("published_at")
            if status == "published" and not published_at:
                published_at = now_dt

            ann_ref.update({
                "title": title,
                "content": content,
                "status": status,
                "version": new_version,
                "require_recheck": require_recheck,
                "published_at": published_at,
                "updated_at": now_dt,
            })
            self._audit(actor["id"], "update_announcement", "announcement", announcement_id,
                        {"version": new_version, "status": status})
        else:
            announcement_id = ann_ref.id
            published_at = now_dt if status == "published" else None
            doc_data = {
                "id": announcement_id,
                "class_id": class_id,
                "author_id": actor["id"],
                "title": title,
                "content": content,
                "status": status,
                "version": 1,
                "require_recheck": require_recheck,
                "published_at": published_at,
                "created_at": now_dt,
                "updated_at": now_dt,
            }
            ann_ref.set(doc_data)
            self._audit(actor["id"], "create_announcement", "announcement", announcement_id,
                        {"version": 1, "status": status})

        result = self._format_announcement(ann_ref.get().to_dict() or {})
        if status == "published" and self._notification_provider and (
                not was_published or result.get("version") != previous_version):
            try:
                self._notification_provider().notify_class_event(
                    "notice", class_id,
                    f"announcement:{announcement_id}:v{result.get('version', 1)}:{now_dt.isoformat()}")
            except Exception:
                pass
        return result

    def _format_announcement(self, data):
        data = dict(data)
        for key in ("created_at", "updated_at", "published_at"):
            if key in data and data[key]:
                data[key] = _iso(data[key])
        return data

    def set_announcement_status(self, actor, payload):
        if not isinstance(payload, dict):
            raise IdentityError("입력 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
        announcement_id = payload.get("id")
        status = payload.get("status")
        if not announcement_id or status not in {"draft", "published", "archived"}:
            raise IdentityError("공지 식별자와 상태를 확인해 주세요.", 400, "INVALID_REQUEST")

        ann_ref = self.db.collection("announcements").document(announcement_id)
        snap = ann_ref.get()
        if not snap.exists:
            raise IdentityError("공지를 찾을 수 없습니다.", 404, "ANNOUNCEMENT_NOT_FOUND")
        ann = snap.to_dict() or {}
        self._teacher_check(actor, ann.get("class_id"), "publish")

        now_dt = _now()
        was_published = ann.get("status") == "published"
        published_at = ann.get("published_at")
        if status == "published" and not published_at:
            published_at = now_dt

        ann_ref.update({"status": status, "published_at": published_at, "updated_at": now_dt})
        self._audit(actor["id"], "set_announcement_status", "announcement", announcement_id, {"status": status})
        result = self._format_announcement(ann_ref.get().to_dict() or {})
        if status == "published" and not was_published and self._notification_provider:
            try:
                self._notification_provider().notify_class_event(
                    "notice", ann.get("class_id"),
                    f"announcement:{announcement_id}:v{result.get('version', 1)}:{now_dt.isoformat()}")
            except Exception:
                pass
        return result

    def get_announcements(self, actor, class_id=None):
        if not isinstance(actor, dict) or not actor.get("role"):
            raise IdentityError("인증 정보가 필요합니다.", 401, "UNAUTHORIZED")

        if actor["role"] == "teacher":
            if not class_id:
                raise IdentityError("학급을 선택해 주세요.", 400, "INVALID_REQUEST")
            self._teacher_check(actor, class_id, "read")

            # Count total active students in class
            total_students = 0
            for snap in self.db.collection("classMemberships").where("class_id", "==", class_id).stream():
                if (snap.to_dict() or {}).get("active") is True:
                    total_students += 1

            announcements = []
            for snap in self.db.collection("announcements").where("class_id", "==", class_id).stream():
                ann = self._format_announcement(snap.to_dict() or {})
                ack_count = 0
                for r_snap in self.db.collection("announcementReads").where("announcement_id", "==", ann["id"]).stream():
                    r_data = r_snap.to_dict() or {}
                    if r_data.get("acknowledged_version") == ann.get("version"):
                        ack_count += 1
                ann["stats"] = {
                    "total_students": total_students,
                    "acknowledged_count": ack_count,
                    "unacknowledged_count": max(0, total_students - ack_count),
                }
                announcements.append(ann)
            announcements.sort(key=lambda x: str(x.get("created_at") or ""), reverse=True)
            return announcements

        elif actor["role"] == "student":
            class_ids = self._student_check(actor, class_id)
            if not class_ids:
                return []

            announcements = []
            for cid in class_ids:
                for snap in self.db.collection("announcements").where("class_id", "==", cid).where("status", "==", "published").stream():
                    ann = self._format_announcement(snap.to_dict() or {})
                    read_ref = self.db.collection("announcementReads").document(f"{ann['id']}__{actor['id']}")
                    read_snap = read_ref.get()
                    read_rec = read_snap.to_dict() or {} if read_snap.exists else {}

                    ack_version = read_rec.get("acknowledged_version", 0)
                    ack_at = _iso(read_rec.get("acknowledged_at"))

                    needs_recheck = False
                    if ack_version == 0:
                        needs_recheck = True
                    elif ann.get("require_recheck") and ack_version < ann.get("version", 1):
                        needs_recheck = True

                    ann["read_status"] = {
                        "acknowledged": ack_version > 0,
                        "acknowledged_version": ack_version,
                        "acknowledged_at": ack_at,
                        "needs_recheck": needs_recheck,
                        "is_latest_version": ack_version == ann.get("version", 1),
                    }
                    announcements.append(ann)
            announcements.sort(key=lambda x: (str(x.get("published_at") or ""), str(x.get("created_at") or "")), reverse=True)
            return announcements

        raise IdentityError("접근 권한이 없습니다.", 403, "ACCESS_DENIED")

    def get_announcement_reads(self, actor, announcement_id):
        if not announcement_id:
            raise IdentityError("공지 식별자를 확인해 주세요.", 400, "INVALID_REQUEST")
        ann_ref = self.db.collection("announcements").document(announcement_id)
        snap = ann_ref.get()
        if not snap.exists:
            raise IdentityError("공지를 찾을 수 없습니다.", 404, "ANNOUNCEMENT_NOT_FOUND")
        ann = self._format_announcement(snap.to_dict() or {})
        self._teacher_check(actor, ann.get("class_id"), "read")

        # Map student reads
        reads_map = {}
        for r_snap in self.db.collection("announcementReads").where("announcement_id", "==", announcement_id).stream():
            r_data = r_snap.to_dict() or {}
            sid = r_data.get("student_id")
            if sid:
                reads_map[sid] = r_data

        reads = []
        for m_snap in self.db.collection("classMemberships").where("class_id", "==", ann.get("class_id")).stream():
            m_data = m_snap.to_dict() or {}
            if m_data.get("active") is not True:
                continue
            sid = m_data.get("student_id")
            r_rec = reads_map.get(sid, {})
            ack_v = r_rec.get("acknowledged_version", 0)
            reads.append({
                "student_id": sid,
                "student_name": m_data.get("name") or m_data.get("display_name") or sid,
                "student_number": m_data.get("number", ""),
                "acknowledged_version": ack_v,
                "acknowledged_at": _iso(r_rec.get("acknowledged_at")),
                "acknowledged": ack_v > 0,
                "is_current_version": ack_v == ann.get("version", 1),
            })

        def sort_key(x):
            try:
                num = int(x.get("student_number") or 9999)
            except ValueError:
                num = 9999
            return (num, str(x.get("student_name") or ""))

        reads.sort(key=sort_key)
        return {
            "announcement": {
                "id": ann["id"],
                "class_id": ann["class_id"],
                "title": ann["title"],
                "version": ann.get("version", 1),
                "require_recheck": ann.get("require_recheck", False),
                "published_at": ann.get("published_at"),
            },
            "reads": reads,
        }

    def acknowledge_announcement(self, actor, payload):
        if not isinstance(payload, dict):
            raise IdentityError("입력 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
        announcement_id = payload.get("announcement_id")
        if not announcement_id:
            raise IdentityError("공지 식별자를 확인해 주세요.", 400, "INVALID_REQUEST")

        if not isinstance(actor, dict) or actor.get("role") != "student":
            raise IdentityError("학생 권한이 필요합니다.", 403, "ACCESS_DENIED")

        ann_ref = self.db.collection("announcements").document(announcement_id)
        snap = ann_ref.get()
        if not snap.exists:
            raise IdentityError("공지를 찾을 수 없습니다.", 404, "ANNOUNCEMENT_NOT_FOUND")
        ann = snap.to_dict() or {}
        if ann.get("status") != "published":
            raise IdentityError("게시 중인 공지만 확인할 수 있습니다.", 404, "ANNOUNCEMENT_NOT_ACTIVE")

        self.identity.authorize_student_class(actor["id"], ann.get("class_id"))

        read_id = f"{announcement_id}__{actor['id']}"
        read_ref = self.db.collection("announcementReads").document(read_id)
        now_dt = _now()
        current_version = ann.get("version", 1)

        read_snap = read_ref.get()
        created_at = (read_snap.to_dict() or {}).get("created_at") if read_snap.exists else now_dt

        read_ref.set({
            "id": read_id,
            "announcement_id": announcement_id,
            "class_id": ann.get("class_id"),
            "student_id": actor["id"],
            "acknowledged_version": current_version,
            "acknowledged_at": now_dt,
            "created_at": created_at,
            "updated_at": now_dt,
        })
        self._audit(actor["id"], "acknowledge_announcement", "announcement_read", read_id,
                    {"announcement_id": announcement_id, "version": current_version})
        return {
            "status": "acknowledged",
            "announcement_id": announcement_id,
            "acknowledged_version": current_version,
            "acknowledged_at": _iso(now_dt),
        }
