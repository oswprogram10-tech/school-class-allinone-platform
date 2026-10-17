"""Capture a private, non-overwriting source/SQLite baseline before cloud work."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOTS = {"서버", "교사용_프로그램", "학생용_프로그램", "게임_서버", "docs", "scripts", "tests", "cloud", ".github"}
SKIP_DIRS = {"node_modules", "__pycache__", ".git", ".essay-secrets", "backups", "tmp", "temp", "dist", ".test-temp", "device-results"}
SKIP_SUFFIXES = {".db", ".sqlite", ".sqlite3", ".pem", ".key", ".crt", ".p12", ".pfx", ".pyc", ".pyo", ".log", ".tsbuildinfo"}


def source_files(root):
    for current, directories, files in os.walk(root, followlinks=False):
        parent = Path(current)
        relative = parent.relative_to(root)
        directories[:] = sorted(d for d in directories if d not in SKIP_DIRS
                                and not (parent / d).is_symlink()
                                and (relative.parts or d in SOURCE_ROOTS)
                                and not (relative.parts == ("서버",) and d == "data"))
        for name in sorted(files):
            path = parent / name
            if path.is_symlink() or path.suffix.lower() in SKIP_SUFFIXES:
                continue
            if name.startswith(".env") or any(x in name.lower() for x in (".sqlite-wal", ".sqlite-shm", ".sqlite3-wal", ".sqlite3-shm", ".db-wal", ".db-shm")):
                continue
            if not relative.parts and name not in {".gitignore", ".gitattributes", "launch.py", "START.bat", "README.md", "requirements.txt", "version.json", "RELEASE_NOTES_2.0.md", "RELEASE_NOTES_3.0.md", "RELEASE_NOTES_3.1.md"}:
                continue
            yield path


def snapshot_database(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        raise FileExistsError("A baseline database is never overwritten")
    with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True, timeout=15)) as original:
        with closing(sqlite3.connect(target)) as copied:
            original.backup(copied)
            if copied.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("Database backup integrity check failed")
            tables = [row[0] for row in copied.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
            counts = {name: copied.execute('SELECT count(*) FROM "' + name.replace('"', '""') + '"').fetchone()[0] for name in tables}
    return {"sha256": hashlib.sha256(target.read_bytes()).hexdigest(), "bytes": target.stat().st_size,
            "integrity": "ok", "table_counts": counts}


def capture(root, output):
    root, output = Path(root).resolve(), Path(output).resolve()
    if output == root or root in output.parents and not output.is_relative_to(root / "backups"):
        raise ValueError("In-project private snapshots must be inside backups/")
    output.mkdir(parents=True, exist_ok=False, mode=0o700)
    files = []
    with zipfile.ZipFile(output / "source.zip", "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in source_files(root):
            data = path.read_bytes()
            relative = path.relative_to(root).as_posix()
            archive.writestr(relative, data)
            files.append({"path": relative, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()})
    databases = {}
    data_root = root / "서버" / "data"
    if data_root.is_dir():
        for path in sorted(data_root.rglob("*")):
            relative = path.relative_to(data_root)
            if path.is_file() and not path.is_symlink() and "backups" not in relative.parts and path.suffix in {".db", ".sqlite", ".sqlite3"}:
                databases[path.relative_to(root).as_posix()] = snapshot_database(path, output / "databases" / relative)
    result = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True)
    manifest = {"created_at": datetime.now(timezone.utc).isoformat(), "git_head": result.stdout.strip() if result.returncode == 0 else None,
                "scope": "Working files including uncommitted integrations; SQLite online-backup snapshots; no credential files",
                "source_files": files, "databases": databases,
                "restore_notes": "Keep the Windows execution account for DPAPI. Secret-store files are not copied. Re-enter teacher API keys on Linux. This directory is private and must not be deployed."}
    (output / "baseline.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"output": str(output), "source_files": len(files), "source_bytes": sum(item["bytes"] for item in files), "database_backups": len(databases)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    print(json.dumps(capture(ROOT, args.output or ROOT / "backups" / ("firebase-baseline-" + stamp)), ensure_ascii=False))
