"""Teacher-approved guardian messaging, notices, and structured replies.

Every operation revalidates the live ``guardianLinks`` row, its
``link_revision``, the owning class, the active student and the active class
membership. A revoked or re-created link therefore loses access immediately,
and content created for an older revision is never returned for the new one.

Guardian messages stay as plain text inside the portal. Optional push and
daily SMS notices contain only a generic event label, never message content.
"""
import hashlib
import re
import uuid
from datetime import datetime, timedelta, timezone

from .evaluation_ai import TRANSLATION_LANGUAGES
from .identity import IdentityError, _timestamp


SAFE_ID_RE_TEXT = "보호자 연결"
MESSAGE_MAX = 2000
TRANSLATION_MAX = 4000
NOTICE_TITLE_MAX = 120
NOTICE_CONTENT_MAX = 5000
NOTICE_REPLY_MAX = 500
MAX_NOTICE_TARGETS = 200
MAX_THREAD_MESSAGES = 200
TRANSLATION_DRAFT_MINUTES = 30
NOTICE_KINDS = {"notice", "consent"}
REPLY_CHOICES = {"notice": {"acknowledge"},
                 "consent": {"acknowledge", "agree", "disagree"}}
CHOICE_LABELS = {"acknowledge": "확인", "agree": "동의", "disagree": "미동의"}
FORBIDDEN_MEDIA_FIELDS = ("attachment", "attachment_id", "attachments", "file", "files", "image", "media")
EMAIL_RE = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")


def _now():
    return datetime.now(timezone.utc)


def _iso(value):
    return value.isoformat() if hasattr(value, "isoformat") else value


def _id(value, label):
    if not isinstance(value, str) or not 1 <= len(value) <= 128:
        raise IdentityError(f"{label}을(를) 확인해 주세요.", 400, "INVALID_REQUEST")
    return value.strip()


def _text(value, label, limit, *, required=True):
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise IdentityError(f"{label}을(를) 확인해 주세요.", 400, "INVALID_REQUEST")
    return value.strip()


def _reject_media(payload):
    if not isinstance(payload, dict):
        return
    if any(field in payload for field in FORBIDDEN_MEDIA_FIELDS):
        raise IdentityError("메시지와 가정통신문은 텍스트만 지원하며 첨부 파일을 받지 않습니다.",
                            400, "ATTACHMENTS_NOT_SUPPORTED")


def _state_id(notice_id, link_id, version):
    raw = f"{notice_id}\0{link_id}\0{int(version)}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _body_hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _preview_hash(link_id, message_id, target_language, text):
    raw = f"{link_id}\0{message_id or ''}\0{target_language}\0{text}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _language(value):
    if value not in TRANSLATION_LANGUAGES:
        raise IdentityError("지원하는 언어 코드를 선택해 주세요.", 400, "TRANSLATION_LANGUAGE_UNSUPPORTED")
    return value


class GuardianEngagementService:
    """B02/B03 service layered on the existing B01 guardian relationship."""

    def __init__(self, identity, guardian_portal, evaluation_materials_provider=None,
                 notification_provider=None):
        self.identity = identity
        self.db = identity.db
        self.guardian_portal = guardian_portal
        self._materials_provider = evaluation_materials_provider
        self._notification_provider = notification_provider

    def _notify(self, callback, *args):
        if not self._notification_provider:
            return
        try:
            callback(self._notification_provider(), *args)
        except Exception:
            # Notification delivery is best-effort and must not undo a saved message.
            pass

    # ------------------------------------------------------------------
    # Shared live authorization
    # ------------------------------------------------------------------

    def _teacher(self, actor):
        if not isinstance(actor, dict) or actor.get("role") != "teacher" or not actor.get("id"):
            raise IdentityError("교사 권한이 필요합니다.", 403, "TEACHER_REQUIRED")
        return actor["id"]

    def _teacher_uid(self, teacher_id):
        snap = self.db.collection("teachers").document(teacher_id).get()
        profile = snap.to_dict() if snap.exists else None
        if not profile or profile.get("active") is not True or not isinstance(profile.get("uid"), str):
            raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        return profile["uid"]

    def _teacher_class(self, actor, class_id, action="read"):
        teacher_id = self._teacher(actor)
        class_id = _id(class_id, "학급")
        uid = self._teacher_uid(teacher_id)
        room = self.identity.authorize_teacher_class(uid, class_id, action, roster=True)
        if room.get("owner_id") != teacher_id:
            raise IdentityError("이 기능은 학급 담당 교사만 사용할 수 있습니다.", 403, "ROSTER_OWNER_REQUIRED")
        return teacher_id, room

    def _live_student(self, class_id, student_id):
        snap = self.db.collection("students").document(student_id).get()
        student = snap.to_dict() if snap.exists else None
        membership = self.db.collection("classMemberships").document(
            f"{class_id}__{student_id}").get()
        member = membership.to_dict() if membership.exists else None
        if (not student or student.get("active") is not True
                or not member or member.get("active") is not True):
            raise IdentityError("현재 학급에 속한 활성 학생을 확인할 수 없습니다.", 409, "LINK_STATE_CHANGED")
        return student

    def _require_teacher_link(self, actor, link_id, *, action="read"):
        teacher_id = self._teacher(actor)
        link_id = _id(link_id, SAFE_ID_RE_TEXT)
        snap = self.db.collection("guardianLinks").document(link_id).get()
        link = snap.to_dict() if snap.exists else None
        if not link or link.get("teacher_id") != teacher_id:
            raise IdentityError("보호자 연결을 찾을 수 없습니다.", 404, "NOT_FOUND")
        class_id = _id(link.get("class_id"), "학급")
        self._teacher_class(actor, class_id, action)
        if link.get("status") != "active":
            raise IdentityError("교사가 승인한 활성 보호자 연결이 아닙니다.", 409, "ACTIVE_LINK_REQUIRED")
        self._live_student(class_id, _id(link.get("student_id"), "학생"))
        link["id"] = link_id
        return link

    def _require_guardian_link(self, guardian, link_id):
        link_id = _id(link_id, SAFE_ID_RE_TEXT)
        snap = self.db.collection("guardianLinks").document(link_id).get()
        link = snap.to_dict() if snap.exists else None
        if not link or link.get("guardian_uid") != guardian.get("id"):
            raise IdentityError("보호자 연결을 찾을 수 없습니다.", 404, "NOT_FOUND")
        class_id = _id(link.get("class_id"), "학급")
        student_id = _id(link.get("student_id"), "학생")
        if link.get("status") != "active":
            raise IdentityError("교사가 승인한 활성 보호자 연결이 아닙니다.", 403, "ACTIVE_LINK_REQUIRED")
        self._require_link_owner(link)
        self._live_student(class_id, student_id)
        link["id"] = link_id
        return link

    def _require_link_owner(self, link):
        """Revalidate the owning class, teacher account, and school policy.

        Each guardian link is checked on its own. A guardian may hold links to
        several classes, and a policy or owner problem in one class must not
        hide or block another class whose owner is still approved.
        """
        class_id = _id(link.get("class_id"), "학급")
        teacher_id = _id(link.get("teacher_id"), "교사")
        room_snap = self.db.collection("classes").document(class_id).get()
        room = room_snap.to_dict() if room_snap.exists else None
        if (not room or room.get("active") is not True
                or room.get("owner_id") != teacher_id):
            raise IdentityError("교사가 승인한 활성 보호자 연결이 아닙니다.", 403, "ACTIVE_LINK_REQUIRED")
        teacher_snap = self.db.collection("teachers").document(teacher_id).get()
        teacher = teacher_snap.to_dict() if teacher_snap.exists else None
        if (not teacher or teacher.get("active") is not True
                or not isinstance(teacher.get("uid"), str)):
            raise IdentityError("학급 담당 교사 계정이 비활성 상태입니다.", 403, "ACCOUNT_INACTIVE")
        mapping_snap = self.db.collection("uidMappings").document(teacher["uid"]).get()
        mapping = mapping_snap.to_dict() if mapping_snap.exists else None
        if (not mapping or mapping.get("role") != "teacher"
                or mapping.get("active") is not True
                or mapping.get("app_user_id") != teacher_id):
            raise IdentityError("학급 담당 교사 계정을 확인할 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        settings = getattr(self.identity, "settings", None)
        if getattr(settings, "onboarding_required", False):
            from .account_setup import AccountSetupService
            AccountSetupService(self.identity).require_owners([teacher_id])

    # ------------------------------------------------------------------
    # B02 messages
    # ------------------------------------------------------------------

    def _messages_for_link(self, link_id, revision, *, teacher=True):
        rows = []
        for snap in self.db.collection("guardianMessages").where(
                "guardian_link_id", "==", link_id).stream():
            row = snap.to_dict() or {}
            if row.get("link_revision") != revision:
                continue
            rows.append(self._message_view(snap.id, row, teacher=teacher))
        rows.sort(key=lambda row: str(row.get("created_at") or ""))
        return rows[-MAX_THREAD_MESSAGES:]

    @staticmethod
    def _translations(row, *, teacher):
        values = row.get("translations")
        if not isinstance(values, dict):
            return {}
        result = {}
        for language, entry in values.items():
            if not isinstance(entry, dict) or not isinstance(entry.get("text"), str):
                continue
            item = {"language": language, "text": entry["text"][:TRANSLATION_MAX],
                    "saved_at": _iso(entry.get("saved_at")), "edited": entry.get("edited") is True}
            if teacher:
                item["provider_id"] = entry.get("provider_id")
                item["model"] = entry.get("model")
            result[language] = item
        return result

    def _message_view(self, message_id, row, *, teacher):
        return {"id": message_id, "sender_role": row.get("sender_role"),
                "body": str(row.get("body") or "")[:MESSAGE_MAX],
                "created_at": _iso(row.get("created_at")),
                "teacher_read_at": _iso(row.get("teacher_read_at")),
                "guardian_read_at": _iso(row.get("guardian_read_at")),
                "translations": self._translations(row, teacher=teacher)}

    def teacher_messages(self, actor, link_id):
        link = self._require_teacher_link(actor, link_id)
        return {"link": self._teacher_link_view(link),
                "messages": self._messages_for_link(link["id"] if link.get("id") else link_id,
                                                    link.get("link_revision")),
                "notice": "메시지는 현재 승인된 보호자 연결에서만 표시됩니다. 연결 해제 시 즉시 접근이 차단됩니다."}

    def _teacher_link_view(self, link):
        student = self.db.collection("students").document(link.get("student_id", "")).get()
        student_row = student.to_dict() if student.exists else {}
        return {"id": link.get("id"), "class_id": link.get("class_id"),
                "student_id": link.get("student_id"), "student_name": student_row.get("name", "학생"),
                "guardian_name": link.get("guardian_name", "보호자"),
                "guardian_email": link.get("guardian_email", ""),
                "status": link.get("status"), "link_revision": link.get("link_revision")}

    def send_message(self, actor, payload):
        _reject_media(payload)
        link = self._require_teacher_link(actor, payload.get("link_id"), action="assign")
        body = _text(payload.get("body"), "메시지", MESSAGE_MAX)
        translation = self._compose_translation(actor, link, payload.get("translation"), body)
        result = self._create_message(link, "teacher", actor["id"], body, translation=translation)
        result.pop("_created", None)
        self._notify(lambda service, lid, role, eid: service.notify_link_message(lid, role, eid),
                     link.get("id"), "teacher", result["message"]["id"])
        return result

    def send_guardian_message(self, guardian, payload, *, operation_id=None, device_context=None):
        _reject_media(payload)
        link = self._require_guardian_link(guardian, payload.get("link_id"))
        body = _text(payload.get("body"), "메시지", MESSAGE_MAX)
        result = self._create_message(link, "guardian", guardian["id"], body, operation_id=operation_id, device_context=device_context)
        if result.pop("_created", True):
            self._notify(lambda service, lid, role, eid: service.notify_link_message(lid, role, eid),
                         link.get("id"), "guardian", result["message"]["id"])
        return result

    def _compose_translation(self, actor, link, value, body):
        """Validate an optional reviewed translation that travels with a message."""
        if value is None:
            return None
        if not isinstance(value, dict):
            raise IdentityError("번역 초안을 확인해 주세요.", 400, "INVALID_REQUEST")
        draft_id = _id(value.get("draft_id"), "번역 초안")
        text = _text(value.get("text"), "번역문", TRANSLATION_MAX)
        draft_snap = self.db.collection("guardianTranslationDrafts").document(draft_id).get()
        draft = draft_snap.to_dict() if draft_snap.exists else None
        expires = _timestamp(draft.get("expires_at")) if draft else None
        if (not draft or draft.get("teacher_id") != actor["id"]
                or draft.get("message_id") not in (None, "")
                or draft.get("guardian_link_id") != link.get("id")
                or draft.get("link_revision") != link.get("link_revision")
                or not isinstance(expires, (int, float)) or expires <= _now().timestamp()):
            raise IdentityError("번역 초안이 만료되었거나 현재 연결과 맞지 않습니다. 다시 번역해 주세요.",
                                409, "TRANSLATION_DRAFT_EXPIRED")
        if draft.get("source_hash") != _body_hash(body):
            raise IdentityError("원문이 바뀌어 번역을 첨부할 수 없습니다. 다시 번역해 주세요.",
                                409, "SOURCE_CHANGED")
        return {"draft_id": draft_id, "draft": draft, "text": text}

    def _create_message(self, link, sender_role, sender_id, body, *, translation=None, operation_id=None, device_context=None):
        now = _now()
        message_id = (hashlib.sha256((sender_id + "\0" + operation_id).encode()).hexdigest() if operation_id else uuid.uuid4().hex)
        row = {
            "id": message_id, "guardian_link_id": link.get("id"),
            "guardian_uid": link.get("guardian_uid"), "class_id": link.get("class_id"),
            "student_id": link.get("student_id"), "teacher_id": link.get("teacher_id"),
            "link_revision": link.get("link_revision"), "sender_role": sender_role,
            "sender_id": sender_id, "body": body,
            "teacher_read_at": now if sender_role == "teacher" else None,
            "guardian_read_at": now if sender_role == "guardian" else None,
            "created_at": now, "updated_at": now,
        }
        message_ref = self.db.collection("guardianMessages").document(message_id)
        link_ref = self.db.collection("guardianLinks").document(link["id"])
        audit_ref = self.db.collection("auditLogs").document(uuid.uuid4().hex)
        draft_ref = (self.db.collection("guardianTranslationDrafts")
                     .document(translation["draft_id"])) if translation else None
        if translation:
            draft = translation["draft"]
            edited = translation["text"] != str(draft.get("draft_text") or "").strip()
            row["translations"] = {
                draft["target_language"]: {
                    "text": translation["text"], "provider_id": draft.get("provider_id"),
                    "model": draft.get("model"), "is_simulated": draft.get("is_simulated") is True,
                    "edited": edited, "saved_by": sender_id, "saved_at": now,
                },
            }
        transaction = self.db.transaction()

        @self.identity._transactional
        def create(tx):
            # A revoked or re-created link must not receive a message even if
            # it was still active when the request started.
            current_link = link_ref.get(transaction=tx)
            link_row = current_link.to_dict() if current_link.exists else None
            previous = message_ref.get(transaction=tx) if operation_id else None
            if device_context:
                device = self.db.collection("offlineDevices").document(device_context["device_id"]).get(transaction=tx)
                device = device.to_dict() if device.exists else {}
                if device.get("revoked") or device.get("epoch") != device_context["epoch"] or device.get("subject_id") != sender_id:
                    raise IdentityError("기기 자격이 변경되었습니다.", 403, "OFFLINE_DEVICE_REVOKED")
            if (not link_row or link_row.get("status") != "active"
                    or link_row.get("link_revision") != link.get("link_revision")
                    or link_row.get("guardian_uid") != link.get("guardian_uid")
                    or link_row.get("class_id") != link.get("class_id")
                    or link_row.get("teacher_id") != link.get("teacher_id")):
                raise IdentityError("보호자 연결 상태가 바뀌었습니다. 새로고침해 주세요.",
                                    409, "ACTIVE_LINK_REQUIRED")
            if previous is not None and previous.exists:
                old = previous.to_dict() or {}
                if any(old.get(k) != row.get(k) for k in ("body", "guardian_link_id", "link_revision", "sender_id", "sender_role")):
                    raise IdentityError("회신 내용이 변경되었습니다.", 409, "OFFLINE_CONFLICT")
                return old, False
            if draft_ref is not None:
                current_draft = draft_ref.get(transaction=tx)
                draft_row = current_draft.to_dict() if current_draft.exists else None
                expires = _timestamp(draft_row.get("expires_at")) if draft_row else None
                if (not draft_row or draft_row.get("teacher_id") != sender_id
                        or draft_row.get("guardian_link_id") != link.get("id")
                        or draft_row.get("source_hash") != _body_hash(body)
                        or not isinstance(expires, (int, float)) or expires <= _now().timestamp()):
                    raise IdentityError("번역 초안이 만료되었거나 이미 사용되었습니다. 다시 번역해 주세요.",
                                        409, "TRANSLATION_DRAFT_EXPIRED")
            tx.create(message_ref, row)
            if draft_ref is not None:
                tx.delete(draft_ref)
            tx.create(audit_ref, {
                "actor_id": sender_id, "action": "guardian_message_sent",
                "target_type": "guardian_message", "target_id": message_id,
                "details": {"class_id": link.get("class_id"),
                            "student_id": link.get("student_id"),
                            "sender_role": sender_role,
                            "translation_attached": translation is not None},
                "created_at": now,
            })
            return row, True

        saved, created = create(transaction)
        return {"status": "sent", "message": self._message_view(message_id, saved, teacher=True), "_created": created}

    def mark_teacher_read(self, actor, payload):
        link = self._require_teacher_link(actor, payload.get("link_id"))
        return self._mark_read(link, reader_field="teacher_read_at", sender_role="guardian")

    def mark_guardian_read(self, guardian, payload):
        link = self._require_guardian_link(guardian, payload.get("link_id"))
        return self._mark_read(link, reader_field="guardian_read_at", sender_role="teacher")

    def _mark_read(self, link, *, reader_field, sender_role):
        now = _now()
        count = 0
        for snap in self.db.collection("guardianMessages").where(
                "guardian_link_id", "==", link.get("id")).stream():
            row = snap.to_dict() or {}
            if (row.get("link_revision") != link.get("link_revision")
                    or row.get("sender_role") != sender_role or row.get(reader_field)):
                continue
            self.db.collection("guardianMessages").document(snap.id).update(
                {reader_field: now, "updated_at": now})
            count += 1
        return {"status": "read", "marked": count}

    def _translation_source(self, link, payload):
        message_id = payload.get("message_id")
        if message_id in (None, ""):
            return None, _text(payload.get("body"), "메시지", MESSAGE_MAX)
        message_id = _id(message_id, "메시지")
        message = self._message_for_teacher(link, message_id)
        message["id"] = message.get("id") or message_id
        return message, str(message.get("body") or "")

    def _translation_sensitivity(self, link, text):
        student = self.db.collection("students").document(str(link.get("student_id") or "")).get()
        student_row = student.to_dict() if student.exists else {}
        student_name = str(student_row.get("name") or "").strip()
        guardian_name = str(link.get("guardian_name") or "").strip()
        guardian_email = str(link.get("guardian_email") or "").strip()
        labels = []
        if student_name and student_name in text:
            labels.append("학생 이름")
        if guardian_name and len(guardian_name) > 1 and guardian_name in text:
            labels.append("보호자 이름")
        contains_email = bool(EMAIL_RE.search(text))
        if guardian_email and guardian_email.casefold() in text.casefold():
            if "보호자 이메일" not in labels:
                labels.append("보호자 이메일")
        elif contains_email:
            labels.append("이메일 주소")
        return {"contains_name": "학생 이름" in labels or "보호자 이름" in labels,
                "contains_email": contains_email, "labels": labels}

    def preview_translation(self, actor, payload):
        """Return the exact outbound text and personal-data warnings before sending.

        This call never contacts an AI provider. The teacher reviews and may
        edit the text here, then confirms the preview hash in
        :meth:`translate_message`.
        """
        _reject_media(payload)
        link = self._require_teacher_link(actor, payload.get("link_id"), action="assign")
        target_language = _language(payload.get("target_language"))
        message, original = self._translation_source(link, payload)
        text = payload.get("text")
        if text is None:
            text = original
        text = _text(text, "외부 AI로 보낼 내용", MESSAGE_MAX)
        message_id = message.get("id") if message else None
        sensitivity = self._translation_sensitivity(link, text)
        warning = ("아래 내용이 수정 없이 외부 AI 제공자에게 전송됩니다. 이름이나 이메일 주소가 포함되어 있으면 함께 전송됩니다. "
                   "원문은 바뀌지 않으며 자동으로 발송되지 않습니다.")
        if sensitivity["labels"]:
            warning += " 확인된 개인정보: " + ", ".join(sensitivity["labels"]) + "."
        return {"status": "preview", "link_id": link["id"], "message_id": message_id,
                "target_language": target_language, "original": original, "text": text,
                "preview_hash": _preview_hash(link["id"], message_id, target_language, text),
                "sensitivity": sensitivity, "notice": warning}

    def translate_message(self, actor, payload):
        _reject_media(payload)
        link = self._require_teacher_link(actor, payload.get("link_id"), action="assign")
        if payload.get("confirm_external") is not True:
            raise IdentityError("메시지 내용을 외부 AI로 전송하는 데 동의해 주세요.",
                                400, "EXTERNAL_TRANSFER_CONFIRMATION_REQUIRED")
        target_language = _language(payload.get("target_language"))
        message, original = self._translation_source(link, payload)
        text = _text(payload.get("text"), "외부 AI로 보낼 내용", MESSAGE_MAX)
        message_id = message.get("id") if message else None
        expected_hash = payload.get("preview_hash")
        if (not isinstance(expected_hash, str)
                or expected_hash != _preview_hash(link["id"], message_id, target_language, text)):
            raise IdentityError("외부로 보낼 내용을 먼저 확인해 주세요. 내용을 수정했다면 다시 확인해야 합니다.",
                                409, "TRANSLATION_PREVIEW_REQUIRED")
        provider = self._materials_provider() if self._materials_provider else None
        if provider is None:
            raise IdentityError("AI 번역 서비스를 사용할 수 없습니다.", 503, "AI_UNAVAILABLE")
        result = provider.ai_translate_text(actor, {
            "class_id": link.get("class_id"), "text": text,
            "target_language": target_language, "confirm_external": True,
        })
        now = _now()
        draft_id = uuid.uuid4().hex
        row = {
            "id": draft_id, "message_id": message_id, "guardian_link_id": link.get("id"),
            "class_id": link.get("class_id"), "teacher_id": actor["id"],
            "guardian_uid": link.get("guardian_uid"), "link_revision": link.get("link_revision"),
            "source_hash": _body_hash(original), "sent_text_hash": _body_hash(text),
            "preview_hash": expected_hash,
            "target_language": result["target_language"], "draft_text": result["translation"],
            "provider_id": result.get("provider_id"), "model": result.get("model"),
            "is_simulated": result.get("is_simulated") is True,
            "created_at": now, "expires_at": now + timedelta(minutes=TRANSLATION_DRAFT_MINUTES),
        }
        self.db.collection("guardianTranslationDrafts").document(draft_id).create(row)
        return {"status": "draft", "draft_id": draft_id, "message_id": message_id,
                "target_language": row["target_language"], "text": row["draft_text"],
                "provider_id": row["provider_id"], "model": row["model"],
                "is_simulated": row["is_simulated"], "expires_at": _iso(row["expires_at"]),
                "notice": ((result.get("notice") or "") +
                           " 번역은 원문을 덮어쓰지 않으며 자동으로 발송되지 않습니다. 교사가 확인·수정한 뒤 직접 저장하거나 메시지에 첨부해 전송해야 합니다.")}

    def _message_for_teacher(self, link, message_id):
        snap = self.db.collection("guardianMessages").document(message_id).get()
        row = snap.to_dict() if snap.exists else None
        if (not row or row.get("guardian_link_id") != link.get("id")
                or row.get("link_revision") != link.get("link_revision")
                or row.get("teacher_id") != link.get("teacher_id")):
            raise IdentityError("메시지를 찾을 수 없습니다.", 404, "NOT_FOUND")
        return row

    def save_translation(self, actor, payload):
        teacher_id = self._teacher(actor)
        draft_id = _id(payload.get("draft_id"), "번역 초안")
        text = _text(payload.get("text"), "번역문", TRANSLATION_MAX)
        draft_snap = self.db.collection("guardianTranslationDrafts").document(draft_id).get()
        draft = draft_snap.to_dict() if draft_snap.exists else None
        expires = _timestamp(draft.get("expires_at")) if draft else None
        if (not draft or draft.get("teacher_id") != teacher_id
                or not isinstance(expires, (int, float)) or expires <= _now().timestamp()):
            raise IdentityError("번역 초안이 만료되었거나 찾을 수 없습니다. 다시 번역해 주세요.",
                                409, "TRANSLATION_DRAFT_EXPIRED")
        message_id = draft.get("message_id")
        if message_id in (None, ""):
            raise IdentityError("작성 중인 메시지의 번역은 메시지를 보낼 때 함께 첨부해 주세요.",
                                400, "COMPOSE_TRANSLATION_ATTACH_ON_SEND")
        link = self._require_teacher_link(actor, draft.get("guardian_link_id"), action="assign")
        if draft.get("link_revision") != link.get("link_revision"):
            raise IdentityError("보호자 연결이 바뀌어 번역을 저장할 수 없습니다.", 409, "LINK_STATE_CHANGED")
        message = self._message_for_teacher(link, _id(message_id, "메시지"))
        if draft.get("source_hash") != _body_hash(message.get("body") or ""):
            raise IdentityError("원문이 바뀌어 번역을 저장할 수 없습니다. 다시 번역해 주세요.",
                                409, "SOURCE_CHANGED")
        now = _now()
        draft_ref = self.db.collection("guardianTranslationDrafts").document(draft_id)
        message_ref = self.db.collection("guardianMessages").document(message["id"])
        audit_ref = self.db.collection("auditLogs").document(uuid.uuid4().hex)
        saved = {}

        @self.identity._transactional
        def save(tx):
            saved.clear()
            current_draft = draft_ref.get(transaction=tx)
            draft_row = current_draft.to_dict() if current_draft.exists else None
            draft_expiry = _timestamp(draft_row.get("expires_at")) if draft_row else None
            if (not draft_row or draft_row.get("teacher_id") != teacher_id
                    or not isinstance(draft_expiry, (int, float)) or draft_expiry <= now.timestamp()):
                raise IdentityError("번역 초안이 만료되었거나 이미 사용되었습니다. 다시 번역해 주세요.",
                                    409, "TRANSLATION_DRAFT_EXPIRED")
            current_message = message_ref.get(transaction=tx)
            message_row = current_message.to_dict() if current_message.exists else None
            if (not message_row or message_row.get("guardian_link_id") != link.get("id")
                    or message_row.get("link_revision") != link.get("link_revision")
                    or message_row.get("teacher_id") != link.get("teacher_id")):
                raise IdentityError("메시지나 보호자 연결이 바뀌었습니다. 새로고침해 주세요.",
                                    409, "LINK_STATE_CHANGED")
            if draft_row.get("source_hash") != _body_hash(message_row.get("body") or ""):
                raise IdentityError("원문이 바뀌어 번역을 저장할 수 없습니다. 다시 번역해 주세요.",
                                    409, "SOURCE_CHANGED")
            translations = message_row.get("translations")
            translations = dict(translations) if isinstance(translations, dict) else {}
            edited = text.strip() != str(draft_row.get("draft_text") or "").strip()
            translations[draft_row["target_language"]] = {
                "text": text, "provider_id": draft_row.get("provider_id"),
                "model": draft_row.get("model"), "is_simulated": draft_row.get("is_simulated") is True,
                "edited": edited, "saved_by": teacher_id, "saved_at": now,
            }
            tx.update(message_ref, {"translations": translations, "updated_at": now})
            tx.delete(draft_ref)
            tx.create(audit_ref, {
                "actor_id": teacher_id, "action": "guardian_message_translation_saved",
                "target_type": "guardian_message", "target_id": message["id"],
                "details": {"class_id": link.get("class_id"), "student_id": link.get("student_id"),
                            "target_language": draft_row["target_language"],
                            "provider_id": draft_row.get("provider_id"), "edited": edited},
                "created_at": now,
            })
            saved["translations"] = translations

        save(self.db.transaction())
        return {"status": "saved", "message_id": message["id"],
                "translations": self._translations({**message, "translations": saved["translations"]},
                                                   teacher=True)}

    # ------------------------------------------------------------------
    # B03 notices and structured replies
    # ------------------------------------------------------------------

    def _active_class_links(self, actor, class_id):
        teacher_id = self._teacher(actor)
        rows = []
        for snap in self.db.collection("guardianLinks").where(
                "class_id", "==", class_id).where("teacher_id", "==", teacher_id).stream():
            row = snap.to_dict() or {}
            if row.get("status") != "active":
                continue
            try:
                self._live_student(class_id, row.get("student_id"))
            except IdentityError:
                continue
            rows.append({**row, "id": snap.id})
        rows.sort(key=lambda row: (str(row.get("student_id") or ""), str(row.get("guardian_uid") or "")))
        return rows

    def _resolve_notice_targets(self, actor, class_id, payload):
        teacher_id = self._teacher(actor)
        active = {row["id"]: row for row in self._active_class_links(actor, class_id)}
        target_type = payload.get("target_type", "all")
        if target_type not in {"all", "selected"}:
            raise IdentityError("공지 대상을 확인해 주세요.", 400, "INVALID_REQUEST")
        if target_type == "all":
            selected = list(active.values())
        else:
            ids = payload.get("link_ids")
            if (not isinstance(ids, list) or not 1 <= len(ids) <= MAX_NOTICE_TARGETS
                    or any(not isinstance(value, str) for value in ids) or len(set(ids)) != len(ids)):
                raise IdentityError("공지할 보호자 연결을 확인해 주세요.", 400, "INVALID_REQUEST")
            selected = [active[value] for value in ids if value in active]
            if len(selected) != len(ids):
                raise IdentityError("선택한 보호자 연결 중 현재 승인된 연결이 아닌 항목이 있습니다. 새로고침해 주세요.",
                                    409, "ACTIVE_LINK_REQUIRED")
        if not selected:
            raise IdentityError("현재 승인된 보호자 연결이 없어 가정통신문을 발행할 수 없습니다.",
                                409, "ACTIVE_LINK_REQUIRED")
        return [{"link_id": row["id"], "link_revision": row.get("link_revision"),
                 "guardian_uid": row.get("guardian_uid"),
                 "student_id": row.get("student_id"), "teacher_id": teacher_id} for row in selected]

    def publish_notice(self, actor, payload):
        _reject_media(payload)
        class_id = _id(payload.get("class_id"), "학급")
        teacher_id, _ = self._teacher_class(actor, class_id, "publish")
        title = _text(payload.get("title"), "가정통신문 제목", NOTICE_TITLE_MAX)
        content = _text(payload.get("content"), "가정통신문 내용", NOTICE_CONTENT_MAX)
        kind = payload.get("kind", "notice")
        if kind not in NOTICE_KINDS:
            raise IdentityError("가정통신문 종류를 확인해 주세요.", 400, "INVALID_REQUEST")
        targets = self._resolve_notice_targets(actor, class_id, payload)
        now = _now()
        notice_id = payload.get("notice_id")
        if notice_id is not None:
            notice_id = _id(notice_id, "가정통신문")
            notice_ref = self.db.collection("guardianNotices").document(notice_id)
            current = notice_ref.get()
            current_row = current.to_dict() if current.exists else None
            if not current_row or current_row.get("teacher_id") != teacher_id or current_row.get("class_id") != class_id:
                raise IdentityError("가정통신문을 찾을 수 없습니다.", 404, "NOT_FOUND")
            version = int(current_row.get("version", 0)) + 1
            expected = payload.get("expected_version")
            if type(expected) is not int or expected != current_row.get("version"):
                raise IdentityError("가정통신문이 다른 창에서 바뀌었습니다. 새로고침해 주세요.",
                                    409, "VERSION_CONFLICT")
            action = "guardian_notice_republished"
        else:
            notice_id = uuid.uuid4().hex
            notice_ref = self.db.collection("guardianNotices").document(notice_id)
            current_row = None
            version = 1
            action = "guardian_notice_published"
        version_id = f"{notice_id}__v{version}"
        version_doc = {"id": version_id, "notice_id": notice_id, "class_id": class_id,
                       "teacher_id": teacher_id, "version": version, "title": title,
                       "content": content, "kind": kind, "targets": targets, "published_at": now}
        notice_doc = {"id": notice_id, "class_id": class_id, "teacher_id": teacher_id,
                      "title": title, "content": content, "kind": kind,
                      "status": "published", "version": version, "current_version_id": version_id,
                      "targets": targets, "created_at": (current_row or {}).get("created_at", now),
                      "updated_at": now}
        version_ref = self.db.collection("guardianNoticeVersions").document(version_id)
        audit_ref = self.db.collection("auditLogs").document(uuid.uuid4().hex)
        transaction = self.db.transaction()

        @self.identity._transactional
        def publish(tx):
            current = notice_ref.get(transaction=tx) if current_row is not None else None
            if current_row is not None:
                row = current.to_dict() if current.exists else None
                if (not row or row.get("teacher_id") != teacher_id
                        or row.get("version") != current_row.get("version")):
                    raise IdentityError("가정통신문이 다른 창에서 바뀌었습니다. 새로고침해 주세요.",
                                        409, "VERSION_CONFLICT")
            tx.set(notice_ref, notice_doc)
            tx.set(version_ref, version_doc)
            tx.set(audit_ref, {
                "actor_id": teacher_id, "action": action, "target_type": "guardian_notice",
                "target_id": notice_id, "details": {"class_id": class_id, "version": version,
                                                     "kind": kind, "target_count": len(targets)},
                "created_at": now,
            })

        publish(transaction)
        self._notify(lambda service, nid, selected, current_version:
                     service.notify_guardian_notice(nid, selected, current_version),
                     notice_id, targets, version)
        return {"status": "published", "notice_id": notice_id, "version": version,
                "version_id": version_id, "target_count": len(targets),
                "message": ("가정통신문을 발행했습니다." if version == 1 else
                            f"수정한 가정통신문을 {version}차로 다시 발행했습니다. 이전 차수의 회신은 현재 회신으로 집계되지 않습니다.")}

    def revoke_notice(self, actor, payload):
        teacher_id = self._teacher(actor)
        notice_id = _id(payload.get("notice_id"), "가정통신문")
        ref = self.db.collection("guardianNotices").document(notice_id)
        snap = ref.get()
        notice = snap.to_dict() if snap.exists else None
        if not notice or notice.get("teacher_id") != teacher_id:
            raise IdentityError("가정통신문을 찾을 수 없습니다.", 404, "NOT_FOUND")
        self._teacher_class(actor, notice.get("class_id"), "publish")
        now = _now()
        ref.update({"status": "revoked", "revoked_at": now, "updated_at": now})
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": teacher_id, "action": "guardian_notice_revoked", "target_type": "guardian_notice",
            "target_id": notice_id, "details": {"class_id": notice.get("class_id")}, "created_at": now,
        })
        return {"status": "revoked", "notice_id": notice_id}

    def _notice_state(self, notice_id, link_id, version):
        state_id = _state_id(notice_id, link_id, version)
        read_snap = self.db.collection("guardianNoticeReads").document(state_id).get()
        reply_snap = self.db.collection("guardianNoticeReplies").document(state_id).get()
        read = read_snap.to_dict() if read_snap.exists else None
        reply = reply_snap.to_dict() if reply_snap.exists else None
        return state_id, read, reply

    def teacher_notices(self, actor, class_id):
        teacher_id, _ = self._teacher_class(actor, class_id, "read")
        result = []
        for snap in self.db.collection("guardianNotices").where("class_id", "==", class_id).stream():
            notice = snap.to_dict() or {}
            if notice.get("teacher_id") != teacher_id:
                continue
            version = int(notice.get("version", 0) or 0)
            targets = notice.get("targets") if isinstance(notice.get("targets"), list) else []
            rows, read_count, reply_count = [], 0, 0
            for target in targets:
                if not isinstance(target, dict):
                    continue
                link_snap = self.db.collection("guardianLinks").document(str(target.get("link_id", ""))).get()
                link = link_snap.to_dict() if link_snap.exists else None
                student = self.db.collection("students").document(str(target.get("student_id", ""))).get()
                student_row = student.to_dict() if student.exists else {}
                access_current = bool(link and link.get("status") == "active"
                                      and link.get("link_revision") == target.get("link_revision"))
                _, read, reply = self._notice_state(snap.id, target.get("link_id"), version)
                current_read = access_current and bool(read)
                current_reply = access_current and bool(reply)
                if current_read:
                    read_count += 1
                if current_reply:
                    reply_count += 1
                rows.append({
                    "link_id": target.get("link_id"), "student_id": target.get("student_id"),
                    "student_name": student_row.get("name", "학생"),
                    "guardian_name": (link or {}).get("guardian_name", "보호자"),
                    "guardian_email": (link or {}).get("guardian_email", ""),
                    "access_current": access_current, "read_at": _iso((read or {}).get("read_at")) if current_read else None,
                    "reply": ({"choice": reply.get("choice"), "choice_label": CHOICE_LABELS.get(reply.get("choice"), reply.get("choice")),
                               "message": reply.get("message", ""), "created_at": _iso(reply.get("created_at")),
                               "updated_at": _iso(reply.get("updated_at"))} if current_reply else None),
                })
            result.append({"id": notice["id"], "title": notice.get("title", ""),
                           "content": notice.get("content", ""), "kind": notice.get("kind", "notice"),
                           "status": notice.get("status"), "version": version,
                           "target_count": len(rows), "read_count": read_count, "reply_count": reply_count,
                           "targets": rows, "updated_at": _iso(notice.get("updated_at")),
                           "notice": "읽음은 회신과 별개입니다. 앱의 확인·동의·미동의는 학교의 공식 출처를 대체하지 않으며 법적 전자서명이나 공식 동의로 인정되지 않습니다."})
        result.sort(key=lambda row: (str(row.get("updated_at") or ""), str(row.get("id"))), reverse=True)
        return result

    def _visible_notice(self, link, notice_id, expected_version=None):
        notice_id = _id(notice_id, "가정통신문")
        snap = self.db.collection("guardianNotices").document(notice_id).get()
        notice = snap.to_dict() if snap.exists else None
        if not notice or notice.get("class_id") != link.get("class_id"):
            raise IdentityError("가정통신문을 찾을 수 없습니다.", 404, "NOT_FOUND")
        if notice.get("status") != "published":
            if expected_version is not None:
                raise IdentityError("가정통신문이 수정되었거나 발행 취소되었습니다. 새 내용을 확인한 뒤 다시 시도해 주세요.",
                                    409, "NOTICE_VERSION_CHANGED")
            raise IdentityError("가정통신문을 찾을 수 없습니다.", 404, "NOT_FOUND")
        target = next((row for row in notice.get("targets", [])
                       if isinstance(row, dict) and row.get("link_id") == link.get("id")), None)
        if (not target or target.get("link_revision") != link.get("link_revision")
                or notice.get("current_version_id") != f"{notice_id}__v{notice.get('version')}"):
            raise IdentityError("이 가정통신문을 볼 수 있는 현재 연결이 아닙니다.", 403, "ACTIVE_LINK_REQUIRED")
        if expected_version is not None and int(notice.get("version", 0) or 0) != expected_version:
            raise IdentityError("가정통신문이 수정되었거나 발행 취소되었습니다. 새 내용을 확인한 뒤 다시 시도해 주세요.",
                                409, "NOTICE_VERSION_CHANGED")
        return notice

    def _guardian_notice_view(self, link, notice):
        version = int(notice.get("version", 0) or 0)
        _, read, reply = self._notice_state(notice["id"], link.get("id"), version)
        kind = notice.get("kind", "notice")
        return {"id": notice["id"], "title": notice.get("title", ""), "content": notice.get("content", ""),
                "kind": kind, "version": version, "status": notice.get("status"),
                "published_at": _iso(notice.get("updated_at")),
                "read_at": _iso((read or {}).get("read_at")),
                "reply": ({"choice": reply.get("choice"), "choice_label": CHOICE_LABELS.get(reply.get("choice"), reply.get("choice")),
                           "message": reply.get("message", ""), "created_at": _iso(reply.get("created_at")),
                           "updated_at": _iso(reply.get("updated_at"))} if reply else None),
                "choices": [{"value": value, "label": CHOICE_LABELS[value]}
                            for value in ("acknowledge", "agree", "disagree") if value in REPLY_CHOICES[kind]],
                "notice": "읽음만으로 동의가 되지 않습니다. 앱 회신은 학교의 공식 출처를 대체하지 않으며 법적 전자서명이나 공식 동의로 인정되지 않습니다."}

    def _notice_version(self, payload):
        version = payload.get("version")
        if type(version) is not int or version < 1:
            raise IdentityError("화면에서 확인한 가정통신문 차수를 함께 보내 주세요. 새로고침한 뒤 다시 시도해 주세요.",
                                400, "NOTICE_VERSION_REQUIRED")
        return version

    def _check_notice_in_transaction(self, tx, link, notice_id, expected_version):
        """Recheck link and notice state atomically before any notice write."""
        link_ref = self.db.collection("guardianLinks").document(link["id"])
        current_link = link_ref.get(transaction=tx)
        link_row = current_link.to_dict() if current_link.exists else None
        if (not link_row or link_row.get("guardian_uid") != link.get("guardian_uid")
                or link_row.get("status") != "active"
                or link_row.get("link_revision") != link.get("link_revision")
                or link_row.get("class_id") != link.get("class_id")
                or link_row.get("teacher_id") != link.get("teacher_id")):
            raise IdentityError("보호자 연결 상태가 바뀌었습니다. 새로고침해 주세요.",
                                409, "ACTIVE_LINK_REQUIRED")
        notice_ref = self.db.collection("guardianNotices").document(notice_id)
        current_notice = notice_ref.get(transaction=tx)
        notice = current_notice.to_dict() if current_notice.exists else None
        if not notice or notice.get("class_id") != link.get("class_id"):
            raise IdentityError("가정통신문을 찾을 수 없습니다.", 404, "NOT_FOUND")
        version = int(notice.get("version", 0) or 0)
        target = next((row for row in notice.get("targets", [])
                       if isinstance(row, dict) and row.get("link_id") == link.get("id")), None)
        if (notice.get("status") != "published" or version != expected_version
                or notice.get("current_version_id") != f"{notice_id}__v{version}"):
            raise IdentityError("가정통신문이 수정되었거나 발행 취소되었습니다. 새 내용을 확인한 뒤 다시 시도해 주세요.",
                                409, "NOTICE_VERSION_CHANGED")
        if (not target or target.get("link_revision") != link.get("link_revision")
                or target.get("guardian_uid") != link.get("guardian_uid")):
            raise IdentityError("이 가정통신문을 볼 수 있는 현재 연결이 아닙니다.", 403, "ACTIVE_LINK_REQUIRED")
        return notice, version

    def mark_notice_read(self, guardian, payload):
        link = self._require_guardian_link(guardian, payload.get("link_id"))
        expected = self._notice_version(payload)
        notice = self._visible_notice(link, payload.get("notice_id"), expected)
        state_id = _state_id(notice["id"], link["id"], expected)
        read_ref = self.db.collection("guardianNoticeReads").document(state_id)
        now = _now()
        saved = {}

        @self.identity._transactional
        def mark(tx):
            saved.clear()
            notice_row, version = self._check_notice_in_transaction(
                tx, link, notice["id"], expected)
            previous = read_ref.get(transaction=tx)
            previous_row = previous.to_dict() if previous.exists else {}
            row = {"id": state_id, "notice_id": notice["id"], "class_id": notice_row["class_id"],
                   "version": version, "link_id": link["id"], "guardian_uid": guardian["id"],
                   "link_revision": link.get("link_revision"),
                   "first_read_at": previous_row.get("first_read_at", now), "read_at": now}
            tx.set(read_ref, row)
            saved["read_at"] = now

        mark(self.db.transaction())
        return {"status": "read", "notice_id": notice["id"], "version": expected,
                "read_at": _iso(saved.get("read_at", now)),
                "notice": "읽음은 회신과 별개이며, 이 읽음만으로 동의가 되지 않습니다."}

    def reply_notice(self, guardian, payload):
        link = self._require_guardian_link(guardian, payload.get("link_id"))
        expected = self._notice_version(payload)
        notice = self._visible_notice(link, payload.get("notice_id"), expected)
        kind = notice.get("kind", "notice")
        choice = payload.get("choice")
        if choice not in REPLY_CHOICES[kind]:
            raise IdentityError("이 가정통신문에 가능한 회신을 선택해 주세요.", 400, "REPLY_CHOICE_INVALID")
        message = payload.get("message", "")
        if message is None:
            message = ""
        message = _text(message, "회신 내용", NOTICE_REPLY_MAX, required=False)
        state_id = _state_id(notice["id"], link["id"], expected)
        reply_ref = self.db.collection("guardianNoticeReplies").document(state_id)
        audit_ref = self.db.collection("auditLogs").document(uuid.uuid4().hex)
        now = _now()
        saved = {}

        @self.identity._transactional
        def reply(tx):
            saved.clear()
            notice_row, version = self._check_notice_in_transaction(
                tx, link, notice["id"], expected)
            previous = reply_ref.get(transaction=tx)
            previous_row = previous.to_dict() if previous.exists else {}
            row = {"id": state_id, "notice_id": notice["id"], "class_id": notice_row["class_id"],
                   "version": version, "link_id": link["id"], "guardian_uid": guardian["id"],
                   "link_revision": link.get("link_revision"), "choice": choice, "message": message,
                   "created_at": previous_row.get("created_at", now), "updated_at": now}
            tx.set(reply_ref, row)
            tx.create(audit_ref, {
                "actor_id": guardian["id"], "action": "guardian_notice_replied",
                "target_type": "guardian_notice", "target_id": notice["id"],
                "details": {"class_id": notice_row["class_id"], "link_id": link["id"],
                            "version": version, "choice": choice},
                "created_at": now,
            })
            saved["version"] = version

        reply(self.db.transaction())
        return {"status": "replied", "notice_id": notice["id"], "version": saved.get("version", expected),
                "choice": choice, "choice_label": CHOICE_LABELS[choice],
                "updated_at": _iso(now)}

    # ------------------------------------------------------------------
    # Guardian inbox
    # ------------------------------------------------------------------

    def guardian_inbox(self, guardian):
        links = []
        for snap in self.db.collection("guardianLinks").where(
                "guardian_uid", "==", guardian["id"]).stream():
            row = snap.to_dict() or {}
            if row.get("status") != "active":
                continue
            try:
                link = self._require_guardian_link(guardian, snap.id)
            except IdentityError:
                continue
            student = self.db.collection("students").document(link["student_id"]).get()
            student_row = student.to_dict() if student.exists else {}
            class_snap = self.db.collection("classes").document(link["class_id"]).get()
            class_row = class_snap.to_dict() if class_snap.exists else {}
            notices = []
            for notice_snap in self.db.collection("guardianNotices").where(
                    "class_id", "==", link["class_id"]).stream():
                notice = notice_snap.to_dict() or {}
                try:
                    visible = self._visible_notice(link, notice_snap.id)
                except IdentityError:
                    continue
                notices.append(self._guardian_notice_view(link, visible))
            notices.sort(key=lambda item: (str(item.get("published_at") or ""), str(item["id"])), reverse=True)
            links.append({"id": link["id"], "class_id": link["class_id"],
                          "class_name": class_row.get("name", "학급"),
                          "student_name": student_row.get("name", "학생"),
                          "link_revision": link.get("link_revision"),
                          "messages": self._messages_for_link(link["id"], link.get("link_revision"), teacher=False),
                          "notices": notices})
        links.sort(key=lambda item: (item["student_name"], item["class_name"]))
        return {"guardian": {"name": guardian.get("name", "보호자"), "email": guardian.get("login", "")},
                "links": links,
                "notice": "메시지와 가정통신문은 교사가 승인한 연결에서만 보이며, 연결이 해제되면 즉시 보이지 않습니다. 앱 회신은 학교의 공식 출처나 법적 동의를 대체하지 않습니다."}
