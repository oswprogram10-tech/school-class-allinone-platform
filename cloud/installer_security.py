"""Fail-closed installer checks using maintained format verifiers and ClamAV.

Uploaded code is never executed. Tool paths and trust settings belong to the
operator, never to the upload request. No certificate-container heuristics count
as cryptographic verification.
"""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
import threading

POLICY = 2
_SCAN_SLOT = threading.BoundedSemaphore(1)


def _tool(setting):
    path = Path(os.environ.get(setting, ""))
    return str(path) if path.is_absolute() and path.is_file() else None


def _run(command):
    return subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, timeout=120, check=False,
                          env={**os.environ, "LC_ALL": "C"}, shell=False)


def verify_installer(data, extension):
    """Return signature/scanner verdicts; unavailable services never mean clean."""
    extension = extension.lower()
    if extension not in {".exe", ".msi", ".apk"}:
        return "unsigned", "untrusted_signature"
    setting = "THINKGROW_APKSIGNER" if extension == ".apk" else "THINKGROW_OSSLSIGNCODE"
    verifier = _tool(setting)
    if not verifier:
        return "verification_unavailable", "not_scanned"
    try:
        with tempfile.TemporaryDirectory(prefix="tg-installer-") as directory:
            artifact = Path(directory) / ("upload" + extension)
            artifact.write_bytes(data)
            if extension == ".apk":
                trusted = {v.strip().lower().replace(":", "") for v in
                           os.environ.get("THINKGROW_APK_SIGNER_SHA256", "").split(",") if v.strip()}
                if not trusted or any(not re.fullmatch(r"[a-f0-9]{64}", v) for v in trusted):
                    return "verification_unavailable", "not_scanned"
                result = _run([verifier, "verify", "--verbose", "--print-certs", str(artifact)])
                signers = set(re.findall(r"Signer #\d+ certificate SHA-256 digest:\s*([a-fA-F0-9]{64})",
                                        result.stdout.decode("utf-8", "replace")))
                if result.returncode or not signers or not {v.lower() for v in signers} <= trusted:
                    return "unsigned", "untrusted_signature"
            else:
                roots = Path(os.environ.get("THINKGROW_CODE_SIGNING_CA", ""))
                if not roots.is_absolute() or not roots.is_file():
                    return "verification_unavailable", "not_scanned"
                result = _run([verifier, "verify", "-CAfile", str(roots), "-in", str(artifact)])
                if result.returncode:
                    return "unsigned", "untrusted_signature"
            scanner = _tool("THINKGROW_CLAMSCAN")
            database = Path(os.environ.get("THINKGROW_CLAMAV_DATABASE", ""))
            if not scanner or not database.is_absolute() or not database.is_dir():
                return "valid_signed", "scanner_unavailable"
            # Require the daily database and a recent update, rather than an old
            # engine with no effective definitions returning success.
            daily = [p for p in database.glob("daily.*") if p.suffix in {".cvd", ".cld"}]
            if not daily or time.time() - max(p.stat().st_mtime for p in daily) > 48 * 3600:
                return "valid_signed", "scanner_unavailable"
            if not _SCAN_SLOT.acquire(timeout=1):return "valid_signed", "scanner_unavailable"
            try:
                result = _run([scanner, "--no-summary", "--alert-exceeds-max=yes",
                               "--max-filesize=300M", "--max-scansize=600M",
                               "--database=" + str(database), str(artifact)])
            finally:
                _SCAN_SLOT.release()
            return "valid_signed", {0: "clean", 1: "malicious"}.get(result.returncode, "scanner_unavailable")
    except (OSError, subprocess.SubprocessError):
        return "verification_unavailable", "scanner_unavailable"
