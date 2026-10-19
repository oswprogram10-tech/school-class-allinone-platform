"""Pure inspection of uploaded static game module archives."""

import base64
import hashlib
import io
import json
import zipfile

from .identity import IdentityError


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
                    archive.writestr(filename, content)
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
