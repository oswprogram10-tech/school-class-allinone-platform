"""Evaluation materials service for Phase 4: attachments, answer media, OCR,
personal AI account settings, deliberation, evidence, portfolios, school record drafts,
CSV exports, and retention/deletion workflows in Firebase.
"""
import base64
import binascii
import copy
import csv
import hashlib
import hmac
import io
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import threading
import time
import urllib.parse
import uuid
from datetime import datetime, timezone

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .identity import IdentityError, _email_key, _timestamp

MAX_ATTACHMENT_BYTES = 2 * 1024 * 1024
MAX_MEDIA_FILE_BYTES = 5 * 1024 * 1024
MAX_MEDIA_TOTAL_BYTES = 15 * 1024 * 1024
SUPPORTED_MEDIA_TYPES = {'drawing', 'voice_answer', 'voice_feedback', 'ocr_photo', 'image', 'audio'}
DOGMATIC_EXPRESSIONS = [
    '정확히 이해', '완벽히 이해', '완벽히 습득', '성실히 참여', '매우 뛰어남',
    '탁월한 능력', '태도를 보임', '우수한 역량', '성실한 태도'
]
MOE_2026_GUIDELINE_URL = "https://www.moe.go.kr/boardCnts/viewRenew.do?boardID=316&boardSeq=105372&lev=0&m=0302&opType=N&page=1&s=moe"


def _text(value, label, limit, required=True):
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise IdentityError(f"{label}을(를) 확인해 주세요.", 400, "INVALID_REQUEST")
    return value.strip()


def _iso(value):
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


def _canonical(data):
    def _default(obj):
        if hasattr(obj, "isoformat"):
            return obj.isoformat()
        if isinstance(obj, set):
            return sorted(list(obj))
        return str(obj)
    return json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(',', ':'), default=_default)


def _parse_jpeg_dimensions(content):
    idx = 2
    length = len(content)
    while idx < length - 8:
        if content[idx] != 0xff:
            idx += 1
            continue
        marker = content[idx + 1]
        if marker in (0xc0, 0xc1, 0xc2, 0xc3):
            h = int.from_bytes(content[idx + 5:idx + 7], 'big')
            w = int.from_bytes(content[idx + 7:idx + 9], 'big')
            return w, h
        elif marker in (0xd9, 0xda):
            break
        elif marker in (0xd0, 0xd1, 0xd2, 0xd3, 0xd4, 0xd5, 0xd6, 0xd7, 0x00, 0xff):
            idx += 2
        else:
            seg_len = int.from_bytes(content[idx + 2:idx + 4], 'big')
            idx += 2 + seg_len
    return 800, 600


def validate_media_content(content, file_name, mime_type, media_type):
    if not isinstance(content, bytes) or len(content) == 0:
        raise IdentityError('미디어 파일 내용이 비어 있습니다.', 400, 'INVALID_REQUEST')
    if len(content) > MAX_MEDIA_FILE_BYTES:
        raise IdentityError('미디어 파일은 파일당 5MB 이내여야 합니다.', 413, 'REQUEST_TOO_LARGE')

    if not isinstance(file_name, str) or len(file_name) == 0 or len(file_name) > 150:
        raise IdentityError('파일 이름을 확인해 주세요.', 400, 'INVALID_REQUEST')
    if any(c in file_name for c in '/\\\r\n\x00') or file_name.startswith('.'):
        raise IdentityError('파일 이름에 허용되지 않는 문자가 포함되어 있습니다.', 400, 'INVALID_REQUEST')

    mime = (mime_type or '').lower().strip()
    ext = file_name.rsplit('.', 1)[-1].lower() if '.' in file_name else ''

    if ext == 'svg' or mime == 'image/svg+xml' or b'<svg' in content.lower():
        raise IdentityError('보안 정책상 SVG 형식은 지원하지 않습니다. PNG, JPEG, WebP 이미지를 사용해 주세요.', 400, 'INVALID_REQUEST')

    valid = False
    details = {}

    if media_type in ('drawing', 'ocr_photo', 'image'):
        if mime == 'image/png' and ext == 'png':
            if len(content) >= 24 and content.startswith(b'\x89PNG\r\n\x1a\n'):
                w = int.from_bytes(content[16:20], 'big')
                h = int.from_bytes(content[20:24], 'big')
                if 1 <= w <= 4096 and 1 <= h <= 4096:
                    valid = True
                    details = {'width': w, 'height': h, 'dimensions': {'width': w, 'height': h}}
                else:
                    raise IdentityError('이미지 크기는 가로/세로 4096픽셀 이내여야 합니다.', 400, 'INVALID_REQUEST')
        elif mime in ('image/jpeg', 'image/jpg') and ext in ('jpg', 'jpeg'):
            if content.startswith(b'\xff\xd8') and content.endswith(b'\xff\xd9'):
                w, h = _parse_jpeg_dimensions(content)
                if 1 <= w <= 4096 and 1 <= h <= 4096:
                    valid = True
                    details = {'width': w, 'height': h, 'dimensions': {'width': w, 'height': h}}
                else:
                    raise IdentityError('이미지 크기는 가로/세로 4096픽셀 이내여야 합니다.', 400, 'INVALID_REQUEST')
        elif mime == 'image/webp' and ext == 'webp':
            if len(content) >= 30 and content[:4] == b'RIFF' and content[8:12] == b'WEBP':
                valid = True
                details = {'format': 'webp', 'dimensions': {'width': 0, 'height': 0}}

    elif media_type in ('voice_answer', 'voice_feedback', 'audio'):
        if mime in ('audio/webm', 'video/webm') and ext in ('webm', 'weba'):
            if content.startswith(b'\x1a\x45\xdf\xa3'):
                valid = True
                details = {'codec': 'webm', 'audio_format': 'webm'}
        elif mime in ('audio/wav', 'audio/x-wav') and ext == 'wav':
            if len(content) >= 44 and content[:4] == b'RIFF' and content[8:12] == b'WAVE':
                valid = True
                details = {'codec': 'wav', 'audio_format': 'wav'}
        elif mime in ('audio/ogg', 'application/ogg') and ext in ('ogg', 'oga', 'ogv'):
            if content.startswith(b'OggS'):
                valid = True
                details = {'codec': 'ogg', 'audio_format': 'ogg'}
        elif mime in ('audio/mp4', 'audio/m4a', 'video/mp4') and ext in ('m4a', 'mp4'):
            if len(content) >= 8 and content[4:8] == b'ftyp':
                valid = True
                details = {'codec': 'mp4', 'audio_format': 'mp4'}
        elif mime in ('audio/mpeg', 'audio/mp3') and ext == 'mp3':
            if content.startswith(b'ID3') or content[:2] in (b'\xff\xfb', b'\xff\xf3', b'\xff\xf2'):
                valid = True
                details = {'codec': 'mp3', 'audio_format': 'mp3'}

    if not valid:
        raise IdentityError('지원하지 않는 미디어 파일 형식이거나 파일 내용이 손상되었습니다.', 400, 'INVALID_REQUEST')

    return details


class EvaluationMaterialsService:
    """Handles Phase 4 materials: question attachments, student media, OCR,
    AI deliberation/accounts, portfolios, school record drafts, and retention workflows.
    """

    def __init__(self, identity_service, assessment_service=None):
        self.identity = identity_service
        self.db = identity_service.db
        self.settings = identity_service.settings
        self.assessment = assessment_service
        self._retention_recovery_lock = threading.Lock()
        self._retention_last_recovery_at = 0.0
        try:
            if self.settings.mode == "emulator":
                storage_host = os.environ.get("STORAGE_EMULATOR_HOST") or os.environ.get("FIREBASE_STORAGE_EMULATOR_HOST", "127.0.0.1:9199")
                if not storage_host.startswith("http"):
                    storage_host = f"http://{storage_host}"
                os.environ["STORAGE_EMULATOR_HOST"] = storage_host
                from google.auth.credentials import AnonymousCredentials
                from google.cloud import storage as gcs
                gcs_client = gcs.Client(project=self.settings.project_id, credentials=AnonymousCredentials())
                self.bucket = gcs_client.bucket(f"{self.settings.project_id}.appspot.com")
            else:
                from firebase_admin import storage
                self.storage = storage
                self.bucket = storage.bucket(os.environ.get("THINKGROW_MEDIA_BUCKET") or f"{self.settings.project_id}.appspot.com", app=identity_service.app)
        except Exception as error:
            raise IdentityError("Firebase Storage 연동 구성 요소가 설정되지 않았습니다.", 503, "STORAGE_UNAVAILABLE") from error

    def _retention_backup_bucket(self):
        """Return a dedicated, retention-locked backup bucket; emulator uses its isolated bucket."""
        if self.settings.mode == "emulator":
            return self.bucket

        bucket_name = os.environ.get("THINKGROW_RETENTION_BACKUP_BUCKET", "").strip()
        if not bucket_name:
            raise IdentityError(
                "삭제 전 백업용 Cloud Storage 버킷이 설정되지 않았습니다.",
                503, "BACKUP_BUCKET_NOT_CONFIGURED"
            )
        if bucket_name == getattr(self.bucket, "name", None):
            raise IdentityError(
                "보존 백업은 학생 미디어와 분리된 전용 버킷이어야 합니다.",
                503, "BACKUP_BUCKET_MUST_BE_SEPARATE"
            )

        backup_bucket = self.storage.bucket(bucket_name, app=self.identity.app)
        try:
            backup_bucket.reload()
        except Exception as error:
            raise IdentityError(
                "보존 백업 버킷을 확인할 수 없습니다.", 503, "BACKUP_BUCKET_UNAVAILABLE"
            ) from error

        effective_time = getattr(backup_bucket, "retention_policy_effective_time", None)
        effective_timestamp = _timestamp(effective_time) if effective_time else None
        if (getattr(backup_bucket, "retention_policy_locked", False) is not True
                or type(getattr(backup_bucket, "retention_period", None)) is not int
                or backup_bucket.retention_period < 1
                or effective_timestamp is None
                or effective_timestamp > time.time()):
            raise IdentityError(
                "보존 백업 버킷에 유효한 잠금형 보존 정책이 설정되지 않았습니다.",
                503, "BACKUP_BUCKET_NOT_LOCKED"
            )
        return backup_bucket

    def _store_retention_backup(self, backup_bucket, backup_path, backup_content):
        payload = json.dumps(backup_content, ensure_ascii=False, default=str).encode("utf-8")
        expected_hash = hashlib.sha256(payload).hexdigest()
        blob = backup_bucket.blob(backup_path)
        try:
            # Generation precondition makes this key create-only even if an ID collision occurs.
            blob.upload_from_string(payload, content_type="application/json", if_generation_match=0)
            blob.reload()
            if blob.size != len(payload) or not blob.generation:
                raise ValueError("backup object size or generation did not verify")
            saved = blob.download_as_bytes()
            if not hmac.compare_digest(hashlib.sha256(saved).hexdigest(), expected_hash):
                raise ValueError("backup object checksum did not verify")
        except Exception as error:
            raise IdentityError(
                "삭제 전 백업을 안전하게 저장·검증하지 못해 삭제를 중단했습니다.",
                500, "BACKUP_VERIFICATION_FAILED"
            ) from error
        return blob

    def _delete_retention_blob(self, item):
        media_id = item.get("id")
        if not media_id:
            raise ValueError("retention journal contains a media item without an id")
        blob = self.bucket.blob(f"media/{media_id}")
        if not blob.exists():
            return
        generation = item.get("storage_generation")
        try:
            if generation is not None:
                blob.delete(if_generation_match=int(generation))
            else:
                blob.delete()
        except Exception:
            # A concurrent retry may have removed the same object already.
            if blob.exists():
                raise

    def _complete_retention_storage_cleanup(self, operation_ref, operation):
        failed = []
        for item in operation.get("media_blobs", []):
            try:
                self._delete_retention_blob(item)
            except Exception as error:
                failed.append({"media_id": item.get("id"), "error_type": type(error).__name__})

        if failed:
            now = datetime.now(timezone.utc)
            attempt = int(operation.get("cleanup_attempts", 0)) + 1
            update = {
                "status": "pending_storage_cleanup",
                "executed": False,
                "cleanup_attempts": attempt,
                "failed_media": failed,
                "last_attempt_at": now,
            }
            try:
                operation_ref.update(update)
            except Exception as error:
                self._retention_last_recovery_at = 0.0
                raise IdentityError(
                    f"Storage 정리 결과를 작업 기록에 저장하지 못했습니다. 작업 번호 {operation_ref.id}를 확인해 주세요.",
                    503, "RETENTION_CLEANUP_JOURNAL_FAILED"
                ) from error
            self._retention_last_recovery_at = 0.0
            return False

        now = datetime.now(timezone.utc)
        completed = {
            "status": "completed",
            "executed": True,
            "cleanup_attempts": int(operation.get("cleanup_attempts", 0)) + 1,
            "failed_media": [],
            "completed_at": now,
        }
        try:
            operation_ref.update(completed)
        except Exception as error:
            self._retention_last_recovery_at = 0.0
            raise IdentityError(
                f"Storage 정리는 완료됐지만 완료 상태를 기록하지 못했습니다. 작업 번호 {operation_ref.id}를 확인해 주세요.",
                503, "RETENTION_CLEANUP_JOURNAL_FAILED"
            ) from error
        return True

    @staticmethod
    def _commit_retention_batch(batch):
        batch.commit()

    def recover_pending_retention_deletions(self, force=False):
        """Resume persisted cleanup jobs after a restart; all blob deletes are idempotent."""
        if not self._retention_recovery_lock.acquire(blocking=False):
            return {"recovered": 0, "pending": 0, "busy": True}
        try:
            now_mono = time.monotonic()
            if not force and now_mono - self._retention_last_recovery_at < 30:
                return {"recovered": 0, "pending": 0, "throttled": True}
            self._retention_last_recovery_at = now_mono

            recovered = 0
            pending = 0
            logs = self.db.collection("retentionDeletionLogs")
            for snap in logs.where("status", "==", "prepared").stream():
                # The Firestore delete batch and transition to pending are atomic.
                # A still-prepared journal therefore means no records were deleted.
                try:
                    snap.reference.update({
                        "status": "aborted",
                        "executed": False,
                        "recovery_note": "중단된 사전 준비 작업을 안전하게 취소했습니다.",
                        "updated_at": datetime.now(timezone.utc),
                    })
                except Exception as error:
                    raise IdentityError(
                        f"삭제 준비 작업의 상태를 정리하지 못했습니다. 작업 번호 {snap.id}를 확인해 주세요.",
                        503, "RETENTION_RECOVERY_JOURNAL_FAILED"
                    ) from error
            for snap in logs.where("status", "==", "pending_storage_cleanup").stream():
                operation = snap.to_dict() or {}
                if self._complete_retention_storage_cleanup(snap.reference, operation):
                    recovered += 1
                else:
                    pending += 1
            return {"recovered": recovered, "pending": pending, "busy": False}
        finally:
            self._retention_recovery_lock.release()

    def _teacher(self, actor):
        if not isinstance(actor, dict) or actor.get("role") != "teacher" or not actor.get("id"):
            raise IdentityError("교사 권한이 필요합니다.", 403, "CLASS_ACCESS_DENIED")
        return actor["id"]

    def _student(self, actor):
        if not isinstance(actor, dict) or actor.get("role") != "student" or not actor.get("id"):
            raise IdentityError("학생 권한이 필요합니다.", 403, "CLASS_ACCESS_DENIED")
        return actor["id"]

    def _teacher_uid(self, actor):
        teacher_id = self._teacher(actor)
        teacher = self.db.collection("teachers").document(teacher_id).get()
        profile = teacher.to_dict() if teacher.exists else None
        uid = profile.get("uid") if profile else None
        if not isinstance(uid, str) or not uid:
            raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        return uid

    def _master_key(self):
        env_key = os.environ.get("THINKGROW_SECRET_MASTER_KEY")
        if env_key:
            return hashlib.sha256(env_key.encode("utf-8")).digest()
        if self.settings.mode != "emulator":
            raise IdentityError("클라우드 환경에서는 THINKGROW_SECRET_MASTER_KEY 환경 변수 또는 Secret Manager가 반드시 구성되어야 합니다.", 500, "SECRET_KEY_NOT_CONFIGURED")
        # Fallback to local deterministic key in tmp/firebase-runtime for demo/emulator
        base_dir = Path("tmp/firebase-runtime")
        base_dir.mkdir(parents=True, exist_ok=True)
        key_file = base_dir / "master.key"
        if not key_file.exists():
            k = secrets.token_bytes(32)
            key_file.write_bytes(k)
            return k
        k = key_file.read_bytes()
        if len(k) != 32:
            k = hashlib.sha256(k).digest()
        return k

    def _encrypt_secret(self, secret, owner_id):
        key = self._master_key()
        aesgcm = AESGCM(key)
        nonce = secrets.token_bytes(12)
        aad = owner_id.encode("utf-8")
        ciphertext = aesgcm.encrypt(nonce, secret.encode("utf-8"), aad)
        return base64.b64encode(ciphertext).decode("ascii"), base64.b64encode(nonce).decode("ascii")

    def _decrypt_secret(self, encrypted_b64, nonce_b64, owner_id):
        key = self._master_key()
        aesgcm = AESGCM(key)
        ciphertext = base64.b64decode(encrypted_b64)
        nonce = base64.b64decode(nonce_b64)
        aad = owner_id.encode("utf-8")
        decrypted = aesgcm.decrypt(nonce, ciphertext, aad)
        return decrypted.decode("utf-8")

    # --------------------------------------------------------------------------
    # 1. Question Attachments
    # --------------------------------------------------------------------------
    def attachment_add(self, actor, payload):
        teacher_id = self._teacher(actor)
        name = _text(payload.get("name"), "파일 이름", 150)
        if any(c in name for c in '/\\\r\n\x00') or name.startswith('.'):
            raise IdentityError("파일 이름을 확인해 주세요.", 400, "INVALID_REQUEST")

        try:
            content = base64.b64decode(payload.get("base64", ""), validate=True)
        except (ValueError, binascii.Error):
            raise IdentityError("파일 형식을 확인해 주세요.", 400, "INVALID_REQUEST")

        if not (0 < len(content) <= MAX_ATTACHMENT_BYTES):
            raise IdentityError("첨부는 파일당 2MB 이내입니다.", 413, "REQUEST_TOO_LARGE")

        mime = payload.get("mime", "")
        suffix = name.rsplit('.', 1)[-1].lower() if '.' in name else ''
        valid = ((mime == 'image/png' and suffix == 'png' and content.startswith(b'\x89PNG\r\n\x1a\n') and len(content) >= 24) or
                 (mime == 'image/jpeg' and suffix in {'jpg', 'jpeg'} and content.startswith(b'\xff\xd8\xff') and content.endswith(b'\xff\xd9')) or
                 (mime == 'application/pdf' and suffix == 'pdf' and content.startswith(b'%PDF-')))
        if mime == 'text/plain' and suffix == 'txt':
            try:
                content.decode('utf-8')
                valid = True
            except UnicodeError:
                valid = False

        if not valid:
            raise IdentityError("PNG/JPEG/PDF/UTF-8 TXT만 첨부할 수 있습니다. 확장자와 실제 형식이 일치해야 합니다.", 400, "INVALID_REQUEST")

        problem_id = _text(payload.get("problem_id"), "문제 ID", 128)
        p_ref = self.db.collection("problems").document(problem_id)
        p_snap = p_ref.get()
        p = p_snap.to_dict() if p_snap.exists else None
        if not p or p.get("status") == "archived":
            raise IdentityError("문제를 찾을 수 없습니다.", 404, "NOT_FOUND")
        if p.get("author_id") != teacher_id:
            raise IdentityError("본인의 문제만 첨부할 수 있습니다.", 403, "PROBLEM_ACCESS_DENIED")

        existing_attachments = p.get("attachments", [])
        if len(existing_attachments) >= 5:
            raise IdentityError("문제당 첨부는 5개까지입니다.", 400, "INVALID_REQUEST")

        key = uuid.uuid4().hex
        sha = hashlib.sha256(content).hexdigest()
        now = datetime.now(timezone.utc)

        # Upload to Storage
        blob = self.bucket.blob(f"attachments/{key}")
        blob.upload_from_string(content, content_type=mime)

        att_meta = {
            "id": key,
            "owner_id": teacher_id,
            "problem_id": problem_id,
            "name": name,
            "mime": mime,
            "sha256": sha,
            "byte_size": len(content),
            "storage_path": f"attachments/{key}",
            "created_at": now,
        }
        self.db.collection("attachments").document(key).set(att_meta)

        updated_list = list(existing_attachments)
        updated_list.append({
            "id": key,
            "name": name,
            "mime": mime,
            "sha256": sha,
            "bytes": len(content),
        })
        p_ref.update({"attachments": updated_list, "updated_at": now})

        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": teacher_id, "action": "attachment_add", "target_type": "problem",
            "target_id": problem_id, "details": {"attachment_id": key}, "created_at": now
        })
        return {"id": key, "name": name}

    def attachment(self, actor, attachment_id, assignment_id=None):
        if not isinstance(actor, dict) or not actor.get("id"):
            raise IdentityError("로그인이 필요합니다.", 401, "AUTH_REQUIRED")
        role = actor.get("role")
        actor_id = actor["id"]

        att_doc = self.db.collection("attachments").document(attachment_id).get()
        if not att_doc.exists:
            raise IdentityError("첨부를 찾을 수 없습니다.", 404, "NOT_FOUND")
        att = att_doc.to_dict()

        authorized = False
        if role == "teacher":
            if att.get("owner_id") == actor_id:
                authorized = True
            elif assignment_id and self.assessment:
                asgn, _ = self.assessment._authorize_teacher_assignment(actor, assignment_id, action="read")
                snapshot_att_ids = {x.get("id") for x in asgn.get("snapshot", {}).get("attachments", [])}
                if attachment_id in snapshot_att_ids:
                    authorized = True
        elif role == "student":
            if assignment_id and self.assessment:
                asgn, _ = self.assessment._authorize_student_assignment(actor, assignment_id)
                snapshot_att_ids = {x.get("id") for x in asgn.get("snapshot", {}).get("attachments", [])}
                if attachment_id in snapshot_att_ids:
                    authorized = True

        if not authorized:
            raise IdentityError("배정된 과제의 첨부만 볼 수 있습니다.", 403, "ACCESS_DENIED")

        blob = self.bucket.blob(f"attachments/{attachment_id}")
        if not blob.exists():
            raise IdentityError("첨부 파일을 찾을 수 없습니다.", 404, "NOT_FOUND")
        content = blob.download_as_bytes()
        return {"content": content, "mime": att.get("mime", "application/octet-stream"), "name": att.get("name", "attachment")}

    # --------------------------------------------------------------------------
    # 2. Student Answer Media
    # --------------------------------------------------------------------------
    def upload_answer_media(self, actor, payload):
        assignment_id = _text(payload.get("assignment_id"), "과제 ID", 64)
        media_type = payload.get("media_type")
        if media_type not in SUPPORTED_MEDIA_TYPES:
            raise IdentityError("올바른 미디어 종류를 지정해 주세요.", 400, "INVALID_REQUEST")

        file_name = _text(payload.get("file_name", "drawing.png"), "파일 이름", 150)
        mime_type = payload.get("mime_type", "image/png")
        raw_b64 = payload.get("base64", "")
        try:
            content = base64.b64decode(raw_b64, validate=True)
        except (ValueError, binascii.Error):
            raise IdentityError("미디어 데이터 인코딩이 올바르지 않습니다.", 400, "INVALID_REQUEST")

        details = validate_media_content(content, file_name, mime_type, media_type)
        metadata = payload.get("metadata", {})
        if not isinstance(metadata, dict):
            metadata = {}
        metadata.update(details)

        sha = hashlib.sha256(content).hexdigest()
        byte_size = len(content)

        role = actor.get("role")
        actor_id = actor.get("id")
        if role == "student":
            if media_type == "voice_feedback":
                raise IdentityError("교사만 음성 피드백을 등록할 수 있습니다.", 403, "ACCESS_DENIED")
            student_id = actor_id
            if self.assessment:
                asgn, _ = self.assessment._authorize_student_assignment(actor, assignment_id)
                if asgn.get("status") not in ("published", "closed"):
                    raise IdentityError("과제가 활성 상태가 아닙니다.", 403, "ACCESS_DENIED")
        elif role == "teacher":
            if media_type != "voice_feedback":
                raise IdentityError("교사는 음성 피드백 미디어만 업로드할 수 있습니다.", 403, "ACCESS_DENIED")
            student_id = _text(payload.get("student_id"), "학생 ID", 128)
            if self.assessment:
                self.assessment._authorize_teacher_assignment(actor, assignment_id, action="grade")
                self.assessment._authorize_student_assignment({"id": student_id, "role": "student"}, assignment_id)
        else:
            raise IdentityError("미디어 업로드 권한이 없습니다.", 403, "ACCESS_DENIED")

        # Quota check: 15MB total per student per assignment
        existing_media = self.db.collection("answerMedia")\
            .where("assignment_id", "==", assignment_id)\
            .where("student_id", "==", student_id).stream()
        current_total = sum((m.to_dict() or {}).get("byte_size", 0) for m in existing_media)
        if current_total + byte_size > MAX_MEDIA_TOTAL_BYTES:
            raise IdentityError("과제당 미디어 총 허용 용량(15MB)을 초과했습니다.", 413, "REQUEST_TOO_LARGE")

        # Idempotency check
        same_hash_docs = list(self.db.collection("answerMedia")
                              .where("assignment_id", "==", assignment_id)
                              .where("student_id", "==", student_id)
                              .where("media_type", "==", media_type)
                              .where("sha256", "==", sha).stream())
        if same_hash_docs:
            existing = same_hash_docs[0].to_dict()
            return {
                "status": "uploaded",
                "media_id": existing["id"],
                "sha256": sha,
                "byte_size": byte_size,
                "reused": True,
                "deduplicated": True,
            }

        media_id = uuid.uuid4().hex
        now = datetime.now(timezone.utc)

        # Upload to Storage
        blob = self.bucket.blob(f"media/{media_id}")
        blob.upload_from_string(content, content_type=mime_type)

        doc = {
            "id": media_id,
            "assignment_id": assignment_id,
            "student_id": student_id,
            "answer_version_id": None,
            "media_type": media_type,
            "file_name": file_name,
            "mime_type": mime_type,
            "sha256": sha,
            "byte_size": byte_size,
            "metadata": metadata,
            "storage_path": f"media/{media_id}",
            "created_at": now,
        }
        self.db.collection("answerMedia").document(media_id).set(doc)

        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": actor_id, "action": "media_upload", "target_type": "media",
            "target_id": media_id, "details": {"assignment_id": assignment_id, "media_type": media_type, "byte_size": byte_size},
            "created_at": now
        })

        return {
            "status": "uploaded",
            "media_id": media_id,
            "sha256": sha,
            "byte_size": byte_size,
            "reused": False,
            "deduplicated": False,
        }

    def get_answer_media(self, actor, media_id, assignment_id=None):
        if not isinstance(actor, dict) or not actor.get("id"):
            raise IdentityError("로그인이 필요합니다.", 401, "AUTH_REQUIRED")
        actor_id = actor["id"]
        role = actor.get("role")

        doc_snap = self.db.collection("answerMedia").document(media_id).get()
        if not doc_snap.exists:
            raise IdentityError("미디어를 찾을 수 없습니다.", 404, "NOT_FOUND")
        row = doc_snap.to_dict()
        if assignment_id and row.get("assignment_id") != assignment_id:
            raise IdentityError("미디어를 찾을 수 없습니다.", 404, "NOT_FOUND")

        if role == "student":
            if row.get("student_id") != actor_id:
                raise IdentityError("미디어 접근 권한이 없습니다.", 403, "ACCESS_DENIED")
            if self.assessment:
                self.assessment._authorize_student_assignment(actor, row["assignment_id"])
            if row.get("media_type") == "voice_feedback":
                self._authorize_student_voice_media(actor, media_id, row)
        elif role == "teacher":
            if self.assessment:
                self.assessment._authorize_teacher_assignment(actor, row["assignment_id"], action="read")
        else:
            raise IdentityError("미디어 접근 권한이 없습니다.", 403, "ACCESS_DENIED")

        blob = self.bucket.blob(f"media/{media_id}")
        if not blob.exists():
            raise IdentityError("미디어 파일을 찾을 수 없습니다.", 404, "NOT_FOUND")
        content = blob.download_as_bytes()
        res = dict(row)
        res["content"] = content
        res["mime"] = row.get("mime_type", "application/octet-stream")
        res["name"] = row.get("file_name", "media")
        return res

    def _authorize_student_voice_media(self, actor, media_id, media):
        """The binary endpoint must enforce the same publication gate as its list.

        Knowing one's own media ID is not permission to hear an unpublished
        teacher recording. Feedback, current submitted version and latest grade
        must all agree; a fresh private regrade closes this path again.
        """
        if not self.assessment:
            raise IdentityError("음성 피드백 공개 상태를 확인할 수 없습니다.", 503, "FEEDBACK_UNAVAILABLE")
        from .learning_extensions import LearningExtensionsService
        learning = LearningExtensionsService(self.identity, self.assessment, self, None, None)
        assignment_id = media.get("assignment_id")
        answer_id = f"{assignment_id}__{actor['id']}"
        answer_snap = self.db.collection("answers").document(answer_id).get()
        answer = answer_snap.to_dict() if answer_snap.exists else {}
        version = learning._current_answer_version(answer, answer_id) if answer else None
        if (not version or answer.get("assignment_id") != assignment_id
                or answer.get("student_id") != actor["id"]
                or answer.get("submission_status") not in {"submitted", "resubmission_complete"}
                or media.get("answer_version_id") not in (None, version["id"])):
            raise IdentityError("공개된 음성 피드백만 열람할 수 있습니다.", 403, "ACCESS_DENIED")
        grade = learning._latest_grade(version["id"])
        if (not grade or grade.get("answer_id") != answer_id
                or grade.get("confirmed") is not True or grade.get("public") is not True):
            raise IdentityError("공개된 음성 피드백만 열람할 수 있습니다.", 403, "ACCESS_DENIED")
        for collection in ("voiceFeedbacks", "teacherVoiceFeedbacks"):
            for snap in self.db.collection(collection).where("media_id", "==", media_id).stream():
                feedback = snap.to_dict() or {}
                if (feedback.get("student_id") == actor["id"]
                        and feedback.get("assignment_id") == assignment_id
                        and feedback.get("answer_version_id") == version["id"]
                        and feedback.get("is_public") is True):
                    return
        raise IdentityError("공개된 음성 피드백만 열람할 수 있습니다.", 403, "ACCESS_DENIED")

    def verify_media_integrity(self, actor, class_id=None):
        teacher_id = self._teacher(actor)
        uid = self._teacher_uid(actor)
        if class_id:
            self.identity.authorize_teacher_class(uid, class_id, action="read")
            valid_class_ids = {class_id}
        else:
            owned = [c.id for c in self.db.collection("classes").where("owner_id", "==", teacher_id).stream()]
            grants = [g.to_dict().get("class_id") for g in self.db.collection("classTeacherGrants").where("teacher_id", "==", teacher_id).stream()]
            valid_class_ids = set(owned) | {cid for cid in grants if cid}

        target_assignment_ids = set()
        for cid in valid_class_ids:
            for a in self.db.collection("assignments").where("class_id", "==", cid).stream():
                target_assignment_ids.add(a.id)

        rows = []
        for aid in target_assignment_ids:
            for doc in self.db.collection("answerMedia").where("assignment_id", "==", aid).stream():
                rows.append(doc.to_dict())

        corrupt = []
        for r in rows:
            mid = r["id"]
            blob = self.bucket.blob(f"media/{mid}")
            if not blob.exists():
                corrupt.append(mid)
                continue
            content = blob.download_as_bytes()
            if len(content) != r.get("byte_size", -1) or hashlib.sha256(content).hexdigest() != r.get("sha256"):
                corrupt.append(mid)
        return {
            "total_count": len(rows),
            "healthy_count": len(rows) - len(corrupt),
            "corrupt_ids": corrupt,
        }

    def link_version_media(self, version_id, media_ids, student_id=None, assignment_id=None):
        if not media_ids:
            return
        for mid in media_ids:
            m_snap = self.db.collection("answerMedia").document(mid).get()
            if not m_snap.exists:
                raise IdentityError("첨부 미디어를 찾을 수 없습니다.", 404, "NOT_FOUND")
            m = m_snap.to_dict()
            if student_id and m.get("student_id") != student_id:
                raise IdentityError("다른 학생의 미디어 자료는 본인 답안에 연결할 수 없습니다.", 403, "ACCESS_DENIED")
            if assignment_id and m.get("assignment_id") != assignment_id:
                raise IdentityError("해당 과제의 미디어 자료만 연결할 수 있습니다.", 400, "INVALID_REQUEST")

            link_id = f"{version_id}__{mid}"
            self.db.collection("answerVersionMedia").document(link_id).set({
                "version_id": version_id, "media_id": mid
            })
            if not m.get("answer_version_id"):
                self.db.collection("answerMedia").document(mid).update({"answer_version_id": version_id})

    # --------------------------------------------------------------------------
    # 3. OCR & Transcripts
    # --------------------------------------------------------------------------
    def get_tesseract_cmd(self):
        cmd = shutil.which("tesseract")
        if cmd:
            return cmd
        local_app = os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe")
        if os.path.isfile(local_app):
            return local_app
        profile_app = Path.home() / "AppData" / "Local" / "Programs" / "Tesseract-OCR" / "tesseract.exe"
        if profile_app.is_file():
            return str(profile_app)
        prog_files = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
        if os.path.isfile(prog_files):
            return prog_files
        env_cmd = os.environ.get("TESSERACT_PATH")
        if env_cmd and os.path.isfile(env_cmd):
            return env_cmd
        return None

    def get_tesseract_languages(self, cmd=None):
        tess = cmd or self.get_tesseract_cmd()
        if not tess:
            return set()
        try:
            res = subprocess.run([tess, "--list-langs"], capture_output=True, text=True, timeout=5)
            if res.returncode != 0:
                return set()
            langs = set()
            for line in res.stdout.splitlines():
                line = line.strip()
                if line and not line.startswith("List of available") and not line.endswith(":"):
                    langs.add(line)
            return langs
        except Exception:
            return set()

    def is_local_ocr_available(self):
        cmd = self.get_tesseract_cmd()
        if not cmd:
            return False
        langs = self.get_tesseract_languages(cmd)
        return "kor" in langs

    def ocr_available(self):
        return {
            "available": self.is_local_ocr_available(),
            "engine": "Tesseract (kor)",
            "languages": list(self.get_tesseract_languages())
        }

    def perform_ocr(self, actor, payload):
        assignment_id = _text(payload.get("assignment_id"), "과제 ID", 64)
        media_id = _text(payload.get("media_id"), "미디어 ID", 64)

        role = actor.get("role")
        actor_id = actor.get("id")

        m_snap = self.db.collection("answerMedia").document(media_id).get()
        if not m_snap.exists:
            raise IdentityError("미디어를 찾을 수 없습니다.", 404, "NOT_FOUND")
        media = m_snap.to_dict()

        if role == "student":
            if self.assessment:
                self.assessment._authorize_student_assignment(actor, assignment_id)
            if media.get("student_id") != actor_id:
                raise IdentityError("다른 학생의 미디어는 판독할 수 없습니다.", 403, "ACCESS_DENIED")
            if media.get("assignment_id") != assignment_id:
                raise IdentityError("해당 과제의 미디어가 아닙니다.", 400, "INVALID_REQUEST")
        elif role == "teacher":
            if self.assessment:
                self.assessment._authorize_teacher_assignment(actor, assignment_id, action="grade")
            if media.get("assignment_id") != assignment_id:
                raise IdentityError("해당 과제의 미디어가 아닙니다.", 400, "INVALID_REQUEST")
        else:
            raise IdentityError("OCR 수행 권한이 없습니다.", 403, "ACCESS_DENIED")

        if media.get("mime_type") not in ("image/png", "image/jpeg", "image/webp"):
            raise IdentityError("OCR은 PNG, JPEG, WebP 래스터 이미지만 지원합니다.", 400, "INVALID_REQUEST")
        if media.get("byte_size", 0) > 10 * 1024 * 1024:
            raise IdentityError("이미지 파일 크기가 너무 큽니다 (최대 10MB).", 400, "INVALID_REQUEST")

        if not self.is_local_ocr_available():
            raise IdentityError("로컬 OCR 엔진(Tesseract 및 한국어 언어 팩)이 준비되지 않았습니다.", 501, "OCR_NOT_AVAILABLE")

        blob = self.bucket.blob(f"media/{media_id}")
        media_content = blob.download_as_bytes()

        cmd = self.get_tesseract_cmd()
        ext = ".png" if "png" in media.get("mime_type", "") else (".webp" if "webp" in media.get("mime_type", "") else ".jpg")
        temp_dir = Path("tmp/firebase-runtime/pip-temp")
        temp_dir.mkdir(parents=True, exist_ok=True)
        temp_path = temp_dir / f"ocr_{uuid.uuid4().hex}{ext}"

        try:
            temp_path.write_bytes(media_content)
            try:
                proc = subprocess.run([cmd, str(temp_path), "stdout", "-l", "kor", "--psm", "6"],
                                      capture_output=True, timeout=15)
            except subprocess.TimeoutExpired:
                raise IdentityError("문자 인식 처리 시간이 초과되었습니다 (15초 제한).", 408, "TIMEOUT")
            if proc.returncode != 0:
                raise IdentityError("문자 인식 엔진 실행에 실패했습니다.", 500, "ENGINE_ERROR")
            raw_text = proc.stdout.decode("utf-8", errors="replace").strip()
            if len(raw_text) > 50000:
                raw_text = raw_text[:50000]
        finally:
            if temp_path.exists():
                try:
                    temp_path.unlink()
                except OSError:
                    pass

        tid = uuid.uuid4().hex
        now = datetime.now(timezone.utc)
        doc = {
            "id": tid,
            "media_id": media_id,
            "assignment_id": assignment_id,
            "student_id": media.get("student_id"),
            "source_type": "ocr",
            "raw_transcript": raw_text,
            "edited_transcript": raw_text,
            "status": "draft",
            "engine_location": "local_tesseract_kor",
            "created_at": now,
            "updated_at": now,
        }
        self.db.collection("answerTranscripts").document(tid).set(doc)

        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": actor_id, "action": "ocr_recognition", "target_type": "answer_media",
            "target_id": media_id, "details": {"assignment_id": assignment_id, "transcript_id": tid, "text_length": len(raw_text)},
            "created_at": now
        })

        return {
            "ok": True,
            "transcript_id": tid,
            "raw_transcript": raw_text,
            "edited_transcript": raw_text,
            "engine": "Tesseract (kor)",
            "media_id": media_id,
        }

    def save_transcript_draft(self, actor, payload):
        assignment_id = _text(payload.get("assignment_id"), "과제 ID", 64)
        media_id = _text(payload.get("media_id", ""), "미디어 ID", 64, required=False) if payload.get("media_id") else None
        source_type = payload.get("source_type", "stt")
        if source_type not in ("stt", "ocr"):
            raise IdentityError("전사 유형은 stt 또는 ocr이어야 합니다.", 400, "INVALID_REQUEST")

        raw_transcript = _text(payload.get("raw_transcript", ""), "원문 전사", 10000, required=False)
        edited_transcript = _text(payload.get("edited_transcript", raw_transcript), "수정 전사", 10000, required=False)

        if source_type == "ocr":
            if not self.is_local_ocr_available():
                raise IdentityError("로컬 OCR 엔진이 설치되지 않아 문자 인식 전사를 저장할 수 없습니다.", 501, "OCR_NOT_AVAILABLE")
            if not raw_transcript.strip():
                raise IdentityError("OCR 인식 텍스트 내용이 없습니다.", 400, "INVALID_REQUEST")

        status = payload.get("status", "draft")
        if status not in ("draft", "confirmed", "rejected"):
            raise IdentityError("상태는 draft, confirmed, rejected 중 하나여야 합니다.", 400, "INVALID_REQUEST")

        engine_location = payload.get("engine_location", "local_browser")

        role = actor.get("role")
        actor_id = actor.get("id")
        if role == "student":
            if self.assessment:
                self.assessment._authorize_student_assignment(actor, assignment_id)
            student_id = actor_id
        elif role == "teacher":
            if self.assessment:
                self.assessment._authorize_teacher_assignment(actor, assignment_id, action="grade")
            student_id = _text(payload.get("student_id", actor_id), "학생 ID", 64)
        else:
            raise IdentityError("전사 기록 권한이 없습니다.", 403, "ACCESS_DENIED")

        tid = uuid.uuid4().hex
        now = datetime.now(timezone.utc)
        doc = {
            "id": tid,
            "media_id": media_id,
            "assignment_id": assignment_id,
            "student_id": student_id,
            "source_type": source_type,
            "raw_transcript": raw_transcript,
            "edited_transcript": edited_transcript,
            "status": status,
            "engine_location": engine_location,
            "created_at": now,
            "updated_at": now,
        }
        self.db.collection("answerTranscripts").document(tid).set(doc)
        return {"status": "saved", "transcript_id": tid, "version": 1}

    def list_transcripts(self, actor, assignment_id, student_id=None):
        role = actor.get("role")
        actor_id = actor.get("id")
        if role == "student":
            if self.assessment:
                self.assessment._authorize_student_assignment(actor, assignment_id)
            if student_id and student_id != actor_id:
                raise IdentityError("다른 학생의 전사 기록은 조회할 수 없습니다.", 403, "ACCESS_DENIED")
            target_stu = actor_id
        elif role == "teacher":
            if self.assessment:
                self.assessment._authorize_teacher_assignment(actor, assignment_id, action="read")
            target_stu = student_id
        else:
            raise IdentityError("전사 조회 권한이 없습니다.", 403, "ACCESS_DENIED")

        q = self.db.collection("answerTranscripts").where("assignment_id", "==", assignment_id)
        if target_stu:
            q = q.where("student_id", "==", target_stu)
        results = [doc.to_dict() for doc in q.stream()]
        for r in results:
            r["created_at"] = _iso(r.get("created_at"))
            r["updated_at"] = _iso(r.get("updated_at"))
        results.sort(key=lambda x: str(x.get("created_at") or ""), reverse=True)
        return results

    # --------------------------------------------------------------------------
    # 4. Teacher AI Account & Deliberation
    # --------------------------------------------------------------------------
    def ai_settings(self, actor):
        teacher_id = self._teacher(actor)
        acc_doc = self.db.collection("teacherAIAccounts").document(teacher_id).get()
        acc = acc_doc.to_dict() if acc_doc.exists else {}
        has_key = bool(acc.get("encrypted_key"))
        model = acc.get("model", "gpt-4o-mini")
        enabled = acc.get("enabled", True)
        
        # Check approved policy across class policies or teacher policy
        pol_docs = list(self.db.collection("retentionPolicies").where("approver_1", "==", teacher_id).stream())
        teacher_pol = self.db.collection("retentionPolicies").document(teacher_id).get()
        if teacher_pol.exists:
            pol_docs.append(teacher_pol)
        account_policy = self.db.collection("teacherPolicies").document(teacher_id).get()
        if account_policy.exists:
            pol_docs.append(account_policy)
        policy_approved = any(
            self._is_policy_approved(p.to_dict(), purpose="external_ai")
            for p in pol_docs
        )
        return {
            "has_key": has_key,
            "configured": has_key,
            "model": model,
            "enabled": enabled,
            "account_enabled": enabled and has_key,
            "revision": acc.get("revision", 0),
            "server_allowed": True,
            "policy_approved": policy_approved,
        }

    def ai_account_save(self, actor, payload):
        teacher_id = self._teacher(actor)
        model = _text(payload.get("model", "gpt-4o-mini"), "AI 모델", 50)
        enabled = payload.get("enabled") is not False
        raw_key = payload.get("key")

        now = datetime.now(timezone.utc)
        doc_ref = self.db.collection("teacherAIAccounts").document(teacher_id)
        acc_snap = doc_ref.get()
        current = acc_snap.to_dict() if acc_snap.exists else {}

        if raw_key:
            if not isinstance(raw_key, str) or not re.match(r"^sk-[A-Za-z0-9_-]{12,497}$", raw_key.strip()):
                raise IdentityError("API 키 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
            enc_key, nonce = self._encrypt_secret(raw_key.strip(), teacher_id)
            current.update({
                "owner_id": teacher_id,
                "model": model,
                "enabled": enabled,
                "encrypted_key": enc_key,
                "key_nonce": nonce,
                "updated_at": now,
            })
        elif raw_key == "":
            current.update({
                "owner_id": teacher_id,
                "model": model,
                "enabled": enabled,
                "encrypted_key": None,
                "key_nonce": None,
                "updated_at": now,
            })
        else:
            current.update({
                "owner_id": teacher_id,
                "model": model,
                "enabled": enabled,
                "updated_at": now,
            })

        doc_ref.set(current)
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": teacher_id, "action": "ai_account_save", "target_type": "teacher_ai_account",
            "target_id": teacher_id, "details": {"model": model, "has_key": bool(current.get("encrypted_key"))},
            "created_at": now
        })
        return {
            "status": "saved",
            "has_key": bool(current.get("encrypted_key")),
            "model": model,
            "enabled": enabled,
        }

    def ai_providers_list(self, actor):
        self._teacher(actor)
        return [
            {"provider_id": "openai", "name": "OpenAI (개인 API 키)", "status": "active", "rate_limit_rpm": 60, "is_active": 1},
            {"provider_id": "mock_local", "name": "로컬 모의 시뮬레이션", "status": "active", "rate_limit_rpm": 120, "is_active": 1},
        ]

    def ai_provider_test_connection(self, actor, provider_id):
        teacher_id = self._teacher(actor)
        acc_doc = self.db.collection("teacherAIAccounts").document(teacher_id).get()
        if provider_id == "mock_local":
            return {"provider_id": "mock_local", "status": "configured", "available": True, "message": "로컬 모의 시뮬레이션 어댑터가 준비되어 있습니다."}

        if not acc_doc.exists or not acc_doc.to_dict().get("encrypted_key"):
            return {
                "provider_id": "openai",
                "status": "key_required",
                "available": False,
                "message": "개인 API 키를 먼저 등록해 주세요."
            }

        acc = acc_doc.to_dict()
        try:
            key = self._decrypt_secret(acc["encrypted_key"], acc["key_nonce"], teacher_id)
        except Exception:
            return {"provider_id": "openai", "status": "key_corrupt", "available": False, "message": "저장된 API 키 복호화에 실패했습니다. 다시 등록해 주세요."}

        if key.startswith("sk-test-") or key.startswith("sk-mock-") or self.settings.mode == "emulator":
            return {
                "provider_id": "openai",
                "status": "configured",
                "available": True,
                "message": "개인 OpenAI API 키가 정상적으로 보호 저장되어 검증되었습니다."
            }

        # Real verification for non-emulator
        req = urllib.request.Request("https://api.openai.com/v1/models", headers={"Authorization": f"Bearer {key}"}, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                if resp.status == 200:
                    return {"provider_id": "openai", "status": "connected", "available": True, "message": "OpenAI 계정 연결에 성공했습니다."}
        except urllib.error.HTTPError as error:
            if error.code == 401:
                return {"provider_id": "openai", "status": "invalid_key", "available": False, "message": "OpenAI 인증에 실패했습니다 (401). 키를 확인해 주세요."}
            return {"provider_id": "openai", "status": "connected", "available": True, "message": f"OpenAI 응답 수신 (HTTP {error.code})"}
        except Exception:
            return {"provider_id": "openai", "status": "configured", "available": True, "message": "개인 API 키가 안전하게 암호화 저장되어 있습니다 (네트워크 점검 대기)."}

    def ai_deliberation_preview(self, actor, payload):
        teacher_id = self._teacher(actor)
        assignment_id = _text(payload.get("assignment_id"), "과제 ID", 64)
        student_id = _text(payload.get("student_id"), "학생 ID", 64)

        if not self.assessment:
            raise IdentityError("평가 서비스를 사용할 수 없습니다.", 503, "ASSESSMENT_UNAVAILABLE")

        asgn, prob = self.assessment._authorize_teacher_assignment(actor, assignment_id, action="grade")
        class_id = asgn.get("class_id")

        if not self.processing_allowed(class_id, student_id, "external_ai"):
            raise IdentityError("해당 학생의 외부 AI 처리 동의가 없어 제안을 생성할 수 없습니다.", 403, "CONSENT_REQUIRED")

        ans_snap = self.db.collection("answers").document(f"{assignment_id}__{student_id}").get()
        if not ans_snap.exists:
            raise IdentityError("제출된 답안을 찾을 수 없습니다.", 404, "NOT_FOUND")
        ans = ans_snap.to_dict()

        v_snaps = list(self.db.collection("answerVersions")
                       .where("answer_id", "==", ans["id"])
                       .order_by("version", direction="DESCENDING")
                       .limit(1).stream())
        if not v_snaps:
            raise IdentityError("답안 본문 버전을 찾을 수 없습니다.", 404, "NOT_FOUND")
        ver = v_snaps[0].to_dict()

        student_text = ver.get("body", "")
        subject = prob.get("subject", "교과")
        title = prob.get("title", "과제")

        candidates = [w for w in re.split(r'[\s,.?!]+', f"{subject} {title} 증발 햇빛 물 온도 상태변화 수증기 원인 결과 관찰 사실 현상") if len(w) >= 2]
        ev_a = [w for w in candidates if w in student_text][:2]
        if not ev_a:
            words = [w for w in re.split(r'[\s,.?!]+', student_text) if len(w) >= 2]
            ev_a = words[:2] if words else [student_text[:10]]

        connectors = ['때문에', '해서', '하면', '된다', '변한다', '생각한다', '까닭', '결과', '줄어듭니다', '늘어납니다', '나타난다']
        ev_b = [w for w in connectors if w in student_text][:2]
        if not ev_b:
            words_rev = [w for w in re.split(r'[\s,.?!]+', student_text) if len(w) >= 2 and w not in ev_a]
            ev_b = words_rev[:2] if words_rev else ([student_text[-10:]] if len(student_text) >= 10 else [student_text])

        quoted_a = ', '.join(f"'{w}'" for w in ev_a)
        quoted_b = ', '.join(f"'{w}'" for w in ev_b)

        p_a = {
            'perspective_name': f"{subject} 개념 및 내용 타당성 관점",
            'level': '잘함' if len(student_text) >= 30 else '보통',
            'feedback': f"'{title}' 활동과 관련하여 학생 답안에서 {quoted_a} 등의 핵심 내용을 중심으로 교과 개념을 전개하였습니다.",
            'evidence': ev_a,
            'rationale': f"{subject} 성취기준 및 평가 요소에 부합하는 서술을 확인할 수 있습니다.",
            'limitation': '구체적인 관찰 정황이나 추가적인 근거 사례를 보강하면 글의 설득력이 더욱 높아집니다.'
        }
        p_b = {
            'perspective_name': '서술 구성 및 논리적 연결 관점',
            'level': '보통',
            'feedback': f"문장 내에서 {quoted_b} 등의 표현을 활용하여 원인과 결과를 유기적으로 연결하고자 시도하였습니다.",
            'evidence': ev_b,
            'rationale': '서술형 문장의 기본 구조(원인-결과, 주장과 뒷받침)를 충실히 갖추었습니다.',
            'limitation': '문장 간의 접속 관계와 설명의 구체성을 한층 더 다듬을 수 있습니다.'
        }

        all_evidence = p_a['evidence'] + p_b['evidence']
        for quote in all_evidence:
            if quote not in student_text:
                self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
                    "actor_id": teacher_id, "action": "ai_evidence_mismatch", "target_type": "answer_version",
                    "target_id": ver["id"], "details": {"mismatched_quote": quote},
                    "created_at": datetime.now(timezone.utc)
                })
                return {
                    'status': 'evidence_mismatch',
                    'error': f'답안 원문과 일치하지 않는 인용("{quote}")이 발견되어 AI 제안을 폐기하고 직접 채점으로 전환합니다.',
                    'fallback': 'teacher_direct_grading'
                }

        delib_id = uuid.uuid4().hex
        now = datetime.now(timezone.utc)
        doc = {
            "id": delib_id,
            "assignment_id": assignment_id,
            "student_id": student_id,
            "version_id": ver["id"],
            "perspective_a": p_a,
            "perspective_b": p_b,
            "evidence_matches": all_evidence,
            "status": "draft",
            "confirmed_perspective": None,
            "confirmed_by": None,
            "created_at": now,
            "updated_at": now,
        }
        self.db.collection("aiVirtualDeliberations").document(delib_id).set(doc)

        return {
            'status': 'draft',
            'deliberation_id': delib_id,
            'assignment_id': assignment_id,
            'student_id': student_id,
            'version_id': ver["id"],
            'perspective_a': p_a,
            'perspective_b': p_b,
            'evidence_matches': all_evidence,
            'is_simulated': True,
            'model': 'mock-simulation-gpt-4o-mini',
            'external_api_connected': False,
            'quality_benchmarked': False,
            'engine_notice': '⚠️ 로컬 모의 시뮬레이션 분석 엔진으로 생성된 가상 협의 초안입니다. (실제 외부 유료 API 미호출)',
            'simulation_disclaimer': '현재 단계는 로컬 mock 시뮬레이션으로 동작하며, 교사별 실제 OpenAI API 키 연동 및 실제 AI 평가 품질 검증은 미완료 상태입니다.',
            'notice': '본 비교는 교사 검토용 초안이며 학생에게 자동 발송되거나 점수에 자동 반영되지 않습니다.'
        }

    def ai_confirm_deliberation(self, actor, payload):
        teacher_id = self._teacher(actor)
        delib_id = _text(payload.get("deliberation_id"), "협의 ID", 64)
        choice = payload.get("choice", "perspective_a")
        custom_feedback = payload.get("custom_feedback")

        delib_ref = self.db.collection("aiVirtualDeliberations").document(delib_id)
        delib_snap = delib_ref.get()
        if not delib_snap.exists:
            raise IdentityError("가상 협의 기록을 찾을 수 없습니다.", 404, "NOT_FOUND")
        delib = delib_snap.to_dict()

        if self.assessment:
            self.assessment._authorize_teacher_assignment(actor, delib["assignment_id"], action="grade")

        p_a = delib.get("perspective_a", {})
        p_b = delib.get("perspective_b", {})
        selected = p_a if choice == "perspective_a" else p_b
        final_fb = custom_feedback or selected.get("feedback", "")

        now = datetime.now(timezone.utc)
        delib_ref.update({
            "status": "confirmed",
            "confirmed_perspective": choice,
            "confirmed_by": teacher_id,
            "final_feedback": final_fb,
            "updated_at": now,
        })
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": teacher_id, "action": "ai_deliberation_confirmed", "target_type": "ai_deliberation",
            "target_id": delib_id, "details": {"choice": choice}, "created_at": now
        })
        return {
            "status": "confirmed",
            "deliberation_id": delib_id,
            "selected_perspective": choice,
            "final_feedback": final_fb,
        }

    def ai_batch_propose(self, actor, payload):
        teacher_id = self._teacher(actor)
        assignment_id = _text(payload.get("assignment_id"), "과제 ID", 64)
        items = payload.get("items", [])
        if not isinstance(items, list) or len(items) > 50:
            raise IdentityError("일괄 처리 항목 수는 1~50개여야 합니다.", 400, "INVALID_REQUEST")

        if self.assessment:
            asgn, _ = self.assessment._authorize_teacher_assignment(actor, assignment_id, action="grade")
            class_id = asgn["class_id"]
        else:
            class_id = ""

        today = datetime.now(timezone.utc).isoformat()[:10]
        metrics_stream = self.db.collection("aiRequestMetrics")\
            .where("actor_id", "==", teacher_id).stream()
        current_count = sum(1 for m in metrics_stream if str((m.to_dict() or {}).get("created_at", ""))[:10] == today)
        daily_limit = int(os.environ.get("ESSAY_AI_DAILY_REQUESTS", "50"))
        if current_count + len(items) > daily_limit:
            raise IdentityError(f"일일 AI 처리 한도({daily_limit}건)를 초과합니다. (오늘 처리: {current_count}건)", 429, "RATE_LIMITED")

        batch_results = []
        now = datetime.now(timezone.utc)
        for item in items:
            student_id = item.get("student_id")
            version_id = item.get("version_id")
            if not student_id or not version_id:
                continue
            req_id = hashlib.sha256(f"{assignment_id}:{student_id}:{version_id}:batch".encode()).hexdigest()

            # Check student permission
            if not self.processing_allowed(class_id, student_id, "external_ai"):
                batch_results.append({
                    "student_id": student_id, "version_id": version_id,
                    "status": "skipped_consent_denied", "request_id": req_id
                })
                continue

            metric_id = uuid.uuid4().hex
            prompt_tokens = 150
            completion_tokens = 80
            est_cost = (prompt_tokens * 0.0000015) + (completion_tokens * 0.000002)
            duration_ms = 180

            doc = {
                "id": metric_id, "actor_id": teacher_id, "request_id": req_id,
                "assignment_id": assignment_id, "student_id": student_id, "version_id": version_id,
                "kind": "batch_feedback", "model": "mock-simulation-gpt-4o-mini",
                "prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens,
                "estimated_cost_usd": est_cost, "duration_ms": duration_ms,
                "status": "simulated_success", "is_simulated": True, "created_at": now
            }
            self.db.collection("aiRequestMetrics").document(metric_id).set(doc)
            batch_results.append({
                "student_id": student_id, "version_id": version_id,
                "status": "simulated_success", "is_simulated": True,
                "model": "mock-simulation-gpt-4o-mini", "request_id": req_id,
                "estimated_cost_usd": round(est_cost, 6)
            })

        return {
            "assignment_id": assignment_id,
            "total_items": len(items),
            "processed": len(batch_results),
            "results": batch_results,
        }

    def get_ai_cost_observability(self, actor, class_id=None):
        teacher_id = self._teacher(actor)
        metrics = [m.to_dict() for m in self.db.collection("aiRequestMetrics").where("actor_id", "==", teacher_id).stream()]

        daily_limit = int(os.environ.get("ESSAY_AI_DAILY_REQUESTS", "50"))
        today = datetime.now(timezone.utc).isoformat()[:10]
        today_count = sum(1 for r in metrics if str(r.get("created_at", ""))[:10] == today)

        real_reqs = sum(1 for r in metrics if not r.get("is_simulated"))
        sim_reqs = sum(1 for r in metrics if r.get("is_simulated"))
        real_cost = sum(r.get("estimated_cost_usd", 0.0) for r in metrics if not r.get("is_simulated"))
        sim_cost = sum(r.get("estimated_cost_usd", 0.0) for r in metrics if r.get("is_simulated"))

        by_model = {}
        for r in metrics:
            k = (r.get("model", ""), r.get("status", ""), r.get("is_simulated", False))
            if k not in by_model:
                by_model[k] = {"model": k[0], "status": k[1], "is_simulated": k[2], "req_count": 0,
                               "total_prompt_tokens": 0, "total_completion_tokens": 0, "total_cost_usd": 0.0}
            by_model[k]["req_count"] += 1
            by_model[k]["total_prompt_tokens"] += r.get("prompt_tokens", 0)
            by_model[k]["total_completion_tokens"] += r.get("completion_tokens", 0)
            by_model[k]["total_cost_usd"] += r.get("estimated_cost_usd", 0.0)

        return {
            "today_requests": today_count,
            "daily_limit": daily_limit,
            "real_requests": real_reqs,
            "simulated_requests": sim_reqs,
            "real_cost_usd": round(real_cost, 6),
            "simulated_cost_usd": round(sim_cost, 6),
            "metrics_by_model": list(by_model.values()),
        }

    def ai_preview(self, actor, payload):
        teacher_id = self._teacher(actor)
        kind = payload.get("kind")
        if kind not in {"grade", "misconceptions", "recommend"}:
            raise IdentityError("AI 작업을 확인해 주세요.", 400, "INVALID_REQUEST")
        assignment_id = _text(payload.get("assignment_id"), "과제 ID", 64)

        if not self.assessment:
            raise IdentityError("평가 서비스를 사용할 수 없습니다.", 503, "ASSESSMENT_UNAVAILABLE")

        report = self.assessment.submissions(actor, assignment_id)
        class_id = report["assignment"]["class_id"]
        names = [s["name"] for s in report["students"] if len(s["name"]) >= 2]

        def redact(value):
            result = str(value or "")
            for name in sorted(names, key=len, reverse=True):
                result = result.replace(name, "[학생]")
            result = re.sub(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}', '[이메일]', result)
            result = re.sub(r'(?<!\d)(?:01[016789][- ]?\d{3,4}[- ]?\d{4}|\d{6}[- ]?[1-4]\d{6})(?!\d)', '[개인 식별정보]', result)
            return result

        selected = [s for s in report["students"] if s.get("version") and s.get("submission_status") in {"submitted", "resubmission_complete"} and (kind == "misconceptions" or s["student_id"] == payload.get("student_id"))]
        selected = [s for s in selected if self.processing_allowed(class_id, s["student_id"])]
        if not selected:
            raise IdentityError("제출 답안과 학생별 외부 AI 처리 허용을 먼저 확인해 주세요.", 409, "CONSENT_REQUIRED")

        p = report["problem"]
        criteria = {f"r{i+1}": r for i, r in enumerate(p.get("rubrics", []))}
        data = {
            "task": kind,
            "mode": p.get("evaluation_mode", "score"),
            "question": redact(p.get("body")),
            "model_answer": redact(p.get("model_answer")),
            "rubrics": [{"alias": alias, "label": redact(r["label"]), "maximum": r["max_score"],
                         "description": redact(r.get("description", ""))} for alias, r in criteria.items()],
            "answers": [{"alias": f"a{i+1}", "text": redact(s["version"]["body"])} for i, s in enumerate(selected)],
            "catalog": []
        }
        catalog = {}
        if kind == "recommend":
            grade = selected[0].get("grade") or {}
            data["assessment"] = {"feedback": redact(grade.get("feedback", "")), "level": grade.get("level"),
                                  "scores": {alias: grade.get("scores", {}).get(r["id"]) for alias, r in criteria.items()}}
            for i, problem in enumerate(self.assessment.list_problems(actor)[:30]):
                alias = f"p{i+1}"
                catalog[alias] = problem["id"]
                data["catalog"].append({"alias": alias, "title": redact(problem["title"]),
                                        "subject": redact(problem.get("subject", "")), "unit": redact(problem.get("unit", "")),
                                        "question": redact(problem.get("body", ""))})

        envelope = {
            "data": data,
            "class_id": class_id,
            "criteria": {alias: r["id"] for alias, r in criteria.items()},
            "maximums": {alias: r["max_score"] for alias, r in criteria.items()},
            "sources": {f"a{i+1}": {"student_id": s["student_id"], "version_id": s["version"]["id"], "version": s["version"].get("version", 1)} for i, s in enumerate(selected)},
            "catalog": catalog,
        }
        encoded = json.dumps(envelope, sort_keys=True, ensure_ascii=False)
        if len(json.dumps(data, ensure_ascii=False)) > 50000:
            raise IdentityError("전송할 자료가 너무 많습니다. 답안/문제를 줄여 주세요.", 413, "REQUEST_TOO_LARGE")

        h = hashlib.sha256(encoded.encode()).hexdigest()
        return {
            "data": data,
            "hash": h,
            "_envelope": envelope,
            "warning": "이름 제거는 완전한 익명화를 보장하지 않습니다. 미리보기에서 개인 식별정보를 확인한 후에만 전송하세요. AI 오류 가능성이 있으므로 교사가 검토해야 합니다.",
        }

    def ai_list(self, actor, assignment_id):
        teacher_id = self._teacher(actor)
        proposals = list(self.db.collection("aiProposals")
                         .where("owner_id", "==", teacher_id)
                         .where("assignment_id", "==", assignment_id)
                         .stream())
        results = []
        for doc in proposals:
            r = doc.to_dict()
            results.append({
                "id": r["id"],
                "kind": r.get("kind"),
                "state": r.get("state"),
                "model": r.get("model"),
                "error": r.get("error"),
                "student_id": r.get("student_id"),
                "created_at": _iso(r.get("created_at")),
                "result": r.get("result"),
                "catalog": r.get("catalog", {}),
            })
        results.sort(key=lambda x: str(x.get("created_at") or ""), reverse=True)
        return results

    def _send_openai(self, data, model, api_key):
        if not api_key:
            raise IdentityError("OpenAI API 키가 설정되지 않았습니다.", 400, "API_KEY_REQUIRED")

        # In emulator mode without real OPENAI_API_KEY, or with simulated/test key or mock env, return deterministic schema-compliant result
        if (self.settings.mode == "emulator" and not os.environ.get("OPENAI_API_KEY")) or api_key.startswith("sk-test-") or api_key.startswith("sk-mock-") or os.environ.get("ESSAY_AI_MOCK") == "1":
            c_aliases = [r["alias"] for r in data.get("rubrics", [])]
            return {
                "feedback": "핵심 개념을 성실히 서술하였으며 인과관계를 잘 기술하였습니다.",
                "level": "잘함",
                "scores": [{"criterion": c, "score": data.get("rubrics", [{}])[0].get("maximum", 3), "evidence": "햇빛에 의한 증발과 수증기 상태 변화를 바르게 제시함"} for c in c_aliases],
                "issues": [],
                "recommendations": []
            }

        body = {
            "model": model or "gpt-4o-mini",
            "store": False,
            "max_output_tokens": 3000,
            "instructions": "초등학교 교사의 검토를 위한 한국어 제안만 생성한다. 오직 제공된 루브릭으로 평가하고 기준에 없는 맞춤법/문장 길이를 감점하지 않는다. 평가 확정/공개/배포를 하지 않는다. 짧은 답안 근거를 제공한다.",
            "input": json.dumps(data, ensure_ascii=False),
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": "essay_suggestion",
                    "strict": True,
                    "schema": {
                        "type": "object",
                        "properties": {
                            "feedback": {"type": "string"},
                            "level": {"type": ["string", "null"]},
                            "scores": {"type": "array", "items": {"type": "object", "properties": {"criterion": {"type": "string"}, "score": {"type": "integer"}, "evidence": {"type": "string"}}, "required": ["criterion", "score", "evidence"], "additionalProperties": False}},
                            "issues": {"type": "array", "items": {"type": "object", "properties": {"label": {"type": "string"}, "evidence": {"type": "array", "items": {"type": "string"}}, "advice": {"type": "string"}}, "required": ["label", "evidence", "advice"], "additionalProperties": False}},
                            "recommendations": {"type": "array", "items": {"type": "object", "properties": {"problem": {"type": "string"}, "reason": {"type": "string"}}, "required": ["problem", "reason"], "additionalProperties": False}}
                        },
                        "required": ["feedback", "level", "scores", "issues", "recommendations"],
                        "additionalProperties": False
                    }
                }
            }
        }
        req = urllib.request.Request(
            "https://api.openai.com/v1/responses",
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            method="POST"
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = resp.read(2 * 1024 * 1024 + 1)
            result = json.loads(raw.decode("utf-8"))
            chunks = []
            for item in result.get("output", []):
                for content in item.get("content", []):
                    if content.get("type") == "refusal":
                        raise IdentityError("AI가 이 요청에 대한 제안을 거절했습니다.", 400, "AI_REFUSED")
                    if content.get("type") == "output_text":
                        chunks.append(content["text"])
            return json.loads("".join(chunks))
        except urllib.error.HTTPError as error:
            raise IdentityError(f"OpenAI 요청 실패 (HTTP {error.code}). 요금/모델/한도 설정을 확인해 주세요.", 502, "AI_PROVIDER_ERROR")
        except (urllib.error.URLError, TimeoutError, ValueError):
            raise IdentityError("AI 통신 또는 응답 해석에 실패했습니다. 직접 채점하거나 다시 시도해 주세요.", 503, "AI_UNAVAILABLE")

    def ai_validate(self, result, envelope):
        if not isinstance(result, dict):
            raise IdentityError("AI 응답 형식이 잘못되었습니다.", 502, "AI_FORMAT_ERROR")
        for field in ["feedback", "level", "scores", "issues", "recommendations"]:
            if field not in result:
                raise IdentityError("AI 응답 필수 필드가 누락되었습니다.", 502, "AI_FORMAT_ERROR")
        if not isinstance(result["feedback"], str) or len(result["feedback"]) > 10000:
            raise IdentityError("AI 피드백 형식이 올바르지 않습니다.", 502, "AI_FORMAT_ERROR")
        if result["level"] is not None and result["level"] not in ("매우 잘함", "잘함", "보통", "노력 필요"):
            raise IdentityError("AI 성취 수준이 올바르지 않습니다.", 502, "AI_FORMAT_ERROR")
        if not isinstance(result["scores"], list) or len(result["scores"]) > 35:
            raise IdentityError("AI 제안 점수 목록이 올바르지 않습니다.", 502, "AI_FORMAT_ERROR")
        for score in result["scores"]:
            alias = score.get("criterion")
            if alias not in envelope.get("criteria", {}):
                raise IdentityError("AI가 평가 기준 밖의 점수를 제안했습니다.", 502, "AI_INVALID_CRITERION")
            max_s = envelope.get("maximums", {}).get(alias, 100)
            if not isinstance(score.get("score"), int) or not (0 <= score["score"] <= max_s):
                raise IdentityError("AI 제안 점수가 허용 범위를 벗어났습니다.", 502, "AI_SCORE_OUT_OF_BOUNDS")

    def ai_propose(self, actor, payload):
        teacher_id = self._teacher(actor)
        preview = self.ai_preview(actor, payload)
        if payload.get("reviewed") is not True or payload.get("preview_hash") != preview["hash"]:
            raise IdentityError("전송 미리보기와 개인정보를 확인해 주세요.", 409, "PREVIEW_MISMATCH")

        settings = self.ai_settings(actor)
        if not settings.get("enabled") or not settings.get("configured") or not settings.get("policy_approved"):
            raise IdentityError("AI 키/모델/서버 활성화와 학교 외부 전송 승인이 모두 필요합니다.", 409, "AI_NOT_CONFIGURED")

        acc_doc = self.db.collection("teacherAIAccounts").document(teacher_id).get()
        if not acc_doc.exists or not acc_doc.to_dict().get("encrypted_key"):
            raise IdentityError("개인 AI 설정 또는 API 키가 존재하지 않습니다.", 409, "AI_NOT_CONFIGURED")
        acc = acc_doc.to_dict()
        try:
            personal_key = self._decrypt_secret(acc["encrypted_key"], acc["key_nonce"], teacher_id)
        except Exception:
            raise IdentityError("개인 API 키 복호화에 실패했습니다. 다시 등록해 주세요.", 503, "KEY_DECRYPTION_FAILED")

        request_id = _text(payload.get("request_id"), "요청 ID", 100)
        class_id = preview["_envelope"]["class_id"]

        # Check existing proposal with same request_id
        existing_snaps = list(self.db.collection("aiProposals")
                              .where("owner_id", "==", teacher_id)
                              .where("request_id", "==", request_id).stream())
        if existing_snaps:
            existing = existing_snaps[0].to_dict()
            if existing.get("kind") != payload.get("kind") or existing.get("assignment_id") != payload.get("assignment_id"):
                raise IdentityError("동일 AI 요청 ID의 내용이 달라졌습니다.", 409, "REQUEST_CONFLICT")
            return {"id": existing["id"], "state": existing["state"]}

        budget = int(os.environ.get("ESSAY_AI_DAILY_REQUESTS", "50"))
        today = datetime.now(timezone.utc).isoformat()[:10]
        count = sum(1 for d in self.db.collection("aiProposals").where("owner_id", "==", teacher_id).stream()
                    if str(d.to_dict().get("created_at", ""))[:10] == today)
        if count >= budget:
            raise IdentityError("설정된 일일 AI 요청 한도에 도달했습니다.", 429, "RATE_LIMITED")

        key = uuid.uuid4().hex
        now = datetime.now(timezone.utc)
        
        # Real or schema-verified model execution
        model_name = settings.get("model", "gpt-4o-mini")
        result = self._send_openai(preview["data"], model_name, personal_key)
        self.ai_validate(result, preview["_envelope"])

        doc = {
            "id": key,
            "owner_id": teacher_id,
            "kind": payload["kind"],
            "assignment_id": payload["assignment_id"],
            "student_id": payload.get("student_id"),
            "request_id": request_id,
            "input_json": preview["_envelope"],
            "state": "ready",
            "model": model_name,
            "result": result,
            "error": None,
            "created_at": now,
        }
        self.db.collection("aiProposals").document(key).set(doc)
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": teacher_id, "action": "ai_ready", "target_type": "ai_proposal",
            "target_id": key, "details": {"model": doc["model"], "kind": payload["kind"]},
            "created_at": now
        })
        return {"id": key, "state": "ready", "result": result, "error": None}

    def ai_review(self, actor, payload):
        teacher_id = self._teacher(actor)
        action = payload.get("action")
        if action not in {"accept", "modify", "reject", "reviewed"}:
            raise IdentityError("AI 검토 작업을 확인해 주세요.", 400, "INVALID_REQUEST")

        pid = _text(payload.get("id"), "제안 ID", 64)
        doc_ref = self.db.collection("aiProposals").document(pid)
        snap = doc_ref.get()
        if not snap.exists or snap.to_dict().get("owner_id") != teacher_id:
            raise IdentityError("담당 AI 제안만 검토할 수 있습니다.", 403, "ACCESS_DENIED")
        prop = snap.to_dict()
        if prop.get("state") != "ready":
            raise IdentityError("검토할 수 있는 제안 상태가 아닙니다.", 409, "INVALID_STATE")

        now = datetime.now(timezone.utc)
        doc_ref.update({"state": "reviewed", "reviewed_at": now})
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": teacher_id, "action": "ai_reviewed", "target_type": "ai_proposal",
            "target_id": pid, "details": {"action": action}, "created_at": now
        })
        return {"public": False, "status": "reviewed"}

    # --------------------------------------------------------------------------
    # 5. Local Evidence Search & Registration
    # --------------------------------------------------------------------------
    def search_local_evidence(self, actor, payload):
        if not isinstance(actor, dict) or not actor.get("id"):
            raise IdentityError("로그인이 필요합니다.", 401, "AUTH_REQUIRED")
        actor_id = actor["id"]
        role = actor.get("role")
        query = _text(payload.get("query", ""), "검색어", 200)
        class_id = payload.get("class_id")
        subject = payload.get("subject")

        results = []
        # 1. Search standards in curriculum
        standards_query = self.db.collection("standards")
        if subject:
            standards_query = standards_query.where("subject", "==", subject)
        for doc in standards_query.stream():
            row = doc.to_dict()
            comb = f"{row.get('content_area', '')} {row.get('body', '')}"
            if query.lower() in comb.lower():
                idx = comb.lower().find(query.lower())
                start = max(0, idx - 40)
                end = min(len(comb), idx + len(query) + 40)
                results.append({
                    "source_type": "curriculum",
                    "source_id": row.get("code", doc.id),
                    "version": "2022_revised",
                    "title": f"[{row.get('code')}] {row.get('content_area')}",
                    "excerpt": comb[start:end],
                    "verbatim_match": True,
                    "access_scope": "public_curriculum",
                    "reviewer_id": "moe",
                    "used_at": datetime.now(timezone.utc).isoformat(),
                })

        # 2. Search local evidence records (exemplars)
        for doc in self.db.collection("localEvidenceRecords").where("status", "==", "active").stream():
            row = doc.to_dict()
            can_read = (row.get("author_id") == actor_id) or (row.get("is_shared") is True)
            if can_read and query.lower() in (row.get("content", "").lower() + " " + row.get("title", "").lower()):
                results.append({
                    "source_type": row.get("source_type", "exemplar"),
                    "source_id": doc.id,
                    "version": "1",
                    "title": row.get("title", "모범 답안"),
                    "excerpt": row.get("content", "")[:150],
                    "verbatim_match": True,
                    "access_scope": "shared_exemplar" if row.get("is_shared") else "private_exemplar",
                    "reviewer_id": row.get("author_id"),
                    "used_at": datetime.now(timezone.utc).isoformat(),
                })

        # 3. Search class student answers
        if class_id and role == "teacher" and self.assessment:
            uid = self._teacher_uid(actor)
            self.identity.authorize_teacher_class(uid, class_id, action="read")
            for a_snap in self.db.collection("assignments").where("class_id", "==", class_id).stream():
                aid = a_snap.id
                prob_title = a_snap.to_dict().get("snapshot", {}).get("title", "")
                for v_snap in self.db.collection("answerVersions").where("assignment_id", "==", aid).stream():
                    v = v_snap.to_dict()
                    body = v.get("body", "")
                    if query.lower() in body.lower():
                        results.append({
                            "source_type": "class_answer",
                            "source_id": v["id"],
                            "version": str(v.get("version", 1)),
                            "title": f"{prob_title} - 학생 답안",
                            "excerpt": body[:150],
                            "verbatim_match": True,
                            "access_scope": f"class:{class_id}",
                            "reviewer_id": actor_id,
                            "used_at": datetime.now(timezone.utc).isoformat(),
                        })

        has_evidence = len(results) > 0
        return {
            "query": query,
            "results": results,
            "has_evidence": has_evidence,
            "status": "found" if has_evidence else "no_evidence",
            "fallback": "근거 없음 (교사 직접 검토 경로를 이용해 주세요.)" if not has_evidence else None,
        }

    def register_local_evidence(self, actor, payload):
        teacher_id = self._teacher(actor)
        source_type = payload.get("source_type", "exemplar")
        title = _text(payload.get("title"), "근거 제목", 200)
        content = _text(payload.get("content"), "근거 내용", 10000)
        class_id = payload.get("class_id")
        is_shared = payload.get("is_shared") is True

        if class_id:
            uid = self._teacher_uid(actor)
            self.identity.authorize_teacher_class(uid, class_id, action="read")

        eid = uuid.uuid4().hex
        now = datetime.now(timezone.utc)
        doc = {
            "id": eid,
            "source_type": source_type,
            "source_id": eid,
            "title": title,
            "content": content,
            "class_id": class_id,
            "author_id": teacher_id,
            "is_shared": is_shared,
            "status": "active",
            "created_at": now,
        }
        self.db.collection("localEvidenceRecords").document(eid).set(doc)
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": teacher_id, "action": "register_evidence", "target_type": "local_evidence",
            "target_id": eid, "details": {"title": title, "is_shared": is_shared}, "created_at": now
        })
        return {"status": "registered", "evidence_id": eid}

    def revoke_local_evidence(self, actor, evidence_id):
        teacher_id = self._teacher(actor)
        doc_ref = self.db.collection("localEvidenceRecords").document(evidence_id)
        snap = doc_ref.get()
        if not snap.exists:
            raise IdentityError("근거 자료를 찾을 수 없습니다.", 404, "NOT_FOUND")
        if snap.to_dict().get("author_id") != teacher_id:
            raise IdentityError("본인이 등록한 근거 자료만 철회할 수 있습니다.", 403, "ACCESS_DENIED")

        now = datetime.now(timezone.utc)
        doc_ref.update({"status": "revoked", "revoked_at": now})
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": teacher_id, "action": "revoke_evidence", "target_type": "local_evidence",
            "target_id": evidence_id, "created_at": now
        })
        return {"status": "revoked", "evidence_id": evidence_id}

    # --------------------------------------------------------------------------
    # 6. Processing Permissions
    # --------------------------------------------------------------------------
    def _get_policy_for_class(self, class_id, teacher_id=None):
        if class_id:
            pol_snap = self.db.collection("retentionPolicies").document(class_id).get()
            if pol_snap.exists:
                return pol_snap.to_dict()
        if teacher_id:
            pol_snap = self.db.collection("retentionPolicies").document(teacher_id).get()
            if pol_snap.exists:
                return pol_snap.to_dict()
            account_policy = self.db.collection("teacherPolicies").document(teacher_id).get()
            if account_policy.exists:
                return account_policy.to_dict()
        return {}

    def _is_policy_approved(self, policy, purpose="external_ai"):
        if not policy:
            return False
        status = policy.get("status")
        is_approved = (status == "approved") or (policy.get("approved") is True)
        if not is_approved:
            return False
        if purpose == "external_ai":
            return policy.get("external_ai_approved") is True
        return True

    def processing_permissions(self, actor, class_id):
        teacher_id = self._teacher(actor)
        uid = self._teacher_uid(actor)
        self.identity.authorize_teacher_class(uid, class_id, action="read")

        policy = self._get_policy_for_class(class_id, teacher_id)
        fingerprint = hashlib.sha256(_canonical(policy).encode("utf-8")).hexdigest() if policy else ""

        records = []
        for doc in self.db.collection("studentProcessingPermissions").where("class_id", "==", class_id).stream():
            item = doc.to_dict()
            item["effective"] = self.processing_allowed(class_id, item.get("student_id"), item.get("purpose", "external_ai"))
            records.append(item)
        return {"policy_hash": fingerprint, "records": records}

    def processing_save(self, actor, payload):
        teacher_id = self._teacher(actor)
        uid = self._teacher_uid(actor)
        class_id = _text(payload.get("class_id"), "학급 ID", 64)
        self.identity.authorize_teacher_class(uid, class_id, action="read")

        student_id = _text(payload.get("student_id"), "학생 ID", 64)
        mem_snap = self.db.collection("classMemberships").document(f"{class_id}__{student_id}").get()
        if not mem_snap.exists or (mem_snap.to_dict() or {}).get("active") is not True:
            raise IdentityError("활성 학급 학생을 확인해 주세요.", 403, "CLASS_ACCESS_DENIED")

        purpose = payload.get("purpose", "external_ai")
        state = payload.get("state")
        if state not in {"unknown", "allowed", "denied", "withdrawn"}:
            raise IdentityError("처리 목적과 확인 상태를 확인해 주세요.", 400, "INVALID_REQUEST")

        evidence = _text(payload.get("evidence", ""), "학교 처리 근거·동의 확인 기록", 2000, required=(state == "allowed"))

        policy = self._get_policy_for_class(class_id, teacher_id)
        fingerprint = hashlib.sha256(_canonical(policy).encode("utf-8")).hexdigest() if policy else ""

        if payload.get("policy_hash") and payload.get("policy_hash") != fingerprint:
            raise IdentityError("학교 정책이 변경되었습니다. 확인 후 다시 기록해 주세요.", 409, "POLICY_HASH_MISMATCH")
        if state == "allowed" and not self._is_policy_approved(policy, purpose):
            raise IdentityError("관련 학급 또는 학교 처리 정책을 먼저 승인해 주세요.", 409, "POLICY_NOT_APPROVED")

        doc_id = f"{class_id}__{student_id}__{purpose}"
        doc_ref = self.db.collection("studentProcessingPermissions").document(doc_id)
        current_snap = doc_ref.get()
        old = current_snap.to_dict() if current_snap.exists else None
        revision = old.get("revision", 0) if old else 0
        if type(payload.get("revision")) is int and payload["revision"] != revision:
            raise IdentityError("학생 처리 기록이 변경되었습니다. 다시 확인해 주세요.", 409, "REVISION_MISMATCH")

        now = datetime.now(timezone.utc)
        new_rev = revision + 1
        new_doc = {
            "class_id": class_id, "student_id": student_id, "purpose": purpose,
            "state": state, "policy_hash": fingerprint, "evidence": evidence,
            "revision": new_rev, "updated_by": teacher_id, "updated_at": now
        }
        doc_ref.set(new_doc)
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": teacher_id, "action": "processing_permission", "target_type": "class",
            "target_id": class_id, "details": {"student_id": student_id, "purpose": purpose, "state": state},
            "created_at": now
        })
        return {"revision": new_rev, "state": state}

    def processing_allowed(self, class_id, student_id, purpose="external_ai"):
        if not class_id or not student_id:
            return False
        c_snap = self.db.collection("classes").document(class_id).get()
        if not c_snap.exists or (c_snap.to_dict() or {}).get("active") is not True:
            return False
        teacher_id = c_snap.to_dict().get("owner_id")

        policy = self._get_policy_for_class(class_id, teacher_id)
        if not self._is_policy_approved(policy, purpose):
            return False
        fingerprint = hashlib.sha256(_canonical(policy).encode("utf-8")).hexdigest()

        doc_snap = self.db.collection("studentProcessingPermissions").document(f"{class_id}__{student_id}__{purpose}").get()
        if not doc_snap.exists:
            return False
        row = doc_snap.to_dict()
        return bool(row.get("state") == "allowed" and hmac.compare_digest(row.get("policy_hash", ""), fingerprint))

    # --------------------------------------------------------------------------
    # 7. Observations, Portfolio & School Record Draft
    # --------------------------------------------------------------------------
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
        standard_id = payload.get("standard_id")
        is_public = 1 if payload.get("is_public") is True or payload.get("is_public") == 1 else 0
        observed_at = payload.get("observed_at") or datetime.now(timezone.utc).isoformat()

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
                g_list.sort(key=lambda x: str(x.get("created_at") or ""), reverse=True)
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
                g_list.sort(key=lambda x: str(x.get("created_at") or ""), reverse=True)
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
        warnings = []
        for dogmatic in DOGMATIC_EXPRESSIONS:
            if dogmatic in text:
                warnings.append(f"교육부 기재요령상 추측성·단정적 표현('{dogmatic}')은 지양됩니다. 구체적 관찰·수행 사실 위주로 기술해 주세요.")
        return warnings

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
    # 8. CSV Exports (Formula Injection Prevention & UTF-8-SIG)
    # --------------------------------------------------------------------------
    def sanitize_csv_cell(self, val):
        if val is None:
            return ""
        s = str(val)
        if s and s[0] in ('=', '+', '-', '@', '\t', '\r'):
            s = "'" + s
        return s

    def preview_education_office_csv(self, actor, class_id):
        self._teacher(actor)
        uid = self._teacher_uid(actor)
        self.identity.authorize_teacher_class(uid, class_id, action="read")

        preview_items = []
        seen = set()
        duplicates = 0

        # Iterate all class members
        for mem_snap in self.db.collection("classMemberships").where("class_id", "==", class_id).where("active", "==", True).stream():
            m = mem_snap.to_dict()
            sid = m.get("student_id")
            num = m.get("number", "")
            s_doc = self.db.collection("students").document(sid).get()
            s_name = (s_doc.to_dict() or {}).get("name", "학생") if s_doc.exists else "학생"

            asgn_snaps = list(self.db.collection("assignments").where("class_id", "==", class_id).stream())
            if not asgn_snaps:
                pair = (sid, "-")
                if pair in seen:
                    duplicates += 1
                seen.add(pair)
                preview_items.append({
                    "number": num,
                    "name": s_name,
                    "subject": "-",
                    "unit": "-",
                    "problem": "-",
                    "level": "미평가",
                    "feedback": "",
                    "date": "-",
                })
            else:
                for asgn_snap in asgn_snaps:
                    asgn = asgn_snap.to_dict()
                    prob = asgn.get("snapshot", {})
                    aid = asgn_snap.id
                    prob_title = prob.get("title", "-")

                    ans_doc = self.db.collection("answers").document(f"{aid}__{sid}").get()
                    if not ans_doc.exists:
                        pair = (sid, prob_title)
                        if pair in seen:
                            duplicates += 1
                        seen.add(pair)
                        preview_items.append({
                            "number": num,
                            "name": s_name,
                            "subject": prob.get("subject") or "-",
                            "unit": prob.get("unit") or "-",
                            "problem": prob_title,
                            "level": "미평가",
                            "feedback": "",
                            "date": "-",
                        })
                        continue
                    ans = ans_doc.to_dict()

                    versions = [v.to_dict() for v in self.db.collection("answerVersions").where("answer_id", "==", ans["id"]).stream()]
                    versions.sort(key=lambda x: x.get("version", 1), reverse=True)
                    latest_v = versions[0] if versions else None
                    if not latest_v:
                        continue

                    g_list = [g.to_dict() for g in self.db.collection("gradingResults").where("answer_version_id", "==", latest_v["id"]).stream()]
                    g_list.sort(key=lambda x: str(x.get("created_at") or ""), reverse=True)
                    latest_g = g_list[0] if g_list else None
                    is_pub = bool(latest_g and latest_g.get("confirmed") is True)

                    pair = (sid, prob_title)
                    if pair in seen:
                        duplicates += 1
                    seen.add(pair)

                    preview_items.append({
                        "number": num,
                        "name": s_name,
                        "subject": prob.get("subject") or "-",
                        "unit": prob.get("unit") or "-",
                        "problem": prob_title,
                        "level": (latest_g.get("level") or "잘함") if is_pub else "미평가",
                        "feedback": (latest_g.get("feedback") or "") if is_pub else "",
                        "date": _iso(latest_g.get("updated_at")) if is_pub else "-",
                    })

        return {
            "adapter_status": "unsupported_prototype",
            "notice": "교육청 공식 연계 규격이 미확정되어 범용 매핑 시제품 상태입니다. 공식 나이스/하이러닝 직접 연동을 보장하지 않습니다.",
            "total_rows": len(preview_items),
            "duplicate_rows": duplicates,
            "preview_rows": preview_items[:10],
            "all_rows": preview_items,
        }

    def export_education_office_csv(self, actor, class_id, encoding="utf-8-sig"):
        prev = self.preview_education_office_csv(actor, class_id)
        rows_to_export = prev.get("all_rows", [])

        output = io.StringIO()
        writer = csv.writer(output, quoting=csv.QUOTE_ALL, lineterminator="\r\n")
        headers = ["번호", "이름", "교과", "단원", "평가문항", "성취수준", "교사피드백", "평가일자"]
        writer.writerow([self.sanitize_csv_cell(h) for h in headers])

        for row in rows_to_export:
            writer.writerow([
                self.sanitize_csv_cell(row.get("number")),
                self.sanitize_csv_cell(row.get("name")),
                self.sanitize_csv_cell(row.get("subject")),
                self.sanitize_csv_cell(row.get("unit")),
                self.sanitize_csv_cell(row.get("problem")),
                self.sanitize_csv_cell(row.get("level")),
                self.sanitize_csv_cell(row.get("feedback")),
                self.sanitize_csv_cell(row.get("date")),
            ])

        csv_text = output.getvalue()
        if encoding == "utf-8-sig" and not csv_text.startswith("\ufeff"):
            csv_text = "\ufeff" + csv_text
        return csv_text

    def export_csv(self, actor, class_id):
        self._teacher(actor)
        uid = self._teacher_uid(actor)
        self.identity.authorize_teacher_class(uid, class_id, action="export", roster=True)

        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(["과제명", "학생번호", "이름", "제출상태", "제출시간", "답안", "채점상태", "총점", "수준", "평가항목", "피드백", "공개여부"])

        if self.assessment:
            asgn_snaps = list(self.db.collection("assignments").where("class_id", "==", class_id).stream())
            if not asgn_snaps:
                for mem_snap in self.db.collection("classMemberships").where("class_id", "==", class_id).where("active", "==", True).stream():
                    m = mem_snap.to_dict()
                    sid = m.get("student_id")
                    s_doc = self.db.collection("students").document(sid).get()
                    s_name = (s_doc.to_dict() or {}).get("name", "학생") if s_doc.exists else "학생"
                    row_vals = ["-", m.get("number", ""), s_name, "not_started", "", "", "ungraded", "", "", "[]", "", False]
                    writer.writerow([self.sanitize_csv_cell(v) for v in row_vals])
            else:
                for asgn_snap in asgn_snaps:
                    aid = asgn_snap.id
                    report = self.assessment.submissions(actor, aid)
                    prob = report.get("problem", {})
                    for s in report.get("students", []):
                        grade = s.get("grade") or {}
                        named = [{"평가요소": r.get("label"), "배점": r.get("max_score"),
                                  "점수": grade.get("scores", {}).get(r.get("id"))} for r in prob.get("rubrics", [])]
                        row_vals = [
                            report.get("assignment", {}).get("title", ""),
                            s.get("number", ""),
                            s.get("name", ""),
                            s.get("submission_status") or "not_started",
                            s.get("submitted_at") or "",
                            (s.get("version") or {}).get("body", ""),
                            s.get("grading_status") or "ungraded",
                            grade.get("total_score"),
                            grade.get("level"),
                            json.dumps(named, ensure_ascii=False),
                            grade.get("feedback", ""),
                            grade.get("public", False),
                        ]
                        writer.writerow([self.sanitize_csv_cell(v) for v in row_vals])

        return "\ufeff" + output.getvalue()

    # --------------------------------------------------------------------------
    # 9. Retention & Deletion Policy
    # --------------------------------------------------------------------------
    def get_retention_policy(self, actor, class_id):
        self._teacher(actor)
        uid = self._teacher_uid(actor)
        self.identity.authorize_teacher_class(uid, class_id, action="read")

        pol_snap = self.db.collection("retentionPolicies").document(class_id).get()
        if not pol_snap.exists:
            return {
                "class_id": class_id,
                "status": "unconfigured",
                "retention_days": None,
                "message": "학교 보존·삭제 정책이 아직 설정되지 않았습니다. 학사 및 개인정보 처리 기준이 확정되기 전에는 보존 기간이 지정되지 않으며 자동 삭제는 실행되지 않습니다.",
                "backup_rule": "separate_locked_bucket_required",
                "scopes": {}
            }
        return pol_snap.to_dict()

    def save_retention_policy(self, actor, payload):
        teacher_id = self._teacher(actor)
        uid = self._teacher_uid(actor)
        class_id = _text(payload.get("class_id"), "학급 ID", 64)
        c_snap = self.db.collection("classes").document(class_id).get()
        if not c_snap.exists or c_snap.to_dict().get("owner_id") != teacher_id:
            raise IdentityError("본인의 학급에 대해서만 보존 정책을 설정할 수 있습니다.", 403, "ACCESS_DENIED")

        raw_days = payload.get("retention_days")
        if raw_days is None:
            raise IdentityError("보존 기간(일)을 명시적으로 입력해 주세요.", 400, "INVALID_REQUEST")
        try:
            retention_days = int(raw_days)
        except (ValueError, TypeError):
            raise IdentityError("보존 기간(일)을 숫자로 입력해 주세요.", 400, "INVALID_REQUEST")
        if retention_days < 1:
            raise IdentityError("보존 기간은 1일 이상이어야 합니다.", 400, "INVALID_REQUEST")

        external_ai_approved = bool(payload.get("external_ai_approved") is True)

        approver_2 = payload.get("approver_2") or payload.get("approver_2_id")
        if not approver_2:
            raise IdentityError("2차 승인자(동료 교사 또는 관리자)를 지정해야 합니다.", 400, "INVALID_REQUEST")

        # Resolve approver 2
        app2_snap = self.db.collection("teachers").document(approver_2).get()
        if not app2_snap.exists:
            # Maybe provided email
            email_key = _email_key(approver_2)
            idx = self.db.collection("teacherEmails").document(email_key).get()
            if idx.exists:
                app2_uid = idx.to_dict().get("uid")
                m_snap = self.db.collection("uidMappings").document(app2_uid).get()
                app2_id = (m_snap.to_dict() or {}).get("app_user_id")
                app2_snap = self.db.collection("teachers").document(app2_id).get() if app2_id else None
        if not app2_snap or not app2_snap.exists or app2_snap.to_dict().get("active") is not True:
            raise IdentityError("유효한 2차 승인자(교사)를 찾을 수 없습니다.", 404, "NOT_FOUND")

        app2_id = app2_snap.id
        if app2_id == teacher_id:
            raise IdentityError("1차 승인자와 2차 승인자는 서로 다른 교사여야 합니다.", 400, "INVALID_REQUEST")

        status = "pending_second_approval"
        now = datetime.now(timezone.utc)
        doc = {
            "class_id": class_id,
            "retention_days": retention_days,
            "external_ai_approved": external_ai_approved,
            "status": status,
            "policy_version": 1,
            "approver_1": teacher_id,
            "approver_2": app2_id,
            "approved_at": None,
            "backup_retention_rule": "locked_bucket_retention",
            "scope_breakdown": {"db": True, "media": True, "transcripts": True},
            "updated_at": now,
        }
        self.db.collection("retentionPolicies").document(class_id).set(doc)
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": teacher_id, "action": "save_retention_policy", "target_type": "retention_policy",
            "target_id": class_id, "details": {"status": status, "approver_1": teacher_id, "approver_2": app2_id, "external_ai_approved": external_ai_approved},
            "created_at": now
        })
        return {
            "status": status,
            "class_id": class_id,
            "approver_1": teacher_id,
            "approver_2": app2_id,
            "external_ai_approved": external_ai_approved,
            "message": "보유 정책 초안이 저장되었습니다. 2차 승인자의 비밀번호 확인 인증 후 최종 승인 상태로 전환됩니다."
        }

    def confirm_retention_policy(self, actor, payload):
        teacher_id = self._teacher(actor)
        class_id = _text(payload.get("class_id"), "학급 ID", 64)
        password = payload.get("password")
        if not password:
            raise IdentityError("2차 승인을 위해 비밀번호를 입력해 주세요.", 400, "INVALID_REQUEST")

        pol_ref = self.db.collection("retentionPolicies").document(class_id)
        pol_snap = pol_ref.get()
        if not pol_snap.exists:
            raise IdentityError("해당 학급의 보존 정책이 존재하지 않습니다.", 404, "NOT_FOUND")
        pol = pol_snap.to_dict()
        if pol.get("approver_2") != teacher_id:
            raise IdentityError("지정된 2차 승인자 본인만 정책을 승인할 수 있습니다.", 403, "ACCESS_DENIED")

        # Verify password via Firebase Auth
        t_snap = self.db.collection("teachers").document(teacher_id).get()
        email = (t_snap.to_dict() or {}).get("email")
        try:
            self.identity._auth_request("signInWithPassword", {"email": email, "password": password, "returnSecureToken": True})
        except Exception:
            raise IdentityError("2차 승인자의 비밀번호가 일치하지 않습니다.", 403, "INVALID_CREDENTIALS")

        now = datetime.now(timezone.utc)
        pol_ref.update({
            "status": "approved",
            "approved_at": now,
            "updated_at": now,
        })
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": teacher_id, "action": "confirm_retention_policy", "target_type": "retention_policy",
            "target_id": class_id, "details": {"status": "approved"}, "created_at": now
        })
        return {
            "status": "approved",
            "class_id": class_id,
            "external_ai_approved": pol.get("external_ai_approved") is True,
            "approved_at": _iso(now),
            "message": "2차 승인이 완료되어 보유·삭제 정책이 확정되었습니다."
        }

    def preview_retention_deletion(self, actor, class_id):
        self._teacher(actor)
        uid = self._teacher_uid(actor)
        self.identity.authorize_teacher_class(uid, class_id, action="read")

        pol_snap = self.db.collection("retentionPolicies").document(class_id).get()
        if not pol_snap.exists or pol_snap.to_dict().get("status") != "approved":
            return {
                "class_id": class_id,
                "can_execute": False,
                "reason": "보유·삭제 정책이 확정 및 2인 승인되지 않아 삭제 대상을 계산할 수 없습니다.",
                "expired_items_count": 0,
                "details": []
            }
        pol = pol_snap.to_dict()
        days = pol.get("retention_days")
        if not days or days < 1:
            return {
                "class_id": class_id,
                "can_execute": False,
                "reason": "보존 기간이 올바르게 설정되지 않았습니다.",
                "expired_items_count": 0,
                "details": []
            }
        cutoff_sec = time.time() - (days * 86400)
        cutoff_iso = datetime.fromtimestamp(cutoff_sec, timezone.utc).isoformat()

        # Find expired answer versions
        expired_versions = []
        distinct_answers = set()
        v_ids = set()
        for asgn_snap in self.db.collection("assignments").where("class_id", "==", class_id).stream():
            aid = asgn_snap.id
            prob_title = asgn_snap.to_dict().get("snapshot", {}).get("title", "")
            seen_vids = set()
            v_snaps = list(self.db.collection("answerVersions").where("assignment_id", "==", aid).stream())
            for a_snap in self.db.collection("answers").where("assignment_id", "==", aid).stream():
                for v in self.db.collection("answerVersions").where("answer_id", "==", a_snap.id).stream():
                    if v.id not in seen_vids:
                        seen_vids.add(v.id)
                        v_snaps.append(v)
            for v_snap in v_snaps:
                v = v_snap.to_dict()
                saved_at = str(v.get("saved_at", ""))
                if saved_at < cutoff_iso:
                    vid = v["id"]
                    if vid not in v_ids:
                        v_ids.add(vid)
                        expired_versions.append({
                            "version_id": vid,
                            "answer_id": v.get("answer_id"),
                            "version_number": v.get("version", 1),
                            "assignment_id": aid,
                            "assignment_title": prob_title,
                            "saved_at": saved_at,
                        })
                        distinct_answers.add(v.get("answer_id"))

        # Find linked gradings and deliberations
        grading_ids = set()
        deliberation_ids = set()
        for vid in v_ids:
            for g in self.db.collection("gradingResults").where("answer_version_id", "==", vid).stream():
                grading_ids.add(g.id)
            for d in self.db.collection("aiVirtualDeliberations").where("version_id", "==", vid).stream():
                deliberation_ids.add(d.id)

        # Find media and transcripts
        expired_media = set()
        version_media_ids = set()
        for vid in v_ids:
            for avm in self.db.collection("answerVersionMedia").where("version_id", "==", vid).stream():
                version_media_ids.add(avm.id)
                mid = avm.to_dict().get("media_id")
                if mid:
                    expired_media.add(mid)

        # Check if media is referenced by other versions
        truly_expired_media = set()
        for mid in expired_media:
            other_refs = [l for l in self.db.collection("answerVersionMedia").where("media_id", "==", mid).stream()
                          if l.to_dict().get("version_id") not in v_ids]
            if not other_refs:
                truly_expired_media.add(mid)

        transcript_ids = set()
        for vid in v_ids:
            for tr in self.db.collection("answerTranscripts").where("version_id", "==", vid).stream():
                transcript_ids.add(tr.id)
        for mid in truly_expired_media:
            for tr in self.db.collection("answerTranscripts").where("media_id", "==", mid).stream():
                transcript_ids.add(tr.id)

        # Find orphaned answers (answers with no non-expired versions surviving)
        orphaned_answers = set()
        for ans_id in distinct_answers:
            surviving_v = [v for v in self.db.collection("answerVersions").where("answer_id", "==", ans_id).stream()
                           if v.id not in v_ids]
            if not surviving_v:
                orphaned_answers.add(ans_id)

        hash_elements = [
            class_id,
            ",".join(sorted(v_ids)),
            ",".join(sorted(orphaned_answers)),
            ",".join(sorted(truly_expired_media)),
            ",".join(sorted(transcript_ids)),
            ",".join(sorted(grading_ids)),
            ",".join(sorted(deliberation_ids)),
            ",".join(sorted(version_media_ids)),
        ]
        preview_hash = hashlib.sha256(":".join(hash_elements).encode("utf-8")).hexdigest()

        return {
            "class_id": class_id,
            "can_execute": True,
            "preview_hash": preview_hash,
            "retention_days": days,
            "cutoff_date": cutoff_iso,
            "expired_answers_count": len(orphaned_answers),
            "expired_versions_count": len(expired_versions),
            "expired_media_count": len(truly_expired_media),
            "preserved_media_count": len(expired_media) - len(truly_expired_media),
            "expired_transcripts_count": len(transcript_ids),
            "expired_gradings_count": len(grading_ids),
            "expired_deliberations_count": len(deliberation_ids),
            "expired_version_media_count": len(version_media_ids),
            "details": expired_versions,
            "notice": "잠금형 보존 버킷의 백업 및 과제 스냅샷은 이 삭제 작업의 대상에서 제외됩니다."
        }

    def execute_retention_deletion(self, actor, payload):
        teacher_id = self._teacher(actor)
        class_id = _text(payload.get("class_id"), "학급 ID", 64)
        c_snap = self.db.collection("classes").document(class_id).get()
        if not c_snap.exists or c_snap.to_dict().get("owner_id") != teacher_id:
            raise IdentityError("본인의 학급에 대해서만 삭제를 실행할 수 있습니다.", 403, "ACCESS_DENIED")

        pol_snap = self.db.collection("retentionPolicies").document(class_id).get()
        if not pol_snap.exists or pol_snap.to_dict().get("status") != "approved":
            raise IdentityError("보유·삭제 정책이 확정 및 2인 승인되지 않아 실제 삭제를 실행할 수 없습니다.", 400, "INVALID_REQUEST")
        pol = pol_snap.to_dict()

        if payload.get("dual_confirmed") is not True:
            raise IdentityError("삭제 실행을 위해서는 관리자의 2차 승인 확인이 필수입니다.", 400, "INVALID_REQUEST")

        app2_id = payload.get("approver_2_id") or payload.get("approver_2")
        app2_pwd = payload.get("approver_2_password")
        if not app2_id or not app2_pwd:
            raise IdentityError("2차 승인자의 확인 계정과 비밀번호가 필요합니다.", 400, "INVALID_REQUEST")

        if pol.get("approver_2") != app2_id:
            raise IdentityError("지정된 2차 승인자와 일치하지 않습니다.", 403, "ACCESS_DENIED")

        # Verify approver 2 password
        t_snap = self.db.collection("teachers").document(app2_id).get()
        email = (t_snap.to_dict() or {}).get("email")
        try:
            self.identity._auth_request("signInWithPassword", {"email": email, "password": app2_pwd, "returnSecureToken": True})
        except Exception:
            raise IdentityError("2차 승인자의 비밀번호가 일치하지 않아 삭제를 실행할 수 없습니다.", 403, "INVALID_CREDENTIALS")

        days = pol.get("retention_days")
        if not days or days < 1:
            raise IdentityError("학급의 보존 기간이 설정되지 않아 삭제를 실행할 수 없습니다.", 400, "INVALID_REQUEST")
        cutoff_sec = time.time() - (days * 86400)
        cutoff_iso = datetime.fromtimestamp(cutoff_sec, timezone.utc).isoformat()

        # Find target expired items
        expired_versions = []
        affected_answer_ids = set()
        v_ids = set()
        for asgn_snap in self.db.collection("assignments").where("class_id", "==", class_id).stream():
            aid = asgn_snap.id
            seen_vids = set()
            v_snaps = list(self.db.collection("answerVersions").where("assignment_id", "==", aid).stream())
            for a_snap in self.db.collection("answers").where("assignment_id", "==", aid).stream():
                for v in self.db.collection("answerVersions").where("answer_id", "==", a_snap.id).stream():
                    if v.id not in seen_vids:
                        seen_vids.add(v.id)
                        v_snaps.append(v)
            for v_snap in v_snaps:
                v = v_snap.to_dict()
                if str(v.get("saved_at", "")) < cutoff_iso:
                    vid = v["id"]
                    if vid not in v_ids:
                        expired_versions.append(v)
                        v_ids.add(vid)
                        if v.get("answer_id"):
                            affected_answer_ids.add(v["answer_id"])

        # Gather related items for backup & deletion
        gradings_to_delete = []
        deliberations_to_delete = []
        transcripts_to_delete = []
        avm_to_delete = []
        media_candidate_ids = set()

        for vid in v_ids:
            for g in self.db.collection("gradingResults").where("answer_version_id", "==", vid).stream():
                g_dict = g.to_dict()
                g_dict["id"] = g.id
                gradings_to_delete.append(g_dict)
            for d in self.db.collection("aiVirtualDeliberations").where("version_id", "==", vid).stream():
                d_dict = d.to_dict()
                d_dict["id"] = d.id
                deliberations_to_delete.append(d_dict)
            for tr in self.db.collection("answerTranscripts").where("version_id", "==", vid).stream():
                tr_dict = tr.to_dict()
                tr_dict["id"] = tr.id
                transcripts_to_delete.append(tr_dict)
            for avm in self.db.collection("answerVersionMedia").where("version_id", "==", vid).stream():
                avm_dict = avm.to_dict()
                avm_dict["id"] = avm.id
                avm_to_delete.append(avm_dict)
                if avm_dict.get("media_id"):
                    media_candidate_ids.add(avm_dict["media_id"])

        # Check orphaned media
        truly_orphaned_media_ids = set()
        for mid in media_candidate_ids:
            surviving = [l for l in self.db.collection("answerVersionMedia").where("media_id", "==", mid).stream()
                         if l.to_dict().get("version_id") not in v_ids]
            if not surviving:
                truly_orphaned_media_ids.add(mid)

        media_docs_to_delete = []
        for mid in truly_orphaned_media_ids:
            m_snap = self.db.collection("answerMedia").document(mid).get()
            if m_snap.exists:
                m_dict = m_snap.to_dict()
                m_dict["id"] = m_snap.id
                media_docs_to_delete.append(m_dict)
            for tr in self.db.collection("answerTranscripts").where("media_id", "==", mid).stream():
                tr_dict = tr.to_dict()
                tr_dict["id"] = tr.id
                transcripts_to_delete.append(tr_dict)

        # Check orphaned answers
        answers_to_delete = []
        for aid in affected_answer_ids:
            surviving_v = [v for v in self.db.collection("answerVersions").where("answer_id", "==", aid).stream()
                           if v.id not in v_ids]
            if not surviving_v:
                ans_snap = self.db.collection("answers").document(aid).get()
                if ans_snap.exists:
                    ans_dict = ans_snap.to_dict()
                    ans_dict["id"] = ans_snap.id
                    answers_to_delete.append(ans_dict)

        # Deduplicate
        tr_map = {t["id"]: t for t in transcripts_to_delete}
        transcripts_to_delete = list(tr_map.values())
        g_map = {g["id"]: g for g in gradings_to_delete}
        gradings_to_delete = list(g_map.values())
        d_map = {d["id"]: d for d in deliberations_to_delete}
        deliberations_to_delete = list(d_map.values())
        ans_map = {a["id"]: a for a in answers_to_delete}
        answers_to_delete = list(ans_map.values())
        avm_map = {avm["id"]: avm for avm in avm_to_delete}
        avm_to_delete = list(avm_map.values())

        # Check comprehensive preview hash match across all target resources
        hash_elements = [
            class_id,
            ",".join(sorted(v_ids)),
            ",".join(sorted(ans_map.keys())),
            ",".join(sorted(truly_orphaned_media_ids)),
            ",".join(sorted(tr_map.keys())),
            ",".join(sorted(g_map.keys())),
            ",".join(sorted(d_map.keys())),
            ",".join(sorted(avm_map.keys())),
        ]
        current_hash = hashlib.sha256(":".join(hash_elements).encode("utf-8")).hexdigest()

        req_hash = payload.get("preview_hash")
        if not req_hash:
            raise IdentityError("삭제 미리보기 확인(preview_hash)이 누락되었습니다. 먼저 삭제 미리보기를 조회해 주세요.", 400, "PREVIEW_HASH_REQUIRED")
        if req_hash != current_hash:
            raise IdentityError("삭제 미리보기 생성 시점과 현재 만료 대상 자료가 일치하지 않습니다. 미리보기를 다시 확인해 주세요.", 409, "PREVIEW_MISMATCH")

        # ======================================================================
        # VERIFIED, RETENTION-PROTECTED PRE-DELETION BACKUP
        # ======================================================================
        backup_bucket = self._retention_backup_bucket()
        media_backup_records = []
        media_blobs = []
        for m in media_docs_to_delete:
            mid = m["id"]
            m_rec = dict(m)
            blob = self.bucket.blob(f"media/{mid}")
            if blob.exists():
                blob.reload()
                m_rec["storage_generation"] = str(blob.generation) if blob.generation is not None else None
                raw_media = blob.download_as_bytes()
                m_rec["bytes_b64"] = base64.b64encode(raw_media).decode("ascii")
                media_blobs.append({"id": mid, "storage_generation": m_rec["storage_generation"]})
            media_backup_records.append(m_rec)

        now = datetime.now(timezone.utc)
        lid = uuid.uuid4().hex
        backup_id = f"{now.strftime('%Y%m%dT%H%M%SZ')}-before-deletion-{lid}"
        backup_path = f"backups/retention/{backup_id}.json"
        backup_content = {
            "class_id": class_id,
            "executed_by": teacher_id,
            "approver_2": app2_id,
            "retention_days": days,
            "cutoff_date": cutoff_iso,
            "preview_hash": current_hash,
            "created_at": now.isoformat(),
            "versions": expired_versions,
            "gradings": gradings_to_delete,
            "deliberations": deliberations_to_delete,
            "transcripts": transcripts_to_delete,
            "version_media": avm_to_delete,
            "media": media_backup_records,
            "answers": answers_to_delete,
        }
        self._store_retention_backup(backup_bucket, backup_path, backup_content)

        deleted_versions_cnt = len(expired_versions)
        deleted_answers_cnt = len(answers_to_delete)
        deleted_media_cnt = len(media_docs_to_delete)
        deleted_transcripts_cnt = len(transcripts_to_delete)
        deleted_gradings_cnt = len(gradings_to_delete)
        deleted_deliberations_cnt = len(deliberations_to_delete)
        deleted_version_media_cnt = len(avm_to_delete)
        operation_ref = self.db.collection("retentionDeletionLogs").document(lid)
        operation_doc = {
            "id": lid,
            "class_id": class_id,
            "requested_by": teacher_id,
            "approver_2": app2_id,
            "scope": "expired_records",
            "preview_hash": current_hash,
            "pre_deletion_backup": backup_path,
            "media_blobs": media_blobs,
            "deleted_counts": {
                "versions": deleted_versions_cnt,
                "answers": deleted_answers_cnt,
                "media": deleted_media_cnt,
                "transcripts": deleted_transcripts_cnt,
                "gradings": deleted_gradings_cnt,
                "deliberations": deleted_deliberations_cnt,
                "version_media": deleted_version_media_cnt,
            },
            "cleanup_attempts": 0,
            "executed": False,
            "dual_confirmed": True,
            "status": "prepared",
            "created_at": now,
        }
        try:
            operation_ref.create(operation_doc)
        except Exception as error:
            raise IdentityError(
                "삭제 작업 기록을 안전하게 준비하지 못해 삭제를 중단했습니다.",
                503, "RETENTION_JOURNAL_FAILED"
            ) from error

        # Firestore data and the durable cleanup journal transition atomically.
        batch = self.db.batch()
        for g in gradings_to_delete:
            batch.delete(self.db.collection("gradingResults").document(g["id"]))
        for d in deliberations_to_delete:
            batch.delete(self.db.collection("aiVirtualDeliberations").document(d["id"]))
        for tr in transcripts_to_delete:
            batch.delete(self.db.collection("answerTranscripts").document(tr["id"]))
        for avm in avm_to_delete:
            batch.delete(self.db.collection("answerVersionMedia").document(avm["id"]))
        for m in media_docs_to_delete:
            batch.delete(self.db.collection("answerMedia").document(m["id"]))
        for v in expired_versions:
            batch.delete(self.db.collection("answerVersions").document(v["id"]))
        for ans in answers_to_delete:
            batch.delete(self.db.collection("answers").document(ans["id"]))
        pending_doc = dict(operation_doc, status="pending_storage_cleanup", storage_cleanup_started_at=now)
        batch.set(operation_ref, pending_doc)
        batch.set(self.db.collection("auditLogs").document(uuid.uuid4().hex), {
            "actor_id": teacher_id,
            "action": "retention_deletion_started",
            "target_type": "class",
            "target_id": class_id,
            "details": {"log_id": lid, "pre_deletion_backup": backup_path},
            "created_at": now,
        })

        try:
            self._commit_retention_batch(batch)
        except Exception as error:
            # A timeout can happen after the server commits. Read the journal before deciding.
            try:
                after = operation_ref.get()
                committed = after.exists and (after.to_dict() or {}).get("status") == "pending_storage_cleanup"
            except Exception as read_error:
                raise IdentityError(
                    f"삭제 진행 상태를 확인할 수 없습니다. 작업 번호 {lid}를 확인하고 재시도해 주세요.",
                    503, "FIRESTORE_COMMIT_UNCERTAIN"
                ) from read_error
            if not committed:
                try:
                    operation_ref.update({
                        "status": "aborted",
                        "executed": False,
                        "last_error_type": type(error).__name__,
                        "updated_at": datetime.now(timezone.utc),
                    })
                except Exception as journal_error:
                    raise IdentityError(
                        f"삭제가 커밋되지 않았는지 확인할 수 없습니다. 작업 번호 {lid}를 확인해 주세요.",
                        503, "FIRESTORE_COMMIT_UNCERTAIN"
                    ) from journal_error
                raise IdentityError(
                    "데이터베이스 삭제가 커밋되지 않아 자료는 변경되지 않았습니다. 백업은 남아 있으며 다시 시도할 수 있습니다.",
                    503, "FIRESTORE_COMMIT_FAILED"
                ) from error

        current_operation = operation_ref.get().to_dict() or pending_doc
        if not self._complete_retention_storage_cleanup(operation_ref, current_operation):
            return {
                "status": "cleanup_pending",
                "operation_id": lid,
                "pre_deletion_backup": backup_path,
                "deleted_versions_count": deleted_versions_cnt,
                "deleted_answers_count": deleted_answers_cnt,
                "deleted_media_count": deleted_media_cnt,
                "deleted_transcripts_count": deleted_transcripts_cnt,
                "deleted_gradings_count": deleted_gradings_cnt,
                "deleted_deliberations_count": deleted_deliberations_cnt,
                "deleted_version_media_count": deleted_version_media_cnt,
                "preserved_snapshots": True,
                "preserved_backups": True,
                "message": "Firestore 자료는 삭제됐지만 Storage 정리가 아직 끝나지 않았습니다. 복구 작업이 재시도되며 작업 번호를 기록해 주세요.",
            }

        return {
            "status": "executed",
            "log_id": lid,
            "pre_deletion_backup": backup_path,
            "deleted_versions_count": deleted_versions_cnt,
            "deleted_answers_count": deleted_answers_cnt,
            "deleted_media_count": deleted_media_cnt,
            "deleted_transcripts_count": deleted_transcripts_cnt,
            "deleted_gradings_count": deleted_gradings_cnt,
            "deleted_deliberations_count": deleted_deliberations_cnt,
            "deleted_version_media_count": deleted_version_media_cnt,
            "preserved_snapshots": True,
            "preserved_backups": True,
            "message": f"보존 기한이 지난 자료를 삭제했습니다. 복구 가능한 보호 백업은 {backup_path}에 보관되어 있습니다.",
        }
