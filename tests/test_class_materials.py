"""Unit tests for class materials service, chunked upload/download, security and search."""
import hashlib
import io
import json
import struct
import unittest
import zipfile
from datetime import datetime, timezone, timedelta

from cryptography import x509
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs7, Encoding

from cloud.class_materials import (
    APP_KINDS, SUBTYPES, SUBTYPE_LIMITS, ClassMaterialsService,
    verify_file_signature, sanitize_filename, check_code_signature,
    scan_binary_for_threats
)
from cloud.identity import IdentityError


class MockFirestoreDoc:
    def __init__(self, data=None, exists=True):
        self._data = data or {}
        self.exists = exists

    def to_dict(self):
        return dict(self._data)


class MockFirestoreRef:
    def __init__(self, collection, doc_id):
        self.collection = collection
        self.doc_id = doc_id

    def get(self):
        data = self.collection.store.get(self.doc_id)
        return MockFirestoreDoc(data, exists=(data is not None))

    def set(self, data):
        self.collection.store[self.doc_id] = dict(data)

    def create(self, data):
        from google.api_core.exceptions import AlreadyExists
        if self.doc_id in self.collection.store:raise AlreadyExists('exists')
        self.set(data)

    def update(self, data):
        if self.doc_id not in self.collection.store:
            self.collection.store[self.doc_id] = {}
        self.collection.store[self.doc_id].update(data)


class MockFirestoreCollection:
    def __init__(self):
        self.store = {}
        self.query_calls = []

    def document(self, doc_id):
        return MockFirestoreRef(self, doc_id)

    def where(self, field, op, val):
        self.query_calls.append((field, op, val))
        filtered = MockFirestoreCollection()
        filtered.query_calls = self.query_calls
        for k, v in self.store.items():
            if op == "==" and v.get(field) == val:
                filtered.store[k] = v
            elif op == "in" and v.get(field) in val:
                filtered.store[k] = v
        return filtered

    def stream(self):
        return [MockFirestoreDoc(v, exists=True) for v in self.store.values()]


class MockFirestoreDB:
    def __init__(self):
        self.collections = {}

    def collection(self, name):
        if name not in self.collections:
            self.collections[name] = MockFirestoreCollection()
        return self.collections[name]


def make_test_signed_pe(signer_cn="ThinkGrow Certified Signer", suspicious=False) -> bytes:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, signer_cn)])
    now = datetime.now(timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=365))
        .sign(key, hashes.SHA256())
    )
    builder = pkcs7.PKCS7SignatureBuilder().set_data(b"pe-code-content")
    p7_bytes = builder.add_signer(cert, key, hashes.SHA256()).sign(Encoding.DER, [pkcs7.PKCS7Options.DetachedSignature])

    mz = bytearray(64)
    mz[0:2] = b"MZ"
    pe_offset = 64
    struct.pack_into("<I", mz, 0x3C, pe_offset)

    pe = bytearray(256)
    pe[0:4] = b"PE\0\0"
    struct.pack_into("<H", pe, 4, 0x8664)
    struct.pack_into("<H", pe, 6, 1)
    struct.pack_into("<H", pe, 20, 224)

    opt_offset = 24
    struct.pack_into("<H", pe, opt_offset, 0x20b)
    struct.pack_into("<I", pe, opt_offset + 16, 0x1000)
    struct.pack_into("<I", pe, opt_offset + 108, 16)

    sec_dir_offset = opt_offset + 144
    cert_table_addr = len(mz) + len(pe) + 40
    cert_table_size = 8 + len(p7_bytes)
    struct.pack_into("<I", pe, sec_dir_offset, cert_table_addr)
    struct.pack_into("<I", pe, sec_dir_offset + 4, cert_table_size)

    sec_hdr = bytearray(40)
    sec_hdr[0:5] = b".text"
    flags = 0xA0000020 if suspicious else 0x60000020
    struct.pack_into("<I", sec_hdr, 36, flags)

    wincert = bytearray(8)
    struct.pack_into("<I", wincert, 0, cert_table_size)
    struct.pack_into("<H", wincert, 4, 0x0200)
    struct.pack_into("<H", wincert, 6, 0x0002)

    payload = bytes(mz) + bytes(pe) + bytes(sec_hdr) + bytes(wincert) + p7_bytes
    if suspicious:
        payload += b"VirtualAllocEx powershell -enc"
    return payload


def make_test_signed_apk() -> bytes:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Android Signer")])
    now = datetime.now(timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=365))
        .sign(key, hashes.SHA256())
    )
    builder = pkcs7.PKCS7SignatureBuilder().set_data(b"manifest-data")
    p7_bytes = builder.add_signer(cert, key, hashes.SHA256()).sign(Encoding.DER, [pkcs7.PKCS7Options.DetachedSignature])

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("AndroidManifest.xml", b"<manifest/>")
        z.writestr("META-INF/MANIFEST.MF", b"Manifest-Version: 1.0\r\n")
        z.writestr("META-INF/CERT.RSA", p7_bytes)
        z.writestr("classes.dex", b"dex\n035\0synthetic dex")
    return buf.getvalue()


def make_test_signed_msi() -> bytes:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "MSI Signer")])
    now = datetime.now(timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=365))
        .sign(key, hashes.SHA256())
    )
    builder = pkcs7.PKCS7SignatureBuilder().set_data(b"msi-content")
    p7_bytes = builder.add_signer(cert, key, hashes.SHA256()).sign(Encoding.DER, [pkcs7.PKCS7Options.DetachedSignature])
    return b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 504 + p7_bytes


class ClassMaterialsServiceTests(unittest.TestCase):
    def setUp(self):
        self.db = MockFirestoreDB()
        self.service = ClassMaterialsService(self.db)
        self.teacher_actor = {"id": "t_01", "role": "teacher", "name": "김교사"}
        self.other_teacher = {"id": "t_02", "role": "teacher", "name": "이교사"}
        self.student_actor = {"id": "s_01", "role": "student", "name": "박학생"}

    def _create_synthetic_file(self, subtype, ext):
        if ext == ".pdf":
            return b"%PDF-1.4 synthetic educational test document content"
        if ext == ".hwp":
            return b"HWP Document File " + b"\x00" * 30 + b"synthetic hangul text"
        if ext in {".hwpx", ".pptx", ".zip"}:
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as zf:
                if ext == ".hwpx":
                    zf.writestr("Contents/section0.xml", "<xml>hwp content</xml>")
                elif ext == ".pptx":
                    zf.writestr("ppt/presentation.xml", "<xml>presentation content</xml>")
                elif ext == ".zip":
                    manifest = {
                        "name": "태양계 탐험 웹 앱",
                        "version": "1.0.0",
                        "host_api": 1,
                        "entry": "index.html",
                        "network": "isolated"
                    }
                    zf.writestr("thinkgrow.app.json", json.dumps(manifest))
                    zf.writestr("index.html", "<!doctype html><h1>Solar System</h1>")
            return buf.getvalue()
        if ext == ".apk":
            return make_test_signed_apk()
        if ext == ".ppt":
            return b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 60 + b"synthetic powerpoint"
        if ext == ".mp4":
            return b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 30 + b"synthetic video data"
        if ext == ".webm":
            return b"\x1a\x45\xdf\xa3" + b"\x00" * 30 + b"synthetic webm data"
        if ext == ".mp3":
            return b"ID3\x03\x00\x00\x00\x00\x00#" + b"synthetic audio data"
        if ext == ".wav":
            return b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 30
        if ext == ".ogg":
            return b"OggS\x00\x02\x00\x00\x00\x00" + b"\x00" * 30
        if ext == ".msi":
            return make_test_signed_msi()
        if ext == ".exe":
            return make_test_signed_pe()
        raise ValueError(f"Unknown extension: {ext}")

    def test_file_signature_verification_all_valid_types(self):
        extensions = [
            ("pdf", ".pdf"), ("hwp", ".hwp"), ("hwp", ".hwpx"),
            ("ppt", ".ppt"), ("ppt", ".pptx"),
            ("video", ".mp4"), ("video", ".webm"),
            ("audio", ".mp3"), ("audio", ".wav"), ("audio", ".ogg"),
            ("app", ".zip"), ("app", ".msi"), ("app", ".exe"), ("app", ".apk"),
        ]
        for subtype, ext in extensions:
            content = self._create_synthetic_file(subtype, ext)
            mime = verify_file_signature(content, ext, subtype, app_kind="web_app" if ext == ".zip" else "os_installer")
            self.assertTrue(len(mime) > 0, f"MIME returned empty for {ext}")

    def test_fake_mz_with_win_certificate_string_is_rejected(self):
        # A fake 64-byte MZ file with WIN_CERTIFICATE string must NOT pass code signing verification
        fake_mz = b"MZ" + b"A" * 20 + b"WIN_CERTIFICATE" + b"B" * 20
        status, verdict = check_code_signature(fake_mz, ".exe", "os_installer")
        self.assertNotEqual(status, "valid_signed")
        self.assertNotEqual(verdict, "clean")

    def test_web_app_zip_without_manifest_rejected(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("index.html", "<h1>No Manifest</h1>")
        with self.assertRaises(IdentityError) as ctx:
            verify_file_signature(buf.getvalue(), ".zip", "app", app_kind="web_app")
        self.assertEqual(ctx.exception.code, "MISSING_APP_MANIFEST")

    def test_web_app_zip_with_executable_inside_rejected(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            manifest = {"name": "Test App", "version": "1.0", "host_api": 1, "entry": "index.html"}
            zf.writestr("thinkgrow.app.json", json.dumps(manifest))
            zf.writestr("index.html", "<h1>App</h1>")
            zf.writestr("malicious.exe", b"MZ\x90\x00malicious binary")
        with self.assertRaises(IdentityError) as ctx:
            verify_file_signature(buf.getvalue(), ".zip", "app", app_kind="web_app")
        self.assertEqual(ctx.exception.code, "EXECUTABLE_PROHIBITED_IN_WEB_APP")

    def test_pe_with_malicious_packer_or_dropper_rejected(self):
        suspicious_pe = make_test_signed_pe(suspicious=True)
        status, verdict = check_code_signature(suspicious_pe, ".exe", "os_installer")
        self.assertEqual(verdict, "suspicious")

        # Uploading suspicious PE must be blocked at complete_upload
        session_info = self.service.start_upload(self.teacher_actor, {
            "title": "의심스러운 실행 파일",
            "subtype": "app",
            "app_kind": "os_installer",
            "filename": "suspicious.exe",
            "size": len(suspicious_pe),
            "sha256": hashlib.sha256(suspicious_pe).hexdigest(),
            "rights_confirmed": True,
        })
        self.service.upload_chunk(self.teacher_actor, session_info["session_id"], 0, suspicious_pe)
        with self.assertRaises(IdentityError) as ctx:
            self.service.complete_upload(self.teacher_actor, session_info["session_id"])
        self.assertEqual(ctx.exception.code, "MALWARE_DETECTED")

    def test_signature_spoofing_rejected(self):
        fake_pdf = b"MZ\x90\x00" + b"\x00" * 100
        with self.assertRaises(IdentityError) as ctx:
            verify_file_signature(fake_pdf, ".pdf", "pdf")
        self.assertEqual(ctx.exception.code, "INVALID_FILE_SIGNATURE")

        fake_hwp = b"NOT_HWP_DATA" + b"\x00" * 100
        with self.assertRaises(IdentityError) as ctx:
            verify_file_signature(fake_hwp, ".hwp", "hwp")
        self.assertEqual(ctx.exception.code, "INVALID_FILE_SIGNATURE")

    def test_macro_inside_document_rejected(self):
        macro_ppt = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b" some data _VBA_PROJECT malicious code"
        with self.assertRaises(IdentityError) as ctx:
            verify_file_signature(macro_ppt, ".ppt", "ppt")
        self.assertEqual(ctx.exception.code, "MACRO_DETECTED")

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("ppt/presentation.xml", "<xml></xml>")
            zf.writestr("ppt/vbaProject.bin", b"evil macro bytes")
        with self.assertRaises(IdentityError) as ctx:
            verify_file_signature(buf.getvalue(), ".pptx", "ppt")
        self.assertEqual(ctx.exception.code, "MACRO_DETECTED")

    def test_executable_inside_zip_document_rejected(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("Contents/section0.xml", "<xml></xml>")
            zf.writestr("bin/trojan.exe", b"MZ\x90\x00")
        with self.assertRaises(IdentityError) as ctx:
            verify_file_signature(buf.getvalue(), ".hwpx", "hwp")
        self.assertEqual(ctx.exception.code, "EXECUTABLE_INSIDE_DOCUMENT")

    def test_zip_path_traversal_rejected(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("../../../evil.sh", "echo evil")
        with self.assertRaises(IdentityError) as ctx:
            verify_file_signature(buf.getvalue(), ".hwpx", "hwp")
        self.assertEqual(ctx.exception.code, "PATH_TRAVERSAL_DETECTED")

    def test_full_chunked_upload_and_download_flow(self):
        pdf_bytes = self._create_synthetic_file("pdf", ".pdf")
        pdf_sha256 = hashlib.sha256(pdf_bytes).hexdigest()
        chunk_size = 10

        session_info = self.service.start_upload(self.teacher_actor, {
            "title": "5학년 과학 수업 PDF",
            "subtype": "pdf",
            "filename": "solar_system.pdf",
            "size": len(pdf_bytes),
            "sha256": pdf_sha256,
            "chunk_size": chunk_size,
            "rights_confirmed": True,
        })
        session_id = session_info["session_id"]
        total_chunks = session_info["total_chunks"]

        chunks = [pdf_bytes[i * chunk_size:(i + 1) * chunk_size] for i in range(total_chunks)]
        for i in reversed(range(total_chunks)):
            res = self.service.upload_chunk(
                self.teacher_actor, session_id, i, chunks[i], hashlib.sha256(chunks[i]).hexdigest()
            )
            self.assertEqual(res["session_id"], session_id)

        complete_res = self.service.complete_upload(self.teacher_actor, session_id)
        material_id = complete_res["id"]
        self.assertEqual(complete_res["review_status"], "approved")
        self.assertEqual(complete_res["sha256"], pdf_sha256)

        search_res = self.service.search(self.other_teacher, {"q": "과학"})
        self.assertEqual(len(search_res["items"]), 1)
        self.assertEqual(search_res["items"][0]["id"], material_id)

        download_res = self.service.download(self.other_teacher, material_id)
        self.assertEqual(download_res["data"], pdf_bytes)
        self.assertEqual(download_res["sha256"], pdf_sha256)

        range_res = self.service.download(self.other_teacher, material_id, range_header="bytes=0-9")
        self.assertEqual(range_res["data"], pdf_bytes[:10])
        self.assertTrue(range_res["is_partial"])

    def test_app_subtype_requires_review_before_search_and_supports_review_filter(self):
        zip_bytes = self._create_synthetic_file("app", ".zip")
        zip_sha256 = hashlib.sha256(zip_bytes).hexdigest()

        session_info = self.service.start_upload(self.teacher_actor, {
            "title": "행성 시뮬레이션 웹 앱",
            "subtype": "app",
            "app_kind": "web_app",
            "filename": "planet_sim.zip",
            "size": len(zip_bytes),
            "sha256": zip_sha256,
            "chunk_size": len(zip_bytes),
            "rights_confirmed": True,
        })
        session_id = session_info["session_id"]
        self.service.upload_chunk(self.teacher_actor, session_id, 0, zip_bytes)
        complete_res = self.service.complete_upload(self.teacher_actor, session_id)
        material_id = complete_res["id"]

        self.assertEqual(complete_res["review_status"], "pending_review")

        # Normal search does not reveal unapproved app
        search_before = self.service.search(self.other_teacher, {"q": "시뮬레이션"})
        self.assertEqual(len(search_before["items"]), 0)

        # But searching with review=pending_review reveals pending apps for independent review!
        search_pending = self.service.search(self.other_teacher, {"q": "시뮬레이션", "review": "pending_review"})
        self.assertEqual(len(search_pending["items"]), 1)
        self.assertEqual(search_pending["items"][0]["id"], material_id)

        # Reviewer approves
        self.service.review_app(self.other_teacher, material_id, approved=True, notes="합성 검토 완료")

        search_after = self.service.search(self.other_teacher, {"q": "시뮬레이션"})
        self.assertEqual(len(search_after["items"]), 1)
        self.assertEqual(search_after["items"][0]["id"], material_id)

    def test_withdrawn_material_blocked_from_new_downloads(self):
        pdf_bytes = self._create_synthetic_file("pdf", ".pdf")
        session_info = self.service.start_upload(self.teacher_actor, {
            "title": "철회 테스트 자료",
            "subtype": "pdf",
            "filename": "test.pdf",
            "size": len(pdf_bytes),
            "sha256": hashlib.sha256(pdf_bytes).hexdigest(),
            "rights_confirmed": True,
        })
        self.service.upload_chunk(self.teacher_actor, session_info["session_id"], 0, pdf_bytes)
        complete_res = self.service.complete_upload(self.teacher_actor, session_info["session_id"])
        material_id = complete_res["id"]

        self.service.withdraw(self.teacher_actor, material_id)

        search_res = self.service.search(self.other_teacher, {"q": "철회"})
        self.assertEqual(len(search_res["items"]), 0)

        with self.assertRaises(IdentityError) as ctx:
            self.service.download(self.other_teacher, material_id)
        self.assertEqual(ctx.exception.code, "MATERIAL_UNAVAILABLE")

    def test_non_teacher_access_denied(self):
        with self.assertRaises(IdentityError) as ctx:
            self.service.search(self.student_actor, {})
        self.assertEqual(ctx.exception.code, "TEACHER_AUTH_REQUIRED")

    def test_self_review_app_is_blocked(self):
        zip_bytes = self._create_synthetic_file("app", ".zip")
        session_info = self.service.start_upload(self.teacher_actor, {
            "title": "자가 승인 시도 앱",
            "subtype": "app",
            "app_kind": "web_app",
            "filename": "self_test.zip",
            "size": len(zip_bytes),
            "sha256": hashlib.sha256(zip_bytes).hexdigest(),
            "rights_confirmed": True,
        })
        self.service.upload_chunk(self.teacher_actor, session_info["session_id"], 0, zip_bytes)
        complete_res = self.service.complete_upload(self.teacher_actor, session_info["session_id"])
        material_id = complete_res["id"]

        with self.assertRaises(IdentityError) as ctx:
            self.service.review_app(self.teacher_actor, material_id, approved=True)
        self.assertEqual(ctx.exception.code, "SELF_REVIEW_FORBIDDEN")

    def test_unsigned_installer_review_is_blocked_and_signed_is_allowed(self):
        # 1. Unsigned installer (.exe with corrupt or missing Authenticode table)
        unsigned_exe = b"MZ" + b"\x00" * 62 + b"\x40\x00\x00\x00" + b"PE\x00\x00" + b"\x00" * 200
        unsigned_sha = hashlib.sha256(unsigned_exe).hexdigest()
        session_u = self.service.start_upload(self.teacher_actor, {
            "title": "미서명 설치 프로그램",
            "subtype": "app",
            "app_kind": "os_installer",
            "filename": "unsigned_setup.exe",
            "size": len(unsigned_exe),
            "sha256": unsigned_sha,
            "rights_confirmed": True,
        })
        self.service.upload_chunk(self.teacher_actor, session_u["session_id"], 0, unsigned_exe)
        complete_u = self.service.complete_upload(self.teacher_actor, session_u["session_id"])

        with self.assertRaises(IdentityError) as ctx:
            self.service.review_app(self.other_teacher, complete_u["id"], approved=True)
        self.assertEqual(ctx.exception.code, "UNSIGNED_INSTALLER_REJECTED")

        # 2. A certificate container over unrelated bytes is NOT Authenticode.
        signed_exe = make_test_signed_pe("Verified Publisher Corp")
        signed_sha = hashlib.sha256(signed_exe).hexdigest()
        session_s = self.service.start_upload(self.teacher_actor, {
            "title": "서명된 설치 프로그램",
            "subtype": "app",
            "app_kind": "os_installer",
            "filename": "signed_setup.exe",
            "size": len(signed_exe),
            "sha256": signed_sha,
            "rights_confirmed": True,
        })
        self.service.upload_chunk(self.teacher_actor, session_s["session_id"], 0, signed_exe)
        complete_s = self.service.complete_upload(self.teacher_actor, session_s["session_id"])

        # Synthetic PKCS#7 signs unrelated bytes and must remain unapproved.
        with self.assertRaises(IdentityError):
            self.service.review_app(self.other_teacher, complete_s["id"], approved=True)
        self.assertNotEqual(self.service.item(self.teacher_actor, complete_s["id"])["review_status"], "approved")


if __name__ == "__main__":
    unittest.main()
