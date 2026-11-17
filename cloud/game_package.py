"""Pure inspection of uploaded static game module archives."""

import base64
import hashlib
import io
import json
import re
import stat
import zipfile
from html.parser import HTMLParser

from .identity import IdentityError


# These are the same project trust anchors used by the local game installer
# (``서버/game_crypto.py``). No new key is generated or stored here. Static
# modules do not require a signature, but if a package ships ``package.sig`` we
# verify it before the package can be shared or copied.
PROJECT_SIGNING_KEY_ID = "think-grow-project-2026-10"
PROJECT_SIGNING_PUBLIC_KEY_HEX = "03e3f10d410859bf31f53024bdb84b2a20a0a429aa6df6f7f8ddb9aefd7edd00"
TRUSTED_PACKAGE_SIGNING_KEYS = {PROJECT_SIGNING_KEY_ID: PROJECT_SIGNING_PUBLIC_KEY_HEX}
MAX_SIGNATURE_BYTES = 16 * 1024


def _ed25519_verify(signature, message, public_key):
    """Return True/False, or None when the verification dependency is absent."""
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    except ImportError:
        return None
    try:
        Ed25519PublicKey.from_public_bytes(public_key).verify(signature, message)
        return True
    except (InvalidSignature, ValueError):
        return False


def _content_digest(items):
    """Canonical digest over (relative path, file bytes), excluding package.sig.

    This matches ``서버.game_crypto.compute_package_digest`` so a cloud-verified
    signature and a stable catalog-content comparison use the same identity.
    """
    digest = hashlib.sha256(b"think-grow-game-package-v1\0")
    for relative, content in sorted(items, key=lambda item: item[0]):
        digest.update(len(relative).to_bytes(4, "big"))
        digest.update(relative)
        digest.update(len(content).to_bytes(8, "big"))
        digest.update(hashlib.sha256(content).digest())
    return digest.digest()


def _safe_zip_entries(archive):
    """Yield ``(path, ZipInfo)`` for safe regular ZIP files, including package.sig.

    Shared by signature hashing and malware scanning so both apply one set of
    path rules. Unsafe paths, links, encrypted entries and duplicates raise.
    """
    seen = set()
    for info in archive.infolist():
        path = info.filename.replace("\\", "/").rstrip("/")
        if not path:
            continue
        parts = path.split("/")
        if any(part in {"", ".", ".."} or ":" in part for part in parts) or any(ord(ch) < 32 for ch in path):
            raise ValueError("unsafe package path")
        mode = info.external_attr >> 16
        if stat.S_ISLNK(mode) or info.flag_bits & 1:
            raise ValueError("unsupported package entry")
        if info.is_dir():
            continue
        if path in seen:
            raise ValueError("duplicate package path")
        seen.add(path)
        yield path, info


def _zip_content_items(archive):
    """Yield safe, regular ZIP members except the root package.sig."""
    for path, info in _safe_zip_entries(archive):
        if path == "package.sig":
            continue
        yield path.encode("utf-8"), archive.read(info)


def _signature_digest(archive):
    """Match ``서버.game_crypto.compute_package_digest`` byte-for-byte."""
    return _content_digest(list(_zip_content_items(archive)))


def package_content_hash(source_bytes):
    """Stable content identity, independent of ZIP timestamps/compression."""
    try:
        with zipfile.ZipFile(io.BytesIO(source_bytes)) as archive:
            return _signature_digest(archive).hex()
    except (ValueError, zipfile.BadZipFile) as exc:
        raise IdentityError("패키지 내용 식별자를 계산할 수 없습니다.", 400,
                            "PACKAGE_CONTENT_INVALID") from exc


def package_content_hash_from_files(files):
    """Stable identity for the server-managed approved catalog file map."""
    items = []
    seen = set()
    for raw_path, raw_content in (files or {}).items():
        path = str(raw_path).replace("\\", "/").rstrip("/")
        parts = path.split("/")
        if (not path or any(part in {"", ".", ".."} or ":" in part for part in parts)
                or any(ord(ch) < 32 for ch in path) or path in seen or path == "package.sig"):
            raise IdentityError("승인 카탈로그 파일 경로가 올바르지 않습니다.", 500,
                                "CATALOG_CONTENT_INVALID")
        seen.add(path)
        content = raw_content.encode("utf-8") if isinstance(raw_content, str) else bytes(raw_content)
        items.append((path.encode("utf-8"), content))
    return _content_digest(items).hex()


_DATA_SCRIPT_TYPES = {"application/json", "application/ld+json"}
_URL_ATTRS = {"href", "src", "action", "formaction"}


class _InlineScriptParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.findings = []
        self._script = None  # (has_src, is_data, text parts) while inside <script>

    def _add(self, message):
        if message not in self.findings:
            self.findings.append(message)

    def handle_starttag(self, tag, attrs):
        values = {}
        for name, value in attrs:
            name = (name or "").lower()
            values.setdefault(name, value or "")
            if name.startswith("on"):
                self._add(f"이벤트 속성({name})을 쓸 수 없습니다.")
            elif name in _URL_ATTRS:
                compact = re.sub(r"\s+", "", value or "").lower()
                if compact.startswith("javascript:"):
                    self._add("javascript: 주소를 쓸 수 없습니다.")
        if tag == "script":
            kind = values.get("type", "").strip().lower().split(";")[0].strip()
            self._script = ("src" in values and bool(values["src"].strip()),
                            kind in _DATA_SCRIPT_TYPES, [])

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag == "script":
            self.handle_endtag(tag)

    def handle_data(self, data):
        if self._script is not None:
            self._script[2].append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self._script is not None:
            has_src, is_data, parts = self._script
            self._script = None
            if not has_src and not is_data and "".join(parts).strip():
                self._add("인라인 <script> 코드를 쓸 수 없습니다.")

    def finish(self):
        self.close()
        if self._script is not None:
            self.handle_endtag("script")


def inline_script_findings(path, data):
    """Return short Korean problem sentences for inline script in an HTML file.

    Only ``.html``/``.htm`` files are inspected. The strong CSP on uploaded game
    content (``script-src 'self'``) blocks inline code, so such packages are
    refused at submission. A parser failure is itself a finding.
    """
    if not str(path).lower().endswith((".html", ".htm")):
        return []
    try:
        try:
            text = bytes(data).decode("utf-8-sig")
        except UnicodeDecodeError:
            text = bytes(data).decode("utf-8-sig", errors="replace")
        parser = _InlineScriptParser()
        parser.feed(text)
        parser.finish()
        return list(parser.findings)
    except Exception:
        return ["HTML을 해석할 수 없어 인라인 스크립트 여부를 확인하지 못했습니다."]


def package_inline_script_findings(source_bytes):
    """Return ``[(path, [findings...])]`` for every HTML file in a ZIP package."""
    result = []
    try:
        with zipfile.ZipFile(io.BytesIO(source_bytes)) as archive:
            for path, info in _safe_zip_entries(archive):
                if not path.lower().endswith((".html", ".htm")):
                    continue
                found = inline_script_findings(path, archive.read(info))
                if found:
                    result.append((path, found))
    except (ValueError, zipfile.BadZipFile):
        result.append(("(zip)", ["패키지를 읽을 수 없어 인라인 스크립트 여부를 확인하지 못했습니다."]))
    return result


def inspect_package_signature(source_bytes, *, trusted_keys=None):
    """Inspect an optional root ``package.sig`` without touching service state.

    ``status`` is one of ``not_present``, ``verified``, ``invalid``, or
    ``unavailable``. A static package without a signature remains valid, matching
    the existing static-module contract; a present but invalid signature never is.
    """
    keys = TRUSTED_PACKAGE_SIGNING_KEYS if trusted_keys is None else trusted_keys
    try:
        with zipfile.ZipFile(io.BytesIO(source_bytes)) as archive:
            signatures = [info for info in archive.infolist()
                          if not info.is_dir()
                          and info.filename.replace("\\", "/").rstrip("/") == "package.sig"]
            if not signatures:
                return {"status": "not_present", "key_id": None, "reason": None}
            if len(signatures) != 1 or signatures[0].file_size > MAX_SIGNATURE_BYTES:
                return {"status": "invalid", "key_id": None,
                        "reason": "package.sig가 중복되었거나 너무 큽니다."}
            try:
                data = json.loads(archive.read(signatures[0]).decode("utf-8"))
            except (UnicodeError, ValueError):
                return {"status": "invalid", "key_id": None,
                        "reason": "package.sig가 올바른 JSON이 아닙니다."}
            if not isinstance(data, dict):
                return {"status": "invalid", "key_id": None,
                        "reason": "package.sig는 JSON 객체여야 합니다."}
            key_id = data.get("key_id")
            public_hex = data.get("public_key")
            signature_hex = data.get("signature")
            digest_hex = data.get("package_digest")
            if not all(isinstance(value, str) and value
                       for value in (key_id, public_hex, signature_hex, digest_hex)):
                return {"status": "invalid", "key_id": key_id,
                        "reason": "package.sig 필수 필드가 누락되었습니다."}
            expected = keys.get(key_id)
            if not isinstance(expected, str) or public_hex.lower() != expected.lower():
                return {"status": "invalid", "key_id": key_id,
                        "reason": "신뢰할 수 없는 서명 키 또는 공개키입니다."}
            try:
                public_key = bytes.fromhex(public_hex)
                signature = bytes.fromhex(signature_hex)
                claimed = bytes.fromhex(digest_hex)
                computed = _signature_digest(archive)
            except (ValueError, zipfile.BadZipFile):
                return {"status": "invalid", "key_id": key_id,
                        "reason": "패키지 서명 다이제스트를 계산할 수 없습니다."}
            if len(public_key) != 32 or len(signature) != 64 or len(claimed) != 32:
                return {"status": "invalid", "key_id": key_id,
                        "reason": "서명 필드 길이가 올바르지 않습니다."}
            if claimed != computed:
                return {"status": "invalid", "key_id": key_id,
                        "reason": "서명 이후 패키지 내용이 변경되었습니다."}
            verified = _ed25519_verify(signature, computed, public_key)
            if verified is None:
                return {"status": "unavailable", "key_id": key_id,
                        "reason": "Ed25519 검증 라이브러리를 사용할 수 없습니다."}
            if not verified:
                return {"status": "invalid", "key_id": key_id,
                        "reason": "Ed25519 서명 검증에 실패했습니다."}
            return {"status": "verified", "key_id": key_id, "reason": None}
    except zipfile.BadZipFile:
        return {"status": "invalid", "key_id": None,
                "reason": "손상되었거나 유효하지 않은 ZIP 아카이브입니다."}


def inspect_package(payload_or_bytes, *, approved_catalog, prohibited_extensions, windows_device_names):
    """Validate an archive without touching Firestore, Storage, or service state.

    Catalog data and platform-specific deny lists are supplied by the caller so
    this module remains independent from the game room and install services.
    """
    reasons = []
    warnings = []
    manifest_data = None

    if isinstance(payload_or_bytes, (bytes, bytearray)):
        source_bytes = bytes(payload_or_bytes)
    elif isinstance(payload_or_bytes, dict):
        if "catalog_id" in payload_or_bytes:
            catalog_id = payload_or_bytes["catalog_id"]
            item = next((entry for entry in approved_catalog if entry["id"] == catalog_id), None)
            if not item:
                raise IdentityError("카탈로그 항목을 찾을 수 없습니다.", 404, "CATALOG_NOT_FOUND")
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w") as archive:
                for filename, content in item["package_files"].items():
                    # Fixed metadata keeps approved-catalog bytes stable across
                    # installs; ZIP's default date_time is wall-clock based.
                    info = zipfile.ZipInfo(filename, date_time=(1980, 1, 1, 0, 0, 0))
                    info.compress_type = zipfile.ZIP_STORED
                    archive.writestr(info, content)
            source_bytes = buffer.getvalue()
        elif "package_base64" in payload_or_bytes:
            try:
                source_bytes = base64.b64decode(payload_or_bytes["package_base64"])
            except Exception as exc:
                raise IdentityError("올바른 Base64 패키지가 아닙니다.", 400, "INVALID_PACKAGE") from exc
        else:
            raise IdentityError("올바른 패키지 데이터 또는 catalog_id가 필요합니다.", 400, "INVALID_REQUEST")
    else:
        raise IdentityError("지원하지 않는 패키지 형식입니다.", 400, "INVALID_REQUEST")

    if len(source_bytes) > 50 * 1024 * 1024:
        raise IdentityError("패키지 용량이 최대 허용치(50MB)를 초과했습니다.", 413, "PACKAGE_TOO_LARGE")

    total_unpacked_size = 0
    file_count = 0

    try:
        with zipfile.ZipFile(io.BytesIO(source_bytes)) as archive:
            infolist = archive.infolist()
            if len(infolist) > 1000:
                raise IdentityError("파일 개수(1,000개)를 초과했습니다.", 400, "FILE_COUNT_EXCEEDED")

            for info in infolist:
                normalized_path = info.filename.replace("\\", "/").rstrip("/")
                if not normalized_path:
                    continue

                # Zip-Slip defense
                parts = normalized_path.split("/")
                if any(part in {".", ".."} or ":" in part for part in parts):
                    raise IdentityError(
                        f"경로 순회 문자가 감지되었습니다: {normalized_path}", 400, "ZIP_SLIP_DETECTED"
                    )

                for part in parts:
                    base_name = part.split(".")[0].lower()
                    if base_name in windows_device_names:
                        raise IdentityError(f"예약 파일명입니다: {part}", 400, "RESERVED_DEVICE_NAME")

                if info.is_dir():
                    continue

                file_count += 1
                total_unpacked_size += info.file_size
                if total_unpacked_size > 200 * 1024 * 1024:
                    raise IdentityError("압축 해제 용량이 200MB를 초과했습니다.", 400, "UNPACKED_SIZE_EXCEEDED")

                suffix = "." + normalized_path.split(".")[-1].lower() if "." in normalized_path else ""
                if suffix in prohibited_extensions:
                    reasons.append(f"금지된 실행 파일 확장자입니다: {normalized_path}")

                if normalized_path == "manifest.json":
                    try:
                        manifest_data = json.loads(archive.read(info).decode("utf-8"))
                    except Exception:
                        reasons.append("manifest.json 파일 형식이 올바르지 않습니다.")

    except zipfile.BadZipFile as exc:
        raise IdentityError("손상되었거나 유효하지 않은 ZIP 아카이브입니다.", 400, "BAD_ZIP_FILE") from exc

    if not manifest_data:
        reasons.append("manifest.json 파일이 누락되었습니다.")

    return {
        "valid": len(reasons) == 0,
        "reasons": reasons,
        "warnings": warnings,
        "file_count": file_count,
        "unpacked_size": total_unpacked_size,
        "sha256": hashlib.sha256(source_bytes).hexdigest(),
        "manifest": manifest_data,
        "_source_bytes": source_bytes,
    }
