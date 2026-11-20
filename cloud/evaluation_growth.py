"""Observation, growth portfolio, and school-record workflows."""

import re
import uuid
from datetime import date, datetime, timedelta, timezone

from .evaluation_common import _iso, _text
from .identity import IdentityError

MOE_2026_GUIDELINE_URL = "https://www.moe.go.kr/boardCnts/viewRenew.do?boardID=316&boardSeq=105372&lev=0&m=0302&opType=N&page=1&s=moe"

DOGMATIC_EXPRESSIONS = (
    "정확히 이해", "완벽히 이해", "완벽히 습득", "성실히 참여", "매우 뛰어남",
    "탁월한 능력", "태도를 보임", "우수한 역량", "성실한 태도",
)


def validate_school_record_guidelines(text):
    """Return advisory warnings for expressions needing evidence-based wording."""
    value = text if isinstance(text, str) else str(text or "")
    return [
        f"교육부 기재요령상 추측성·단정적 표현('{phrase}')은 지양됩니다. 구체적 관찰·수행 사실 위주로 기술해 주세요."
        for phrase in DOGMATIC_EXPRESSIONS
        if phrase in value
    ]


_STANDARD_CODE_RE = re.compile(r"^[\[\]0-9A-Za-z가-힣\-_. ]{1,64}$")


def _observation_date(value):
    """Return the observed_at value to store: now (UTC ISO) when empty, else a checked ISO date or datetime."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return datetime.now(timezone.utc).isoformat()
    error = "관찰 날짜를 확인해 주세요."
    if not isinstance(value, str):
        raise IdentityError(error, 400, "INVALID_REQUEST")
    text = value.strip()
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            moment = datetime.fromisoformat(text + "T00:00:00")
        else:
            moment = datetime.fromisoformat(text)
    except ValueError:
        raise IdentityError(error, 400, "INVALID_REQUEST") from None
    if moment.tzinfo is not None:
        moment = moment.astimezone(timezone.utc)
    day = moment.date()
    today = datetime.now(timezone.utc).date()
    if day < date(2000, 1, 1) or day > today + timedelta(days=1):
        raise IdentityError(error, 400, "INVALID_REQUEST")
    return text


def _standard_code(value):
    """Return a checked standard code (e.g. [4국01-01]) or None when empty."""
    if value is None:
        return None
    error = "성취기준 코드를 확인해 주세요."
    if not isinstance(value, str):
        raise IdentityError(error, 400, "INVALID_REQUEST")
    text = value.strip()
    if not text:
        return None
    if len(text) > 64 or not _STANDARD_CODE_RE.fullmatch(text):
        raise IdentityError(error, 400, "INVALID_REQUEST")
    return text


class EvaluationGrowthMixin:
    """Student growth records sharing the host service's authorization and database boundaries."""

    def create_observation(self, actor, payload):
        teacher_id = self._teacher(actor)
        uid = self._teacher_uid(actor)
        class_id = _text(payload.get("class_id"), "학급 ID", 64)
        self.identity.authorize_teacher_class(uid, class_id, action="grade")

        student_id = _text(payload.get("student_id"), "학생 ID", 64)
        mem_snap = self.db.collection("classMemberships").document(f"{class_id}__{student_id}").get()
        if not mem_snap.exists or (mem_snap.to_dict() or {}).get("active") is not True:
            raise IdentityError("해당 학급의 학생이 아닙니다.", 404, "NOT_FOUND")

        note_text = _text(payload.get("note_text"), "관찰 기록", 2000)
        standard_id = _standard_code(payload.get("standard_id"))
        is_public = 1 if payload.get("is_public") is True or payload.get("is_public") == 1 else 0
        observed_at = _observation_date(payload.get("observed_at"))

        oid = uuid.uuid4().hex
        now = datetime.now(timezone.utc)
        doc = {
            "id": oid, "teacher_id": teacher_id, "class_id": class_id,
            "student_id": student_id, "standard_id": standard_id, "note_text": note_text,
            "is_public": is_public, "observed_at": observed_at, "created_at": now
        }
        self.db.collection("observations").document(oid).set(doc)
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": teacher_id, "action": "create_observation", "target_type": "observation",
            "target_id": oid, "details": {"is_public": is_public}, "created_at": now
        })
        return {"status": "created", "observation_id": oid, "is_public": bool(is_public)}

    def list_observations(self, actor, class_id, student_id=None):
        if not isinstance(actor, dict) or not actor.get("id"):
            raise IdentityError("로그인이 필요합니다.", 401, "AUTH_REQUIRED")
        role = actor.get("role")
        actor_id = actor["id"]

        q = self.db.collection("observations").where("class_id", "==", class_id)
        if role == "teacher":
            uid = self._teacher_uid(actor)
            self.identity.authorize_teacher_class(uid, class_id, action="read")
            if student_id:
                q = q.where("student_id", "==", student_id)
            rows = [d.to_dict() for d in q.stream()]
        elif role == "student":
            if student_id and student_id != actor_id:
                raise IdentityError("다른 학생의 관찰 기록은 조회할 수 없습니다.", 403, "ACCESS_DENIED")
            q = q.where("student_id", "==", actor_id).where("is_public", "==", 1)
            rows = [d.to_dict() for d in q.stream()]
        else:
            raise IdentityError("권한이 없습니다.", 403, "ACCESS_DENIED")

        for r in rows:
            r["observed_at"] = _iso(r.get("observed_at"))
            r["created_at"] = _iso(r.get("created_at"))
        rows.sort(key=lambda x: str(x.get("observed_at") or ""), reverse=True)
        return rows

    def generate_growth_portfolio(self, actor, class_id, student_id, options=None):
        if not isinstance(actor, dict) or not actor.get("id"):
            raise IdentityError("로그인이 필요합니다.", 401, "AUTH_REQUIRED")
        role = actor.get("role")
        actor_id = actor["id"]
        options = options or {}
        excluded_ids = set(options.get("excluded_ids", []))

        if role == "teacher":
            uid = self._teacher_uid(actor)
            self.identity.authorize_teacher_class(uid, class_id, action="read")
        elif role == "student":
            if actor_id != student_id:
                raise IdentityError("다른 학생의 포트폴리오는 조회할 수 없습니다.", 403, "ACCESS_DENIED")
        else:
            raise IdentityError("조회 권한이 없습니다.", 403, "ACCESS_DENIED")

        stu_doc = self.db.collection("students").document(student_id).get()
        if not stu_doc.exists:
            raise IdentityError("해당 학급의 학생 정보를 찾을 수 없습니다.", 404, "NOT_FOUND")
        stu = stu_doc.to_dict()

        mem_doc = self.db.collection("classMemberships").document(f"{class_id}__{student_id}").get()
        stu_number = (mem_doc.to_dict() or {}).get("number", "") if mem_doc.exists else ""

        # Collect answer versions
        history_items = []
        for asgn_snap in self.db.collection("assignments").where("class_id", "==", class_id).stream():
            asgn = asgn_snap.to_dict()
            if asgn.get("migration_job_id"):
                job = self.db.collection("migrationV3Jobs").document(asgn["migration_job_id"]).get()
                if (not asgn.get("migration_reviewed") or not job.exists
                        or (job.to_dict() or {}).get("status") != "completed"):
                    continue
            aid = asgn_snap.id
            prob_title = asgn.get("snapshot", {}).get("title", "")
            subject = asgn.get("snapshot", {}).get("subject", "")

            ans_doc = self.db.collection("answers").document(f"{aid}__{student_id}").get()
            if not ans_doc.exists:
                continue
            ans = ans_doc.to_dict()

            versions = [v.to_dict() for v in self.db.collection("answerVersions").where("answer_id", "==", ans["id"]).stream()]
            versions.sort(key=lambda x: x.get("version", 1))

            for v in versions:
                vid = v["id"]
                if vid in excluded_ids:
                    continue

                # Get latest confirmed and public grading result
                g_list = [g.to_dict() for g in self.db.collection("gradingResults").where("answer_version_id", "==", vid).stream()]
                g_list.sort(key=lambda x: (str(x.get("created_at") or ""), x.get("migration_order", 0)), reverse=True)
                latest_g = g_list[0] if g_list else None

                is_pub = bool(latest_g and latest_g.get("confirmed") is True and latest_g.get("public") is True)
                eval_display = {
                    "status": "published" if is_pub else "미평가",
                    "score": latest_g.get("total_score") if (is_pub and latest_g.get("total_score") is not None) else ("미평가" if not is_pub else None),
                    "level": (latest_g.get("level") or ("잘함" if latest_g.get("total_score", 0) >= 4 else "보통")) if is_pub else "미평가",
                    "feedback": latest_g.get("feedback", "") if is_pub else "",
                }
                history_items.append({
                    "item_id": vid,
                    "assignment_title": prob_title,
                    "subject": subject,
                    "version": v.get("version", 1),
                    "excerpt": v.get("body", "")[:120],
                    "created_at": _iso(v.get("saved_at")),
                    "evaluation": eval_display,
                })

        # Observations: strictly ONLY public (is_public == 1)
        obs_rows = [d.to_dict() for d in self.db.collection("observations")
                    .where("class_id", "==", class_id)
                    .where("student_id", "==", student_id)
                    .where("is_public", "==", 1).stream()]
        obs_rows.sort(key=lambda x: str(x.get("observed_at") or ""), reverse=True)
        observations = [
            {
                "observation_id": r["id"],
                "title": "성실한 관찰 기록",
                "content": r.get("note_text", ""),
                "observed_at": _iso(r.get("observed_at")),
                "created_at": _iso(r.get("created_at")),
            }
            for r in obs_rows if r["id"] not in excluded_ids
        ]

        return {
            "student_id": student_id,
            "student_name": stu.get("name", "학생"),
            "student_number": stu_number,
            "class_id": class_id,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "version_trajectories": history_items,
            "public_observations": observations,
        }

    def save_growth_portfolio(self, actor, payload):
        teacher_id = self._teacher(actor)
        uid = self._teacher_uid(actor)
        class_id = _text(payload.get("class_id"), "학급 ID", 64)
        self.identity.authorize_teacher_class(uid, class_id, action="grade")

        student_id = _text(payload.get("student_id"), "학생 ID", 64)
        title = _text(payload.get("title", "성장 포트폴리오"), "제목", 100)
        items = payload.get("items", {})

        pid = uuid.uuid4().hex
        now = datetime.now(timezone.utc)
        doc = {
            "id": pid, "student_id": student_id, "class_id": class_id,
            "title": title, "items": items, "summary_text": payload.get("summary_text", ""),
            "created_by": teacher_id, "created_at": now, "updated_at": now,
        }
        self.db.collection("studentPortfolios").document(pid).set(doc)
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": teacher_id, "action": "save_portfolio", "target_type": "student_portfolio",
            "target_id": pid, "created_at": now
        })
        return {"status": "saved", "portfolio_id": pid}

    def generate_school_record_draft(self, actor, class_id, student_id, subject):
        teacher_id = self._teacher(actor)
        uid = self._teacher_uid(actor)
        self.identity.authorize_teacher_class(uid, class_id, action="read")

        stu_doc = self.db.collection("students").document(student_id).get()
        if not stu_doc.exists:
            raise IdentityError("학생 정보를 찾을 수 없습니다.", 404, "NOT_FOUND")
        stu = stu_doc.to_dict()

        standard_title = "2026 교육부 학교생활기록부 기재요령 (초등학교 교과학습발달상황)"
        sentences = []
        anchors = []

        # Find published evaluations for this subject
        for asgn_snap in self.db.collection("assignments").where("class_id", "==", class_id).stream():
            asgn = asgn_snap.to_dict()
            if asgn.get("migration_job_id"):
                job = self.db.collection("migrationV3Jobs").document(asgn["migration_job_id"]).get()
                if (not asgn.get("migration_reviewed") or not job.exists
                        or (job.to_dict() or {}).get("status") != "completed"):
                    continue
            prob = asgn.get("snapshot", {})
            if prob.get("subject") != subject:
                continue

            ans_doc = self.db.collection("answers").document(f"{asgn_snap.id}__{student_id}").get()
            if not ans_doc.exists:
                continue
            ans = ans_doc.to_dict()

            versions = [v.to_dict() for v in self.db.collection("answerVersions").where("answer_id", "==", ans["id"]).stream()]
            versions.sort(key=lambda x: x.get("version", 1))

            for v in versions:
                vid = v["id"]
                g_list = [g.to_dict() for g in self.db.collection("gradingResults").where("answer_version_id", "==", vid).stream()]
                g_list.sort(key=lambda x: (str(x.get("created_at") or ""), x.get("migration_order", 0)), reverse=True)
                latest_g = g_list[0] if g_list else None
                if not latest_g or latest_g.get("confirmed") is not True:
                    continue

                unit_str = f"[{prob.get('unit')}]" if prob.get("unit") else ""
                body_text = re.sub(r'\s+', ' ', (v.get("body", "") or "")).strip()
                level = latest_g.get("level") or ("잘함" if latest_g.get("total_score", 0) >= 4 else "보통")
                feedback = (latest_g.get("feedback") or "").strip()

                excerpt = body_text[:180]
                desc = f'답안에 “{excerpt}”라고 작성함' if excerpt else '답안 내용이 비어 있음'

                fb_clause = ""
                ver_num = v.get("version", 1)
                total_vers = len(versions)
                if feedback:
                    fb_clean = re.sub(r'\s+', ' ', feedback)[:80]
                    fb_clause = f' (확정 평가 수준: {level}; 교사 피드백 기록: “{fb_clean}”)'
                elif ver_num > 1 or total_vers > 1:
                    fb_clause = f' (답안 버전 {ver_num}; 전체 기록 버전 {total_vers})'

                s = f"{unit_str} {prob.get('title', '과제')} 활동에서 {desc}{fb_clause}."
                sentences.append(s)
                anchors.append({
                    "sentence": s,
                    "source_type": "answer_version",
                    "source_id": vid,
                    "problem_title": prob.get("title", ""),
                    "answer_excerpt": excerpt,
                    "level": level,
                    "confirmed_feedback": feedback,
                    "timestamp": _iso(latest_g.get("updated_at")),
                    "official_guideline_url": MOE_2026_GUIDELINE_URL,
                })

        if not sentences:
            return {
                "student_id": student_id,
                "subject": subject,
                "status": "draft",
                "draft_text": "평가 완료된 공개 학습 기록이 부족하여 문안을 구성할 수 없습니다. 서술형 평가 결과를 먼저 확정해 주세요.",
                "evidence_anchors": [],
                "official_standard": standard_title,
                "official_guideline_url": MOE_2026_GUIDELINE_URL,
            }

        full_draft = ' '.join(sentences)
        return {
            "student_id": student_id,
            "student_name": stu.get("name", "학생"),
            "class_id": class_id,
            "subject": subject,
            "status": "draft",
            "draft_text": full_draft,
            "evidence_anchors": anchors,
            "official_standard": standard_title,
            "official_guideline_url": MOE_2026_GUIDELINE_URL,
            "notice": "본 문안은 교사 검토 및 승인 전 초안입니다. 교사의 수정·확정 후에만 공식 기록에 반영할 수 있습니다."
        }

    def validate_school_record_guidelines(self, text):
        return validate_school_record_guidelines(text)

    def save_school_record_draft(self, actor, payload):
        teacher_id = self._teacher(actor)
        uid = self._teacher_uid(actor)
        class_id = _text(payload.get("class_id"), "학급 ID", 64)
        self.identity.authorize_teacher_class(uid, class_id, action="grade")

        student_id = _text(payload.get("student_id"), "학생 ID", 64)
        subject = _text(payload.get("subject"), "교과목", 64)
        draft_text = _text(payload.get("draft_text"), "기재 문안", 5000)
        evidence = payload.get("evidence_anchors", [])

        action = payload.get("action")
        is_approved = payload.get("is_approved") is True or action == "approve"
        status = "approved" if is_approved else "draft"

        warnings = self.validate_school_record_guidelines(draft_text)

        rid = f"{class_id}__{student_id}__{subject}"
        now = datetime.now(timezone.utc)
        doc = {
            "id": rid, "student_id": student_id, "class_id": class_id,
            "subject": subject, "draft_text": draft_text, "evidence": evidence,
            "status": status, "teacher_id": teacher_id, "created_at": now, "updated_at": now
        }
        self.db.collection("schoolRecordDrafts").document(rid).set(doc)
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": teacher_id, "action": "save_school_record", "target_type": "school_record",
            "target_id": rid, "details": {"subject": subject, "status": status, "is_approved": is_approved, "warnings_count": len(warnings)},
            "created_at": now
        })
        return {
            "status": "saved",
            "record_id": rid,
            "approval_status": status,
            "guideline_warnings": warnings,
            "message": "생활기록부 문안이 성공적으로 승인·확정되었습니다." if status == "approved" else "생활기록부 문안이 임시 저장(초안)되었습니다."
        }

    # --------------------------------------------------------------------------
