"""Safe PDF/PPTX upload validation for the online inquiry workspace."""
import io
import os
import zipfile

from .identity import IdentityError


class InquiryFileValidationMixin:
    """Validate submitted files without accessing identity, Firestore, or Storage."""

    MAX_FILE_BYTES = 20 * 1024 * 1024
    MAX_UNCOMPRESSED_BYTES = 60 * 1024 * 1024

    def _sanitize_pdf(self, file_bytes: bytes) -> None:
        if not file_bytes.startswith(b"%PDF-"):
            raise IdentityError("파일 내용이 올바른 PDF 형식이 아닙니다.", 400, "INVALID_FILE_CONTENT")
        if len(file_bytes) < 32:
            raise IdentityError("손상되었거나 너무 짧은 PDF 파일입니다.", 400, "INVALID_FILE_CONTENT")

    def _sanitize_pptx(self, file_bytes: bytes) -> None:
        try:
            zf = zipfile.ZipFile(io.BytesIO(file_bytes))
        except Exception as e:
            raise IdentityError("손상되었거나 올바르지 않은 PPTX 파일입니다.", 400, "INVALID_PPTX") from e

        with zf:
            infolist = zf.infolist()
            if not infolist:
                raise IdentityError("비어 있는 프레젠테이션 파일입니다.", 400, "EMPTY_PPTX")

            total_uncompressed = 0
            total_compressed = 0
            disallowed_extensions = (
                ".bin", ".exe", ".dll", ".bat", ".cmd", ".msi", ".vbs", ".js", ".ps1", ".scr", ".com", ".pif"
            )

            for info in infolist:
                filename = info.filename
                if ".." in filename or filename.startswith("/") or filename.startswith("\\") or filename.startswith("~"):
                    raise IdentityError("보안상 안전하지 않은 파일 경로가 포함되어 있습니다.", 400, "INSECURE_PPTX_PATH")

                lower_name = filename.lower()
                if "vbaproject.bin" in lower_name or any(lower_name.endswith(ext) for ext in disallowed_extensions):
                    raise IdentityError("매크로 또는 실행 파일이 포함된 프레젠테이션은 업로드할 수 없습니다.", 400, "MACRO_EXEC_DISALLOWED")

                total_uncompressed += info.file_size
                total_compressed += info.compress_size

                if info.file_size > 30 * 1024 * 1024:
                    raise IdentityError("단일 슬라이드 또는 내부 파일 크기가 너무 큽니다.", 413, "ZIP_BOMB_DETECTED")


            if total_uncompressed > self.MAX_UNCOMPRESSED_BYTES:
                raise IdentityError("압축 해제 크기가 안전 기준(60MB)을 초과했습니다.", 413, "ZIP_BOMB_DETECTED")

            ratio = total_uncompressed / max(1, total_compressed)
            if ratio > 100.0 and total_uncompressed > 1024 * 1024:
                raise IdentityError("압축률이 비정상적으로 높아 업로드할 수 없습니다.", 400, "SUSPICIOUS_COMPRESSION_RATIO")
            for info in infolist:
                lower_name = info.filename.lower()
                if lower_name.endswith(".xml") or lower_name.endswith(".rels"):
                    entry_bytes = zf.read(info)
                    entry_upper = entry_bytes.upper()
                    if b"<!DOCTYPE" in entry_upper or b"<!ENTITY" in entry_upper:
                        raise IdentityError("보안상 안전하지 않은 XML 선언(DTD/ENTITY)이 포함되어 있습니다.", 400, "XXE_DETECTED")

    def _validate_file_upload(self, filename: str, file_bytes: bytes) -> tuple[str, str]:
        if not file_bytes or len(file_bytes) == 0:
            raise IdentityError("파일 내용이 비어 있습니다.", 400, "EMPTY_FILE")

        if len(file_bytes) > self.MAX_FILE_BYTES:
            raise IdentityError("파일 크기가 허용 범위(20MB)를 초과했습니다.", 413, "REQUEST_TOO_LARGE")

        clean_name = os.path.basename(filename.strip().replace("\\", "/"))
        if not clean_name or len(clean_name) > 150:
            raise IdentityError("파일 이름을 확인해 주세요.", 400, "INVALID_FILENAME")

        if any(c in clean_name for c in "\r\n\x00"):
            raise IdentityError("파일 이름에 유효하지 않은 문자가 포함되어 있습니다.", 400, "INVALID_FILENAME")

        if "." not in clean_name:
            raise IdentityError("파일 확장자가 누락되었습니다.", 400, "INVALID_FILE_TYPE")

        ext = clean_name.rsplit(".", 1)[-1].lower()

        if ext == "ppt":
            raise IdentityError(
                "옛날 PPT 형식(.ppt)은 지원되지 않습니다. PowerPoint에서 '다른 이름으로 저장'을 눌러 .pptx 또는 .pdf로 변환한 후 올려주세요.",
                400,
                "PPT_NOT_SUPPORTED",
            )

        if ext not in ("pdf", "pptx"):
            raise IdentityError(
                "PDF(.pdf) 또는 PowerPoint(.pptx) 파일만 제출할 수 있습니다.",
                400,
                "INVALID_FILE_TYPE",
            )

        if ext == "pdf":
            self._sanitize_pdf(file_bytes)
            file_type = "pdf"
        else:
            if not file_bytes.startswith(b"PK\x03\x04"):
                raise IdentityError("파일 내용이 올바른 PPTX 형식이 아닙니다.", 400, "INVALID_FILE_CONTENT")
            self._sanitize_pptx(file_bytes)
            file_type = "pptx"

        return clean_name, file_type
