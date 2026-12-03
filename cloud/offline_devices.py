"""Explicitly configured offline device enrollment. No key generation or DB migration."""
import base64
import hashlib
import json
import os
import re
import secrets
import time
import uuid
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from .identity import IdentityError
from . import core_store

APPS = {"teacher": "com.thinkgrow.offline.teacher", "student": "com.thinkgrow.offline.student", "guardian": "com.thinkgrow.offline.parent"}
WEEK = 7 * 24 * 60 * 60 * 1000


def invalid():
    return IdentityError("기기 등록 정보를 확인해 주세요.", 400, "OFFLINE_DEVICE_INVALID")


def text(value, limit=160):
    if not isinstance(value, str) or not value or len(value.encode("utf-8")) > limit or any(ord(c) < 32 for c in value):
        raise invalid()
    return value


def uuid_text(value):
    try:
        if str(uuid.UUID(value)) != value:
            raise ValueError()
    except (ValueError, TypeError, AttributeError):
        raise invalid() from None
    return value


def encode(raw):
    return base64.b64encode(raw).decode("ascii")


def fingerprint(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class OfflineDeviceService:
    def __init__(self, identity, assessment_provider, guardian_provider, access_provider):
        self.identity, self.db = identity, identity.db
        self.assessment, self.guardians, self.access = assessment_provider, guardian_provider, access_provider
        self.enabled = os.environ.get("THINKGROW_OFFLINE_ENROLLMENT_ENABLED", "").lower() == "true"
        self.signer = None
        self.key_id = os.environ.get("THINKGROW_OFFLINE_CREDENTIAL_KEY_ID", "")
        raw = os.environ.get("THINKGROW_OFFLINE_CREDENTIAL_KEY", "")
        if raw:
            try:
                seed = base64.b64decode(raw, validate=True)
                if len(seed) != 32 or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", self.key_id):
                    raise ValueError()
                self.signer = Ed25519PrivateKey.from_private_bytes(seed)
            except (ValueError, TypeError):
                raise IdentityError("설치판 자격 발급 설정을 확인해 주세요.", 503, "OFFLINE_NOT_CONFIGURED") from None
        # Receipt signing is independent from credential issuance. A missing
        # pair leaves the submission receiver unavailable without affecting
        # enrollment or lesson preparation.
        self.receipt_signer = None
        self.receipt_key_id = os.environ.get("THINKGROW_OFFLINE_RECEIPT_KEY_ID", "")
        receipt_raw = os.environ.get("THINKGROW_OFFLINE_RECEIPT_KEY", "")
        if receipt_raw and self.receipt_key_id:
            try:
                seed = base64.b64decode(receipt_raw, validate=True)
                if len(seed) != 32 or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", self.receipt_key_id):
                    raise ValueError()
                self.receipt_signer = Ed25519PrivateKey.from_private_bytes(seed)
            except (ValueError, TypeError):
                raise IdentityError("설치판 제출 확인 키 설정을 확인해 주세요.", 503, "OFFLINE_NOT_CONFIGURED") from None

    def receipt_ready(self):
        if self.receipt_signer is None or not self.receipt_key_id:
            raise IdentityError("설치판 제출 수신을 준비 중입니다.", 503, "OFFLINE_NOT_CONFIGURED")
        return self.receipt_signer

    def capabilities(self):
        from cryptography.hazmat.primitives import serialization
        keys = {}
        if self.signer is not None:
            raw = self.signer.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
            keys[self.key_id] = encode(raw)
        online = {}
        if self.receipt_signer is not None:
            raw = self.receipt_signer.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
            online[self.receipt_key_id] = encode(raw)
        return {"protocol": 1, "registration_enabled": self.enabled and self.signer is not None,
                "role_workspace_enabled": self.enabled and self.signer is not None, "offline_game_host_api": 1,
                "credential_keys": keys, "online_receipt_keys": online, "app_ids": list(APPS.values())}

    def ready(self):
        if not self.enabled or self.signer is None:
            raise IdentityError("설치판 기기 등록 서비스를 준비 중입니다.", 503, "OFFLINE_NOT_CONFIGURED")

    def current(self, role, subject):
        subject = text(subject)
        if role == "student":
            actor, _ = self.identity._student_profile(subject)
        elif role == "teacher":
            snap = self.db.collection("teachers").document(subject).get()
            row = snap.to_dict() if snap.exists else {}
            actor = self.identity._teacher_profile(row.get("uid", ""))
        elif role == "guardian":
            actor = self.guardians()._guardian_profile(subject)
        else:
            raise IdentityError("설치판을 이용할 수 없는 계정입니다.", 403, "ACCESS_DENIED")
        if actor.get("role") != role or actor.get("id") != subject:
            raise IdentityError("계정 연결을 확인해 주세요.", 403, "ACCOUNT_INACTIVE")
        if role in {"teacher", "student"} and self.identity.settings.onboarding_required:
            self.access().require_access(actor)
        return actor

    def scopes(self, actor, assignments):
        if not isinstance(assignments, list) or len(assignments) > 128 or any(not isinstance(v, str) for v in assignments) or len(set(assignments)) != len(assignments):
            raise invalid()
        if actor["role"] != "student" and assignments:
            raise invalid()
        scopes = []
        for assignment_id in assignments:
            assignment_id = text(assignment_id)
            assignment, _ = self.assessment()._authorize_student_assignment(actor, assignment_id)
            class_id = text(assignment.get("class_id"))
            room = core_store.class_doc(self.db, class_id).get()
            room = room.to_dict() if room.exists else {}
            school_id = room.get("school_id")
            if not school_id:
                raise IdentityError("학교에 연결된 수업만 설치판으로 준비할 수 있습니다.", 409, "OFFLINE_CLASS_NOT_READY")
            scopes.append({"school_id": text(school_id), "class_id": class_id, "assignment_id": assignment_id})
        return scopes

    def prepare_lessons(self, payload):
        from .offline_lessons import prepare
        return prepare(self, payload)

    def available_assignments(self, actor):
        self.ready()
        actor = self.current(actor.get("role"), actor.get("id"))
        if actor["role"] != "student": raise IdentityError("학생 계정으로 로그인하세요.", 403, "ACCESS_DENIED")
        return {"assignments": [{k: row.get(k, "") for k in ("id", "problem_title", "class_name")} for row in self.assessment().list_assignments(actor) if row.get("state") == "active"][:128]}

    def issue_code(self, actor, payload):
        self.ready()
        if not isinstance(payload, dict) or set(payload) - {"app_id", "assignment_ids"}:
            raise invalid()
        actor = self.current(actor.get("role"), actor.get("id"))
        app_id = APPS[actor["role"]]
        if payload.get("app_id") != app_id:
            raise IdentityError("계정 역할과 설치판이 일치하지 않습니다.", 403, "ACCESS_DENIED")
        assignments = payload.get("assignment_ids", [])
        self.scopes(actor, assignments)
        current = int(time.time() * 1000)
        code = secrets.token_urlsafe(32)
        ref = self.db.collection("offlineDeviceCodes").document(fingerprint(code))
        limit_ref = self.db.collection("offlineDeviceIssuance").document(fingerprint(app_id + "\0" + actor["id"]))

        @self.identity.firestore.transactional
        def issue(tx):
            snap = limit_ref.get(transaction=tx)
            last = (snap.to_dict() or {}).get("last_ms", 0) if snap.exists else 0
            if current - last < 30000:
                raise IdentityError("잠시 후 새 등록 코드를 요청해 주세요.", 429, "RATE_LIMITED")
            tx.create(ref, {"role": actor["role"], "subject_id": actor["id"], "app_id": app_id,
                            "assignment_ids": assignments, "created_ms": current,
                            "expires_ms": current + 10 * 60 * 1000, "redeemed": False})
            tx.set(limit_ref, {"last_ms": current})
        issue(self.db.transaction())
        return {"registration_code": code, "expires_ms": current + 10 * 60 * 1000, "app_id": app_id}

    def redeem(self, payload):
        self.ready()
        expected = {"protocol", "app_id", "registration_code", "request_id", "device_id", "device_public_key"}
        if not isinstance(payload, dict) or set(payload) != expected or type(payload.get("protocol")) is not int or payload["protocol"] != 1:
            raise invalid()
        code = payload["registration_code"]
        if not isinstance(code, str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", code):
            raise invalid()
        app_id = text(payload["app_id"])
        if app_id not in APPS.values():
            raise invalid()
        device_id, request_id = uuid_text(payload["device_id"]), uuid_text(payload["request_id"])
        public = payload["device_public_key"]
        try:
            public_bytes = base64.b64decode(public, validate=True)
            if len(public_bytes) != 32 or encode(public_bytes) != public:
                raise ValueError()
        except (ValueError, TypeError):
            raise invalid() from None
        ref = self.db.collection("offlineDeviceCodes").document(fingerprint(code))
        initial = ref.get()
        row = initial.to_dict() if initial.exists else None
        if not row or row.get("app_id") != app_id:
            raise IdentityError("등록 코드가 만료되었거나 사용할 수 없습니다.", 403, "OFFLINE_CODE_REJECTED")
        actor = self.current(row.get("role"), row.get("subject_id"))
        scopes = self.scopes(actor, row.get("assignment_ids"))
        device_ref = self.db.collection("offlineDevices").document(device_id)
        current = int(time.time() * 1000)
        binding = fingerprint(json.dumps([app_id, request_id, device_id, public], separators=(",", ":")))

        @self.identity.firestore.transactional
        def redeem(tx):
            snap = ref.get(transaction=tx)
            row = snap.to_dict() if snap.exists else None
            device_snap = device_ref.get(transaction=tx)
            device = device_snap.to_dict() if device_snap.exists else None
            if not row or row.get("app_id") != app_id or row.get("role") != actor["role"] or row.get("subject_id") != actor["id"]:
                raise IdentityError("등록 코드를 사용할 수 없습니다.", 403, "OFFLINE_CODE_REJECTED")
            if row.get("redeemed"):
                if (row.get("binding") != binding or not device or device.get("revoked")
                        or row.get("credential_expires_ms", 0) <= current
                        or row.get("credential_epoch") != device.get("epoch")):
                    raise IdentityError("이미 사용했거나 만료된 등록 코드입니다.", 409, "OFFLINE_CODE_USED")
                return {"credential": row["credential"]}
            if row.get("expires_ms", 0) <= current:
                raise IdentityError("등록 코드가 만료되었습니다.", 403, "OFFLINE_CODE_REJECTED")
            if device and (device.get("app_id") != app_id or device.get("subject_id") != actor["id"] or device.get("public_key") != public or device.get("revoked")):
                raise IdentityError("기기 등록 연결을 확인해 주세요.", 409, "OFFLINE_DEVICE_CONFLICT")
            epoch = device.get("epoch", 0) + 1 if device else 1
            if type(epoch) is not int or not 1 <= epoch <= 9223372036854775807:
                raise invalid()
            grant = {"protocol": 1, "app_id": app_id, "subject_id": actor["id"], "device_id": device_id,
                     "device_public_key": public, "epoch": epoch, "issued_ms": current,
                     "expires_ms": current + WEEK, "scopes": scopes}
            raw = json.dumps(grant, ensure_ascii=False, separators=(",", ":"))
            signed = {"key_id": self.key_id, "payload": raw,
                      "signature": encode(self.signer.sign(b"thinkgrow.credential.v1\0" + raw.encode("utf-8")))}
            tx.set(device_ref, {"app_id": app_id, "subject_id": actor["id"], "role": actor["role"], "public_key": public,
                                "epoch": epoch, "revoked": False, "updated_ms": current})
            tx.update(ref, {"redeemed": True, "binding": binding, "credential": signed, "credential_expires_ms": grant["expires_ms"], "credential_epoch": epoch})
            return {"credential": signed}
        return redeem(self.db.transaction())
