"""Teacher-moderated anonymous peer review service mixin."""

import hashlib
import re
import uuid
from datetime import datetime, timezone

from .identity import IdentityError
from .learning_common import iso as _iso, safe_id as _safe_id, text as _text


DEFAULT_PEER_ALIASES = [
    "반짝별", "달빛숲", "푸른솔", "하늘새", "초록잎", "맑은샘",
    "노랑나비", "다정한벗", "생각나무", "햇살바람", "꿈꾸는별", "지혜바위",
]


class PeerReviewMixin:
    """Peer-review operations; authorization and transactions remain service-owned."""

    def _peer_participant(self, assignment_id, student_id, tx=None):
        student_id = _safe_id(student_id, "학생 ID")
        assignment, _ = self.assessment._authorize_student_assignment(
            {"id": student_id, "role": "student"}, assignment_id, tx=tx)
        if assignment.get("status") in {"draft", "archived", "ended"}:
            raise IdentityError("활성 과제만 동료 피드백에 사용할 수 있습니다.", 403, "PEER_ACCESS_DENIED")
        if tx is not None:
            class_id = assignment["class_id"]
            room = self.db.collection("classes").document(class_id).get(transaction=tx).to_dict() or {}
            student = self.db.collection("students").document(student_id).get(transaction=tx).to_dict() or {}
            self.db.collection("uidMappings").document(student.get("uid") or student_id).get(transaction=tx)
            self.db.collection("classMemberships").document(f"{class_id}__{student_id}").get(transaction=tx)
            self.db.collection("studentProcessingPermissions").document(
                f"{class_id}__{student_id}__peer_review").get(transaction=tx)
            self.db.collection("retentionPolicies").document(class_id).get(transaction=tx)
            if room.get("owner_id"):
                self.db.collection("retentionPolicies").document(room["owner_id"]).get(transaction=tx)
                self.db.collection("teacherPolicies").document(room["owner_id"]).get(transaction=tx)
            self.identity.authorize_student_class(student_id, class_id)
        allowed = getattr(self.materials, "processing_allowed", None)
        if not callable(allowed) or allowed(assignment["class_id"], student_id, "peer_review") is not True:
            raise IdentityError("동료 공유 처리 권한을 확인해 주세요.", 403, "PEER_CONSENT_REQUIRED")
        return assignment

    def _authorize_peer_pair(self, pair, assignment_id=None, tx=None):
        pair_assignment = _safe_id(pair.get("assignment_id"), "과제 ID")
        if assignment_id and pair_assignment != assignment_id:
            raise IdentityError("배정된 동료 피드백을 확인해 주세요.", 403, "PEER_ACCESS_DENIED")
        if pair.get("reviewer_id") == pair.get("reviewee_id"):
            raise IdentityError("동료 피드백 배정을 확인해 주세요.", 403, "PEER_ACCESS_DENIED")
        for key in ("reviewer_id", "reviewee_id"):
            self._peer_participant(pair_assignment, pair.get(key), tx=tx)

    def _peer_review_pair(self, review, tx=None, allow_missing=False):
        pair_id = _safe_id(review.get("pair_id"), "동료 짝 ID")
        snap = self.db.collection("peerReviewPairs").document(pair_id).get(transaction=tx)
        if not snap.exists and allow_missing:
            return None
        if not re.fullmatch(r"[0-9a-f]{32}", pair_id):
            raise IdentityError("익명 피드백 짝을 다시 배정해 주세요.", 409, "PEER_REASSIGN_REQUIRED")
        pair = snap.to_dict() if snap.exists else None
        if not pair or any(pair.get(key) != review.get(key)
                           for key in ("assignment_id", "reviewer_id", "reviewee_id")):
            raise IdentityError("동료 피드백 배정을 확인해 주세요.", 403, "PEER_ACCESS_DENIED")
        self._authorize_peer_pair(pair, review.get("assignment_id"), tx=tx)
        return pair

    def _peer_answer_version(self, pair, tx=None):
        answer_id = f"{pair['assignment_id']}__{pair['reviewee_id']}"
        snap = self.db.collection("answers").document(answer_id).get(transaction=tx)
        answer = snap.to_dict() if snap.exists else {}
        if (answer.get("assignment_id") != pair["assignment_id"]
                or answer.get("student_id") != pair["reviewee_id"]
                or answer.get("submission_status") not in {"submitted", "resubmission_complete"}):
            return None
        return self._current_answer_version(answer, answer_id, tx=tx)

    def assign_peer_pairs(self, actor, payload):
        @self.identity._transactional
        def persist(tx):
            return self._assign_peer_pairs(actor, payload, tx)
        return persist(self.db.transaction())

    def _assign_peer_pairs(self, actor, payload, tx):
        teacher_id = self._teacher(actor)
        assignment_id = _safe_id(payload.get("assignment_id"), "과제 ID")
        raw_pairs = payload.get("pairs")
        if raw_pairs is not None and (not isinstance(raw_pairs, list) or not raw_pairs or len(raw_pairs) > 249):
            raise IdentityError("동료 피드백 배정 목록을 확인해 주세요.", 400, "INVALID_REQUEST")

        self.assessment._authorize_teacher_assignment(actor, assignment_id, "assign", tx=tx)
        a_snap = self.db.collection("assignments").document(assignment_id).get(transaction=tx)
        assignment = a_snap.to_dict() or {}
        class_id = assignment.get("class_id", "")
        self.db.collection("classes").document(class_id).get(transaction=tx)
        self.db.collection("teachers").document(teacher_id).get(transaction=tx)
        self.db.collection("classTeacherGrants").document(f"{class_id}__{teacher_id}").get(transaction=tx)
        self.assessment._authorize_teacher_assignment(actor, assignment_id, "assign", tx=tx)

        active_students = []
        memberships = self.db.collection("classMemberships").where("class_id", "==", class_id).stream(transaction=tx)
        for m_snap in memberships:
            m_doc = m_snap.to_dict() or {}
            if m_doc.get("active") is True:
                sid = m_doc.get("student_id")
                if sid and (not assignment.get("student_id") or assignment["student_id"] == sid):
                    try:
                        self._peer_participant(assignment_id, sid, tx=tx)
                    except IdentityError as error:
                        if error.status in {401, 403}:
                            continue
                        raise
                    active_students.append(sid)
        active_students = sorted(set(active_students))
        if len(active_students) < 2:
            raise IdentityError("동료 피드백을 진행하려면 학급에 2명 이상의 학생이 필요합니다.", 400, "INVALID_REQUEST")

        pairs_to_create = []
        if raw_pairs and isinstance(raw_pairs, list):
            for pair in raw_pairs:
                if not isinstance(pair, dict):
                    raise IdentityError("동료 피드백 배정을 확인해 주세요.", 400, "INVALID_REQUEST")
                reviewer = _safe_id(pair.get("reviewer_id"), "작성 학생 ID")
                reviewee = _safe_id(pair.get("reviewee_id"), "대상 학생 ID")
                if reviewer not in active_students or reviewee not in active_students:
                    raise IdentityError("학급에 소속된 활성 학생만 지정할 수 있습니다.", 400, "INVALID_REQUEST")
                if reviewer == reviewee:
                    raise IdentityError("본인을 동료 평가 대상으로 지정할 수 없습니다.", 400, "INVALID_REQUEST")
                if any(item[0] == reviewer for item in pairs_to_create):
                    raise IdentityError("학생마다 한 명의 동료만 배정해 주세요.", 400, "INVALID_REQUEST")
                alias = DEFAULT_PEER_ALIASES[len(pairs_to_create) % len(DEFAULT_PEER_ALIASES)]
                pairs_to_create.append((reviewer, reviewee, alias))
        else:
            count = len(active_students)
            for index, reviewer in enumerate(active_students):
                reviewee = active_students[(index + 1) % count]
                alias = DEFAULT_PEER_ALIASES[index % len(DEFAULT_PEER_ALIASES)]
                pairs_to_create.append((reviewer, reviewee, alias))

        now = datetime.now(timezone.utc)
        batch = tx
        previous_pairs = list(self.db.collection("peerReviewPairs").where(
            "assignment_id", "==", assignment_id).stream(transaction=tx))
        if len(previous_pairs) + len(pairs_to_create) + 2 > 500:
            raise IdentityError("한 번에 처리할 수 있는 배정 수를 초과했습니다.", 400, "REQUEST_TOO_LARGE")
        for snap in previous_pairs:
            batch.delete(snap.reference)
        for reviewer, reviewee, alias in pairs_to_create:
            pair_doc_id = uuid.uuid4().hex
            batch.set(self.db.collection("peerReviewPairs").document(pair_doc_id), {
                "id": pair_doc_id,
                "assignment_id": assignment_id,
                "reviewer_id": reviewer,
                "reviewee_id": reviewee,
                "reviewer_alias": alias,
                "created_at": now,
            })
        tx.update(a_snap.reference, {"peer_pair_revision": assignment.get("peer_pair_revision", 0) + 1})
        batch.create(self.db.collection("auditLogs").document(uuid.uuid4().hex), {
            "actor_id": teacher_id,
            "action": "peer_pairs_assigned",
            "target_type": "assignment",
            "target_id": assignment_id,
            "details": {"count": len(pairs_to_create)},
            "created_at": now,
        })
        return {"status": "assigned", "pairs_count": len(pairs_to_create)}

    def get_peer_review_task(self, actor, assignment_id):
        @self.identity._transactional
        def read(tx):
            return self._get_peer_review_task(actor, assignment_id, tx)
        return read(self.db.transaction())

    def _get_peer_review_task(self, actor, assignment_id, tx):
        student_id = self._student(actor)
        assignment_id = _safe_id(assignment_id, "과제 ID")
        self._peer_participant(assignment_id, student_id, tx=tx)
        stream = (self.db.collection("peerReviewPairs")
                  .where("assignment_id", "==", assignment_id)
                  .where("reviewer_id", "==", student_id)
                  .stream(transaction=tx))
        pair_doc = None
        for snap in stream:
            pair_doc = snap.to_dict() or {}
            pair_doc["id"] = snap.id
            break
        if not pair_doc:
            return {"has_task": False, "message": "배정된 동료 피드백 과제가 없습니다."}

        self._authorize_peer_pair(pair_doc, assignment_id, tx=tx)
        if not re.fullmatch(r"[0-9a-f]{32}", pair_doc["id"]):
            raise IdentityError("익명 피드백 짝을 다시 배정해 주세요.", 409, "PEER_REASSIGN_REQUIRED")
        version = self._peer_answer_version(pair_doc, tx=tx)
        target_has_submitted = version is not None
        target_body = version.get("body", "") if version else ""
        existing_review = None
        for review_snap in self.db.collection("peerReviews").where(
                "pair_id", "==", pair_doc["id"]).stream(transaction=tx):
            review = review_snap.to_dict() or {}
            if any(review.get(key) != pair_doc.get(key)
                   for key in ("assignment_id", "reviewer_id", "reviewee_id")):
                continue
            if not version or review.get("answer_version_id") != version["id"]:
                continue
            existing_review = {key: review.get(key) for key in ("feedback_text", "praise_text", "status")}
            existing_review["updated_at"] = _iso(review.get("updated_at"))
        return {
            "has_task": True,
            "pair_id": pair_doc["id"],
            "reviewer_alias": pair_doc.get("reviewer_alias") if pair_doc.get("reviewer_alias") in DEFAULT_PEER_ALIASES else "동료",
            "reviewee_name": "동료 학생",
            "target_has_submitted": target_has_submitted,
            "target_answer_body": target_body,
            "existing_review": existing_review,
        }

    def submit_peer_review(self, actor, payload):
        @self.identity._transactional
        def persist(tx):
            return self._submit_peer_review(actor, payload, tx)
        return persist(self.db.transaction())

    def _submit_peer_review(self, actor, payload, tx):
        student_id = self._student(actor)
        pair_id = _safe_id(payload.get("pair_id"), "동료 짝 ID")
        feedback_text = _text(payload.get("feedback_text"), "동료 피드백", 1000)
        praise_text = _text(payload.get("praise_text", ""), "칭찬 한마디", 1000, required=False)
        pair_snap = self.db.collection("peerReviewPairs").document(pair_id).get(transaction=tx)
        if not pair_snap.exists:
            raise IdentityError("배정된 동료 피드백을 찾을 수 없습니다.", 404, "PAIR_NOT_FOUND")
        pair = pair_snap.to_dict() or {}
        if pair.get("reviewer_id") != student_id:
            raise IdentityError("본인에게 배정된 동료 피드백만 작성할 수 있습니다.", 403, "PEER_ACCESS_DENIED")
        self._authorize_peer_pair(pair, tx=tx)
        if not re.fullmatch(r"[0-9a-f]{32}", pair_id):
            raise IdentityError("익명 피드백 짝을 다시 배정해 주세요.", 409, "PEER_REASSIGN_REQUIRED")
        version = self._peer_answer_version(pair, tx=tx)
        if not version:
            raise IdentityError("제출된 동료 답안만 평가할 수 있습니다.", 409, "PEER_ANSWER_REQUIRED")

        now = datetime.now(timezone.utc)
        review_id = hashlib.sha256(("peer-review:" + pair_id).encode("utf-8")).hexdigest()
        tx.set(self.db.collection("peerReviews").document(review_id), {
            "id": review_id,
            "pair_id": pair_id,
            "assignment_id": pair.get("assignment_id"),
            "reviewer_id": student_id,
            "reviewee_id": pair.get("reviewee_id"),
            "answer_version_id": version["id"],
            "feedback_text": feedback_text,
            "praise_text": praise_text,
            "status": "pending_review",
            "teacher_comment": "",
            "is_exemplary": False,
            "created_at": now,
            "updated_at": now,
        })
        tx.create(self.db.collection("auditLogs").document(uuid.uuid4().hex), {
            "actor_id": student_id, "action": "peer_review_submit", "target_type": "peer_review",
            "target_id": review_id, "details": {"assignment_id": pair.get("assignment_id")}, "created_at": now,
        })
        return {"status": "pending_review", "review_id": review_id}

    def list_peer_reviews_for_teacher(self, actor, assignment_id, status=None):
        self._teacher(actor)
        assignment_id = _safe_id(assignment_id, "과제 ID")
        self.assessment._authorize_teacher_assignment(actor, assignment_id, "grade")
        stream = self.db.collection("peerReviews").where("assignment_id", "==", assignment_id).stream()
        results = []
        for snap in stream:
            doc = snap.to_dict() or {}
            if status and doc.get("status") != status:
                continue
            doc["id"] = snap.id
            doc["created_at"] = _iso(doc.get("created_at"))
            doc["updated_at"] = _iso(doc.get("updated_at"))
            reviewer = self.db.collection("students").document(doc.get("reviewer_id", "")).get()
            reviewee = self.db.collection("students").document(doc.get("reviewee_id", "")).get()
            doc["reviewer_name"] = (reviewer.to_dict() or {}).get("name", "학생") if reviewer.exists else "학생"
            doc["reviewee_name"] = (reviewee.to_dict() or {}).get("name", "학생") if reviewee.exists else "학생"
            pair_snap = self.db.collection("peerReviewPairs").document(doc.get("pair_id", "")).get()
            doc["reviewer_alias"] = (pair_snap.to_dict() or {}).get("reviewer_alias", "동료") if pair_snap.exists else "동료"
            results.append(doc)
        results.sort(key=lambda item: str(item.get("created_at") or ""))
        return results

    def moderate_peer_review(self, actor, payload):
        @self.identity._transactional
        def persist(tx):
            return self._moderate_peer_review(actor, payload, tx)
        return persist(self.db.transaction())

    def _moderate_peer_review(self, actor, payload, tx):
        teacher_id = self._teacher(actor)
        review_id = _safe_id(payload.get("review_id"), "피드백 ID")
        action = payload.get("action")
        if action not in ("approve", "reject", "mark_exemplary", "unmark_exemplary"):
            raise IdentityError(
                "올바른 검토 동작(approve, reject, mark_exemplary, unmark_exemplary)을 선택해 주세요.",
                400, "INVALID_REQUEST")
        comment = _text(payload.get("teacher_comment", ""), "교사 지도 메모", 500, required=False)
        review_ref = self.db.collection("peerReviews").document(review_id)
        snap = review_ref.get(transaction=tx)
        if not snap.exists:
            raise IdentityError("피드백을 찾을 수 없습니다.", 404, "NOT_FOUND")
        review = snap.to_dict() or {}
        assignment, _ = self.assessment._authorize_teacher_assignment(
            actor, review.get("assignment_id"), "grade", tx=tx)
        self.db.collection("teachers").document(teacher_id).get(transaction=tx)
        self.db.collection("classTeacherGrants").document(
            f"{assignment['class_id']}__{teacher_id}").get(transaction=tx)
        pair = self._peer_review_pair(review, tx=tx)
        self.assessment._authorize_teacher_assignment(actor, review.get("assignment_id"), "grade", tx=tx)
        version = self._peer_answer_version(pair, tx=tx)
        if not version or review.get("answer_version_id") != version["id"]:
            raise IdentityError("답안이 변경되어 동료 피드백을 다시 확인해야 합니다.", 409, "PEER_ANSWER_CHANGED")

        now = datetime.now(timezone.utc)
        update_doc = {"updated_at": now}
        if action == "approve":
            update_doc.update({"status": "approved", "teacher_comment": comment})
            new_status = "approved"
        elif action == "reject":
            update_doc.update({"status": "rejected", "teacher_comment": comment})
            new_status = "rejected"
        elif action == "mark_exemplary":
            update_doc["is_exemplary"] = True
            new_status = review.get("status")
        else:
            update_doc["is_exemplary"] = False
            new_status = review.get("status")
        tx.update(review_ref, update_doc)
        tx.create(self.db.collection("auditLogs").document(uuid.uuid4().hex), {
            "actor_id": teacher_id, "action": "peer_review_moderate", "target_type": "peer_review",
            "target_id": review_id, "details": {"action": action}, "created_at": now,
        })
        return {"status": "moderated", "action": action, "current_status": new_status}

    def get_received_peer_reviews(self, actor, assignment_id):
        @self.identity._transactional
        def read(tx):
            return self._get_received_peer_reviews(actor, assignment_id, tx)
        return read(self.db.transaction())

    def _get_received_peer_reviews(self, actor, assignment_id, tx):
        student_id = self._student(actor)
        assignment_id = _safe_id(assignment_id, "과제 ID")
        self._peer_participant(assignment_id, student_id, tx=tx)
        stream = (self.db.collection("peerReviews")
                  .where("assignment_id", "==", assignment_id)
                  .where("reviewee_id", "==", student_id)
                  .stream(transaction=tx))
        results = []
        for snap in stream:
            doc = snap.to_dict() or {}
            if doc.get("status") != "approved":
                continue
            pair = self._peer_review_pair(doc, tx=tx, allow_missing=True)
            if pair is None:
                continue
            version = self._peer_answer_version(pair, tx=tx)
            if not version or doc.get("answer_version_id") != version["id"]:
                continue
            alias = pair.get("reviewer_alias") if pair.get("reviewer_alias") in DEFAULT_PEER_ALIASES else "동료"
            results.append({
                "id": snap.id,
                "status": "approved",
                "feedback_text": doc.get("feedback_text", ""),
                "praise_text": doc.get("praise_text", ""),
                "reviewer_alias": alias,
                "is_exemplary": bool(doc.get("is_exemplary")),
                "created_at": _iso(doc.get("created_at")),
            })
        results.sort(key=lambda item: (not item["is_exemplary"], str(item.get("created_at") or "")))
        return results

    def report_peer_review(self, actor, payload):
        @self.identity._transactional
        def persist(tx):
            return self._report_peer_review(actor, payload, tx)
        return persist(self.db.transaction())

    def _report_peer_review(self, actor, payload, tx):
        student_id = self._student(actor)
        review_id = _safe_id(payload.get("review_id"), "피드백 ID")
        reason = _text(payload.get("reason", "부적절한 내용 신고"), "신고 사유", 300)
        review_ref = self.db.collection("peerReviews").document(review_id)
        snap = review_ref.get(transaction=tx)
        if not snap.exists:
            raise IdentityError("피드백을 찾을 수 없습니다.", 404, "NOT_FOUND")
        review = snap.to_dict() or {}
        if review.get("reviewee_id") != student_id:
            raise IdentityError("본인이 수신한 피드백만 신고할 수 있습니다.", 403, "PEER_ACCESS_DENIED")
        self._peer_review_pair(review, tx=tx)
        now = datetime.now(timezone.utc)
        tx.update(review_ref, {"status": "reported", "report_reason": reason, "updated_at": now})
        tx.create(self.db.collection("auditLogs").document(uuid.uuid4().hex), {
            "actor_id": student_id, "action": "peer_review_report", "target_type": "peer_review",
            "target_id": review_id, "details": {"reason": reason}, "created_at": now,
        })
        return {"status": "reported", "review_id": review_id}
