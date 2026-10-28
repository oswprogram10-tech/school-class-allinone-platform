"""School-unit administrator dashboard and account provisioning (B05).

The dashboard intentionally exposes only school- and class-level aggregates.
It never returns student names, student identifiers, individual answers, or
individual learning records. Small classes are omitted from the class table and
counted only as an aggregate number. All counts are derived from existing
Firestore records; no metric is inferred from logins or game activity.
"""
import hashlib
import re
from datetime import datetime, timedelta, timezone

from .identity import IdentityError
from .admin_application_bridge import AdminApplicationBridge

SCHOOL_ADMIN_MEMBERSHIPS = "schoolAdminMemberships"

# A class is listed only when it has at least this many active students. The
# same minimum hides school-level person counts that would describe a very
# small group.
MIN_AGGREGATE_STUDENTS = 5

ALLOWED_PERIODS = (7, 28, 90)
PUBLISHED_ASSIGNMENT_STATES = frozenset({"published", "active", "closed"})
SUBMITTED_ASSIGNMENT_STATES = frozenset(
    {"submitted", "resubmission_complete", "revision_allowed"})
MAX_ASSIGNMENTS_SCANNED = 2000
# Bound historical reads as well as in-period results. Legacy records can store
# dates as strings, so a timestamp-only Firestore query could omit valid rows.
# If the bound is exceeded, the caller withholds incomplete assignment metrics.
MAX_ASSIGNMENT_DOCUMENTS_SCANNED = 5000
# Firestore pagination size for one class's assignment documents. The scan cap
# above is a defensive bound on in-period assignments, not on historical rows:
# every page is read so a class never turns into a silently truncated total.
ASSIGNMENT_PAGE_SIZE = 500
# School-wide person/event totals that can be reconstructed by subtracting the
# published class rows from the school total. They are withheld whenever at
# least one small class is hidden (complementary suppression).
HIDDEN_CLASS_SUPPRESSED_METRICS = (
    "active_students", "submission_count", "participating_students",
    "game_events", "game_students",
)
INCOMPLETE_SCAN_SUPPRESSED_METRICS = (
    "assignments_published", "assignments_with_submissions",
    "submission_count", "participating_students",
)
# Metrics that describe people or events and are hidden below the minimum
# group size. Assignment counts are not person-level and are not thresholded.
MINIMUM_GROUP_METRICS = frozenset({
    "active_teachers", "active_students", "submission_count",
    "participating_students", "game_events", "game_students",
})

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


def _cell(value):
    """Return a value only when it is at or above the aggregation minimum."""
    if value is None or value < MIN_AGGREGATE_STUDENTS:
        return None
    return value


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
        for snapshot in self.db.collection("classes").where("school_id", "==", school_id).stream():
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
        for snapshot in self.db.collection("classMemberships").where("class_id", "==", class_id).stream():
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

    def _assignment_activity(self, class_id, start, end):
        """Return in-period assignments, their submission facts, and a flag.

        The date window is the assignment publication date. Submissions are
        attributed to the publication week of their assignment so the trend
        rows add up to the totals. Only server records are counted; no grade,
        score, or learning judgement is derived.

        The second return value is True when the defensive in-period scan cap
        was reached. Callers must then withhold assignment/submission figures
        instead of returning a partial number as if it were the whole class.
        """
        assignments = []
        incomplete = False
        scanned = 0
        for snapshot in self._assignment_snapshots(class_id):
            if scanned >= MAX_ASSIGNMENT_DOCUMENTS_SCANNED:
                incomplete = True
                break
            scanned += 1
            row = snapshot.to_dict() or {}
            if row.get("status") not in PUBLISHED_ASSIGNMENT_STATES:
                continue
            created = _as_utc(row.get("created_at"))
            if not created or created < start or created > end:
                continue
            if len(assignments) >= MAX_ASSIGNMENTS_SCANNED:
                incomplete = True
                break
            assignments.append((snapshot.id, created))
        assignments.sort(key=lambda item: (item[1], item[0]))

        facts = []
        for assignment_id, created in assignments:
            submissions = 0
            student_ids = set()
            for snapshot in self.db.collection("answers").where("assignment_id", "==", assignment_id).stream():
                row = snapshot.to_dict() or {}
                if row.get("submission_status") not in SUBMITTED_ASSIGNMENT_STATES:
                    continue
                if not row.get("submitted_at"):
                    continue
                submissions += 1
                student_id = row.get("student_id")
                if isinstance(student_id, str) and student_id:
                    student_ids.add(student_id)
            facts.append({
                "assignment_id": assignment_id,
                "created": created,
                "submissions": submissions,
                "student_ids": student_ids,
            })
        return facts, incomplete

    def _game_activity(self, class_id, start, end):
        events = 0
        student_ids = set()
        for snapshot in self.db.collection("gameActivityLogs").where("class_id", "==", class_id).stream():
            row = snapshot.to_dict() or {}
            created = _as_utc(row.get("created_at"))
            if not created or created < start or created > end:
                continue
            events += 1
            student_id = row.get("student_id")
            if isinstance(student_id, str) and student_id:
                student_ids.add(student_id)
        return events, student_ids

    # --------------------------------------------------------------- dashboard
    def dashboard(self, actor, days=28):
        membership, school = self._admin_membership(actor)
        days = _period_days(days)
        now = datetime.now(timezone.utc)
        start = now - timedelta(days=days)
        school_id = membership["school_id"]

        classes = self._active_classes(school_id)
        active_teachers = self._teacher_count(school_id)

        class_rows = []
        all_students = set()
        participating = set()
        game_students = set()
        assignments_published = 0
        assignments_with_submissions = 0
        submission_count = 0
        game_events = 0
        hidden_classes = 0
        incomplete = False
        incomplete_classes = 0

        buckets = []
        bucket_span = timedelta(days=7)
        cursor = start
        while cursor < now:
            bucket_end = min(cursor + bucket_span, now)
            buckets.append({"start": cursor, "end": bucket_end,
                            "assignments_published": 0, "submission_count": 0})
            cursor = bucket_end

        def bucket_for(value):
            for bucket in buckets:
                if bucket["start"] <= value <= bucket["end"]:
                    return bucket
            return None

        for room in classes:
            students = self._class_students(room["id"])
            all_students |= students
            facts, class_incomplete = self._assignment_activity(room["id"], start, now)
            if class_incomplete:
                incomplete = True
                incomplete_classes += 1
            class_submissions = 0
            class_students_submitted = set()
            for fact in facts:
                assignments_published += 1
                submission_count += fact["submissions"]
                class_submissions += fact["submissions"]
                class_students_submitted |= fact["student_ids"]
                if fact["submissions"]:
                    assignments_with_submissions += 1
                bucket = bucket_for(fact["created"])
                if bucket is not None:
                    bucket["assignments_published"] += 1
                    bucket["submission_count"] += fact["submissions"]
            participating |= class_students_submitted
            events, event_students = self._game_activity(room["id"], start, now)
            game_events += events
            game_students |= event_students

            if len(students) < MIN_AGGREGATE_STUDENTS:
                hidden_classes += 1
                continue
            class_row = {
                "name": room["name"],
                "grade": room["grade"],
                "section": room["section"],
                "student_count": len(students),
                "assignments_published": len(facts),
                "submission_count": _cell(class_submissions),
                "participating_students": _cell(len(class_students_submitted)),
                "game_events": _cell(events),
                "incomplete": class_incomplete,
            }
            if class_incomplete:
                # A truncated scan is a lower bound, not a class total.
                class_row.update({
                    "assignments_published": None,
                    "submission_count": None,
                    "participating_students": None,
                })
            class_row["suppressed"] = any(value is None for value in (
                class_row["assignments_published"], class_row["submission_count"],
                class_row["participating_students"], class_row["game_events"]))
            class_rows.append(class_row)

        # Complementary suppression: if any class is hidden, a school-wide
        # person/event total minus the published class rows would expose the
        # hidden aggregate (and the exact size when only one class is hidden).
        hidden = hidden_classes > 0
        suppressed_metrics = []
        if hidden:
            suppressed_metrics.extend(HIDDEN_CLASS_SUPPRESSED_METRICS)
        if incomplete:
            suppressed_metrics.extend(INCOMPLETE_SCAN_SUPPRESSED_METRICS)
        suppressed_metrics = tuple(dict.fromkeys(suppressed_metrics))

        def metric(name, value):
            if name in suppressed_metrics:
                return None
            return _cell(value) if name in MINIMUM_GROUP_METRICS else value

        trend = []
        for bucket in buckets:
            bucket_suppressed = hidden or incomplete
            trend.append({
                "start": bucket["start"].isoformat(),
                "end": bucket["end"].isoformat(),
                "assignments_published": (None if incomplete
                                          else bucket["assignments_published"]),
                "submission_count": (None if bucket_suppressed
                                     else _cell(bucket["submission_count"])),
                "suppressed": bucket_suppressed,
            })

        warnings = []
        if hidden:
            warnings.append(
                f"활성 학생 {MIN_AGGREGATE_STUDENTS}명 미만인 학급 {hidden_classes}개가 있어 "
                "학교 전체 인원·제출·활동 합계와 추세 제출 수를 표시하지 않습니다. "
                "공개 학급 값과의 차이로 숨긴 학급을 계산할 수 없게 하기 위한 조치입니다.")
        if incomplete:
            warnings.append(
                f"과제 자료가 많은 학급 {incomplete_classes}개는 조회 상한에 도달해 "
                "과제·제출 수를 표시하지 않습니다. 이 값은 전체 통계가 아닙니다.")

        return {
            "school": {"name": school.get("name") or "학교"},
            "period": {"days": days, "start": start.isoformat(), "end": now.isoformat()},
            "complete": not incomplete,
            "warnings": warnings,
            "privacy": {
                "min_group_size": MIN_AGGREGATE_STUDENTS,
                "hidden_class_count": hidden_classes,
                "complementary_suppression": hidden,
                "suppressed_metrics": list(suppressed_metrics),
                "note": (f"활성 학생이 {MIN_AGGREGATE_STUDENTS}명 미만인 학급은 학급 표에서 제외하고 "
                         "개수만 합산합니다. 숨긴 학급이 있으면 학교 전체 인원·제출·활동 합계도 "
                         "표시하지 않아 차이로 역산할 수 없게 합니다."),
            },
            "metrics": {
                "active_classes": len(classes),
                "active_teachers": _cell(active_teachers),
                "active_students": metric("active_students", len(all_students)),
                "assignments_published": metric("assignments_published", assignments_published),
                "assignments_with_submissions": metric("assignments_with_submissions",
                                                       assignments_with_submissions),
                "submission_count": metric("submission_count", submission_count),
                "participating_students": metric("participating_students", len(participating)),
                "game_events": metric("game_events", game_events),
                "game_students": metric("game_students", len(game_students)),
            },
            "trend": trend,
            "classes": class_rows,
            "definitions": METRIC_DEFINITIONS,
            "disclaimer": ACTIVITY_DISCLAIMER,
            "generated_at": now.isoformat(),
        }


METRIC_DEFINITIONS = {
    "active_classes": "집계 시점에 active=true이고 학교 ID가 관리자 소속 학교와 같은 학급 수",
    "active_teachers": "해당 학교의 schoolMemberships.state=active이고 teachers.active=true인 교사 수(중복 제거)",
    "active_students": "해당 학교 활성 학급의 active classMemberships와 active students 문서가 모두 확인된 학생 수(중복 제거)",
    "assignments_published": "집계 기간에 created_at이 있고 상태가 published·active·closed인 과제 수",
    "assignments_with_submissions": "위 과제 중 제출 기록이 한 건 이상 있는 과제 수",
    "submission_count": "위 과제에 제출 시각과 제출 상태가 기록된 답안 수(성취 수준·점수 아님)",
    "participating_students": "위 과제에 한 번 이상 제출한 학생 수(중복 제거)",
    "game_events": "집계 기간 gameActivityLogs에 기록된 활동 이벤트 수(자기보고 기록, 출결·성취 아님)",
    "game_students": "집계 기간 게임 활동 기록이 있는 학생 수(중복 제거)",
    "trend": "과제 게시일 기준 7일 구간별 과제 수와 그 과제에 제출된 답안 수",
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
        }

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
