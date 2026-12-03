"""Paper-card scan operations (A13) for ``LearningExtensionsService``.

``LearningExtensionsService`` in ``cloud/learning_extensions.py`` inherits ``PaperCardScanMixin``.
Rule: this module never imports ``cloud.learning_extensions`` (that module imports this one).
"""

import hashlib
import secrets
import uuid
from datetime import datetime, timezone

from .identity import IdentityError
from .learning_common import iso as _iso, safe_id as _safe_id, text as _text
from . import core_store


# A13 paper-card scan. The QR carries only an opaque, single-use student token.
# The session document stores SHA-256 digests; the token index detects a card
# from another class without revealing that class or student to the teacher.
PAPER_CARD_MAX_CARDS = 60
PAPER_CARD_MAX_ANSWER = 40
PAPER_CARD_MAX_TITLE = 120
PAPER_CARD_TOKEN_BYTES = 18
PAPER_CARD_NOTICE = (
    "학생 카드의 QR에는 이름·학번 대신 일회용 불투명 토큰만 들어갑니다. "
    "스캔 결과는 교사가 확인하기 전까지 서버에 저장되지 않으며, 확인 시 토큰이 사용 처리됩니다. "
    "잘못 읽음·중복·다른 학급 카드는 결과에 반영하지 말고 원본 카드와 대조해 주세요."
)


class PaperCardScanMixin:
    """Paper-card scan sessions; authorization helpers and audit remain service-owned."""

    # ------------------------------------------------------------------
    # A13 paper-card scan: opaque tokens, class authorization, confirmation
    # ------------------------------------------------------------------
    @staticmethod
    def _paper_card_token_hash(token):
        return hashlib.sha256(str(token).encode("utf-8")).hexdigest()

    def _paper_card_session_doc(self, actor, session_id):
        self._teacher(actor)
        session_id = _text(session_id, "수업 세션 ID", 128)
        snap = self.db.collection("paperCardSessions").document(session_id).get()
        if not snap.exists:
            raise IdentityError("종이 카드 수업 세션을 찾을 수 없습니다.", 404,
                                "PAPER_CARD_SESSION_NOT_FOUND")
        doc = snap.to_dict() or {}
        doc["id"] = snap.id
        self.identity.authorize_teacher_class(
            self._teacher_uid(actor), doc.get("class_id"), action="grade")
        return snap.reference, doc

    @staticmethod
    def _paper_card_view(doc, include_cards=False):
        cards = doc.get("cards") if isinstance(doc.get("cards"), list) else []
        responses = doc.get("responses") if isinstance(doc.get("responses"), list) else []
        safe_responses = [{
            "id": row.get("id"), "student_id": row.get("student_id"),
            "student_name": row.get("student_name"), "answer": row.get("answer"),
            "confirmed_at": _iso(row.get("confirmed_at")),
        } for row in responses]
        counts = {}
        for row in safe_responses:
            answer = row.get("answer")
            if isinstance(answer, str) and answer:
                counts[answer] = counts.get(answer, 0) + 1
        view = {
            "id": doc.get("id"), "class_id": doc.get("class_id"),
            "assignment_id": doc.get("assignment_id"), "title": doc.get("title"),
            "created_at": _iso(doc.get("created_at")), "updated_at": _iso(doc.get("updated_at")),
            "card_count": len(cards),
            "used_count": sum(1 for card in cards if card.get("used_at")),
            "confirmed_count": len(safe_responses), "responses": safe_responses,
            "counts": counts, "notice": PAPER_CARD_NOTICE,
        }
        if include_cards:
            view["cards"] = [{
                "student_id": card.get("student_id"), "student_name": card.get("student_name"),
                "used": bool(card.get("used_at")),
            } for card in cards]
        return view

    def _paper_card_roster(self, class_id):
        roster = []
        for snap in self.db.collection("classMemberships").where(
                "class_id", "==", class_id).stream():
            member = snap.to_dict() or {}
            if member.get("active") is not True:
                continue
            student_id = member.get("student_id")
            if not isinstance(student_id, str) or not student_id:
                continue
            student_snap = self.db.collection("students").document(student_id).get()
            student = student_snap.to_dict() if student_snap.exists else {}
            if student.get("active") is not True:
                continue
            roster.append({"student_id": student_id,
                           "student_name": student.get("name") or "학생"})
        roster.sort(key=lambda row: (row["student_name"], row["student_id"]))
        return roster

    def create_paper_card_session(self, actor, payload):
        teacher_id = self._teacher(actor)
        uid = self._teacher_uid(actor)
        class_id = _safe_id(payload.get("class_id"), "학급")
        room = self.identity.authorize_teacher_class(uid, class_id, action="grade", roster=True)
        assignment_id = payload.get("assignment_id")
        title = ""
        if assignment_id:
            assignment_id = _text(assignment_id, "활동 ID", 128)
            a_snap = self.db.collection("assignments").document(assignment_id).get()
            assignment = a_snap.to_dict() if a_snap.exists else {}
            if not a_snap.exists or assignment.get("class_id") != class_id:
                raise IdentityError("선택한 학급의 활동만 연결할 수 있습니다.", 404,
                                    "PAPER_CARD_ACTIVITY_NOT_FOUND")
            snapshot = assignment.get("snapshot") or {}
            title = ((snapshot.get("problem") or {}).get("title")
                     or assignment.get("title") or "")
        else:
            assignment_id = None
        title = _text(payload.get("title") or title or "종이 카드 응답",
                      "수업 이름", PAPER_CARD_MAX_TITLE)
        roster = self._paper_card_roster(class_id)
        if not roster:
            raise IdentityError("이 학급에 활성 학생이 없습니다.", 409, "PAPER_CARD_EMPTY_ROSTER")
        if len(roster) > PAPER_CARD_MAX_CARDS:
            raise IdentityError(
                f"학생 카드는 한 수업에 {PAPER_CARD_MAX_CARDS}장까지 만들 수 있습니다.",
                409, "PAPER_CARD_TOO_MANY_CARDS")
        session_id = "pcs_" + uuid.uuid4().hex
        now = datetime.now(timezone.utc)
        cards, printable = [], []
        for student in roster:
            while True:
                token = secrets.token_urlsafe(PAPER_CARD_TOKEN_BYTES)
                token_hash = self._paper_card_token_hash(token)
                if not self.db.collection("paperCardTokens").document(token_hash).get().exists:
                    break
            cards.append({"token_hash": token_hash, "student_id": student["student_id"],
                          "student_name": student["student_name"], "used_at": None,
                          "response_id": None})
            printable.append({"student_id": student["student_id"],
                              "student_name": student["student_name"], "token": token,
                              "payload": {"v": 2, "kind": "student", "t": token}})
        doc = {
            "id": session_id, "teacher_id": teacher_id, "class_id": class_id,
            "assignment_id": assignment_id, "title": title,
            "cards": cards, "responses": [], "created_at": now, "updated_at": now,
        }
        self.db.collection("paperCardSessions").document(session_id).set(doc)
        for card in cards:
            self.db.collection("paperCardTokens").document(card["token_hash"]).set({
                "session_id": session_id, "class_id": class_id,
                "student_id": card["student_id"], "used_at": None,
                "created_at": now,
            })
        self._create_audit(teacher_id, "paper_card_session_create", "class", class_id,
                           {"session_id": session_id, "card_count": len(cards)})
        view = self._paper_card_view(doc)
        return {"session": view, "class_name": room.get("name") or "학급",
                "cards": printable, "notice": PAPER_CARD_NOTICE,
                "token_notice": ("토큰은 이 응답에서 한 번만 표시됩니다. "
                                 "카드를 인쇄하거나 저장한 뒤 창을 닫으세요.")}

    def get_paper_card_session(self, actor, session_id):
        _, doc = self._paper_card_session_doc(actor, session_id)
        return self._paper_card_view(doc, include_cards=True)

    def resolve_paper_card(self, actor, payload):
        _, doc = self._paper_card_session_doc(actor, payload.get("session_id"))
        token = _text(payload.get("token"), "카드 토큰", 200)
        token_hash = self._paper_card_token_hash(token)
        index_snap = self.db.collection("paperCardTokens").document(token_hash).get()
        if not index_snap.exists:
            raise IdentityError(
                "카드를 다시 읽거나 수동 입력을 확인해 주세요. 알 수 없는 카드입니다.",
                409, "PAPER_CARD_TOKEN_UNKNOWN")
        index = index_snap.to_dict() or {}
        if index.get("session_id") != doc.get("id"):
            raise IdentityError(
                "다른 학급·수업의 카드입니다. 이 수업 카드인지 확인해 주세요.",
                409, "PAPER_CARD_OTHER_CLASS")
        card = next((row for row in (doc.get("cards") or [])
                     if row.get("token_hash") == token_hash), None)
        if not card:
            raise IdentityError("이 수업의 학생 카드가 아닙니다.", 409,
                                "PAPER_CARD_TOKEN_UNKNOWN")
        member = self.db.collection("classMemberships").document(
            f"{doc.get('class_id')}__{card.get('student_id')}").get()
        if not member.exists or (member.to_dict() or {}).get("active") is not True:
            raise IdentityError("이 학급 학생이 아닌 카드입니다.", 409,
                                "PAPER_CARD_OTHER_CLASS")
        if card.get("used_at"):
            raise IdentityError(
                "이미 사용한 학생 카드입니다. 같은 카드로 다시 답할 수 없습니다.",
                409, "PAPER_CARD_TOKEN_USED")
        return {"session_id": doc.get("id"), "student_id": card.get("student_id"),
                "student_name": card.get("student_name"), "used": False,
                "notice": ("학생 카드를 읽었습니다. 답 카드를 읽은 뒤 "
                           "교사 확인을 눌러 주세요.")}

    def confirm_paper_card(self, actor, payload):
        teacher_id = self._teacher(actor)
        _, session = self._paper_card_session_doc(actor, payload.get("session_id"))
        session_ref = self.db.collection("paperCardSessions").document(session["id"])
        token = _text(payload.get("token"), "카드 토큰", 200)
        answer = _text(payload.get("answer"), "답", PAPER_CARD_MAX_ANSWER)
        key = payload.get("idempotency_key")
        key = _text(key, "요청 키", 128) if key is not None else uuid.uuid4().hex
        token_hash = self._paper_card_token_hash(token)
        index_ref = self.db.collection("paperCardTokens").document(token_hash)
        now = datetime.now(timezone.utc)
        holder = {}

        @self.identity._transactional
        def commit(t):
            session_snap = session_ref.get(transaction=t)
            if not session_snap.exists:
                raise IdentityError("종이 카드 수업 세션을 찾을 수 없습니다.", 404,
                                    "PAPER_CARD_SESSION_NOT_FOUND")
            current = session_snap.to_dict() or {}
            if current.get("id") != session["id"]:
                raise IdentityError("종이 카드 수업 세션을 찾을 수 없습니다.", 404,
                                    "PAPER_CARD_SESSION_NOT_FOUND")
            core_store.class_doc(self.db, current.get("class_id")).get(transaction=t)
            index_snap = index_ref.get(transaction=t)
            index = index_snap.to_dict() if index_snap.exists else {}
            if not index:
                raise IdentityError("알 수 없는 카드입니다. 다시 읽어 주세요.", 409,
                                    "PAPER_CARD_TOKEN_UNKNOWN")
            if index.get("session_id") != session["id"]:
                raise IdentityError(
                    "다른 학급·수업의 카드입니다. 이 수업 카드인지 확인해 주세요.",
                    409, "PAPER_CARD_OTHER_CLASS")
            cards = list(current.get("cards") or [])
            responses = list(current.get("responses") or [])
            card = next((row for row in cards if row.get("token_hash") == token_hash), None)
            if not card:
                raise IdentityError("이 수업의 학생 카드가 아닙니다.", 409,
                                    "PAPER_CARD_TOKEN_UNKNOWN")
            if card.get("used_at"):
                existing = next((row for row in responses
                                 if row.get("token_hash") == token_hash), None)
                if (existing and existing.get("idempotency_key") == key
                        and existing.get("answer") == answer):
                    holder["result"] = {"duplicate": True, "response": {
                        "id": existing.get("id"), "student_id": existing.get("student_id"),
                        "student_name": existing.get("student_name"),
                        "answer": existing.get("answer"),
                        "confirmed_at": _iso(existing.get("confirmed_at"))}}
                    return
                raise IdentityError(
                    "이미 사용한 학생 카드입니다. 같은 카드로 다시 답할 수 없습니다.",
                    409, "PAPER_CARD_TOKEN_USED")
            member_snap = self.db.collection("classMemberships").document(
                f"{current.get('class_id')}__{card.get('student_id')}").get(transaction=t)
            if not member_snap.exists or (member_snap.to_dict() or {}).get("active") is not True:
                raise IdentityError("이 학급 학생이 아닌 카드입니다.", 409,
                                    "PAPER_CARD_OTHER_CLASS")
            response = {"id": "pcr_" + uuid.uuid4().hex,
                        "student_id": card.get("student_id"),
                        "student_name": card.get("student_name"), "answer": answer,
                        "idempotency_key": key, "token_hash": token_hash,
                        "confirmed_at": now}
            for row in cards:
                if row.get("token_hash") == token_hash:
                    row["used_at"] = now
                    row["response_id"] = response["id"]
            responses.append(response)
            t.update(session_ref, {"cards": cards, "responses": responses,
                                   "updated_at": now})
            t.update(index_ref, {"used_at": now, "response_id": response["id"]})
            holder["result"] = {
                "duplicate": False,
                "response": {"id": response["id"], "student_id": response["student_id"],
                             "student_name": response["student_name"],
                             "answer": response["answer"], "confirmed_at": _iso(now)},
                "session": self._paper_card_view({**current, "cards": cards,
                                                  "responses": responses,
                                                  "updated_at": now}),
            }

        tx = self.db.transaction()
        commit(tx)
        self._create_audit(teacher_id, "paper_card_confirm", "class", session.get("class_id"),
                           {"session_id": session["id"]})
        return holder["result"]
