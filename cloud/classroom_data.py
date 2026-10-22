"""Small Firestore-backed classroom roster slice for phase 3.

Only class and roster endpoints are enabled here. Assessment, answer, media,
AI, retention, and export APIs remain unavailable until their own contracts
and transactional authorization are implemented.
"""
import hashlib
import secrets
import uuid
from datetime import datetime, timezone

from .identity import IdentityError, _password_hash, _timestamp


CLASS_ACTIONS = ["read", "assign", "grade", "publish", "export", "analyze", "game"]


def _text(value, label, limit, required=True):
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise IdentityError(f"{label}을(를) 확인해 주세요.", 400, "INVALID_REQUEST")
    return value.strip()


def _safe_id(value, label):
    value = _text(value, label, 128)
    if any(char not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for char in value):
        raise IdentityError(f"{label}을(를) 확인해 주세요.", 400, "INVALID_REQUEST")
    return value


def _iso(value):
    return value.isoformat() if isinstance(value, datetime) else value


class ClassroomDataService:
    """Expose only class and roster data after rechecking Firebase identity."""

    def __init__(self, identity_service):
        self.identity = identity_service
        self.db = identity_service.db

    def _teacher_uid(self, actor):
        if not isinstance(actor, dict) or actor.get("role") != "teacher" or not actor.get("id"):
            raise IdentityError("교사 권한이 필요합니다.", 403, "CLASS_ACCESS_DENIED")
        teacher = self.db.collection("teachers").document(actor["id"]).get()
        profile = teacher.to_dict() if teacher.exists else None
        uid = profile.get("uid") if profile else None
        if not isinstance(uid, str) or not uid:
            raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        return uid

    def create_class(self, actor, payload):
        uid = self._teacher_uid(actor)
        teacher_profile = self.identity._teacher_profile(uid)
        name = _text(payload.get("name"), "학급명", 100)
        grade = _text(payload.get("grade", ""), "학년", 30, False)
        section = _text(payload.get("section", ""), "반", 30, False)
        class_id = uuid.uuid4().hex
        created = datetime.now(timezone.utc)
        document = {"id": class_id, "name": name, "grade": grade, "section": section,
                    "owner_id": actor["id"], "active": True, "status": "active",
                    "created_at": created}

        # Stage 4: School affiliation verification
        client_school_id = payload.get("school_id")
        verified_school_id = teacher_profile.get("school_id")
        has_active_membership = (teacher_profile.get("membership_status") == "active" and bool(verified_school_id))

        if client_school_id is not None:
            if not isinstance(client_school_id, str):
                raise IdentityError("학교 ID 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
            if has_active_membership and client_school_id != verified_school_id:
                raise IdentityError("클라이언트가 전송한 임의의 school_id는 허용되지 않습니다.", 400, "INVALID_SCHOOL_ID")
            elif not has_active_membership and client_school_id != "":
                raise IdentityError("소속 학교가 없는 교사는 임의의 school_id를 지정할 수 없습니다.", 403, "MEMBERSHIP_REQUIRED")

        if has_active_membership:
            document["school_id"] = verified_school_id
        batch = self.db.batch()
        batch.create(self.db.collection("classes").document(class_id), document)
        batch.create(self.db.collection("auditLogs").document(uuid.uuid4().hex), {
            "actor_id": actor["id"], "action": "create", "target_type": "class",
            "target_id": class_id, "details": {}, "created_at": created,
        })
        batch.commit()
        return {**document, "teacher_id": actor["id"], "created_at": created.isoformat(),
                "owner": True, "permissions": CLASS_ACTIONS, "subjects": []}

    def list_classes(self, actor):
        uid = self._teacher_uid(actor)
        self.identity._teacher_profile(uid)
        rows = {}
        owner_query = self.db.collection("classes").where("owner_id", "==", actor["id"])
        for snapshot in owner_query.stream():
            data = snapshot.to_dict() or {}
            if data.get("active") is True:
                data["id"] = snapshot.id
                data.update(owner=True, teacher_id=data.get("owner_id"),
                            permissions=CLASS_ACTIONS, subjects=[])
                rows[snapshot.id] = data

        grants = self.db.collection("classTeacherGrants").where("teacher_id", "==", actor["id"]).stream()
        for grant_snapshot in grants:
            grant = grant_snapshot.to_dict() or {}
            class_id = grant.get("class_id")
            if not isinstance(class_id, str) or class_id in rows:
                continue
            try:
                room = self.identity.authorize_teacher_class(uid, class_id, "read", roster=True)
            except IdentityError as error:
                if error.status in {403, 404}:
                    continue
                raise
            rows[class_id] = {**room, "id": class_id, "teacher_id": room.get("owner_id"),
                              "owner": False, "permissions": grant.get("actions", []),
                              "subjects": grant.get("subjects", [])}

        result = list(rows.values())
        result.sort(key=lambda item: (_iso(item.get("created_at")) or "", item.get("id", "")))
        for item in result:
            item["created_at"] = _iso(item.get("created_at"))
        return result

    def list_students(self, actor, class_id):
        uid = self._teacher_uid(actor)
        class_id = _safe_id(class_id, "학급")
        self.identity.authorize_teacher_class(uid, class_id, "read", roster=True)
        members = self.db.collection("classMemberships").where("class_id", "==", class_id).stream()
        result = []
        for member in members:
            membership = member.to_dict() or {}
            if membership.get("active") is not True:
                continue
            student_id = membership.get("student_id")
            if not isinstance(student_id, str) or not student_id:
                continue
            student_snapshot = self.db.collection("students").document(student_id).get()
            student = student_snapshot.to_dict() if student_snapshot.exists else None
            if not student or student.get("active") is not True:
                continue
            result.append({"id": student_id, "name": student.get("name", "학생"),
                           "number": membership.get("number", ""), "login": student.get("login", "")})
        def order(item):
            number = item["number"]
            try:
                numeric = int(number)
            except (ValueError, TypeError):
                numeric = 2**31
            return numeric, item["name"].casefold(), item["id"]
        result.sort(key=order)
        return result

    def save_student(self, actor, payload):
        uid = self._teacher_uid(actor)
        class_id = _safe_id(payload.get("class_id"), "학급")
        room = self.identity.authorize_teacher_class(uid, class_id, "assign")
        if room.get("owner_id") != actor["id"]:
            raise IdentityError("학급 명부 변경은 담당 교사만 할 수 있습니다.", 403, "ROSTER_OWNER_REQUIRED")
        name = _text(payload.get("name"), "학생 이름", 80)
        number = _text(payload.get("number", ""), "번호", 30, False)
        student_id = payload.get("id")
        if student_id:
            student_id = _safe_id(student_id, "학생")
            student_ref = self.db.collection("students").document(student_id)
            member_ref = self.db.collection("classMemberships").document(class_id + "__" + student_id)
            transaction = self.db.transaction()

            @self.identity._transactional
            def update(tx):
                student_snapshot = student_ref.get(transaction=tx)
                member_snapshot = member_ref.get(transaction=tx)
                student = student_snapshot.to_dict() if student_snapshot.exists else None
                member = member_snapshot.to_dict() if member_snapshot.exists else None
                if (not student or student.get("active") is not True or not member
                        or member.get("active") is not True):
                    raise IdentityError("담당 학급의 학생만 수정할 수 있습니다.", 403, "CLASS_ACCESS_DENIED")
                tx.update(student_ref, {"name": name, "updated_at": datetime.now(timezone.utc)})
                tx.update(member_ref, {"number": number, "updated_at": datetime.now(timezone.utc)})
                tx.create(self.db.collection("auditLogs").document(uuid.uuid4().hex), {
                    "actor_id": actor["id"], "action": "update_student", "target_type": "user",
                    "target_id": student_id, "details": {}, "created_at": datetime.now(timezone.utc),
                })

            update(transaction)
            return {"id": student_id}

        student_id = uuid.uuid4().hex
        login = "s-" + student_id[:16]
        code = secrets.token_urlsafe(12)
        salt = secrets.token_hex(16)
        created = datetime.now(timezone.utc)
        student_ref = self.db.collection("students").document(student_id)
        login_ref = self.db.collection("studentLogins").document(hashlib.sha256(login.casefold().encode("utf-8")).hexdigest())
        membership_ref = self.db.collection("classMemberships").document(class_id + "__" + student_id)
        transaction = self.db.transaction()

        @self.identity._transactional
        def create(tx):
            existing = login_ref.get(transaction=tx)
            if existing.exists:
                raise IdentityError("학생 접속 ID를 안전하게 만들지 못했습니다. 다시 시도해 주세요.", 409, "STUDENT_LOGIN_CONFLICT")
            tx.create(student_ref, {"uid": student_id, "login": login, "code_salt": salt,
                                     "code_hash": _password_hash(code, salt), "name": name,
                                     "active": True, "created_at": created})
            tx.create(login_ref, {"student_id": student_id, "created_at": created})
            tx.create(membership_ref, {"student_id": student_id, "class_id": class_id,
                                       "active": True, "number": number, "joined_at": created})
            tx.create(self.db.collection("auditLogs").document(uuid.uuid4().hex), {
                "actor_id": actor["id"], "action": "add_student", "target_type": "class",
                "target_id": class_id, "details": {"student_id": student_id}, "created_at": created,
            })

        create(transaction)
        return {"id": student_id, "login": login, "code": code}
