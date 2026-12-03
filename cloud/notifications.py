"""Opt-in push and daily email notifications with content-minimizing payloads."""
import hashlib
import hmac
import json
import os
import re
import secrets
import smtplib
import ssl
from email.message import EmailMessage
import urllib.parse
from datetime import datetime, timedelta, timezone

from .identity import IdentityError
from . import core_store


KST = timezone(timedelta(hours=9), "Asia/Seoul")
EVENTS = {
    "assignment": ("새 학습 활동", "새 학습 활동이 등록되었습니다. 앱에서 확인해 주세요."),
    "notice": ("새 공지", "새 공지가 도착했습니다. 앱에서 확인해 주세요."),
    "message": ("새 메시지", "새 메시지가 도착했습니다. 앱에서 확인해 주세요."),
    "deadline": ("마감 안내", "마감이 가까운 학습 활동이 있습니다. 앱에서 확인해 주세요."),
}
PUSH_HOSTS = {"fcm.googleapis.com", "updates.push.services.mozilla.com",
              "web.push.apple.com", "notify.windows.com"}
EMAIL_RE = re.compile(r"^[A-Za-z0-9.!#$%&\'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?\.[A-Za-z]{2,63}$")
BASE64URL_RE = re.compile(r"^[A-Za-z0-9_-]{16,512}$")


def _now():
    return datetime.now(timezone.utc)


def _owner_key(actor):
    role, user_id = actor.get("role"), actor.get("id")
    if role not in {"teacher", "student", "guardian"} or not isinstance(user_id, str) or not user_id:
        raise IdentityError("알림 설정을 사용할 수 있는 계정이 아닙니다.", 403, "ACCESS_DENIED")
    return hashlib.sha256(f"{role}\0{user_id}".encode("utf-8")).hexdigest()


def _iso(value):
    return value.isoformat() if isinstance(value, datetime) else value


def _email(value):
    if not isinstance(value, str) or len(value) > 254 or not EMAIL_RE.fullmatch(value.strip()):
        raise IdentityError("이메일 주소를 확인해 주세요.", 400, "INVALID_EMAIL")
    return value.strip()


class NotificationService:
    """Store owner-scoped subscriptions and dispatch generic event notices."""

    def __init__(self, identity):
        self.identity = identity
        self.db = identity.db

    def _settings_ref(self, actor):
        return self.db.collection("notificationSettings").document(_owner_key(actor))

    def _settings_row(self, actor):
        snap = self._settings_ref(actor).get()
        return snap.to_dict() if snap.exists else {}

    def push_config(self):
        public_key = os.environ.get("THINKGROW_PUSH_VAPID_PUBLIC_KEY", "").strip()
        private_key = os.environ.get("THINKGROW_PUSH_VAPID_PRIVATE_KEY", "").strip()
        subject = os.environ.get("THINKGROW_PUSH_VAPID_SUBJECT", "").strip()
        if not (public_key and private_key and subject):
            return {"available": False, "public_key": ""}
        return {"available": True, "public_key": public_key}

    def settings(self, actor):
        owner = _owner_key(actor)
        row = self._settings_row(actor)
        subscriptions = list(self.db.collection("pushSubscriptions").where("owner_key", "==", owner).stream())
        email = row.get("verified_email") if row.get("email_verified") is True else ""
        masked = (email[:1] + "•••@" + email.split("@", 1)[1]) if isinstance(email, str) and "@" in email else ""
        return {
            "role": actor.get("role"),
            "push_enabled": row.get("push_enabled") is True and bool(subscriptions),
            "push_available": self.push_config()["available"],
            "push_public_key": self.push_config()["public_key"],
            "push_subscription_count": len(subscriptions),
            "email_consent": row.get("email_consent") is True,
            "email_digest_enabled": row.get("email_digest_enabled") is True,
            "email_verified": row.get("email_verified") is True,
            "email_masked": masked,
            "email_available": self._mail_ready() and bool(os.environ.get("THINKGROW_NOTIFICATION_OTP_PEPPER")),
            "email_batch_time": "매일 오후 6시 (한국 시간)",
        }

    def save_preferences(self, actor, payload):
        if not isinstance(payload, dict):
            raise IdentityError("알림 설정을 확인해 주세요.", 400, "INVALID_REQUEST")
        ref = self._settings_ref(actor)
        row = self._settings_row(actor)
        updates = {"updated_at": _now(), "role": actor.get("role")}
        if "email_consent" in payload:
            if type(payload["email_consent"]) is not bool:
                raise IdentityError("이메일 수신 동의 여부를 확인해 주세요.", 400, "INVALID_REQUEST")
            updates["email_consent"] = payload["email_consent"]
            updates["email_consent_at"] = _now() if payload["email_consent"] else None
            if not payload["email_consent"]:
                updates.update({"email_digest_enabled": False, "verified_email": None,
                                "email_verified": False, "email_verified_at": None})
        if "email_digest_enabled" in payload:
            if type(payload["email_digest_enabled"]) is not bool:
                raise IdentityError("이메일 수신 설정을 확인해 주세요.", 400, "INVALID_REQUEST")
            enabled = payload["email_digest_enabled"] is True
            effective_consent = payload.get("email_consent", row.get("email_consent")) is True
            if enabled and (row.get("email_verified") is not True or not effective_consent):
                raise IdentityError("이메일 주소 인증과 이메일 수신 동의 후 요약 이메일을 켤 수 있습니다.",
                                    409, "EMAIL_VERIFICATION_REQUIRED")
            updates["email_digest_enabled"] = enabled
        if "push_enabled" in payload:
            enabled = payload["push_enabled"] is True
            if enabled and not list(self.db.collection("pushSubscriptions").where(
                    "owner_key", "==", _owner_key(actor)).limit(1).stream()):
                raise IdentityError("먼저 이 기기에서 푸시 알림을 허용해 주세요.", 409, "PUSH_SUBSCRIPTION_REQUIRED")
            updates["push_enabled"] = enabled
        ref.set(updates, merge=True)
        if updates.get("email_consent") is False:
            challenge_ref = self.db.collection("notificationEmailChallenges").document(_owner_key(actor))
            challenge_ref.delete()
        return self.settings(actor)

    def subscribe(self, actor, payload):
        if not self.push_config()["available"]:
            raise IdentityError("푸시 발송 설정이 아직 준비되지 않았습니다.", 503, "PUSH_NOT_CONFIGURED")
        if not isinstance(payload, dict) or not isinstance(payload.get("subscription"), dict):
            raise IdentityError("브라우저 알림 정보를 확인해 주세요.", 400, "INVALID_REQUEST")
        subscription = payload["subscription"]
        endpoint = subscription.get("endpoint")
        keys = subscription.get("keys")
        if not isinstance(endpoint, str) or len(endpoint) > 2048 or not isinstance(keys, dict):
            raise IdentityError("브라우저 알림 정보를 확인해 주세요.", 400, "INVALID_REQUEST")
        parsed = urllib.parse.urlsplit(endpoint)
        host = (parsed.hostname or "").lower().rstrip(".")
        if (parsed.scheme != "https" or not host or parsed.username or parsed.password
                or parsed.port not in (None, 443) or not self._push_host_allowed(host)):
            raise IdentityError("지원하지 않는 브라우저 알림 주소입니다.", 400, "INVALID_PUSH_ENDPOINT")
        p256dh, auth = keys.get("p256dh"), keys.get("auth")
        if not isinstance(p256dh, str) or not BASE64URL_RE.fullmatch(p256dh):
            raise IdentityError("브라우저 알림 키를 확인해 주세요.", 400, "INVALID_PUSH_KEY")
        if not isinstance(auth, str) or not re.fullmatch(r"^[A-Za-z0-9_-]{8,128}$", auth):
            raise IdentityError("브라우저 알림 키를 확인해 주세요.", 400, "INVALID_PUSH_KEY")
        owner = _owner_key(actor)
        ref = self.db.collection("pushSubscriptions").document(hashlib.sha256(endpoint.encode()).hexdigest())
        ref.set({"owner_key": owner, "role": actor.get("role"), "endpoint": endpoint,
                 "keys": {"p256dh": p256dh, "auth": auth}, "updated_at": _now()}, merge=True)
        self._settings_ref(actor).set({"push_enabled": True, "role": actor.get("role"), "updated_at": _now()}, merge=True)
        return self.settings(actor)

    def unsubscribe(self, actor, payload):
        endpoint = payload.get("endpoint") if isinstance(payload, dict) else None
        if not isinstance(endpoint, str) or len(endpoint) > 2048:
            raise IdentityError("이 기기의 브라우저 알림 정보를 확인해 주세요.", 400, "INVALID_REQUEST")
        owner = _owner_key(actor)
        ref = self.db.collection("pushSubscriptions").document(hashlib.sha256(endpoint.encode()).hexdigest())
        snap = ref.get()
        if snap.exists and (snap.to_dict() or {}).get("owner_key") == owner:
            ref.delete()
        has_remaining = bool(list(self.db.collection("pushSubscriptions").where(
            "owner_key", "==", owner).limit(1).stream()))
        self._settings_ref(actor).set({"push_enabled": has_remaining, "updated_at": _now()}, merge=True)
        return self.settings(actor)

    def request_email_verification(self, actor, payload):
        if not isinstance(payload, dict) or payload.get("email_consent") is not True:
            raise IdentityError("이메일 수신에 동의한 뒤 이메일 주소를 인증해 주세요.", 400, "EMAIL_CONSENT_REQUIRED")
        if payload.get("email_digest_enabled") is not True:
            raise IdentityError("하루 1회 요약 이메일 수신을 선택해 주세요.", 400, "EMAIL_DIGEST_CONSENT_REQUIRED")
        if not self._mail_ready() or not os.environ.get("THINKGROW_NOTIFICATION_OTP_PEPPER"):
            raise IdentityError("이메일 인증 서비스가 아직 준비되지 않았습니다. 설정 후 이용할 수 있습니다.",
                                503, "EMAIL_NOT_CONFIGURED")
        email = _email(payload.get("email"))
        owner = _owner_key(actor)
        ref = self.db.collection("notificationEmailChallenges").document(owner)
        rate_ref = self.db.collection("notificationRateLimits").document(owner)
        previous_snap = rate_ref.get()
        previous = previous_snap.to_dict() if previous_snap.exists else {}
        now = _now()
        requested = previous.get("request_times", [])
        requested = [x for x in requested if isinstance(x, datetime) and x > now - timedelta(hours=1)]
        if requested and now - max(requested) < timedelta(seconds=60):
            raise IdentityError("인증 메일을 다시 요청하기 전에 잠시 기다려 주세요.", 429, "EMAIL_RATE_LIMITED")
        if len(requested) >= 3:
            raise IdentityError("인증 메일은 한 시간에 세 번까지 요청할 수 있습니다.", 429, "EMAIL_RATE_LIMITED")
        code = f"{secrets.randbelow(1_000_000):06d}"
        pepper = os.environ["THINKGROW_NOTIFICATION_OTP_PEPPER"].encode("utf-8")
        digest = hmac.new(pepper, f"{owner}\0{code}".encode("utf-8"), hashlib.sha256).hexdigest()
        rate_ref.set({"request_times": requested + [now],
                      "delete_after": now + timedelta(days=2), "updated_at": now}, merge=True)
        ref.set({"email": email, "code_digest": digest, "expires_at": now + timedelta(minutes=5),
                 "attempts": 0, "updated_at": now})
        try:
            self._send_email(email, f"생각쑥쑥 인증번호 {code}입니다. 5분 안에 입력해 주세요.")
        except Exception:
            ref.delete()
            raise IdentityError("인증 메일을 보내지 못했습니다. 잠시 후 다시 시도해 주세요.",
                                503, "EMAIL_SEND_FAILED") from None
        return {"status": "sent", "message": "인증 메일을 보냈습니다. 5분 안에 입력해 주세요."}

    def use_account_email(self, actor, payload):
        """Teachers only: turn on the digest with the already verified login address."""
        if not isinstance(actor, dict) or actor.get("role") != "teacher" or not actor.get("id"):
            raise IdentityError("교사 계정에서만 쓸 수 있습니다.", 403, "ACCESS_DENIED")
        if not isinstance(payload, dict) or payload.get("email_consent") is not True:
            raise IdentityError("이메일 수신에 동의한 뒤 이메일 주소를 인증해 주세요.", 400, "EMAIL_CONSENT_REQUIRED")
        if payload.get("email_digest_enabled") is not True:
            raise IdentityError("하루 1회 요약 이메일 수신을 선택해 주세요.", 400, "EMAIL_DIGEST_CONSENT_REQUIRED")
        if not self._mail_ready():
            raise IdentityError("이메일 인증 서비스가 아직 준비되지 않았습니다. 설정 후 이용할 수 있습니다.",
                                503, "EMAIL_NOT_CONFIGURED")
        lookup_error = IdentityError("계정 정보를 확인하지 못했습니다. 잠시 후 다시 시도해 주세요.",
                                     503, "ACCOUNT_LOOKUP_FAILED")
        try:
            snap = self.db.collection("teachers").document(actor["id"]).get()
            profile = snap.to_dict() if snap.exists else None
            uid = profile.get("uid") if profile else None
            if not isinstance(uid, str) or not uid:
                raise lookup_error
            user = self.identity.auth.get_user(uid, app=self.identity.app)
            verified = getattr(user, "email_verified", False) is True
            address = getattr(user, "email", None)
        except IdentityError:
            raise
        except Exception:
            raise lookup_error from None
        not_verified = IdentityError("로그인 주소 인증을 먼저 마쳐 주세요.", 409, "ACCOUNT_EMAIL_NOT_VERIFIED")
        if not verified:
            raise not_verified
        try:
            address = _email(address)
        except IdentityError:
            raise not_verified from None
        now = _now()
        self._settings_ref(actor).set({
            "role": "teacher", "verified_email": address, "email_verified": True,
            "email_verified_at": now, "email_verified_by": "account",
            "email_consent": True, "email_consent_at": now,
            "email_digest_enabled": True, "updated_at": now,
        }, merge=True)
        self.db.collection("notificationEmailChallenges").document(_owner_key(actor)).delete()
        return self.settings(actor)

    def verify_email(self, actor, payload):
        code = payload.get("code") if isinstance(payload, dict) else None
        if not isinstance(code, str) or not re.fullmatch(r"[0-9]{6}", code):
            raise IdentityError("6자리 인증번호를 입력해 주세요.", 400, "INVALID_CODE")
        pepper = os.environ.get("THINKGROW_NOTIFICATION_OTP_PEPPER", "").encode("utf-8")
        if not pepper:
            raise IdentityError("이메일 인증 설정을 확인해 주세요.", 503, "EMAIL_NOT_CONFIGURED")
        owner = _owner_key(actor)
        ref = self.db.collection("notificationEmailChallenges").document(owner)
        settings_ref = self._settings_ref(actor)
        now = _now()
        actual = hmac.new(pepper, f"{owner}\0{code}".encode("utf-8"), hashlib.sha256).hexdigest()
        result = {}

        @self.identity._transactional
        def verify(tx):
            result.clear()
            snap = ref.get(transaction=tx)
            challenge = snap.to_dict() if snap.exists else None
            if not challenge or not isinstance(challenge.get("expires_at"), datetime) or challenge["expires_at"] <= now:
                tx.delete(ref)
                result["error"] = IdentityError("인증번호가 만료되었습니다. 다시 요청해 주세요.", 400, "OTP_EXPIRED")
            elif int(challenge.get("attempts", 0)) >= 5:
                result["error"] = IdentityError("인증번호 입력 횟수를 초과했습니다. 다시 요청해 주세요.", 429, "OTP_ATTEMPTS_EXCEEDED")
            elif not hmac.compare_digest(actual, str(challenge.get("code_digest", ""))):
                tx.update(ref, {"attempts": int(challenge.get("attempts", 0)) + 1, "updated_at": now})
                result["error"] = IdentityError("인증번호가 일치하지 않습니다.", 400, "INVALID_CODE")
            else:
                tx.set(settings_ref, {
                    "role": actor.get("role"), "verified_email": challenge["email"], "email_verified": True,
                    "email_verified_at": now, "email_consent": True, "email_consent_at": now,
                    "email_digest_enabled": True, "updated_at": now,
                }, merge=True)
                tx.delete(ref)

        verify(self.db.transaction())
        if "error" in result:
            raise result["error"]
        return self.settings(actor)

    def notify_class_event(self, event_type, class_id, event_id, *, student_ids=None,
                           due_at=None, entity_type=None, entity_id=None, notify_now=True):
        if event_type not in EVENTS or not isinstance(class_id, str) or not class_id:
            return
        selected = set(student_ids or [])
        student_rows = []
        if student_ids is not None:
            for student_id in selected:
                if self._active_student_member(class_id, student_id):
                    student_rows.append(student_id)
        else:
            for snap in core_store.class_membership_collection(self.db).where("class_id", "==", class_id).stream():
                row = snap.to_dict() or {}
                if row.get("active") is True and row.get("student_id") and self._active_student_member(
                        class_id, row["student_id"]):
                    student_rows.append(row["student_id"])
        recipients = {("student", sid) for sid in student_rows}
        guardians = self.db.collection("guardianLinks").where("class_id", "==", class_id).stream()
        for snap in guardians:
            link = snap.to_dict() or {}
            sid, guardian_uid = link.get("student_id"), link.get("guardian_uid")
            if link.get("status") == "active" and guardian_uid and sid in student_rows:
                recipients.add(("guardian", guardian_uid))
        if notify_now:
            for role, recipient_id in recipients:
                self.notify_actor({"role": role, "id": recipient_id}, event_type, event_id)
        if due_at:
            self._schedule_deadline(class_id, event_id, student_ids, due_at, entity_type, entity_id)

    def _active_student_member(self, class_id, student_id):
        if not isinstance(class_id, str) or not class_id or not isinstance(student_id, str) or not student_id:
            return False
        classroom = core_store.class_doc(self.db, class_id).get()
        if not classroom.exists or (classroom.to_dict() or {}).get("active") is not True:
            return False
        membership = core_store.class_membership_doc(self.db, f"{class_id}__{student_id}").get()
        member = membership.to_dict() if membership.exists else {}
        if member.get("active") is not True:
            return False
        student = self.db.collection("students").document(student_id).get()
        return student.exists and (student.to_dict() or {}).get("active") is True

    def notify_link_message(self, link_id, sender_role, event_id):
        if not isinstance(link_id, str) or sender_role not in {"teacher", "guardian"}:
            return
        snap = self.db.collection("guardianLinks").document(link_id).get()
        link = snap.to_dict() if snap.exists else None
        if (not link or link.get("status") != "active"
                or not self._active_student_member(link.get("class_id"), link.get("student_id"))):
            return
        if sender_role == "teacher":
            target = {"role": "guardian", "id": link.get("guardian_uid")}
        else:
            target = {"role": "teacher", "id": link.get("teacher_id")}
        if target.get("id"):
            self.notify_actor(target, "message", event_id)

    def notify_guardian_notice(self, notice_id, targets, version):
        if not isinstance(targets, list):
            return
        for target in targets:
            if not isinstance(target, dict) or not target.get("link_id"):
                continue
            snap = self.db.collection("guardianLinks").document(str(target["link_id"])).get()
            link = snap.to_dict() if snap.exists else None
            if (link and link.get("status") == "active" and link.get("guardian_uid")
                    and self._active_student_member(link.get("class_id"), link.get("student_id"))):
                self.notify_actor({"role": "guardian", "id": link["guardian_uid"]},
                                  "notice", f"guardian-notice:{notice_id}:v{version}")

    def notify_actor(self, actor, event_type, event_id):
        if event_type not in EVENTS or not isinstance(event_id, str):
            return
        if not self._recipient_is_active(actor):
            return
        owner = _owner_key(actor)
        row = self.db.collection("notificationSettings").document(owner).get()
        settings = row.to_dict() if row.exists else {}
        if settings.get("push_enabled") is True:
            self._send_push(owner, actor.get("role"), event_type)
        if (settings.get("email_consent") is True and settings.get("email_digest_enabled") is True
                and settings.get("email_verified") is True and settings.get("verified_email")):
            self._add_email_digest(owner, actor.get("role"), event_type, event_id, actor.get("id"))

    def _recipient_is_active(self, actor):
        role, user_id = actor.get("role"), actor.get("id")
        if role == "student":
            return bool(user_id) and self._active_student_profile(user_id)
        if role == "teacher" and isinstance(user_id, str) and user_id:
            snap = self.db.collection("teachers").document(user_id).get()
            return snap.exists and (snap.to_dict() or {}).get("active") is True
        if role == "guardian" and isinstance(user_id, str) and user_id:
            snap = self.db.collection("uidMappings").document(user_id).get()
            row = snap.to_dict() if snap.exists else {}
            if row.get("role") not in {"guardian", "teacher"} or row.get("active") is not True:
                return False
            return any((link.to_dict() or {}).get("status") == "active"
                       and self._active_student_member((link.to_dict() or {}).get("class_id"),
                                                       (link.to_dict() or {}).get("student_id"))
                       for link in self.db.collection("guardianLinks").where("guardian_uid", "==", user_id).stream())
        return False

    def _active_student_profile(self, student_id):
        snap = self.db.collection("students").document(student_id).get()
        return snap.exists and (snap.to_dict() or {}).get("active") is True

    def run_due(self, *, limit=100):
        now = _now()
        self._requeue_expired_claims("notificationJobs", now)
        self._requeue_expired_claims("notificationEmailDigests", now)
        processed_jobs = 0
        jobs = self.db.collection("notificationJobs").where("status", "==", "queued").where(
            "deliver_at", "<=", now).limit(limit).stream()
        for snap in jobs:
            if not self._claim(snap.reference):
                continue
            job = snap.to_dict() or {}
            try:
                if self._deadline_is_current(job):
                    event_id = f"{job.get('event_id', '')}:deadline"
                    self.notify_class_event("deadline", job.get("class_id"), event_id,
                                            student_ids=job.get("student_ids"),
                                            entity_type=job.get("entity_type"),
                                            entity_id=job.get("entity_id"))
                snap.reference.update({"status": "done", "finished_at": now,
                                       "delete_after": now + timedelta(days=30)})
            except Exception:
                snap.reference.update({"status": "failed", "finished_at": now,
                                       "delete_after": now + timedelta(days=30)})
                continue
            processed_jobs += 1

        digests = self.db.collection("notificationEmailDigests").where("status", "==", "queued").where(
            "send_after", "<=", now).limit(limit).stream()
        processed_digests = 0
        for snap in digests:
            if not self._claim(snap.reference):
                continue
            digest = snap.to_dict() or {}
            try:
                if now - (digest.get("created_at") or now) > timedelta(hours=48):
                    snap.reference.update({"status": "expired", "finished_at": now,
                                           "delete_after": now + timedelta(days=30)})
                    continue
                settings_snap = self.db.collection("notificationSettings").document(digest.get("owner_key", "")).get()
                settings = settings_snap.to_dict() if settings_snap.exists else {}
                if not self._recipient_is_active({"role": digest.get("role"), "id": digest.get("actor_id")}):
                    snap.reference.update({"status": "cancelled", "delete_after": now + timedelta(days=30)})
                    continue
                if not (settings.get("email_consent") is True and settings.get("email_digest_enabled") is True
                        and settings.get("email_verified") is True and settings.get("verified_email")):
                    snap.reference.update({"status": "cancelled", "finished_at": now,
                                           "delete_after": now + timedelta(days=30)})
                    continue
                if not self._mail_ready():
                    snap.reference.update({"status": "blocked_configuration", "finished_at": now,
                                           "delete_after": now + timedelta(days=30)})
                    continue
                count = len(digest.get("event_ids", []))
                message = f"생각쑥쑥 알림 {count}건이 도착했습니다. 앱에서 확인해 주세요."
                self._send_email(settings["verified_email"], message + "\n\n알림 설정에서 이메일 수신을 해제할 수 있습니다.")
                snap.reference.update({"status": "sent", "finished_at": now, "event_count": count,
                                       "delete_after": now + timedelta(days=30)})
                processed_digests += 1
            except Exception:
                # Provider timeouts can have an ambiguous result. Do not retry
                # automatically because that could send duplicate email messages.
                snap.reference.update({"status": "failed", "finished_at": now,
                                       "delete_after": now + timedelta(days=30)})
        return {"deadline_jobs": processed_jobs, "email_digests": processed_digests}

    def _schedule_deadline(self, class_id, event_id, student_ids, due_at, entity_type, entity_id):
        parsed = self._parse_date(due_at)
        if not parsed:
            return
        delivery = parsed - timedelta(hours=24)
        if delivery <= _now():
            return
        token = hashlib.sha256(f"{event_id}\0deadline".encode()).hexdigest()
        self.db.collection("notificationJobs").document(token).set({
            "status": "queued", "event_type": "deadline", "event_id": event_id,
            "class_id": class_id, "student_ids": list(student_ids) if student_ids is not None else None,
            "entity_type": entity_type, "entity_id": entity_id,
            "due_at": _iso(parsed), "deliver_at": delivery, "created_at": _now(),
        }, merge=True)

    def _deadline_is_current(self, job):
        entity_type, entity_id = job.get("entity_type"), job.get("entity_id")
        collection = {"assignment": "assignments", "general_task": "generalTasks"}.get(entity_type)
        if not collection or not entity_id:
            return False
        snap = self.db.collection(collection).document(entity_id).get()
        row = snap.to_dict() if snap.exists else None
        allowed_statuses = {"published", "active"} if entity_type == "assignment" else {"published"}
        if not row or row.get("status") not in allowed_statuses:
            return False
        expected = self._parse_date(job.get("due_at"))
        current = self._parse_date(row.get("due_at"))
        return bool(expected and current and expected == current)

    def _parse_date(self, value):
        if isinstance(value, datetime):
            parsed = value
        elif isinstance(value, str):
            try:
                parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            except ValueError:
                return None
        else:
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)

    def _claim(self, ref):
        transaction = self.db.transaction()
        claimed = {"value": False}
        now = _now()

        @self.identity._transactional
        def claim(tx):
            snap = ref.get(transaction=tx)
            row = snap.to_dict() if snap.exists else None
            if not row or row.get("status") != "queued":
                return
            tx.update(ref, {"status": "processing", "updated_at": now,
                            "processing_until": now + timedelta(minutes=5)})
            claimed["value"] = True

        claim(transaction)
        return claimed["value"]

    def _requeue_expired_claims(self, collection, now):
        rows = self.db.collection(collection).where("status", "==", "processing").stream()
        for snap in rows:
            row = snap.to_dict() or {}
            expires = self._parse_date(row.get("processing_until"))
            if expires and expires <= now:
                snap.reference.update({"status": "failed" if collection == "notificationEmailDigests" else "queued",
                                       "updated_at": now, "processing_until": None,
                                       "delete_after": now + timedelta(days=30)})

    def _add_email_digest(self, owner, role, event_type, event_id, actor_id):
        today = _now().astimezone(KST).date()
        send_after_local = datetime.combine(today, datetime.min.time(), tzinfo=KST).replace(hour=18)
        if send_after_local <= _now().astimezone(KST):
            send_after_local += timedelta(days=1)
        day = send_after_local.date().isoformat()
        digest_id = hashlib.sha256(f"{owner}\0{day}".encode()).hexdigest()
        ref = self.db.collection("notificationEmailDigests").document(digest_id)
        transaction = self.db.transaction()

        @self.identity._transactional
        def add(tx):
            snap = ref.get(transaction=tx)
            row = snap.to_dict() if snap.exists else {}
            ids = list(row.get("event_ids", []))
            if event_id not in ids:
                ids.append(event_id)
            tx.set(ref, {"owner_key": owner, "role": role, "actor_id": actor_id, "date": day,
                         "event_ids": ids[:100], "send_after": send_after_local.astimezone(timezone.utc),
                         "status": "queued", "created_at": row.get("created_at") or _now(),
                         "updated_at": _now()}, merge=True)

        add(transaction)

    def _send_push(self, owner, role, event_type):
        config = self.push_config()
        if not config["available"]:
            return
        subscriptions = self.db.collection("pushSubscriptions").where("owner_key", "==", owner).stream()
        title, body = EVENTS[event_type]
        target_path = {"teacher": "/교사용_프로그램/essay.html",
                       "student": "/학생용_프로그램/essay.html",
                       "guardian": "/guardian.html"}.get(role, "/")
        payload = json.dumps({"title": title, "body": body, "url": target_path}, ensure_ascii=False)
        try:
            from pywebpush import WebPushException, webpush
        except ImportError:
            return
        for snap in subscriptions:
            row = snap.to_dict() or {}
            info = {"endpoint": row.get("endpoint"), "keys": row.get("keys") or {}}
            try:
                webpush(info, payload, vapid_private_key=os.environ["THINKGROW_PUSH_VAPID_PRIVATE_KEY"],
                        vapid_claims={"sub": os.environ["THINKGROW_PUSH_VAPID_SUBJECT"]})
            except WebPushException as error:
                response = getattr(error, "response", None)
                status = getattr(error, "status_code", None) or getattr(response, "status_code", None)
                if status in {404, 410}:
                    snap.reference.delete()
            except Exception:
                continue

    @staticmethod
    def _push_host_allowed(host):
        return host in PUSH_HOSTS or host.endswith(".push.apple.com")

    @staticmethod
    def _mail_ready():
        required = ("THINKGROW_MAIL_HOST", "THINKGROW_MAIL_USERNAME",
                    "THINKGROW_MAIL_PASSWORD", "THINKGROW_MAIL_FROM")
        return all(os.environ.get(name, "").strip() for name in required)

    def _send_email(self, recipient, content):
        if not self._mail_ready():
            raise RuntimeError("Email is not configured")
        message = EmailMessage()
        message["Subject"] = "생각쑥쑥 알림"
        message["From"] = _email(os.environ["THINKGROW_MAIL_FROM"])
        message["To"] = _email(recipient)
        origin = os.environ.get("THINKGROW_PUBLIC_ORIGIN", "").rstrip("/")
        if origin.startswith("https://"):
            content += f"\n\n생각쑥쑥: {origin}/\n알림 설정: {origin}/notifications.html"
        message.set_content(content)
        host = os.environ["THINKGROW_MAIL_HOST"].strip()
        port = int(os.environ.get("THINKGROW_MAIL_PORT", "465"))
        context = ssl.create_default_context()
        if port not in (465, 587):
            raise RuntimeError("Use authenticated TLS SMTP on port 465 or 587")
        client = smtplib.SMTP_SSL(host, port, timeout=10, context=context) if port == 465 else smtplib.SMTP(host, port, timeout=10)
        with client as smtp:
            if port == 587:
                smtp.ehlo()
                smtp.starttls(context=context)
                smtp.ehlo()
            smtp.login(os.environ["THINKGROW_MAIL_USERNAME"], os.environ["THINKGROW_MAIL_PASSWORD"])
            if smtp.send_message(message):
                raise RuntimeError("Email recipient was refused")
