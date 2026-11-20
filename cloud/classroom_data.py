"""Small Firestore-backed classroom roster slice for phase 3.

Only class and roster endpoints are enabled here. Assessment, answer, media,
AI, retention, and export APIs remain unavailable until their own contracts
and transactional authorization are implemented.
"""
import csv
import hashlib
import hmac
import io
import json
import re
import uuid
from datetime import datetime, timezone

from .identity import IdentityError, _timestamp, grant_is_active


CLASS_ACTIONS = ["read", "assign", "grade", "publish", "export", "analyze", "game", "vote"]

ROSTER_IMPORT_MAX_BYTES = 512 * 1024
# One student import creates three documents (student, login index, membership)
# plus one audit record. Firestore transactions accept at most 500 writes, so
# cap the batch well below that limit while still covering a full class roster.
ROSTER_IMPORT_MAX_ROWS = 100
ROSTER_IMPORT_PREVIEW_ROWS = 20
ROSTER_HEADER_ALIASES = {
    "name": ("이름", "성명", "학생명", "학생 이름"),
    "number": ("번호", "학번", "반번호", "학생번호"),
}
_ROSTER_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _csv_cell(value, label, limit, required=True):
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise IdentityError(f"{label}을(를) 확인해 주세요.", 400, "INVALID_REQUEST")
    value = " ".join(value.split())
    if len(value) > limit or _ROSTER_CONTROL.search(value) or (required and not value):
        raise IdentityError(f"{label}을(를) 확인해 주세요.", 400, "INVALID_REQUEST")
    return value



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

    def _teacher_name(self, teacher_id):
        if not isinstance(teacher_id, str) or not teacher_id:
            return ""
        snap = self.db.collection("teachers").document(teacher_id).get()
        data = snap.to_dict() if snap.exists else None
        name = (data or {}).get("name")
        return name if isinstance(name, str) else ""

    def _teacher_uid(self, actor):
        if not isinstance(actor, dict) or actor.get("role") != "teacher" or not actor.get("id"):
            raise IdentityError("교사 권한이 필요합니다.", 403, "CLASS_ACCESS_DENIED")
        teacher = self.db.collection("teachers").document(actor["id"]).get()
        profile = teacher.to_dict() if teacher.exists else None
        uid = profile.get("uid") if profile else None
        if not isinstance(uid, str) or not uid:
            raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        return uid

    def create_class(self, actor, payload, *, migration_id=None):
        uid = self._teacher_uid(actor)
        teacher_profile = self.identity._teacher_profile(uid)
        name = _text(payload.get("name"), "학급명", 100)
        grade = _text(payload.get("grade", ""), "학년", 30, False)
        section = _text(payload.get("section", ""), "반", 30, False)
        class_id = _safe_id(migration_id, "이관 학급") if migration_id else uuid.uuid4().hex
        if migration_id:
            previous = self.db.collection("classes").document(class_id).get()
            if previous.exists:
                current = previous.to_dict() or {}
                if current.get("owner_id") != actor["id"] or current.get("migration_id") != migration_id:
                    raise IdentityError("기존 학급과 충돌했습니다.", 409, "MIGRATION_CONFLICT")
                return {**current, "id": class_id}
        created = datetime.now(timezone.utc)
        document = {"id": class_id, "name": name, "grade": grade, "section": section,
                    "owner_id": actor["id"], "active": True, "status": "active",
                    "created_at": created}

        if migration_id:
            document["migration_id"] = migration_id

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
            if not grant_is_active(grant):
                continue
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
                              "subjects": grant.get("subjects", []),
                              "expires_at": _iso(grant.get("expires_at")),
                              "owner_name": self._teacher_name(room.get("owner_id"))}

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

    def save_academic_profile(self, actor, payload):
        uid = self._teacher_uid(actor)
        class_id = _safe_id(payload.get("class_id"), "학급")
        room = self.identity.authorize_teacher_class(uid, class_id, "read", roster=True)
        if room.get("owner_id") != actor["id"]:
            raise IdentityError("대표 교사만 학급의 학년 정보를 변경할 수 있습니다.", 403, "CLASS_ACCESS_DENIED")
        level = payload.get("school_level")
        year, grade, term = (payload.get(key) for key in ("academic_year", "grade_level", "term"))
        if (level not in {"elementary", "middle"} or any(type(n) is not int for n in (year, grade, term))
                or not 2000 <= year <= 2100 or not 1 <= grade <= (6 if level == "elementary" else 3)
                or term not in {1, 2}):
            raise IdentityError("학교급·학년도·학년·학기를 확인해 주세요.", 400, "INVALID_ACADEMIC_PROFILE")
        from google.cloud.firestore import transactional
        ref = self.db.collection("classes").document(class_id)
        @transactional
        def save(tx):
            snap = ref.get(transaction=tx)
            current = snap.to_dict() if snap.exists else {}
            if current.get("active") is not True or current.get("owner_id") != actor["id"]:
                raise IdentityError("학급 관리 권한을 확인해 주세요.", 403, "CLASS_ACCESS_DENIED")
            revision = current.get("academic_revision", 0)
            if type(payload.get("expected_revision")) is not int or payload["expected_revision"] != revision:
                raise IdentityError("다른 창에서 학년 정보가 변경됐습니다. 다시 불러와 주세요.", 409, "ACADEMIC_CONFLICT")
            values = dict(school_level=level, academic_year=year, grade_level=grade, term=term,
                          academic_revision=revision + 1, academic_updated_by=actor["id"],
                          academic_updated_at=datetime.now(timezone.utc).isoformat())
            tx.update(ref, values)
            tx.create(self.db.collection("auditLogs").document(uuid.uuid4().hex), {
                "actor_id": actor["id"], "action": "academic-profile-update", "target_type": "class",
                "target_id": class_id, "details": values, "created_at": datetime.now(timezone.utc)})
            return values
        return save(self.db.transaction())

    def update_class(self, actor, payload):
        uid = self._teacher_uid(actor)
        class_id = _safe_id(payload.get("class_id"), "학급")
        self.identity.authorize_teacher_class(uid, class_id, "read", roster=True)
        name = _text(payload.get("name"), "학급명", 100)
        section = _text(payload.get("section", ""), "반", 30, False)
        grade = _text(payload.get("grade", ""), "학년", 30, False)
        from google.cloud.firestore import transactional
        ref = self.db.collection("classes").document(class_id)
        @transactional
        def save(tx):
            snap = ref.get(transaction=tx)
            current = snap.to_dict() if snap.exists else {}
            if current.get("active") is not True or current.get("owner_id") != actor["id"]:
                raise IdentityError("대표 교사만 학급 정보를 고칠 수 있습니다.", 403, "CLASS_ACCESS_DENIED")
            if grade not in {"", "1", "2", "3", "4", "5", "6"} and grade != current.get("grade"):
                raise IdentityError("학년을 확인해 주세요.", 400, "INVALID_REQUEST")
            revision = current.get("academic_revision", 0)
            wanted = {"name": name, "section": section, "grade": grade}
            before = {k: current.get(k, "") for k in wanted if current.get(k, "") != wanted[k]}
            after = {k: wanted[k] for k in before}
            synced = False
            academic = {}
            if (grade in {"1", "2", "3", "4", "5", "6"} and isinstance(revision, int) and revision > 0
                    and (current.get("grade_level") != int(grade) or current.get("school_level") != "elementary")):
                now_iso = datetime.now(timezone.utc).isoformat()
                academic = dict(grade_level=int(grade), school_level="elementary",
                                academic_revision=revision + 1, academic_updated_by=actor["id"],
                                academic_updated_at=now_iso)
                synced = True
                before["grade_level"] = current.get("grade_level")
                before["school_level"] = current.get("school_level")
                after["grade_level"] = int(grade)
                after["school_level"] = "elementary"
            result = {"id": class_id, "name": name, "grade": grade, "section": section,
                      "grade_level": current.get("grade_level"), "school_level": current.get("school_level"),
                      "academic_revision": revision, "academic_synced": False}
            if not after:
                return result
            now = datetime.now(timezone.utc)
            tx.update(ref, {**wanted, **academic, "updated_at": now, "updated_by": actor["id"]})
            tx.create(self.db.collection("auditLogs").document(uuid.uuid4().hex), {
                "actor_id": actor["id"], "action": "class-update", "target_type": "class",
                "target_id": class_id, "details": {"before": before, "after": after, "academic_synced": synced},
                "created_at": now})
            if synced:
                result.update(grade_level=academic["grade_level"], school_level="elementary",
                              academic_revision=academic["academic_revision"], academic_synced=True)
            return result
        return save(self.db.transaction())

    def transition_roster(self, actor):
        """Minimal, owner-only academic/roster assertion for the B22 login callback."""
        profile = self.identity._teacher_profile(self._teacher_uid(actor))
        if profile.get("membership_status") != "active" or profile.get("school_id") != actor.get("school_id"):
            raise IdentityError("소속 학교를 다시 확인해 주세요.", 403, "MEMBERSHIP_REQUIRED")
        result = []
        for room in self.list_classes(actor):
            if room.get("owner_id") != actor["id"] or room.get("school_id") != actor.get("school_id"):
                continue
            period = {("elementary", 6, 2): "ELEM_6_TERM_2", ("middle", 1, 1): "MID_1_TERM_1"}.get(
                (room.get("school_level"), room.get("grade_level"), room.get("term")))
            if not period or not room.get("academic_revision"):
                continue
            if len(result) >= 20:
                raise IdentityError("연결할 학급 수를 확인해 주세요.", 409, "ROSTER_LIMIT")
            students = self.list_students(actor, room["id"])
            if len(students) > 100:
                raise IdentityError("학급 학생 수를 확인해 주세요.", 409, "ROSTER_LIMIT")
            result.append({**{k: room.get(k) for k in ("id", "name", "school_id", "academic_year", "school_level", "grade_level", "term", "academic_revision")},
                           "period": period, "students": [{"id": s["id"], "name": s["name"]} for s in students]})
        return {"classes": result, "verified_at": datetime.now(timezone.utc).isoformat()}

    @staticmethod
    def _number_key(value):
        value = str(value or "").strip()
        return str(int(value)) if value.isascii() and value.isdigit() else value

    def _ensure_number_free(self, class_id, number, exclude_id=None):
        key = self._number_key(number)
        if not key:
            return
        for student_id, row in self._existing_roster(class_id).items():
            if student_id != exclude_id and self._number_key(row["number"]) == key:
                raise IdentityError(f"같은 반에 {number.strip()}번 학생이 이미 있습니다. 다른 번호를 넣어 주세요.",
                                    409, "STUDENT_NUMBER_TAKEN")

    def save_student(self, actor, payload, *, migration_id=None):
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
            current_member = member_ref.get()
            current_number = (current_member.to_dict() or {}).get("number") if current_member.exists else None
            if self._number_key(current_number) != self._number_key(number):
                self._ensure_number_free(class_id, number, student_id)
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

        student_id = _safe_id(migration_id, "이관 학생") if migration_id else uuid.uuid4().hex
        if migration_id:
            previous = self.db.collection("students").document(student_id).get()
            if previous.exists:
                student = previous.to_dict() or {}
                member = self.db.collection("classMemberships").document(class_id + "__" + student_id).get()
                if student.get("migration_id") != migration_id or not member.exists or (member.to_dict() or {}).get("active") is not True:
                    raise IdentityError("기존 학생과 충돌했습니다.", 409, "MIGRATION_CONFLICT")
                return {"id": student_id, "login": student.get("login")}
        if not migration_id:
            self._ensure_number_free(class_id, number)
        login = "s-" + student_id[:16]
        code, credential_fields = self.identity.new_student_access_code(student_id)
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
            tx.create(student_ref, {"uid": student_id, "login": login, **credential_fields, "name": name, **({"migration_id": migration_id} if migration_id else {}),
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

    # -------------------------------------------------------- roster CSV import
    def _import_authorize(self, actor, class_id):
        uid = self._teacher_uid(actor)
        class_id = _safe_id(class_id, "학급")
        room = self.identity.authorize_teacher_class(uid, class_id, action="assign")
        if room.get("owner_id") != actor["id"]:
            raise IdentityError("학급 명부 변경은 담당 교사만 할 수 있습니다.", 403,
                                "ROSTER_OWNER_REQUIRED")
        return class_id

    @staticmethod
    def _roster_row_error(field, code, message):
        return {"field": field, "code": code, "message": message}

    def _parse_roster_csv(self, payload):
        text = payload.get("csv_text")
        if not isinstance(text, str) or not text.strip():
            raise IdentityError("CSV 내용을 확인해 주세요.", 400, "INVALID_REQUEST")
        if len(text.encode("utf-8")) > ROSTER_IMPORT_MAX_BYTES:
            raise IdentityError("CSV 파일이 허용 크기를 넘었습니다.", 413, "IMPORT_TOO_LARGE")
        text = text.lstrip("\ufeff")
        if "\x00" in text:
            raise IdentityError("CSV 형식을 확인해 주세요.", 400, "INVALID_CSV")
        mapping = payload.get("mapping") or {}
        if not isinstance(mapping, dict) or any(key not in {"name", "number"} for key in mapping):
            raise IdentityError("열 매핑을 확인해 주세요.", 400, "INVALID_REQUEST")

        try:
            reader = csv.reader(io.StringIO(text, newline=""), strict=True)
            header = next(reader)
            header = [str(cell).strip().lstrip("\ufeff") for cell in header]
            if not header or len(header) > 50 or not any(header):
                raise IdentityError("CSV 첫 줄에 열 이름이 필요합니다.", 400, "INVALID_CSV_HEADER")

            resolved = {}
            for field in ("name", "number"):
                requested = mapping.get(field)
                if requested is not None:
                    if not isinstance(requested, str) or not requested.strip():
                        raise IdentityError("열 매핑을 확인해 주세요.", 400, "INVALID_REQUEST")
                    label = requested.strip()
                    if label not in header:
                        raise IdentityError("CSV에서 매핑한 열을 찾을 수 없습니다.", 400,
                                            "UNKNOWN_COLUMN")
                    if header.count(label) > 1:
                        raise IdentityError("같은 이름의 열이 여러 개입니다.", 400,
                                            "DUPLICATE_HEADER")
                    resolved[field] = header.index(label)
                else:
                    resolved[field] = next(
                        (index for index, value in enumerate(header)
                         if value in ROSTER_HEADER_ALIASES[field]), None)
            if resolved["name"] is None:
                raise IdentityError("이름 열을 매핑해 주세요.", 400, "NAME_COLUMN_REQUIRED")
            if resolved["number"] is not None and resolved["number"] == resolved["name"]:
                raise IdentityError("이름과 번호에 서로 다른 열을 지정해 주세요.", 400,
                                    "DUPLICATE_MAPPING")
            for index in resolved.values():
                if index is not None and header.count(header[index]) > 1:
                    raise IdentityError("같은 이름의 열이 여러 개입니다.", 400,
                                        "DUPLICATE_HEADER")

            rows = []
            for line, raw in enumerate(reader, start=2):
                if not raw or all(not str(cell).strip() for cell in raw):
                    continue
                if len(rows) >= ROSTER_IMPORT_MAX_ROWS:
                    raise IdentityError(
                        f"한 번에 {ROSTER_IMPORT_MAX_ROWS}명까지만 가져올 수 있습니다.", 413,
                        "IMPORT_TOO_MANY_ROWS")
                errors = []
                extra_cells = [cell for cell in raw[len(header):] if str(cell).strip()]
                if extra_cells:
                    errors.append(self._roster_row_error(
                        "", "COLUMN_COUNT", "열 수가 첫 줄보다 많습니다."))
                name_raw = raw[resolved["name"]] if resolved["name"] < len(raw) else ""
                number_raw = (raw[resolved["number"]]
                              if resolved["number"] is not None and resolved["number"] < len(raw)
                              else "")
                try:
                    name = _csv_cell(name_raw, "이름", 80)
                except IdentityError:
                    name = ""
                    errors.append(self._roster_row_error(
                        "name", "INVALID_NAME", "이름은 1~80자이며 제어문자를 포함할 수 없습니다."))
                try:
                    number = _csv_cell(number_raw, "번호", 30, required=False)
                except IdentityError:
                    number = ""
                    errors.append(self._roster_row_error(
                        "number", "INVALID_NUMBER", "번호는 30자 이하여야 합니다."))
                rows.append({"line": line, "name": name, "number": number, "errors": errors})

            if not rows:
                raise IdentityError("가져올 학생 행이 없습니다.", 400, "EMPTY_CSV")
            return header, {
                "name": header[resolved["name"]],
                "number": (header[resolved["number"]]
                           if resolved["number"] is not None else None),
            }, rows
        except csv.Error:
            raise IdentityError("CSV 형식을 확인해 주세요. 쉼표로 구분된 UTF-8 파일이어야 합니다.",
                                400, "INVALID_CSV") from None

    def _existing_roster(self, class_id):
        rows = {}
        for snapshot in self.db.collection("classMemberships").where("class_id", "==", class_id).stream():
            membership = snapshot.to_dict() or {}
            if membership.get("active") is not True:
                continue
            student_id = membership.get("student_id")
            if not isinstance(student_id, str) or not student_id:
                continue
            student_snapshot = self.db.collection("students").document(student_id).get()
            student = student_snapshot.to_dict() if student_snapshot.exists else None
            if not student or student.get("active") is not True:
                continue
            name = " ".join(str(student.get("name") or "").split())[:80]
            number = " ".join(str(membership.get("number") or "").split())[:30]
            if not name:
                continue
            rows[student_id] = {"name": name, "number": number}
        return rows

    def _roster_review(self, actor, payload):
        class_id = self._import_authorize(actor, payload.get("class_id"))
        header, mapping_labels, rows = self._parse_roster_csv(payload)
        existing = self._existing_roster(class_id)
        by_number = {row["number"]: student_id for student_id, row in existing.items()
                     if row["number"]}
        by_name = {}
        for student_id, row in existing.items():
            by_name.setdefault(row["name"].casefold(), []).append(student_id)

        seen = {}
        for row in rows:
            key = (("number", row["number"]) if row["number"]
                   else ("name", row["name"].casefold()))
            if key in seen:
                row["errors"].append(self._roster_row_error(
                    "number" if row["number"] else "name", "DUPLICATE_IN_FILE",
                    "같은 파일 안에 같은 번호 또는 이름이 이미 있습니다."))
            else:
                seen[key] = row["line"]

            if row["errors"]:
                row["status"] = "error"
                continue
            number_id = by_number.get(row["number"]) if row["number"] else None
            name_ids = by_name.get(row["name"].casefold(), [])
            if number_id:
                if existing[number_id]["name"].casefold() != row["name"].casefold():
                    row["status"] = "conflict"
                    row["errors"].append(self._roster_row_error(
                        "number", "NUMBER_CONFLICT", "같은 번호의 다른 학생이 이미 있습니다."))
                else:
                    row["status"] = "existing"
            elif len(name_ids) == 1:
                student_id = name_ids[0]
                if (row["number"] and existing[student_id]["number"]
                        and existing[student_id]["number"] != row["number"]):
                    row["status"] = "conflict"
                    row["errors"].append(self._roster_row_error(
                        "number", "NUMBER_CONFLICT", "같은 이름의 학생 번호와 다릅니다."))
                else:
                    row["status"] = "existing"
            elif len(name_ids) > 1:
                row["status"] = "conflict"
                row["errors"].append(self._roster_row_error(
                    "name", "AMBIGUOUS_NAME", "같은 이름의 학생이 여러 명이라 자동으로 구분할 수 없습니다."))
            else:
                row["status"] = "new"

        new_rows = [row for row in rows if row["status"] == "new"]
        existing_rows = sum(1 for row in rows if row["status"] == "existing")
        conflict_rows = sum(1 for row in rows if row["status"] == "conflict")
        error_rows = sum(1 for row in rows if row["status"] == "error")
        duplicate_rows = sum(1 for row in rows for error in row["errors"]
                             if error["code"] == "DUPLICATE_IN_FILE")
        digest_payload = {
            "class_id": class_id,
            "header": header,
            "mapping": mapping_labels,
            "rows": [[row["line"], row["name"], row["number"], row["status"],
                      [error["code"] for error in row["errors"]]] for row in rows],
            "existing": sorted([student_id, row["name"].casefold(), row["number"]]
                               for student_id, row in existing.items()),
        }
        digest = hashlib.sha256(
            json.dumps(digest_payload, ensure_ascii=False, sort_keys=True,
                       separators=(",", ":")).encode("utf-8")).hexdigest()
        public = {
            "class_id": class_id,
            "headers": header,
            "mapping": mapping_labels,
            "total_rows": len(rows),
            "new_rows": len(new_rows),
            "existing_rows": existing_rows,
            "conflict_rows": conflict_rows,
            "error_rows": error_rows,
            "duplicate_rows": duplicate_rows,
            "preview_rows": [{
                "line": row["line"], "name": row["name"], "number": row["number"],
                "status": row["status"], "errors": row["errors"],
            } for row in rows[:ROSTER_IMPORT_PREVIEW_ROWS]],
            "errors": [{"line": row["line"], "name": row["name"], "number": row["number"],
                        "status": row["status"], "errors": row["errors"]}
                       for row in rows if row["errors"]],
            "preview_digest": digest,
            "requires_confirmation": True,
            "notice": ("미리보기 단계에서는 명부를 변경하지 않습니다. 오류·충돌 행을 고친 뒤 "
                       "화면에서 확인하고 적용해야 반영됩니다."),
        }
        return {"public": public, "new_rows": new_rows, "error_rows": error_rows,
                "conflict_rows": conflict_rows, "digest": digest, "class_id": class_id}

    def preview_roster_import(self, actor, payload):
        return self._roster_review(actor, payload)["public"]

    def apply_roster_import(self, actor, payload):
        if payload.get("confirm") is not True:
            raise IdentityError("미리보기를 확인한 뒤 명시적으로 확정해 주세요.", 409,
                                "IMPORT_CONFIRMATION_REQUIRED")
        digest = payload.get("preview_digest")
        if not isinstance(digest, str) or not digest:
            raise IdentityError("미리보기 확인 값이 필요합니다. 다시 미리보기해 주세요.", 409,
                                "IMPORT_PREVIEW_REQUIRED")
        review = self._roster_review(actor, payload)
        if not hmac.compare_digest(digest, review["digest"]):
            raise IdentityError("미리보기 이후 명부가 바뀌었습니다. 다시 미리보기해 주세요.", 409,
                                "IMPORT_PREVIEW_STALE")
        if review["error_rows"] or review["conflict_rows"]:
            raise IdentityError("오류 또는 충돌 행을 먼저 해결해 주세요.", 409,
                                "IMPORT_NEEDS_REVIEW")
        if not review["new_rows"]:
            raise IdentityError("새로 추가할 학생이 없습니다.", 409, "IMPORT_NOTHING_TO_ADD")

        class_id = review["class_id"]
        now = datetime.now(timezone.utc)
        prepared = []
        for row in review["new_rows"]:
            student_id = uuid.uuid4().hex
            login = "s-" + student_id[:16]
            code, credential_fields = self.identity.new_student_access_code(student_id)
            login_key = hashlib.sha256(login.casefold().encode("utf-8")).hexdigest()
            prepared.append({
                "student_id": student_id,
                "login": login,
                "code": code,
                "number": row["number"],
                "line": row["line"],
                "student_ref": self.db.collection("students").document(student_id),
                "login_ref": self.db.collection("studentLogins").document(login_key),
                "membership_ref": self.db.collection("classMemberships").document(
                    class_id + "__" + student_id),
                "student": {"uid": student_id, "login": login, **credential_fields,
                            "name": row["name"], "active": True, "created_at": now},
            })
        audit_ref = self.db.collection("auditLogs").document(uuid.uuid4().hex)
        transaction = self.db.transaction()

        @self.identity._transactional
        def create_all(tx):
            for item in prepared:
                if item["login_ref"].get(transaction=tx).exists:
                    raise IdentityError("학생 접속 ID를 안전하게 만들지 못했습니다. 다시 시도해 주세요.",
                                        409, "STUDENT_LOGIN_CONFLICT")
            for item in prepared:
                tx.create(item["student_ref"], item["student"])
                tx.create(item["login_ref"], {"student_id": item["student_id"], "created_at": now})
                tx.create(item["membership_ref"], {
                    "student_id": item["student_id"], "class_id": class_id, "active": True,
                    "number": item["number"], "joined_at": now,
                })
            # Import history intentionally keeps only actor, class, and counts.
            tx.create(audit_ref, {
                "actor_id": actor["id"], "action": "roster_import", "target_type": "class",
                "target_id": class_id,
                "details": {"created_count": len(prepared)},
                "created_at": now,
            })

        create_all(transaction)
        return {
            "class_id": class_id,
            "created_count": len(prepared),
            "skipped_existing": review["public"]["existing_rows"],
            "credentials": [{"line": item["line"], "number": item["number"],
                             "login": item["login"], "code": item["code"]}
                            for item in prepared],
            "notice": ("학생별 접속 코드는 이 응답에서만 확인할 수 있습니다. 안전하게 전달한 뒤 "
                       "화면을 닫아 주세요."),
        }
