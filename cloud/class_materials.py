"""Class materials domain service: chunked upload, storage, verification, search and withdrawal.

Strictly isolates teacher-uploaded educational documents, media, and applications.
Enforces file signatures, MIME types, size bounds, and macro/malware guards.
"""
import base64
import hashlib
import io
import json
import logging
import os
import re
import unicodedata
import uuid
import zipfile
from datetime import datetime, timezone
import struct
import threading


from .identity import IdentityError
from .marketplace_covers import drop_quietly
from .marketplace_popular import MarketplacePopularStore

logger = logging.getLogger(__name__)

SUBTYPES = frozenset({"pdf", "hwp", "ppt", "video", "audio", "app"})
APP_KINDS = frozenset({"web_app", "os_installer", "web", "installer"})

SUBTYPE_LIMITS = {
    "pdf": 50 * 1024 * 1024,
    "hwp": 50 * 1024 * 1024,
    "ppt": 100 * 1024 * 1024,
    "video": 500 * 1024 * 1024,
    "audio": 50 * 1024 * 1024,
    "app": 300 * 1024 * 1024,
}
TEACHER_STORAGE_LIMIT = 2 * 1024 * 1024 * 1024  # 2 GB

DEFAULT_CHUNK_SIZE = 2 * 1024 * 1024  # 2 MB
MAX_CHUNK_SIZE = 5 * 1024 * 1024  # 5 MB
SESSION_TTL_SECONDS = 3600  # 1 hour

EXTENSION_MAP = {
    "pdf": {".pdf"},
    "hwp": {".hwp", ".hwpx"},
    "ppt": {".ppt", ".pptx"},
    "video": {".mp4", ".webm"},
    "audio": {".mp3", ".m4a", ".wav", ".ogg"},
    "app": {".zip", ".msi", ".exe", ".apk"},
}

MACRO_PATTERNS = (b"vbaProject.bin", b"_VBA_PROJECT", b"Macros", b"VBA")
DISALLOWED_INTERNAL_EXTENSIONS = frozenset({
    ".exe", ".dll", ".so", ".dylib", ".bat", ".cmd", ".vbs", ".ps1", ".sh", ".com", ".scr"
})


def sanitize_filename(filename):
    if not filename or not isinstance(filename, str):
        raise IdentityError("올바른 파일명을 입력해 주세요.", 400, "INVALID_FILENAME")
    cleaned = os.path.basename(filename.replace("\\", "/")).strip()
    if not cleaned or cleaned in {".", ".."} or any(ord(c) < 32 for c in cleaned):
        raise IdentityError("올바른 파일명을 입력해 주세요.", 400, "INVALID_FILENAME")
    if len(cleaned) > 200:
        raise IdentityError("파일명이 너무 깁니다. 200자 이하로 지정해 주세요.", 400, "FILENAME_TOO_LONG")
    return cleaned


def normalize_search_text(*values):
    parts = []
    for value in values:
        if not value:
            continue
        if not isinstance(value, str):
            value = str(value)
        normalized = unicodedata.normalize("NFKC", value).lower()
        normalized = re.sub(r"[\s,.;:!?()\[\]{}<>'\"\-_/\\|]+", "", normalized)
        if normalized:
            parts.append(normalized)
    return " ".join(parts)


def verify_file_signature(content, extension, subtype, app_kind=None):
    """Verify that file content matches the declared extension and subtype."""
    if len(content) < 4:
        raise IdentityError("파일 크기가 너무 작거나 비어 있습니다.", 400, "FILE_TOO_SMALL")
    ext = extension.lower()

    if ext == ".pdf":
        if not content.startswith(b"%PDF-"):
            raise IdentityError("PDF 파일 시그니처가 올바르지 않습니다.", 400, "INVALID_FILE_SIGNATURE")
        return "application/pdf"

    if ext == ".hwp":
        if not content.startswith(b"HWP Document File"):
            raise IdentityError("한글(HWP) 파일 시그니처가 올바르지 않습니다.", 400, "INVALID_FILE_SIGNATURE")
        if any(pat in content for pat in MACRO_PATTERNS):
            raise IdentityError("문서에 매크로 또는 스크립트가 포함되어 있어 업로드할 수 없습니다.", 400, "MACRO_DETECTED")
        return "application/x-hwp"

    if ext == ".hwpx":
        if not content.startswith(b"PK\x03\x04"):
            raise IdentityError("한글(HWPX) 파일 시그니처가 올바르지 않습니다.", 400, "INVALID_FILE_SIGNATURE")
        _check_zip_archive(content, allow_executables=False)
        return "application/vnd.hancom.hwpx"

    if ext == ".ppt":
        if not content.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
            raise IdentityError("PPT 파일 시그니처가 올바르지 않습니다.", 400, "INVALID_FILE_SIGNATURE")
        if any(pat in content for pat in MACRO_PATTERNS):
            raise IdentityError("PPT 문서에 매크로가 포함되어 있어 업로드할 수 없습니다.", 400, "MACRO_DETECTED")
        return "application/vnd.ms-powerpoint"

    if ext == ".pptx":
        if not content.startswith(b"PK\x03\x04"):
            raise IdentityError("PPTX 파일 시그니처가 올바르지 않습니다.", 400, "INVALID_FILE_SIGNATURE")
        _check_zip_archive(content, allow_executables=False)
        return "application/vnd.openxmlformats-officedocument.presentationml.presentation"

    if ext == ".mp4":
        if len(content) < 12 or content[4:8] != b"ftyp":
            raise IdentityError("MP4 비디오 파일 시그니처가 올바르지 않습니다.", 400, "INVALID_FILE_SIGNATURE")
        return "video/mp4"

    if ext == ".webm":
        if not content.startswith(b"\x1a\x45\xdf\xa3"):
            raise IdentityError("WebM 비디오 파일 시그니처가 올바르지 않습니다.", 400, "INVALID_FILE_SIGNATURE")
        return "video/webm"

    if ext == ".mp3":
        is_id3 = content.startswith(b"ID3")
        is_sync = (len(content) >= 2 and content[0] == 0xFF and (content[1] & 0xE0) == 0xE0)
        if not (is_id3 or is_sync):
            raise IdentityError("MP3 오디오 파일 시그니처가 올바르지 않습니다.", 400, "INVALID_FILE_SIGNATURE")
        return "audio/mpeg"

    if ext == ".m4a":
        if len(content) < 12 or content[4:8] != b"ftyp":
            raise IdentityError("M4A 오디오 파일 시그니처가 올바르지 않습니다.", 400, "INVALID_FILE_SIGNATURE")
        return "audio/mp4"

    if ext == ".wav":
        if not (content.startswith(b"RIFF") and len(content) >= 12 and content[8:12] == b"WAVE"):
            raise IdentityError("WAV 오디오 파일 시그니처가 올바르지 않습니다.", 400, "INVALID_FILE_SIGNATURE")
        return "audio/wav"

    if ext == ".ogg":
        if not content.startswith(b"OggS"):
            raise IdentityError("OGG 오디오 파일 시그니처가 올바르지 않습니다.", 400, "INVALID_FILE_SIGNATURE")
        return "audio/ogg"

    if ext == ".zip":
        if not content.startswith(b"PK\x03\x04"):
            raise IdentityError("ZIP 압축 파일 시그니처가 올바르지 않습니다.", 400, "INVALID_FILE_SIGNATURE")
        is_web = (subtype == "app" and app_kind in {"web", "web_app", ""})
        _check_zip_archive(content, allow_executables=False, is_web_app=is_web)
        return "application/zip"

    if ext == ".msi":
        if not content.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
            raise IdentityError("MSI 설치 파일 시그니처가 올바르지 않습니다.", 400, "INVALID_FILE_SIGNATURE")
        return "application/x-msi"

    if ext == ".exe":
        if not content.startswith(b"MZ"):
            raise IdentityError("EXE 설치 파일 시그니처가 올바르지 않습니다.", 400, "INVALID_FILE_SIGNATURE")
        return "application/x-msdownload"

    if ext == ".apk":
        if not content.startswith(b"PK\x03\x04"):
            raise IdentityError("APK 패키지 시그니처가 올바르지 않습니다.", 400, "INVALID_FILE_SIGNATURE")
        _check_apk_archive(content)
        return "application/vnd.android.package-archive"

    raise IdentityError("지원하지 않는 파일 형식입니다.", 400, "UNSUPPORTED_EXTENSION")


def _check_zip_archive(content, allow_executables=False, is_web_app=False):
    """Guard against ZIP bombs, path traversal, malicious macros, and unverified binaries."""
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as zf:
            total_uncompressed = 0
            entries = zf.infolist()
            if len(entries) > 10000:
                raise IdentityError("압축 파일 내 파일 수가 너무 많습니다.", 400, "ZIP_TOO_MANY_FILES")
            names = set(zf.namelist())
            if len(names) != len(entries):
                raise IdentityError("압축 파일에 중복된 경로가 있습니다.", 400, "DUPLICATE_ZIP_PATH")
            if sum(i.file_size for i in entries) > (64*1024*1024 if is_web_app else 1024*1024*1024):
                raise IdentityError("압축 해제 크기가 허용 범위를 넘었습니다.",400,"ZIP_BOMB_DETECTED")

            if is_web_app:
                if "thinkgrow.app.json" not in names:
                    raise IdentityError("웹 앱 패키지 루트에 thinkgrow.app.json 매니페스트 파일이 필요합니다.", 400, "MISSING_APP_MANIFEST")
                try:
                    manifest_data = json.loads(zf.read("thinkgrow.app.json").decode("utf-8"))
                except Exception:
                    raise IdentityError("웹 앱 매니페스트(thinkgrow.app.json)가 올바른 JSON 형식이 아닙니다.", 400, "INVALID_APP_MANIFEST")

                if not isinstance(manifest_data, dict):
                    raise IdentityError("웹 앱 매니페스트 형식이 올바르지 않습니다.", 400, "INVALID_APP_MANIFEST")

                name = str(manifest_data.get("name") or "").strip()
                version = str(manifest_data.get("version") or "").strip()
                host_api = manifest_data.get("host_api")
                entry = str(manifest_data.get("entry") or "").strip()

                if not name or len(name) > 100:
                    raise IdentityError("웹 앱 매니페스트의 name 필드가 올바르지 않습니다.", 400, "INVALID_APP_MANIFEST")
                if not version or len(version) > 40:
                    raise IdentityError("웹 앱 매니페스트의 version 필드가 올바르지 않습니다.", 400, "INVALID_APP_MANIFEST")
                if type(host_api) is not int or host_api != 1:
                    raise IdentityError("웹 앱 매니페스트의 host_api는 1이어야 합니다.", 400, "INVALID_APP_MANIFEST")
                if not entry or not entry.lower().endswith(".html"):
                    raise IdentityError("웹 앱 매니페스트의 entry는 HTML 파일이어야 합니다.", 400, "INVALID_APP_MANIFEST")
                if entry not in names:
                    raise IdentityError("웹 앱 매니페스트에 지정된 진입 파일이 압축 파일 내에 존재하지 않습니다.", 400, "MANIFEST_ENTRY_NOT_FOUND")
                from .offline_roles import valid_online_origin
                network = manifest_data.get("network", "offline")
                origins = manifest_data.get("allowed_origins", [])
                if (network not in {"isolated", "offline", "online"} or not isinstance(origins,list)
                        or len(origins)>10 or not all(valid_online_origin(o) for o in origins)
                        or (network != "online" and origins)):
                    raise IdentityError("웹 앱의 연결 정책이 올바르지 않습니다.",400,"INVALID_APP_NETWORK")
                if manifest_data.get("permissions", []) != []:
                    raise IdentityError("지원하지 않는 앱 권한입니다.",400,"INVALID_APP_PERMISSIONS")
                for member in entries:
                    if member.is_dir():continue
                    if (not re.fullmatch(r"[A-Za-z0-9_.~/-]{1,240}",member.filename)
                            or member.file_size>16*1024*1024 or (member.external_attr>>16)&0o170000==0o120000):
                        raise IdentityError("웹 앱의 경로나 파일 크기를 확인해 주세요.",400,"INVALID_APP_PATH")
                hashes = manifest_data.get("files")
                if hashes is not None:
                    expected={n for n in names if not n.endswith('/') and n!='thinkgrow.app.json'}
                    if not isinstance(hashes,dict) or set(hashes)!=expected or any(hashlib.sha256(zf.read(n)).hexdigest()!=hashes[n] for n in expected):
                        raise IdentityError("웹 앱의 파일 해시가 일치하지 않습니다.",400,"APP_HASH_MISMATCH")

            for info in entries:
                name = info.filename
                if ".." in name or name.startswith("/") or name.startswith("\\"):
                    raise IdentityError("압축 파일 내 유효하지 않은 경로가 포함되어 있습니다.", 400, "PATH_TRAVERSAL_DETECTED")
                total_uncompressed += info.file_size
                lower = name.lower()

                if not allow_executables or is_web_app:
                    if any(lower.endswith(bad) for bad in DISALLOWED_INTERNAL_EXTENSIONS):
                        err_code = "EXECUTABLE_PROHIBITED_IN_WEB_APP" if is_web_app else "EXECUTABLE_INSIDE_DOCUMENT"
                        msg = "웹 앱 패키지에 실행 파일이나 스크립트 바이너리를 포함할 수 없습니다." if is_web_app else "문서 파일 안에 실행 파일이 포함되어 있습니다."
                        raise IdentityError(msg, 400, err_code)
                    if any(pat.lower().decode("latin-1") in lower for pat in MACRO_PATTERNS):
                        raise IdentityError("압축 파일 안에 매크로가 포함되어 있습니다.", 400, "MACRO_DETECTED")

                    if info.file_size >= 2:
                        first_bytes = zf.read(info.filename)[:4]
                        if first_bytes[:2] == b"MZ" or first_bytes[:4] == b"\x7fELF" or first_bytes[:4] in {b"\xca\xfe\xba\xbe", b"\xce\xfa\xed\xfe", b"\xcf\xfa\xed\xfe"}:
                            err_code = "EXECUTABLE_PROHIBITED_IN_WEB_APP" if is_web_app else "EXECUTABLE_INSIDE_DOCUMENT"
                            msg = "웹 앱 패키지에 실행 파일이나 스크립트 바이너리를 포함할 수 없습니다." if is_web_app else "문서 파일 안에 실행 파일이 포함되어 있습니다."
                            raise IdentityError(msg, 400, err_code)

            if total_uncompressed > 1024 * 1024 * 1024:
                raise IdentityError("압축 해제 크기가 허용 범위를 넘었습니다.", 400, "ZIP_BOMB_DETECTED")
            if len(content) > 0 and (total_uncompressed / max(len(content), 1)) > 100 and total_uncompressed > 50 * 1024 * 1024:
                raise IdentityError("비정상적인 압축률이 감지되었습니다.", 400, "ZIP_BOMB_DETECTED")
    except IdentityError:
        raise
    except zipfile.BadZipFile:
        raise IdentityError("압축 파일이 손상되었습니다.", 400, "CORRUPT_ZIP")


def _check_apk_archive(content):
    """Verify APK contains required AndroidManifest.xml."""
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as zf:
            names = set(zf.namelist())
            if "AndroidManifest.xml" not in names:
                raise IdentityError("유효한 Android APK 패키지가 아닙니다.", 400, "INVALID_APK")
    except zipfile.BadZipFile:
        raise IdentityError("APK 패키지 파일이 손상되었습니다.", 400, "CORRUPT_APK")


def scan_binary_for_threats(full_bytes: bytes, extension: str) -> tuple[str, list]:
    """Heuristic and structural threat inspection for binaries."""
    findings = []
    ext = extension.lower()

    if ext == ".exe":
        if len(full_bytes) >= 64 and full_bytes[:2] == b"MZ":
            pe_offset = int.from_bytes(full_bytes[0x3C:0x40], "little")
            if pe_offset + 24 <= len(full_bytes) and full_bytes[pe_offset:pe_offset+4] == b"PE\0\0":
                num_sections = int.from_bytes(full_bytes[pe_offset+6:pe_offset+8], "little")
                opt_size = int.from_bytes(full_bytes[pe_offset+20:pe_offset+22], "little")
                sec_table_start = pe_offset + 24 + opt_size
                for i in range(min(num_sections, 96)):
                    sec_hdr = sec_table_start + (i * 40)
                    if sec_hdr + 40 <= len(full_bytes):
                        sec_name = full_bytes[sec_hdr:sec_hdr+8].split(b"\x00")[0].lower()
                        charact = int.from_bytes(full_bytes[sec_hdr+36:sec_hdr+40], "little")
                        if (charact & 0x20000000) and (charact & 0x80000000):
                            findings.append(f"suspicious_section_w_x:{sec_name.decode('latin-1', 'replace')}")
                        if any(bad in sec_name for bad in [b".upx", b".aspack", b".themida"]):
                            findings.append(f"known_packer_section:{sec_name.decode('latin-1', 'replace')}")

    suspicious_patterns = [
        b"VirtualAllocEx", b"WriteProcessMemory", b"CreateRemoteThread",
        b"powershell -enc", b"cmd.exe /c powershell", b"Invoke-Expression",
        b"WScript.Shell", b"rundll32.exe"
    ]
    for pat in suspicious_patterns:
        if pat in full_bytes:
            findings.append(f"suspicious_string:{pat.decode('latin-1')}")

    if findings:
        return "suspicious", findings
    return "no_heuristic_findings", []


def check_code_signature(full_bytes: bytes, extension: str, app_kind: str) -> tuple[str, str]:
    """Only external cryptographic verification and a current AV scan grant clean."""
    if app_kind not in {"installer", "os_installer"}:
        return "not_applicable", "not_scanned"
    threat, _ = scan_binary_for_threats(full_bytes, extension)
    if threat == "suspicious":
        return "unverified", "suspicious"
    from .installer_security import verify_installer
    return verify_installer(full_bytes, extension)


class ClassMaterialsService:
    """Manages class materials: upload sessions, validation, storage, metadata and downloads."""

    def __init__(self, db, bucket=None, identity=None):
        self.db = db
        self.bucket = bucket
        self.identity = identity
        self.blobs = {}  # In-memory storage fallback for testing/emulator
        self._range_verified = {}
        self._range_lock = threading.Lock()

    def _teacher(self, actor):
        if not actor or actor.get("role") != "teacher" or not actor.get("id"):
            raise IdentityError("교사 계정으로 로그인해 주세요.", 401, "TEACHER_AUTH_REQUIRED")
        return actor["id"]

    def _storage_path(self, material_id, version, sha256):
        return f"class-materials/approved/{material_id}/{version}/{sha256}/data"

    def _quarantine_chunk_path(self, session_id, chunk_index):
        return f"class-materials/quarantine/{session_id}/chunk_{chunk_index:05d}"

    def _write_bytes(self, path, data):
        if self.bucket is not None:
            blob = self.bucket.blob(path)
            blob.upload_from_string(data)
        else:
            self.blobs[path] = data

    def _read_bytes(self, path):
        if self.bucket is not None:
            blob = self.bucket.blob(path)
            if not blob.exists():
                return None
            return blob.download_as_bytes()
        return self.blobs.get(path)

    def _delete_bytes(self, path):
        if self.bucket is not None:
            blob = self.bucket.blob(path)
            if blob.exists():
                blob.delete()
        else:
            self.blobs.pop(path, None)

    # -------------------------------------------------------------------------
    # Upload Session API (Chunked Resumable Upload)
    # -------------------------------------------------------------------------

    def start_upload(self, actor, data):
        teacher_id = self._teacher(actor)
        title = str(data.get("title") or "").strip()
        if not title or len(title) > 200:
            raise IdentityError("자료 제목을 1~200자 사이로 입력해 주세요.", 400, "INVALID_TITLE")

        subtype = str(data.get("subtype") or "").lower().strip()
        if subtype not in SUBTYPES:
            raise IdentityError("올바른 수업 자료 하위 유형을 선택해 주세요.", 400, "INVALID_SUBTYPE")

        app_kind = data.get("app_kind")
        if subtype == "app":
            if app_kind not in APP_KINDS:
                raise IdentityError("애플리케이션 종류(웹 앱 또는 OS 설치 파일)를 선택해 주세요.", 400, "INVALID_APP_KIND")
        else:
            app_kind = None

        filename = sanitize_filename(data.get("filename"))
        ext = os.path.splitext(filename)[1].lower()
        if ext not in EXTENSION_MAP.get(subtype, set()):
            raise IdentityError(f"선택한 유형({subtype})에 허용되지 않는 확장자({ext})입니다.", 400, "INVALID_EXTENSION")

        try:
            raw_size = data.get("size") if data.get("size") is not None else data.get("size_bytes", 0)
            expected_size = int(raw_size)
        except (ValueError, TypeError):
            raise IdentityError("파일 크기를 확인해 주세요.", 400, "INVALID_FILE_SIZE")

        limit = SUBTYPE_LIMITS[subtype]
        if expected_size <= 0 or expected_size > limit:
            mb = limit // (1024 * 1024)
            raise IdentityError(f"파일 크기는 1바이트 이상 {mb}MB 이하여야 합니다.", 400, "FILE_SIZE_LIMIT_EXCEEDED")

        expected_sha256 = str(data.get("sha256") or "").lower().strip()
        if not re.fullmatch(r"[0-9a-f]{64}", expected_sha256):
            raise IdentityError("전체 파일 SHA-256 해시를 확인해 주세요.", 400, "INVALID_SHA256")

        rights_confirmed = bool(data.get("rights_confirmed"))
        if not rights_confirmed:
            raise IdentityError("저작권 및 학생 개인정보 미포함 확인 서약이 필요합니다.", 400, "RIGHTS_CONFIRMATION_REQUIRED")

        # Check total teacher storage budget
        current_total = self._get_teacher_storage_usage(teacher_id)
        if current_total + expected_size > TEACHER_STORAGE_LIMIT:
            raise IdentityError("교사별 전체 자료 보관 한도(2GB)를 초과했습니다.", 400, "STORAGE_QUOTA_EXCEEDED")

        chunk_size = int(data.get("chunk_size", DEFAULT_CHUNK_SIZE))
        if chunk_size <= 0 or chunk_size > MAX_CHUNK_SIZE:
            chunk_size = DEFAULT_CHUNK_SIZE
        total_chunks = (expected_size + chunk_size - 1) // chunk_size

        session_id = f"cmup_{uuid.uuid4().hex}"
        session_data = {
            "session_id": session_id,
            "teacher_id": teacher_id,
            "title": title,
            "description": str(data.get("description") or "")[:2000],
            "subject": str(data.get("subject") or "")[:100],
            "grade_band": str(data.get("grade_band") or "")[:40],
            "unit": str(data.get("unit") or "")[:100],
            "tags": [str(t)[:40] for t in (data.get("tags") or []) if isinstance(t, str)][:20],
            "subtype": subtype,
            "app_kind": app_kind,
            "app_meta": data.get("app_meta") if subtype == "app" else None,
            "filename": filename,
            "extension": ext,
            "expected_size": expected_size,
            "expected_sha256": expected_sha256,
            "chunk_size": chunk_size,
            "total_chunks": total_chunks,
            "received_chunks": [],
            "status": "uploading",
            "rights_confirmed": True,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }

        self.db.collection("classMaterialUploadSessions").document(session_id).set(session_data)
        return {
            "session_id": session_id,
            "chunk_size": chunk_size,
            "total_chunks": total_chunks,
            "expected_size": expected_size,
        }

    def upload_chunk(self, actor, session_id, chunk_index, chunk_bytes, chunk_sha256=""):
        teacher_id = self._teacher(actor)
        snap = self.db.collection("classMaterialUploadSessions").document(session_id).get()
        if not snap.exists:
            raise IdentityError("업로드 세션을 찾을 수 없습니다. 처음부터 다시 시도해 주세요.", 404, "SESSION_NOT_FOUND")
        session = snap.to_dict() or {}
        if session.get("teacher_id") != teacher_id:
            raise IdentityError("세션 소유 교사만 청크를 업로드할 수 있습니다.", 403, "SESSION_ACCESS_DENIED")
        if session.get("status") != "uploading":
            raise IdentityError("이미 완료되었거나 취소된 세션입니다.", 409, "SESSION_NOT_ACTIVE")

        total_chunks = session["total_chunks"]
        if chunk_index < 0 or chunk_index >= total_chunks:
            raise IdentityError("유효하지 않은 청크 번호입니다.", 400, "INVALID_CHUNK_INDEX")

        computed_chunk_hash = hashlib.sha256(chunk_bytes).hexdigest()
        if chunk_sha256 and chunk_sha256.lower() != computed_chunk_hash:
            raise IdentityError("청크 해시가 일치하지 않습니다.", 400, "CHUNK_HASH_MISMATCH")

        path = self._quarantine_chunk_path(session_id, chunk_index)
        self._write_bytes(path, chunk_bytes)

        received = set(session.get("received_chunks", []))
        received.add(chunk_index)
        self.db.collection("classMaterialUploadSessions").document(session_id).update({
            "received_chunks": sorted(received),
        })

        return {
            "session_id": session_id,
            "chunk_index": chunk_index,
            "received_count": len(received),
            "total_chunks": total_chunks,
            "is_complete": len(received) == total_chunks,
        }

    def complete_upload(self, actor, session_id):
        teacher_id = self._teacher(actor)
        snap = self.db.collection("classMaterialUploadSessions").document(session_id).get()
        if not snap.exists:
            raise IdentityError("업로드 세션을 찾을 수 없습니다.", 404, "SESSION_NOT_FOUND")
        session = snap.to_dict() or {}
        if session.get("teacher_id") != teacher_id:
            raise IdentityError("세션 소유 교사만 완료할 수 있습니다.", 403, "SESSION_ACCESS_DENIED")
        if session.get("status") != "uploading":
            raise IdentityError("유효하지 않은 업로드 상태입니다.", 409, "SESSION_NOT_ACTIVE")

        total_chunks = session["total_chunks"]
        received = set(session.get("received_chunks", []))
        if len(received) < total_chunks:
            missing = sorted(set(range(total_chunks)) - received)
            raise IdentityError(f"누락된 청크가 있습니다: {missing[:5]}", 400, "CHUNKS_INCOMPLETE")

        # Assemble chunks from quarantine
        assembled = bytearray()
        for i in range(total_chunks):
            chunk = self._read_bytes(self._quarantine_chunk_path(session_id, i))
            if chunk is None:
                raise IdentityError(f"청크 {i} 데이터를 읽을 수 없습니다. 다시 업로드해 주세요.", 409, "CHUNK_DATA_MISSING")
            assembled.extend(chunk)

        full_bytes = bytes(assembled)
        actual_size = len(full_bytes)
        if actual_size != session["expected_size"]:
            raise IdentityError("합산된 파일 크기가 예상 크기와 일치하지 않습니다.", 400, "SIZE_MISMATCH")

        actual_sha256 = hashlib.sha256(full_bytes).hexdigest()
        if actual_sha256 != session["expected_sha256"]:
            raise IdentityError("합산된 파일의 SHA-256 해시가 일치하지 않습니다.", 400, "HASH_MISMATCH")

        # Security & signature verification
        mime_type = verify_file_signature(
            full_bytes, session["extension"], session["subtype"], session.get("app_kind"))

        material_id = f"mat_{uuid.uuid4().hex[:16]}"
        version = "1.0.0"

        # Applications require independent human review; general documents auto-approve
        is_app = (session["subtype"] == "app")
        sig_status, scanner_verdict = check_code_signature(full_bytes, session["extension"], session.get("app_kind") or "")
        app_manifest = None
        if is_app and session.get("app_kind") in {"web", "web_app"}:
            with zipfile.ZipFile(io.BytesIO(full_bytes)) as archive:
                app_manifest = json.loads(archive.read("thinkgrow.app.json"))
        if scanner_verdict in {"suspicious", "malicious"}:
            raise IdentityError("보안 위협 또는 비정상적인 구조가 감지된 파일은 업로드할 수 없습니다.", 400, "MALWARE_DETECTED")
        review_status = "pending_review" if is_app else "approved"
        if not is_app:
            sig_status = "not_applicable"
            scanner_verdict = "clean"

        # Save to approved storage
        final_storage_path = self._storage_path(material_id, version, actual_sha256)
        self._write_bytes(final_storage_path, full_bytes)

        # Cleanup quarantine chunks
        for i in range(total_chunks):
            self._delete_bytes(self._quarantine_chunk_path(session_id, i))

        now_iso = datetime.now(timezone.utc).isoformat()
        material_doc = {
            "id": material_id,
            "type": "class_material",
            "subtype": session["subtype"],
            "app_kind": session.get("app_kind"),
            "app_meta": app_manifest,
            "offline_available": not app_manifest or app_manifest.get("network") != "online",
            "title": session["title"],
            "description": session["description"],
            "subject": session["subject"],
            "grade_band": session["grade_band"],
            "unit": session["unit"],
            "tags": session["tags"],
            "owner_id": teacher_id,
            "version": version,
            "filename": session["filename"],
            "extension": session["extension"],
            "mime_type": mime_type,
            "sha256": actual_sha256,
            "size": actual_size,
            "review_status": review_status,
            "security_policy": 2,
            "signature_status": sig_status,
            "scanner_verdict": scanner_verdict,
            "rights_confirmed": True,
            "created_at": now_iso,
            "updated_at": now_iso,
            "published_at": now_iso if review_status == "approved" else None,
            "search_blob": normalize_search_text(
                session["title"], session["description"], session["subject"],
                session["grade_band"], session["unit"], " ".join(session["tags"]),
                session["subtype"], session.get("app_kind") or ""
            ),
        }

        self.db.collection("classMaterials").document(material_id).set(material_doc)
        self.db.collection("classMaterialUploadSessions").document(session_id).update({
            "status": "completed",
            "material_id": material_id,
            "completed_at": now_iso,
        })

        return {
            "id": material_id,
            "version": version,
            "review_status": review_status,
            "filename": session["filename"],
            "size": actual_size,
            "sha256": actual_sha256,
            "note": "애플리케이션은 검토 승인 후 게시됩니다." if is_app else "자료가 성공적으로 게시되었습니다.",
        }

    def abort_upload(self, actor, session_id):
        teacher_id = self._teacher(actor)
        snap = self.db.collection("classMaterialUploadSessions").document(session_id).get()
        if not snap.exists:
            return {"aborted": True}
        session = snap.to_dict() or {}
        if session.get("teacher_id") != teacher_id:
            raise IdentityError("세션 소유 교사만 취소할 수 있습니다.", 403, "SESSION_ACCESS_DENIED")

        total_chunks = session.get("total_chunks", 0)
        for i in range(total_chunks):
            self._delete_bytes(self._quarantine_chunk_path(session_id, i))

        self.db.collection("classMaterialUploadSessions").document(session_id).update({
            "status": "aborted",
            "aborted_at": datetime.now(timezone.utc).isoformat(),
        })
        return {"aborted": True}

    # -------------------------------------------------------------------------
    # Search and View API
    # -------------------------------------------------------------------------

    def search(self, actor, query):
        self._teacher(actor)  # Enforce teacher authentication
        def q(key, default=""):
            val = query.get(key)
            if val is None:
                return default
            if isinstance(val, (list, tuple)):
                return str(val[0]) if val else default
            return str(val)
        needle = normalize_search_text(q("q"))
        subtype = q("subtype", "").lower().strip()
        subject = normalize_search_text(q("subject"))
        grade = normalize_search_text(q("grade"))
        app_kind = q("app_kind", "").strip()
        review_filter = q("review", "").strip()

        docs = self.db.collection("classMaterials").stream()
        results = []
        for doc in docs:
            item = doc.to_dict() or {}
            # Public search only reveals approved materials unless explicitly searching pending review
            if review_filter == "pending_review":
                if item.get("review_status") != "pending_review":
                    continue
            else:
                if item.get("review_status") != "approved" or not self._security_current(item):
                    continue
            if subtype and item.get("subtype") != subtype:
                continue
            if app_kind and item.get("app_kind") != app_kind:
                continue
            if subject and subject not in normalize_search_text(item.get("subject", "")):
                continue
            if grade and grade not in normalize_search_text(item.get("grade_band", "")):
                continue
            if needle:
                blob = item.get("search_blob") or normalize_search_text(
                    item.get("title", ""), item.get("description", ""), item.get("subject", ""),
                    item.get("grade_band", ""), item.get("unit", "")
                )
                if needle not in blob:
                    continue
            results.append(self._sanitize_summary(item))

        results.sort(key=lambda r: r.get("published_at") or r.get("created_at") or "", reverse=True)
        return {"items": results, "total": len(results)}

    def item(self, actor, material_id):
        teacher_id = self._teacher(actor)
        snap = self.db.collection("classMaterials").document(material_id).get()
        if not snap.exists:
            raise IdentityError("수업 자료를 찾을 수 없습니다.", 404, "MATERIAL_NOT_FOUND")
        item = snap.to_dict() or {}
        # Only owner can view withdrawn or unapproved materials
        if (item.get("review_status") != "approved" or not self._security_current(item)) and item.get("owner_id") != teacher_id:
            raise IdentityError("승인되지 않았거나 철회된 자료입니다.", 403, "MATERIAL_UNAVAILABLE")
        return self._sanitize_detail(item, is_owner=(item.get("owner_id") == teacher_id))

    def list_mine(self, actor):
        teacher_id = self._teacher(actor)
        docs = self.db.collection("classMaterials").where("owner_id", "==", teacher_id).stream()
        results = [self._sanitize_summary(doc.to_dict() or {}) for doc in docs]
        results.sort(key=lambda r: r.get("created_at") or "", reverse=True)
        return {"items": results}

    def withdraw(self, actor, material_id):
        teacher_id = self._teacher(actor)
        ref = self.db.collection("classMaterials").document(material_id)
        snap = ref.get()
        if not snap.exists:
            raise IdentityError("수업 자료를 찾을 수 없습니다.", 404, "MATERIAL_NOT_FOUND")
        item = snap.to_dict() or {}
        if item.get("owner_id") != teacher_id:
            raise IdentityError("자료 소유자만 철회할 수 있습니다.", 403, "ACCESS_DENIED")
        now_iso = datetime.now(timezone.utc).isoformat()
        ref.update({
            "review_status": "withdrawn",
            "withdrawn_at": now_iso,
            "updated_at": now_iso,
        })
        drop_quietly(getattr(self, "cover_drop", None), "class_material", material_id)  # MKCOVER
        return {"id": material_id, "review_status": "withdrawn"}

    @staticmethod
    def _security_current(item):
        return (item.get("app_kind") not in {"installer", "os_installer"} or
                (item.get("security_policy") == 2 and item.get("signature_status") == "valid_signed"
                 and item.get("scanner_verdict") == "clean"))

    def review_app(self, actor, material_id, approved, verdict="clean", notes=""):
        """Independent human review for applications."""
        teacher_id = self._teacher(actor)
        ref = self.db.collection("classMaterials").document(material_id)
        snap = ref.get()
        if not snap.exists:
            raise IdentityError("수업 자료를 찾을 수 없습니다.", 404, "MATERIAL_NOT_FOUND")
        item = snap.to_dict() or {}
        if item.get("subtype") != "app":
            raise IdentityError("애플리케이션 유형만 독립 검토 대상입니다.", 400, "NOT_AN_APP")
        if item.get("owner_id") == teacher_id:
            raise IdentityError("작성자 본인은 자신이 올린 애플리케이션을 검토·승인할 수 없습니다.", 403, "SELF_REVIEW_FORBIDDEN")
        if type(approved) is not bool:
            raise IdentityError("승인 여부를 확인해 주세요.", 400, "INVALID_APPROVAL")
        security = {}
        if approved and item.get("app_kind") in {"installer", "os_installer"}:
            raw = self._read_bytes(self._storage_path(material_id, item["version"], item["sha256"]))
            if raw is None or hashlib.sha256(raw).hexdigest() != item["sha256"]:
                raise IdentityError("검토 원본의 무결성을 확인할 수 없습니다.", 409, "MATERIAL_FILE_TAMPERED")
            signature, scan = check_code_signature(raw, item["extension"], item["app_kind"])
            item.update(signature_status=signature, scanner_verdict=scan)
            security = {"security_policy": 2, "signature_status": signature, "scanner_verdict": scan}
            ref.update({**security,"review_status":"pending_review"})
            if item.get("signature_status") != "valid_signed":
                raise IdentityError("유효한 OS 코드 서명이 확인되지 않은 설치 파일은 승인할 수 없습니다.", 400, "UNSIGNED_INSTALLER_REJECTED")
            if item.get("scanner_verdict") != "clean":
                raise IdentityError("보안 검사를 통과하지 못한 설치 파일은 승인할 수 없습니다.", 400, "SCANNER_CHECK_FAILED")
        now_iso = datetime.now(timezone.utc).isoformat()
        status = "approved" if approved else "rejected"
        ref.update({
            "review_status": status,
            "review_verdict": str(verdict)[:100],
            **security,
            "reviewer_id": teacher_id,
            "review_notes": str(notes)[:500],
            "reviewed_at": now_iso,
            "published_at": now_iso if approved else None,
            "updated_at": now_iso,
        })
        return {"id": material_id, "review_status": status}

    # -------------------------------------------------------------------------
    # Download API
    # -------------------------------------------------------------------------

    def _verified_storage_range(self,item,path,range_header):
        blob=self.bucket.blob(path);blob.reload()
        size=int(blob.size);generation=int(blob.generation)
        if size!=int(item.get('size',0)) or not 0<size<=max(SUBTYPE_LIMITS.values()):
            raise IdentityError('게시된 자료의 크기가 변경됐습니다.',409,'MATERIAL_FILE_TAMPERED')
        try:
            bounds=range_header.removeprefix('bytes=').split('-')
            start=int(bounds[0]);end=min(int(bounds[1]) if bounds[1] else size-1,size-1)
            if len(bounds)!=2 or not 0<=start<=end<size:raise ValueError()
        except (ValueError,IndexError):
            raise IdentityError('다운로드 범위를 확인해 주세요.',416,'MATERIAL_RANGE_INVALID')
        if end-start+1>524288:
            raise IdentityError('자료를 작은 조각으로 요청해 주세요.',413,'MATERIAL_CHUNK_TOO_LARGE')
        pinned=self.bucket.blob(path,generation=generation)
        key=(path,generation,item['sha256'])
        # Verify each immutable generation once without buffering the whole
        # file. Other requests then fetch only their bounded byte range.
        with self._range_lock:
            if key not in self._range_verified:
                digest=hashlib.sha256();count=0
                with pinned.open('rb',chunk_size=4*1024*1024,if_generation_match=generation,raw_download=True) as reader:
                    while block:=reader.read(4*1024*1024):
                        count+=len(block)
                        if count>size:raise IdentityError('원본 크기가 변경됐습니다.',409,'MATERIAL_FILE_TAMPERED')
                        digest.update(block)
                if count!=size or digest.hexdigest()!=item['sha256']:
                    raise IdentityError('원본 무결성을 확인하지 못했습니다.',409,'MATERIAL_FILE_TAMPERED')
                if len(self._range_verified)>=128:self._range_verified.pop(next(iter(self._range_verified)))
                self._range_verified[key]=True
        chunk=pinned.download_as_bytes(start=start,end=end,if_generation_match=generation,raw_download=True)
        if len(chunk)!=end-start+1:raise IdentityError('다운로드 조각이 불완전합니다.',409,'MATERIAL_FILE_TAMPERED')
        return {'data':chunk,'filename':item['filename'],'content_type':item['mime_type'],'sha256':item['sha256'],
                'size':size,'range':(start,end,size),'is_partial':True}

    def download(self, actor, material_id, expected_version="", range_header="", *, bounded_range=False):
        result = self._download(actor, material_id, expected_version, range_header,
                                bounded_range=bounded_range)
        # MKPOP: remember the use for the popularity ranking. It never blocks the download,
        # and the owner's own download is not recorded. A browser sends many Range requests
        # for one big file, so only a full response or the first piece (start 0) is recorded.
        span = result.get("range") if isinstance(result, dict) else None
        if result.get("is_partial") and (not span or span[0] != 0):
            return result
        try:
            snap = self.db.collection("classMaterials").document(material_id).get()
            owner_id = (snap.to_dict() or {}).get("owner_id") if snap.exists else None
            MarketplacePopularStore(self.db).record_usage(
                "class_material", material_id, actor.get("id"), "download", owner_id=owner_id)
        except Exception:
            logging.getLogger(__name__).warning("marketplace_usage_failed")
        return result

    def _download(self, actor, material_id, expected_version="", range_header="", *, bounded_range=False):
        teacher_id = self._teacher(actor)
        snap = self.db.collection("classMaterials").document(material_id).get()
        if not snap.exists:
            raise IdentityError("수업 자료를 찾을 수 없습니다.", 404, "MATERIAL_NOT_FOUND")
        item = snap.to_dict() or {}
        if (item.get("review_status") != "approved" or not self._security_current(item)) and item.get("owner_id") != teacher_id:
            raise IdentityError("승인되지 않았거나 철회된 자료입니다.", 403, "MATERIAL_UNAVAILABLE")

        if expected_version and item.get("version") != expected_version:
            raise IdentityError("요청한 버전과 현재 게시된 버전이 다릅니다.", 409, "VERSION_MISMATCH")

        path = self._storage_path(material_id, item["version"], item["sha256"])
        if bounded_range and self.bucket is not None and range_header.startswith('bytes='):
            return self._verified_storage_range(item,path,range_header)
        content = self._read_bytes(path)
        if content is None:
            raise IdentityError("보관소에서 원본 파일을 찾을 수 없습니다.", 404, "MATERIAL_FILE_UNAVAILABLE")

        if hashlib.sha256(content).hexdigest() != item["sha256"]:
            raise IdentityError("게시된 자료가 기록된 무결성 해시와 일치하지 않습니다.", 409, "MATERIAL_FILE_TAMPERED")

        size = len(content)
        # Support HTTP Range requests for resumable downloads
        if range_header and range_header.startswith("bytes="):
            byte_range = range_header.removeprefix("bytes=").split("-")
            start = int(byte_range[0]) if byte_range[0] else 0
            end = int(byte_range[1]) if len(byte_range) > 1 and byte_range[1] else size - 1
            start = max(0, min(start, size - 1))
            end = max(start, min(end, size - 1))
            chunk = content[start:end + 1]
            return {
                "data": chunk,
                "filename": item["filename"],
                "content_type": item["mime_type"],
                "sha256": item["sha256"],
                "size": size,
                "range": (start, end, size),
                "is_partial": True,
            }

        return {
            "data": content,
            "filename": item["filename"],
            "content_type": item["mime_type"],
            "sha256": item["sha256"],
            "size": size,
            "range": None,
            "is_partial": False,
        }

    # -------------------------------------------------------------------------
    # Helpers
    # -------------------------------------------------------------------------

    def _get_teacher_storage_usage(self, teacher_id):
        docs = self.db.collection("classMaterials").where("owner_id", "==", teacher_id).stream()
        total = 0
        for doc in docs:
            item = doc.to_dict() or {}
            if item.get("review_status") != "withdrawn":
                total += int(item.get("size", 0))
        return total

    def _sanitize_summary(self, item):
        return {
            "id": item.get("id"),
            "type": "class_material",
            "subtype": item.get("subtype"),
            "app_kind": item.get("app_kind"),
            "offline_available": item.get("offline_available", True),
            "title": item.get("title"),
            "subject": item.get("subject"),
            "grade_band": item.get("grade_band"),
            "unit": item.get("unit"),
            "tags": item.get("tags", []),
            "version": item.get("version"),
            "filename": item.get("filename"),
            "size": item.get("size"),
            "sha256": item.get("sha256"),
            "review_status": item.get("review_status"),
            "created_at": item.get("created_at"),
            "published_at": item.get("published_at"),
        }

    def _sanitize_detail(self, item, is_owner=False):
        summary = self._sanitize_summary(item)
        summary.update({
            "description": item.get("description", ""),
            "extension": item.get("extension", ""),
            "mime_type": item.get("mime_type", ""),
            "app_meta": item.get("app_meta") if item.get("subtype") == "app" else None,
            "scanner_verdict": item.get("scanner_verdict", "clean"),
            "signature_status": item.get("signature_status", "not_applicable"),
            "is_owner": is_owner,
        })
        return summary
