"""Question attachments and student answer media for Firebase evaluations."""
import base64
import binascii
import hashlib
import uuid
from datetime import datetime, timezone

from .identity import IdentityError, grant_is_active
from .evaluation_common import _text
from . import core_store

MAX_ATTACHMENT_BYTES = 2 * 1024 * 1024
MAX_MEDIA_FILE_BYTES = 5 * 1024 * 1024
MAX_MEDIA_TOTAL_BYTES = 15 * 1024 * 1024
SUPPORTED_MEDIA_TYPES = {'drawing', 'voice_answer', 'voice_feedback', 'ocr_photo', 'image', 'audio'}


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


def validate_attachment_content(content, name, mime):
    if not isinstance(name, str) or not name or any(c in name for c in "/\\\r\n\x00") or name.startswith(".") or len(name)>150:
        raise IdentityError("파일 이름을 확인해 주세요.", 400, "INVALID_REQUEST")
    if not 0 < len(content) <= MAX_ATTACHMENT_BYTES:
        raise IdentityError("첨부는 파일당 2MB 이내입니다.", 413, "REQUEST_TOO_LARGE")
    mime = mime or ""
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


class EvaluationMediaMixin:
    """Media operations that use the host evaluation service's auth and storage."""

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

        validate_attachment_content(content, name, payload.get("mime", ""))
        mime = payload.get("mime", "")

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

        core_store.audit_log_doc(self.db, uuid.uuid4().hex).set({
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

        existing_media = self.db.collection("answerMedia")\
            .where("assignment_id", "==", assignment_id)\
            .where("student_id", "==", student_id).stream()
        current_total = sum((m.to_dict() or {}).get("byte_size", 0) for m in existing_media)
        if current_total + byte_size > MAX_MEDIA_TOTAL_BYTES:
            raise IdentityError("과제당 미디어 총 허용 용량(15MB)을 초과했습니다.", 413, "REQUEST_TOO_LARGE")

        media_id = uuid.uuid4().hex
        now = datetime.now(timezone.utc)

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

        core_store.audit_log_doc(self.db, uuid.uuid4().hex).set({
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
            owned = [c.id for c in core_store.class_collection(self.db).where("owner_id", "==", teacher_id).stream()]
            grants = [gd.get("class_id") for gd in (g.to_dict() or {} for g in self.db.collection("classTeacherGrants").where("teacher_id", "==", teacher_id).stream())
                      if grant_is_active(gd)]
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
