"""Malware and risk scanning for uploaded static game packages.

Four tools run as separate processes or a sandboxed library, never inside the
API's own interpreter state: ClamAV (every file), YARA-X (our own text rules),
GuardDog (review stage, local source rules) and retire.js (review stage, known
vulnerable JavaScript libraries with an offline repository). The package is
unpacked into a temporary folder and never executed.

Fail closed: a tool that cannot run reports ``unavailable`` and the verdict is
``unavailable`` (callers refuse the package). The only way to skip scanning is
the emulator-only ``off`` mode; ``settings.mode == "cloud"`` always enforces.
"""
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading
import time
import zipfile

from . import installer_security
from .game_package import _safe_zip_entries

STAGES = ("upload", "review")
MAX_FINDINGS = 50
MAX_FILES = 1000
MAX_UNPACKED_BYTES = 200 * 1024 * 1024
YARA_EXTENSIONS = {".html", ".htm", ".js", ".mjs", ".cjs", ".json", ".svg", ".css", ".txt", ".xml"}
YARA_MAX_FILE_BYTES = 10 * 1024 * 1024
YARA_FILE_TIMEOUT_SECONDS = 30
GUARDDOG_TIMEOUT_SECONDS = 180
RETIRE_TIMEOUT_SECONDS = 120
RETIRE_REPO_MAX_AGE_SECONDS = 30 * 24 * 3600
RULES_PATH = Path(__file__).resolve().parent / "scan_rules" / "game_js.yar"
SEVERITY_ORDER = {"none": 0, "low": 1, "medium": 2, "moderate": 2, "high": 3, "critical": 4}

_rules_lock = threading.Lock()
_rules_cache = {}


class ScanPackageError(ValueError):
    """The archive cannot be safely unpacked for scanning."""


def _now_iso():
    return datetime.now(timezone.utc).isoformat()


def scan_mode(settings):
    """``enforce`` or ``off``.

    ``settings.mode == "cloud"`` (or any mode other than the emulator) always
    enforces; no environment value can turn scanning off there. Only a local
    emulator, or a bare unit-test service without settings (production services
    always carry ``Settings``), may run with scanning off, and that is the default
    unless ``THINKGROW_GAME_SCAN_MODE=enforce`` asks for it.
    """
    mode = getattr(settings, "mode", None)
    if mode not in (None, "emulator"):
        return "enforce"
    value = os.environ.get("THINKGROW_GAME_SCAN_MODE", "").strip().lower()
    return "enforce" if value == "enforce" else "off"


# ---------------------------------------------------------------------------
# Unpacking
# ---------------------------------------------------------------------------
def _extract(source_bytes, destination):
    """Unpack into ``destination`` and return sorted relative file paths."""
    root = Path(destination).resolve()
    names = []
    total = 0
    try:
        with zipfile.ZipFile(io.BytesIO(source_bytes)) as archive:
            for path, info in _safe_zip_entries(archive):
                if len(names) >= MAX_FILES:
                    raise ScanPackageError("too many files")
                target = (root / path).resolve()
                if root not in target.parents:
                    raise ScanPackageError("unsafe package path")
                target.parent.mkdir(parents=True, exist_ok=True)
                written = 0
                with archive.open(info) as source, open(target, "xb") as out:
                    while True:
                        chunk = source.read(1024 * 1024)
                        if not chunk:
                            break
                        written += len(chunk)
                        if written > info.file_size or total + written > MAX_UNPACKED_BYTES:
                            raise ScanPackageError("unpacked size exceeds limit")
                        out.write(chunk)
                total += written
                names.append(path)
    except ScanPackageError:
        raise
    except (ValueError, OSError, zipfile.BadZipFile, RuntimeError, NotImplementedError) as exc:
        raise ScanPackageError("package cannot be unpacked safely") from exc
    return sorted(names)


# ---------------------------------------------------------------------------
# Result helpers
# ---------------------------------------------------------------------------
def _finish(tool, findings):
    """Attach findings capped at 50; the status was decided before capping."""
    tool["findings"] = findings[:MAX_FINDINGS]
    if len(findings) > MAX_FINDINGS:
        tool["truncated"] = True
    return tool


def _unavailable(tool, error=""):
    tool["status"] = "unavailable"
    tool["findings"] = []
    if error:
        tool["error"] = error[:200]
    return tool


def _scanner_env(home):
    """Minimal environment: scanners handling uploaded code never see API secrets."""
    env = {"PATH": os.environ.get("PATH", ""), "LC_ALL": "C", "HOME": str(home),
           "TMPDIR": tempfile.gettempdir()}
    if os.environ.get("SYSTEMROOT"):  # Windows needs it to start any process
        env["SYSTEMROOT"] = os.environ["SYSTEMROOT"]
    return env


def _run_tool(command, *, timeout, cwd):
    """Run a scanner without a shell. stdout and stderr stay separate."""
    return subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, timeout=timeout, check=False, cwd=str(cwd),
                          env=_scanner_env(cwd), shell=False)


def _tool_version(executable, arguments, pattern):
    """Best effort version string; a failure never changes a scan result."""
    try:
        result = _run_tool([executable, *arguments], timeout=30, cwd=tempfile.gettempdir())
        match = re.search(pattern, result.stdout.decode("utf-8", "replace"))
        return match.group(1) if match else ""
    except (OSError, subprocess.SubprocessError):
        return ""


# ---------------------------------------------------------------------------
# ClamAV
# ---------------------------------------------------------------------------
def _scan_clamav(directory):
    try:
        report = installer_security.clamscan_directory(directory)
        tool = {"status": report["status"], "version": report.get("version", ""),
                "db_updated_at": report.get("db_updated_at")}
        return _finish(tool, list(report.get("findings") or []))
    except Exception as exc:  # noqa: BLE001 - any failure means "could not scan"
        return _unavailable({"version": "", "db_updated_at": None}, type(exc).__name__)


# ---------------------------------------------------------------------------
# YARA-X
# ---------------------------------------------------------------------------
def _compiled_rules():
    """Compile the rule file once per process; returns ``(rules, sha256, version)``."""
    with _rules_lock:
        if "rules" not in _rules_cache:
            import yara_x
            data = RULES_PATH.read_bytes()
            rules = yara_x.compile(data.decode("utf-8"))
            try:
                version = importlib.metadata.version("yara-x")
            except importlib.metadata.PackageNotFoundError:
                version = ""
            _rules_cache["rules"] = (rules, hashlib.sha256(data).hexdigest(), version)
        return _rules_cache["rules"]


def _scan_yara(directory, names):
    tool = {"version": "", "rules_sha256": ""}
    try:
        import yara_x
        rules, tool["rules_sha256"], tool["version"] = _compiled_rules()
        scanner = yara_x.Scanner(rules)
        scanner.set_timeout(YARA_FILE_TIMEOUT_SECONDS)
        findings = []
        seen = set()
        for name in names:
            if Path(name).suffix.lower() not in YARA_EXTENSIONS:
                continue
            file = Path(directory) / name
            if file.stat().st_size > YARA_MAX_FILE_BYTES:
                findings.append({"path": name, "rule": "file_too_large_for_yara", "severity": "low"})
                continue
            for match in scanner.scan(file.read_bytes()).matching_rules:
                severity = "low" if dict(match.metadata).get("severity") == "low" else "high"
                if (name, match.identifier) in seen:
                    continue
                seen.add((name, match.identifier))
                findings.append({"path": name, "rule": match.identifier, "severity": severity})
    except Exception as exc:  # noqa: BLE001 - missing library, bad rules, timeout
        return _unavailable(tool, type(exc).__name__)
    findings.sort(key=lambda item: (item["severity"] != "high", item["path"], item["rule"]))
    tool["status"] = ("blocked" if any(f["severity"] == "high" for f in findings)
                      else "warn" if findings else "clean")
    return _finish(tool, findings)


# ---------------------------------------------------------------------------
# GuardDog (review)
# ---------------------------------------------------------------------------
def _package_identity(directory):
    """Name/version for a synthetic package.json, taken from the game manifest."""
    name, version = "game-package", "0.0.0"
    try:
        manifest = json.loads((Path(directory) / "manifest.json").read_text(encoding="utf-8"))
        candidate = re.sub(r"[^a-z0-9._-]", "-", str(manifest.get("id") or "").lower()).strip("-._")
        if candidate:
            name = candidate[:100]
        raw_version = str(manifest.get("version") or "")
        if re.fullmatch(r"\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?", raw_version):
            version = raw_version
    except (OSError, ValueError, AttributeError):
        pass
    return name, version


# Rules that look the package up on the npm registry or other web services.
# A local scan has no registry entry, so only the source-code rules run.
GUARDDOG_METADATA_RULES = (
    "typosquatting", "potentially_compromised_email_domain", "unclaimed_maintainer_email_domain",
    "deceptive_author", "metadata_mismatch", "provenance_regression", "risky_new_dependency",
    "bundled_binary", "direct_url_dependency")


def _guarddog_findings(data):
    """Flatten GuardDog's JSON (rule name -> [{location, code, match, message}]) into findings."""
    results = data.get("results") if isinstance(data, dict) else None
    if not isinstance(results, dict):
        raise ValueError("unexpected guarddog output")
    if data.get("errors"):
        raise ValueError("guarddog reported rule errors")
    findings = []
    for rule, evidence in results.items():
        if not evidence:
            continue
        for entry in (evidence if isinstance(evidence, list) else [evidence]):
            path, message = "", ""
            if isinstance(entry, dict):
                path = str(entry.get("location") or entry.get("file") or entry.get("path") or "")
                message = str(entry.get("message") or entry.get("code") or "")
            else:
                message = str(entry)
            findings.append({"path": path[:300], "rule": str(rule)[:100], "message": message[:300]})
    return findings


def _scan_guarddog(directory):
    tool = {"version": ""}
    guarddog = installer_security._tool("THINKGROW_GUARDDOG")
    if not guarddog:
        return _unavailable(tool, "not_installed")
    try:
        root = Path(directory)
        if not (root / "package.json").exists():
            name, version = _package_identity(root)
            (root / "package.json").write_text(json.dumps({"name": name, "version": version}),
                                               encoding="utf-8")
        tool["version"] = _tool_version(guarddog, ["--version"], r"(\d+\.\d+\.\d+\S*)")
        command = [guarddog, "npm", "scan", str(root)]
        for rule in GUARDDOG_METADATA_RULES:
            command += ["-x", rule]
        command += ["--output-format", "json"]
        with tempfile.TemporaryDirectory(prefix="tg-guarddog-cwd-") as cwd:
            # The kernel sandbox is required by default. Where the platform cannot
            # provide it (some container runtimes), retry once without it: the scan
            # only reads text files and runs with a scrubbed environment.
            tool["sandbox"] = True
            result = _run_tool(command, timeout=GUARDDOG_TIMEOUT_SECONDS, cwd=cwd)
            if result.returncode != 0:
                tool["sandbox"] = False
                result = _run_tool(command + ["--no-sandbox"], timeout=GUARDDOG_TIMEOUT_SECONDS, cwd=cwd)
        if result.returncode != 0:
            return _unavailable(tool, f"exit_{result.returncode}")
        findings = _guarddog_findings(json.loads(result.stdout.decode("utf-8")))
    except Exception as exc:  # noqa: BLE001 - timeout, bad JSON, missing tool
        return _unavailable(tool, type(exc).__name__)
    tool["status"] = "warn" if findings else "clean"
    return _finish(tool, findings)


# ---------------------------------------------------------------------------
# retire.js (review)
# ---------------------------------------------------------------------------
def _highest(severities):
    best = "low"
    for value in severities:
        value = str(value or "critical").lower()  # retire.js treats a missing level as critical
        if value not in SEVERITY_ORDER:
            value = "critical"
        if SEVERITY_ORDER[value] > SEVERITY_ORDER[best]:
            best = value
    return best


def _retire_findings(data, directory):
    if not isinstance(data, dict) or not isinstance(data.get("data"), list):
        raise ValueError("unexpected retire output")
    if data.get("errors"):
        raise ValueError("retire reported errors")
    findings = []
    base = os.path.abspath(str(directory))
    for item in data["data"]:
        file = str(item.get("file") or "")
        try:
            relative = os.path.relpath(os.path.abspath(file), base).replace("\\", "/")
        except ValueError:
            relative = file
        for result in item.get("results") or []:
            vulnerabilities = result.get("vulnerabilities") or []
            if not vulnerabilities:
                continue
            identifiers = []
            for vuln in vulnerabilities:
                ids = vuln.get("identifiers") or {}
                values = list(ids.get("CVE") or [])
                if ids.get("githubID"):
                    values.append(ids["githubID"])
                for value in values:
                    if isinstance(value, str) and value not in identifiers:
                        identifiers.append(value)
            findings.append({
                "path": relative[:300],
                "component": str(result.get("component") or "")[:100],
                "version": str(result.get("version") or "")[:50],
                "severity": _highest(v.get("severity") for v in vulnerabilities),
                "identifiers": identifiers[:10],
            })
    return findings


def _scan_retire(directory):
    tool = {"version": "", "repo_updated_at": None}
    cli = installer_security._tool("THINKGROW_RETIRE")
    repo = installer_security._tool("THINKGROW_RETIRE_REPO")
    node = installer_security._tool("THINKGROW_NODE") or shutil.which("node")
    if not cli or not repo or not node:
        return _unavailable(tool, "not_installed")
    try:
        repo_mtime = Path(repo).stat().st_mtime
        tool["repo_updated_at"] = datetime.fromtimestamp(repo_mtime, timezone.utc).isoformat()
        stale = time.time() - repo_mtime > RETIRE_REPO_MAX_AGE_SECONDS
        with tempfile.TemporaryDirectory(prefix="tg-retire-") as work:
            output = Path(work) / "retire.json"
            cwd = Path(work) / "cwd"  # keeps package-supplied .retireignore files out of reach
            cwd.mkdir()
            result = _run_tool(
                [node, cli, "--path", str(directory), "--jsrepo", repo, "--ext", "js,mjs,cjs",
                 "--outputformat", "json", "--outputpath", str(output), "--exitwith", "0",
                 "--nocache"],
                timeout=RETIRE_TIMEOUT_SECONDS, cwd=cwd)
            if result.returncode != 0 or not output.is_file():
                return _unavailable(tool, f"exit_{result.returncode}")
            data = json.loads(output.read_text(encoding="utf-8"))
        tool["version"] = str(data.get("version") or "")
        findings = _retire_findings(data, directory)
    except Exception as exc:  # noqa: BLE001
        return _unavailable(tool, type(exc).__name__)
    findings.sort(key=lambda f: (-SEVERITY_ORDER.get(f["severity"], 4), f["path"]))
    if stale:
        findings.append({"path": "", "component": "retire_repository_stale", "version": "",
                         "severity": "low", "identifiers": []})
    if any(SEVERITY_ORDER.get(f["severity"], 4) >= SEVERITY_ORDER["high"] for f in findings):
        tool["status"] = "vulnerable"
    else:
        tool["status"] = "warn" if findings else "clean"
    return _finish(tool, findings)


# ---------------------------------------------------------------------------
# Verdict and public entry points
# ---------------------------------------------------------------------------
def compute_verdict(stage, tools):
    """Apply the fail-closed combination rules to per-tool statuses."""
    # Firm evidence wins even when another tool is down, so the uploader is told
    # the file was rejected instead of being invited to retry the same file.
    if tools.get("clamav", {}).get("status") == "malicious":
        return "blocked"
    if tools.get("yara_x", {}).get("status") == "blocked":
        return "blocked"
    if stage == "review" and tools.get("retire", {}).get("status") == "vulnerable":
        return "blocked"
    if any(tool.get("status") == "unavailable" for tool in tools.values()):
        return "unavailable"
    return "clean"


def blocking_reason(report):
    """``(tool, rule)`` of the first blocking evidence, for an error message."""
    tools = report.get("tools") or {}
    for key, status, field in (("clamav", "malicious", "signature"), ("yara_x", "blocked", "rule"),
                               ("retire", "vulnerable", "component")):
        tool = tools.get(key) or {}
        if tool.get("status") == status:
            for finding in tool.get("findings") or []:
                if key != "yara_x" or finding.get("severity") == "high":
                    return key, str(finding.get(field) or "")
            return key, ""
    return "package", str(report.get("reason") or "")


def scan_package(source_bytes, *, stage, settings):
    """Scan a ZIP package. ``stage``: ``upload`` (ClamAV + YARA-X) or ``review`` (all four)."""
    if stage not in STAGES:
        raise ValueError("stage must be upload or review")
    mode = scan_mode(settings)
    report = {"stage": stage, "mode": mode,
              "package_sha256": hashlib.sha256(source_bytes).hexdigest(),
              "scanned_at": _now_iso(), "verdict": "skipped", "tools": {}}
    if mode == "off":
        return report
    with tempfile.TemporaryDirectory(prefix="tg-gamescan-") as temp:
        directory = Path(temp) / "package"
        directory.mkdir()
        try:
            names = _extract(source_bytes, directory)
        except ScanPackageError:
            report.update(verdict="blocked", reason="unsafe_package")
            return report
        tools = {"clamav": _scan_clamav(directory), "yara_x": _scan_yara(directory, names)}
        if stage == "review":
            tools["guarddog"] = _scan_guarddog(directory)
            tools["retire"] = _scan_retire(directory)
    report["tools"] = tools
    report["verdict"] = compute_verdict(stage, tools)
    return report


def scan_status(scan_report):
    """Per-stage verdict summary for list views: ``{"upload": v|None, "review": v|None}``."""
    scan_report = scan_report if isinstance(scan_report, dict) else {}
    return {stage: (scan_report.get(stage) or {}).get("verdict") for stage in STAGES}
