"""Fail-closed installer checks using maintained format verifiers and ClamAV.

Uploaded code is never executed. Tool paths and trust settings belong to the
operator, never to the upload request. No certificate-container heuristics count
as cryptographic verification.
"""
from datetime import datetime, timezone
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
import threading

POLICY = 2
_SCAN_SLOT = threading.BoundedSemaphore(1)
# One clamscan at a time for installers AND games: each loads the full signature
# database (about 1.1 GiB), and the service runs in a 2 GiB instance, so two at
# once would exhaust memory. Only the wait differs (installers 1 s, games 60 s).
CLAMAV_MAX_AGE_SECONDS = 48 * 3600
GAME_SCAN_WAIT_SECONDS = 60
GAME_SCAN_TIMEOUT_SECONDS = 300


def _tool(setting):
    path = Path(os.environ.get(setting, ""))
    return str(path) if path.is_absolute() and path.is_file() else None


def _run(command, timeout=120):
    return subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, timeout=timeout, check=False,
                          env={**os.environ, "LC_ALL": "C"}, shell=False)


def _clamav_database_ready(database):
    """Return ``(ready, newest_daily_mtime_iso)`` for a ClamAV database folder.

    Requires an absolute folder holding a daily database updated within 48 hours,
    rather than an old engine with no effective definitions returning success.
    """
    database = Path(database)
    if not database.is_absolute() or not database.is_dir():
        return False, None
    daily = [p for p in database.glob("daily.*") if p.suffix in {".cvd", ".cld"}]
    if not daily:
        return False, None
    newest = max(p.stat().st_mtime for p in daily)
    updated = datetime.fromtimestamp(newest, timezone.utc).isoformat()
    return time.time() - newest <= CLAMAV_MAX_AGE_SECONDS, updated


def _clamav_version(scanner):
    try:
        result = _run([scanner, "--version"], timeout=20)
        lines = result.stdout.decode("utf-8", "replace").strip().splitlines()
        return lines[0].strip() if result.returncode == 0 and lines else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def clamscan_directory(path):
    """Scan every file under ``path`` with ClamAV (separate process, GPL isolated).

    Returns the ``tools.clamav`` report shape. Anything other than a clean or an
    explicit detection result is ``unavailable``; it never means clean.
    """
    root = Path(path)
    report = {"status": "unavailable", "version": "", "db_updated_at": None, "findings": []}
    scanner = _tool("THINKGROW_CLAMSCAN")
    database = Path(os.environ.get("THINKGROW_CLAMAV_DATABASE", ""))
    try:
        ready, updated = _clamav_database_ready(database)
        report["db_updated_at"] = updated
        if not scanner or not ready:
            return report
        report["version"] = _clamav_version(scanner)
        if not _SCAN_SLOT.acquire(timeout=GAME_SCAN_WAIT_SECONDS):
            return report
        try:
            result = _run([scanner, "-r", "--no-summary", "--infected", "--alert-exceeds-max=yes",
                           "--max-filesize=300M", "--max-scansize=600M",
                           "--database=" + str(database), str(root)],
                          timeout=GAME_SCAN_TIMEOUT_SECONDS)
        finally:
            _SCAN_SLOT.release()
    except (OSError, subprocess.SubprocessError):
        return report
    if result.returncode == 0:
        report["status"] = "clean"
    elif result.returncode == 1:
        report["status"] = "malicious"
        prefix = str(root).rstrip("/\\")
        for line in result.stdout.decode("utf-8", "replace").splitlines():
            line = line.rstrip()
            if not line.endswith(" FOUND") or ": " not in line:
                continue
            found_path, signature = line[:-len(" FOUND")].rsplit(": ", 1)
            if found_path.startswith(prefix):
                found_path = found_path[len(prefix):].lstrip("/\\")
            report["findings"].append({"path": found_path.replace("\\", "/"),
                                       "signature": signature})
        if not report["findings"]:
            # Exit 1 without a parsable line is still a detection, not a pass.
            report["findings"].append({"path": "", "signature": "unparsed_detection"})
    return report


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
            if not scanner or not _clamav_database_ready(database)[0]:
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
