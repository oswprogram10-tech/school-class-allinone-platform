"""Local Korean OCR and transcript draft workflows for Firebase evaluation."""
import os
from pathlib import Path
import shutil
import subprocess
import uuid
from datetime import datetime, timezone

from .evaluation_common import _iso, _text
from .identity import IdentityError
from . import core_store


class EvaluationOCRMixin:
    """OCR operations that retain the evaluation service's auth and data scope."""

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
            "languages": list(self.get_tesseract_languages()),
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

        core_store.audit_log_doc(self.db, uuid.uuid4().hex).set({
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
