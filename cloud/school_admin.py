"""School-unit administrator dashboard and account provisioning (B05).

The dashboard shows school- and class-level counts that need no student
records beyond membership: classes, teachers, students, published assignments
and game activity events. Submission and answer figures are not computed.
A school administrator may open one class of their own school to read its
roster (number and name) and the teacher's seating plan; that view is
read-only, returns no student identifiers and is written to the audit log.
"""
import hashlib
import re
import uuid
from datetime import datetime, timedelta, timezone

from . import class_roster
from .identity import IdentityError
from .admin_application_bridge import AdminApplicationBridge
from . import core_store

SCHOOL_ADMIN_MEMBERSHIPS = "schoolAdminMemberships"

ALLOWED_PERIODS = (7, 28, 90)
PUBLISHED_ASSIGNMENT_STATES = frozenset({"published", "active", "closed"})
MAX_ASSIGNMENTS_SCANNED = 2000
# Bound historical reads as well as in-period results. Legacy records can store
# dates as strings, so a timestamp-only Firestore query could omit valid rows.
# If the bound is exceeded, the caller withholds incomplete assignment metrics.
MAX_ASSIGNMENT_DOCUMENTS_SCANNED = 5000
# Firestore pagination size for one class's assignment documents. The scan cap
# above is a defensive bound on in-period assignments, not on historical rows:
# every page is read so a class never turns into a silently truncated total.
ASSIGNMENT_PAGE_SIZE = 500

EMAIL_RE = re.compile(r"^[^@\s]{1,120}@[^@\s]{1,180}$")
ADMIN_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")


def _as_utc(value):
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str) and value.strip():
        try:
            parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except (TypeError, ValueError, OverflowError):
            return None
    else:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _iso(value):
    parsed = _as_utc(value)
    return parsed.isoformat() if parsed else None


def _text(value, label, limit, required=True):
    if not isinstance(value, str):
        raise IdentityError(f"{label}을(를) 확인해 주세요.", 400, "INVALID_REQUEST")
    value = value.strip()
    if (required and not value) or len(value) > limit or any(ord(char) < 32 for char in value):
        raise IdentityError(f"{label}을(를) 확인해 주세요.", 400, "INVALID_REQUEST")
    return value


def _identifier(value, label):
    value = _text(value, label, 128)
    if not ADMIN_ID_RE.fullmatch(value):
        raise IdentityError(f"{label}을(를) 확인해 주세요.", 400, "INVALID_REQUEST")
    return value


def _period_days(value):
    if isinstance(value, bool):
        raise IdentityError("집계 기간을 확인해 주세요.", 400, "INVALID_PERIOD")
    try:
        days = int(value)
    except (TypeError, ValueError):
        raise IdentityError("집계 기간을 확인해 주세요.", 400, "INVALID_PERIOD") from None
    if days not in ALLOWED_PERIODS:
        raise IdentityError("집계 기간은 7일, 28일, 90일 중에서 선택해 주세요.", 400,
                            "INVALID_PERIOD")
    return days


def require_school_admin(identity_service, actor):
    """Return the verified membership and school for one school administrator.

    ``schoolAdminMemberships`` is authoritative and must agree with the role
    and school carried by the authenticated session. This helper is shared by
    school-wide features so none of them can accept a teacher or platform
    operator as a substitute for a school administrator.
    """
    if (not isinstance(actor, dict) or actor.get("role") != "school_admin"
            or not actor.get("id") or not actor.get("school_id")):
        raise IdentityError("학교 관리자 권한이 필요합니다.", 403, "SCHOOL_ADMIN_REQUIRED")
    admin_id = _identifier(actor["id"], "관리자 계정")
    snapshot = identity_service.db.collection(SCHOOL_ADMIN_MEMBERSHIPS).document(admin_id).get()
    membership = snapshot.to_dict() if getattr(snapshot, "exists", False) else None
    if (not membership or membership.get("state") != "active"
            or membership.get("school_id") != actor["school_id"]):
        raise IdentityError("활성 학교 관리자 소속을 확인할 수 없습니다.", 403,
                            "SCHOOL_ADMIN_REQUIRED")
    school_snapshot = identity_service.db.collection("schools").document(actor["school_id"]).get()
    school = school_snapshot.to_dict() if getattr(school_snapshot, "exists", False) else None
    if not school or school.get("status") != "active":
        raise IdentityError("활성 학교 정보를 확인할 수 없습니다.", 403,
                            "SCHOOL_MEMBERSHIP_UNAVAILABLE")
    settings = getattr(identity_service, "settings", None)
    if settings is not None and settings.mode == "cloud":
        if not settings.admin_api_url:
            raise IdentityError("학교 운영 상태 확인 서비스가 설정되지 않았습니다.", 503,
                                "SCHOOL_REGISTRY_UNAVAILABLE")
        authoritative = AdminApplicationBridge(settings).school_admin_status(actor["school_id"])
        if (authoritative.get("school_id") != actor["school_id"]
                or authoritative.get("status") not in ("active", "enrollment_closed")):
            raise IdentityError("운영이 종료된 학교의 대시보드는 열 수 없습니다.", 403,
                                "SCHOOL_MEMBERSHIP_UNAVAILABLE")
    return membership, school


class SchoolAdminDashboardService:
    """Read-only aggregate dashboard bound to one verified school."""

    def __init__(self, identity_service):
        self.identity = identity_service
        self.db = identity_service.db

    # ------------------------------------------------------------------ access
    def _admin_membership(self, actor):
        return require_school_admin(self.identity, actor)

    # --------------------------------------------------------------- utilities
    def _documents(self, collection, identifiers):
        ids = sorted({item for item in identifiers if isinstance(item, str) and item})
        if not ids:
            return {}
        refs = [self.db.collection(collection).document(item) for item in ids]
        get_all = getattr(self.db, "get_all", None)
        if callable(get_all):
            try:
                snapshots = list(get_all(refs))
            except Exception:
                snapshots = [ref.get() for ref in refs]
        else:
            snapshots = [ref.get() for ref in refs]
        return {snapshot.id: (snapshot.to_dict() or {})
                for snapshot in snapshots if getattr(snapshot, "exists", False)}

    def _active_classes(self, school_id):
        rows = []
        for snapshot in core_store.class_collection(self.db).where("school_id", "==", school_id).stream():
            data = snapshot.to_dict() or {}
            if data.get("active") is not True:
                continue
            rows.append({
                "id": snapshot.id,
                "name": data.get("name") or "학급",
                "grade": data.get("grade") or "",
                "section": data.get("section") or "",
            })
        rows.sort(key=lambda row: (row["grade"], row["section"], row["name"]))
        return rows

    def _class_students(self, class_id):
        student_ids = set()
        for snapshot in core_store.class_membership_collection(self.db).where("class_id", "==", class_id).stream():
            row = snapshot.to_dict() or {}
            if row.get("active") is not True:
                continue
            student_id = row.get("student_id")
            if isinstance(student_id, str) and student_id:
                student_ids.add(student_id)
        students = self._documents("students", student_ids)
        return {student_id for student_id, row in students.items() if row.get("active") is True}

    def _teacher_count(self, school_id):
        teacher_ids = set()
        for snapshot in self.db.collection("schoolMemberships").where("school_id", "==", school_id).stream():
            row = snapshot.to_dict() or {}
            if row.get("state") != "active":
                continue
            teacher_id = row.get("teacher_id") or snapshot.id
            if isinstance(teacher_id, str) and teacher_id:
                teacher_ids.add(teacher_id)
        teachers = self._documents("teachers", teacher_ids)
        return sum(1 for row in teachers.values() if row.get("active") is True)

    def _assignment_snapshots(self, class_id):
        """Yield every assignment document for a class, page by page.

        Firestore queries support ``order_by``/``limit``/``start_after``.
        Simpler test doubles can fall back to a stream; the caller applies the
        period filter and a separate bound on all documents in either case.
        """
        base = self.db.collection("assignments").where("class_id", "==", class_id)
        order_by = getattr(base, "order_by", None)
        limit = getattr(base, "limit", None)
        start_after = getattr(base, "start_after", None)
        if not (callable(order_by) and callable(limit) and callable(start_after)):
            yield from base.stream()
            return
        cursor = None
        # One extra row distinguishes an exactly full scan from a truncated
        # one. Avoid fetching a whole additional page just to make that check.
        remaining = MAX_ASSIGNMENT_DOCUMENTS_SCANNED + 1
        while remaining:
            page_size = min(ASSIGNMENT_PAGE_SIZE, remaining)
            page = base.order_by("__name__").limit(page_size)
            if cursor is not None:
                page = page.start_after(cursor)
            rows = list(page.stream())
            if not rows:
                return
            remaining -= len(rows)
            yield from rows
            cursor = rows[-1]
            if len(rows) < page_size:
                return

    def _published_assignments(self, class_id, start, end):
        """Return the publication dates of in-period assignments and a flag.

        The second return value is True when the defensive scan cap was
        reached. Callers must then withhold the assignment count instead of
        returning a partial number as if it were the whole class.
        """
        created_dates = []
        scanned = 0
        for snapshot in self._assignment_snapshots(class_id):
            if scanned >= MAX_ASSIGNMENT_DOCUMENTS_SCANNED:
                return created_dates, True
            scanned += 1
            row = snapshot.to_dict() or {}
            if row.get("status") not in PUBLISHED_ASSIGNMENT_STATES:
                continue
            created = _as_utc(row.get("created_at"))
            if not created or created < start or created > end:
                continue
            if len(created_dates) >= MAX_ASSIGNMENTS_SCANNED:
                return created_dates, True
            created_dates.append(created)
        return created_dates, False

    def _game_activity(self, class_id, start, end):
        events = 0
        for snapshot in self.db.collection("gameActivityLogs").where("class_id", "==", class_id).stream():
            row = snapshot.to_dict() or {}
            created = _as_utc(row.get("created_at"))
            if created and start <= created <= end:
                events += 1
        return events

    # --------------------------------------------------------------- dashboard
    def dashboard(self, actor, days=28):
        membership, school = self._admin_membership(actor)
        days = _period_days(days)
        now = datetime.now(timezone.utc)
        start = now - timedelta(days=days)
        school_id = membership["school_id"]

        classes = self._active_classes(school_id)
        active_teachers = self._teacher_count(school_id)

        buckets = []
        cursor = start
        while cursor < now:
            bucket_end = min(cursor + timedelta(days=7), now)
            buckets.append({"start": cursor, "end": bucket_end, "assignments_published": 0})
            cursor = bucket_end

        all_students = set()
        assignments_published = 0
        game_events = 0
        incomplete_classes = 0
        class_rows = []
        for room in classes:
            students = self._class_students(room["id"])
            all_students |= students
            created_dates, class_incomplete = self._published_assignments(room["id"], start, now)
            events = self._game_activity(room["id"], start, now)
            game_events += events
            if class_incomplete:
                incomplete_classes += 1
            else:
                assignments_published += len(created_dates)
                for created in created_dates:
                    for bucket in buckets:
                        if bucket["start"] <= created <= bucket["end"]:
                            bucket["assignments_published"] += 1
                            break
            class_rows.append({
                "id": room["id"],
                "name": room["name"],
                "grade": room["grade"],
                "section": room["section"],
                "student_count": len(students),
                "assignments_published": None if class_incomplete else len(created_dates),
                "game_events": events,
                "incomplete": class_incomplete,
            })

        incomplete = incomplete_classes > 0
        warnings = []
        if incomplete:
            warnings.append(
                f"과제 자료가 많은 학급 {incomplete_classes}개는 조회 상한에 도달해 "
                "게시 과제 수를 표시하지 않습니다. 학교 전체 게시 과제 수와 주별 추세도 "
                "전체 통계가 아니므로 표시하지 않습니다.")

        return {
            "school": {"name": school.get("name") or "학교"},
            "period": {"days": days, "start": start.isoformat(), "end": now.isoformat()},
            "complete": not incomplete,
            "warnings": warnings,
            "metrics": {
                "active_classes": len(classes),
                "active_teachers": active_teachers,
                "active_students": len(all_students),
                "assignments_published": None if incomplete else assignments_published,
                "game_events": game_events,
            },
            "trend": [{
                "start": bucket["start"].isoformat(),
                "end": bucket["end"].isoformat(),
                "assignments_published": None if incomplete else bucket["assignments_published"],
            } for bucket in buckets],
            "classes": class_rows,
            "definitions": METRIC_DEFINITIONS,
            "disclaimer": ACTIVITY_DISCLAIMER,
            "generated_at": now.isoformat(),
        }

    # ------------------------------------------------------------ class detail
    def class_detail(self, actor, class_id):
        """Read-only roster and seating plan for one class of the admin's school.

        Returns numbers, names and seat positions only: no student identifiers,
        answers, points or notes. Every read is written to ``auditLogs``.
        """
        membership, _school = self._admin_membership(actor)
        class_id = _identifier(class_id, "학급")
        snapshot = core_store.class_doc(self.db, class_id).get()
        room = snapshot.to_dict() if getattr(snapshot, "exists", False) else None
        if (not room or room.get("school_id") != membership["school_id"]
                or room.get("active") is not True):
            raise IdentityError("이 학교의 학급을 찾을 수 없습니다.", 404, "CLASS_NOT_FOUND")

        roster = class_roster.active_roster(self.db, class_id)
        by_id = {row["student_id"]: row for row in roster}
        plan_snapshot = self.db.collection("seatingPlans").document(class_id).get()
        plan = (plan_snapshot.to_dict() or {}) if getattr(plan_snapshot, "exists", False) else {}
        seating = None
        if plan:
            layout = plan.get("layout") or {}
            seats = []
            for item in plan.get("assignments") or []:
                if not isinstance(item, dict) or item.get("student_id") not in by_id:
                    continue
                student = by_id[item["student_id"]]
                seats.append({"row": int(item.get("row") or 0), "col": int(item.get("col") or 0),
                              "number": student.get("number", ""), "name": student["name"]})
            seats.sort(key=lambda seat: (seat["row"], seat["col"]))
            groups = []
            for group in plan.get("groups") or []:
                if not isinstance(group, dict):
                    continue
                members = [{"number": by_id[sid].get("number", ""), "name": by_id[sid]["name"]}
                           for sid in group.get("student_ids") or [] if sid in by_id]
                groups.append({"name": group.get("name") or "", "members": members})
            seating = {
                "layout": {
                    "rows": int(layout.get("rows") or 5),
                    "cols": int(layout.get("cols") or 6),
                    "blocked": [key for key in layout.get("blocked") or [] if isinstance(key, str)],
                },
                "seats": seats,
                "groups": groups,
                "updated_at": _iso(plan.get("updated_at")),
            }

        core_store.audit_log_doc(self.db, uuid.uuid4().hex).set({
            "actor_id": actor["id"],
            "actor_role": "school_admin",
            "action": "school_admin.class_detail.read",
            "target_type": "class",
            "target_id": class_id,
            "details": {"school_id": membership["school_id"], "student_count": len(roster)},
            "created_at": datetime.now(timezone.utc),
        })
        return {
            "class": {"id": class_id, "name": room.get("name") or "학급",
                      "grade": room.get("grade") or "", "section": room.get("section") or ""},
            "students": [{"number": row.get("number", ""), "name": row["name"]} for row in roster],
            "seating": seating,
        }


METRIC_DEFINITIONS = {
    "active_classes": "집계 시점에 active=true이고 학교 ID가 관리자 소속 학교와 같은 학급 수",
    "active_teachers": "해당 학교의 schoolMemberships.state=active이고 teachers.active=true인 교사 수(중복 제거)",
    "active_students": "해당 학교 활성 학급의 active classMemberships와 active students 문서가 모두 확인된 학생 수(중복 제거)",
    "assignments_published": "집계 기간에 created_at이 있고 상태가 published·active·closed인 과제 수. 주별 추세는 과제 게시일 기준 7일 구간",
    "game_events": "집계 기간 gameActivityLogs에 기록된 활동 이벤트 수(자기보고 기록, 출결·성취 아님)",
}

ACTIVITY_DISCLAIMER = ("게임 이용 기록은 학생이 남긴 활동 기록이며 출결·학습 성취·평가 결과로 "
                       "해석하지 않습니다. 로그인 기록도 집계하지 않습니다.")


class SchoolAdminProvisioningService:
    """Narrow, OIDC-protected account issuance for the school registry.

    The external school registry owns school and administrator approval. This
    service only creates or links a Firebase account to a school-admin role
    after the registry's service account is authenticated. It never reuses a
    teacher, student, guardian, or platform-operator account.
    """

    def __init__(self, identity_service):
        self.identity = identity_service
        self.db = identity_service.db
        self.auth = identity_service.auth

    @staticmethod
    def _admin_id(uid):
        return hashlib.sha256(b"thinkgrow-school-admin\0" + uid.encode("utf-8")).hexdigest()[:32]

    @staticmethod
    def _new_uid(school_id, email):
        # Stable across retries, but distinct from existing unrelated accounts.
        digest = hashlib.sha256((school_id + "\0" + email).encode("utf-8")).hexdigest()
        return "tgsa_" + digest[:48]

    def _school(self, school_id):
        snapshot = self.db.collection("schools").document(school_id).get()
        row = snapshot.to_dict() if getattr(snapshot, "exists", False) else None
        if not row or row.get("status") != "active":
            raise IdentityError("활성 학교 정보를 확인할 수 없습니다.", 404, "SCHOOL_NOT_FOUND")
        return row

    def _find_user(self, email):
        try:
            return self.auth.get_user_by_email(email, app=self.identity.app)
        except self.auth.UserNotFoundError:
            return None

    def _role_conflict(self, uid, school_id):
        mapping = self.db.collection("uidMappings").document(uid).get()
        row = mapping.to_dict() if getattr(mapping, "exists", False) else None
        if not row:
            return None
        if row.get("role") != "school_admin":
            raise IdentityError("이미 다른 역할로 사용 중인 계정에는 학교 관리자 권한을 연결할 수 없습니다.",
                                409, "ACCOUNT_ROLE_CONFLICT")
        admin_id = row.get("app_user_id")
        membership = self.db.collection(SCHOOL_ADMIN_MEMBERSHIPS).document(admin_id).get()
        member = membership.to_dict() if getattr(membership, "exists", False) else None
        if not member or member.get("school_id") != school_id:
            raise IdentityError("다른 학교에 연결된 관리자 계정입니다.", 409,
                                "SCHOOL_MEMBERSHIP_CONFLICT")
        if member.get("state") != "active":
            raise IdentityError("해제된 관리자 계정은 다시 발급할 수 없습니다. 별도 계정을 지정해 주세요.",
                                409, "SCHOOL_ADMIN_DISABLED")
        return admin_id

    def provision(self, payload):
        email = _text(payload.get("email"), "이메일", 254).casefold()
        if not EMAIL_RE.fullmatch(email):
            raise IdentityError("이메일을 확인해 주세요.", 400, "INVALID_REQUEST")
        name = _text(payload.get("name"), "관리자 이름", 80)
        school_id = _identifier(payload.get("school_id"), "학교")
        school_ref = self.db.collection("schools").document(school_id)
        if not school_ref.get().exists and payload.get("school_name"):
            # The authenticated registry owns this projection; create only if
            # absent so a concurrent school-state update is never overwritten.
            school_name = _text(payload.get("school_name"), "학교 이름", 160)
            try:
                school_ref.create({"school_id": school_id, "name": school_name, "status": "active"})
            except Exception:
                if not school_ref.get().exists:
                    raise IdentityError("학교 정보를 연결하지 못했습니다.", 503,
                                        "SCHOOL_MEMBERSHIP_UNAVAILABLE") from None
        self._school(school_id)

        user = self._find_user(email)
        expected_uid = self._new_uid(school_id, email)
        if user is not None:
            existing_admin = self._role_conflict(user.uid, school_id)
            if existing_admin is None and user.uid != expected_uid:
                raise IdentityError("이미 사용 중인 이메일입니다. 별도의 관리자 이메일을 사용해 주세요.",
                                    409, "ACCOUNT_ROLE_CONFLICT")
            admin_id = existing_admin or self._admin_id(user.uid)
            uid = user.uid
        else:
            try:
                user = self.auth.create_user(uid=expected_uid, email=email, email_verified=False,
                                             app=self.identity.app)
            except Exception:
                # A concurrent retry can have created the same account.
                user = self._find_user(email)
                if user is None or user.uid != expected_uid:
                    raise IdentityError("학교 관리자 계정을 만들지 못했습니다.", 503,
                                        "IDENTITY_UNAVAILABLE") from None
            uid = user.uid
            admin_id = self._admin_id(uid)

        now = datetime.now(timezone.utc)
        mapping_ref = self.db.collection("uidMappings").document(uid)
        membership_ref = self.db.collection(SCHOOL_ADMIN_MEMBERSHIPS).document(admin_id)
        transaction = self.db.transaction()

        @self.identity._transactional
        def write(tx):
            mapping_snapshot = mapping_ref.get(transaction=tx)
            mapping = mapping_snapshot.to_dict() if getattr(mapping_snapshot, "exists", False) else None
            if mapping and (mapping.get("role") != "school_admin"
                            or mapping.get("app_user_id") != admin_id):
                raise IdentityError("계정 역할이 변경되어 연결할 수 없습니다.", 409,
                                    "ACCOUNT_ROLE_CONFLICT")
            membership_snapshot = membership_ref.get(transaction=tx)
            membership = (membership_snapshot.to_dict()
                          if getattr(membership_snapshot, "exists", False) else None)
            if membership and membership.get("school_id") != school_id:
                raise IdentityError("다른 학교에 연결된 관리자 계정입니다.", 409,
                                    "SCHOOL_MEMBERSHIP_CONFLICT")
            if membership and membership.get("state") != "active":
                raise IdentityError("해제된 관리자 계정은 다시 발급할 수 없습니다.", 409,
                                    "SCHOOL_ADMIN_DISABLED")
            revision = int((membership or {}).get("revision", 0)) + 1
            tx.set(mapping_ref, {"app_user_id": admin_id, "role": "school_admin", "active": True,
                                 "created_at": (mapping or {}).get("created_at", now),
                                 "updated_at": now})
            tx.set(membership_ref, {
                "schema_version": 1, "admin_id": admin_id, "uid": uid, "school_id": school_id,
                "state": "active", "display_name": name, "email": email,
                "created_at": (membership or {}).get("created_at", now),
                "updated_at": now, "revision": revision,
            })

        try:
            write(transaction)
            self.auth.update_user(uid, disabled=False, app=self.identity.app)
        except IdentityError:
            raise
        except Exception:
            raise IdentityError("학교 관리자 계정 연결을 완료하지 못했습니다.", 503,
                                "IDENTITY_UNAVAILABLE") from None

        setup_url = None
        try:
            setup_url = self.auth.generate_password_reset_link(email, app=self.identity.app)
        except Exception:
            setup_url = None
        return {
            "admin_id": admin_id,
            "school_id": school_id,
            "state": "active",
            "setup_url": setup_url,
            "setup_link_status": "ready" if setup_url else "unavailable",
            "setup_email_status": self._send_setup_email(email) if payload.get("send_setup_email") is True
                                  else "not_requested",
        }

    def _send_setup_email(self, email):
        """Ask Firebase Auth to mail its own password-setup link to the new admin.

        Firebase sends the message with the project's password-reset template,
        so no mail server or extra service is needed. A failure is reported, not
        raised: the account is already issued and the operator still has the link.
        """
        try:
            self.identity._auth_request("sendOobCode", {"requestType": "PASSWORD_RESET", "email": email})
            return "sent"
        except Exception:
            return "failed"

    def deactivate(self, payload):
        admin_id = _identifier(payload.get("admin_id"), "관리자 계정")
        school_id = _identifier(payload.get("school_id"), "학교")
        membership_ref = self.db.collection(SCHOOL_ADMIN_MEMBERSHIPS).document(admin_id)
        membership_snapshot = membership_ref.get()
        membership = (membership_snapshot.to_dict()
                      if getattr(membership_snapshot, "exists", False) else None)
        if not membership or membership.get("school_id") != school_id:
            raise IdentityError("해당 학교의 관리자 계정을 찾을 수 없습니다.", 404,
                                "SCHOOL_ADMIN_NOT_FOUND")
        uid = membership.get("uid")
        if not isinstance(uid, str) or not uid:
            raise IdentityError("관리자 계정 연결을 확인할 수 없습니다.", 409, "ACCOUNT_INACTIVE")
        now = datetime.now(timezone.utc)
        mapping_ref = self.db.collection("uidMappings").document(uid)
        transaction = self.db.transaction()

        @self.identity._transactional
        def write(tx):
            mapping_snapshot = mapping_ref.get(transaction=tx)
            mapping = mapping_snapshot.to_dict() if getattr(mapping_snapshot, "exists", False) else None
            if (not mapping or mapping.get("role") != "school_admin"
                    or mapping.get("app_user_id") != admin_id):
                raise IdentityError("관리자 계정 역할을 확인할 수 없습니다.", 409,
                                    "ACCOUNT_ROLE_CONFLICT")
            tx.update(mapping_ref, {"active": False, "updated_at": now})
            tx.update(membership_ref, {
                "state": "disabled", "updated_at": now,
                "revision": int(membership.get("revision", 0)) + 1,
            })

        try:
            write(transaction)
            self.auth.update_user(uid, disabled=True, app=self.identity.app)
            self.auth.revoke_refresh_tokens(uid, app=self.identity.app)
        except IdentityError:
            raise
        except Exception:
            raise IdentityError("학교 관리자 계정을 비활성화하지 못했습니다.", 503,
                                "IDENTITY_UNAVAILABLE") from None
        return {"admin_id": admin_id, "school_id": school_id, "state": "disabled"}

    def list_admins(self, payload):
        school_id = _identifier(payload.get("school_id"), "학교")
        query = self.db.collection(SCHOOL_ADMIN_MEMBERSHIPS).where("school_id", "==", school_id)
        rows = list(query.limit(101).stream()) if callable(getattr(query, "limit", None)) else list(query.stream())[:101]
        admins = []
        for snapshot in rows[:100]:
            data = snapshot.to_dict() or {}
            admins.append({"admin_id": snapshot.id, "name": str(data.get("display_name") or "")[:80],
                           "email": str(data.get("email") or "")[:254],
                           "state": data.get("state") if data.get("state") in ("active", "disabled") else "disabled"})
        return {"school_id": school_id, "admins": admins, "has_more": len(rows) > 100}
