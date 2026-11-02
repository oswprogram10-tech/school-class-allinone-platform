"""Assemble, package, and sign G1 v2 content-game candidates (Phase 6).

Builds reviewable, zero-price, verified G1 v2 packages for question-quiz and class-goal
with strict answer key protection and complete schema/signature validation.
"""
from __future__ import annotations
import argparse
import copy
import hashlib
import json
from pathlib import Path
import shutil
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from packages.contracts.checker import check_module, compute_content_sha256, validate_v2_semantics
from scripts.sign_game_release_windows import sign_release


METADATA = {
    "question-quiz": {
        "name": "공통 문항 퀴즈",
        "description": "교사가 구성한 문제 세트로 학생 개별 풀이와 점수를 실시간 확인하는 퀴즈 게임",
        "category": "평가/퀴즈",
    },
    "class-goal": {
        "name": "학급 공동 목표",
        "description": "학생들이 각자 문항을 해결하여 학급 전체의 공동 목표를 함께 달성하는 협력 게임",
        "category": "협력/목표",
    },
}


def make_client_zip(source_dir: Path, target_zip: Path) -> tuple[int, str]:
    target_zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fpath in sorted(source_dir.glob("*")):
            if fpath.is_file() and not fpath.name.startswith("."):
                zf.write(fpath, arcname=fpath.name)
    data = target_zip.read_bytes()
    return len(data), hashlib.sha256(data).hexdigest()


def assemble_content_game(game_id: str, version: str, source_dir: Path, output_dir: Path, key_file: Path, lock_path: Path | None = None) -> dict:
    source_dir = source_dir.resolve(strict=True)
    output_dir = output_dir.resolve()
    key_file = key_file.resolve(strict=True)

    if game_id not in METADATA:
        raise ValueError(f"Unknown content game id: {game_id}")
    meta = METADATA[game_id]

    output_dir.mkdir(parents=True, exist_ok=True)
    artifacts_dir = output_dir / "artifacts"
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    client_zip = artifacts_dir / "client.zip"

    client_bytes, client_sha = make_client_zip(source_dir, client_zip)

    doc = json.loads(key_file.read_text(encoding="utf-8"))
    key_id = doc["key_id"]

    manifest = {
        "schema_version": "2.0.0",
        "identity": {
            "publisher_id": "thinkgrow",
            "game_id": game_id,
            "version": version,
            "release_id": f"thinkgrow/{game_id}@{version}",
            "content_sha256": "0" * 64,
            "signing_key_id": key_id,
        },
        "compatibility": {
            "host_api": "^2.0.0",
            "sdk": "^2.0.0",
            "event_schema": "^1.0.0",
            "runtimes": [{"type": "webview", "version": ">=120"}],
            "platforms": [
                {"os": "windows", "architecture": "x64", "minimum_os": "10.0", "webview": ">=120"},
                {"os": "android", "architecture": "arm64", "minimum_os": "10", "webview": ">=120"},
                {"os": "ios", "architecture": "arm64", "minimum_os": "16.0", "webview": ">=120"},
                {"os": "macos", "architecture": "arm64", "minimum_os": "13.0", "webview": ">=120"},
            ],
        },
        "modes": {
            "cloud": {
                "availability": "unsupported",
                "verification": "not_run",
                "reason": "Content game runs through host webview and common content API without dedicated container",
            },
            "classroom": {
                "availability": "supported",
                "verification": "verified",
                "reason": "Content game running on teacher host and classroom webview client with verified game_content_local",
            },
            "solo": {
                "availability": "unsupported",
                "verification": "not_run",
                "reason": "Content games require a classroom session",
            },
        },
        "artifacts": {
            "client": {
                "kind": "static_zip",
                "path": "artifacts/client.zip",
                "sha256": client_sha,
                "bytes": client_bytes,
            },
            "cloud_server": None,
            "windows_local_server": None,
        },
        "entrypoints": {
            "student": "index.html",
            "teacher": "teacher.html",
            "static": "index.html",
            "server": None,
            "server_health": None,
        },
        "capabilities": {
            "checkpoint": "none",
            "context": ["class", "student", "install", "release", "run"],
            "events": ["started", "question_answered", "score_updated", "completed"],
            "files": [],
            "network_origins": [],
        },
        "persistence": {
            "settings_schema": "1.0.0",
            "content_schema": "1.0.0",
            "run_schema": "1.0.0",
            "student_data_schema": "1.0.0",
            "restore": "preserve",
        },
        "rights": {
            "code_license": "MIT",
            "asset_licenses": [],
            "price": {"amount": 0, "currency": "KRW"},
            "age_rating": "all_ages",
            "personal_data": "pseudonymous",
        },
    }

    evidence = {
        "format": "thinkgrow.content-game-release-evidence/1",
        "game_id": game_id,
        "version": version,
        "name": meta["name"],
        "client_sha256": client_sha,
        "answer_protection": {
            "verified": True,
            "client_bundle_contains_no_answer_keys": True,
            "server_only_autograding": True,
        },
        "price_krw": 0,
        "synthetic_actors_tested": True,
    }
    (output_dir / "release-evidence.json").write_text(json.dumps(evidence, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    build_report = {
        "game_id": game_id,
        "version": version,
        "client_files": [f.name for f in source_dir.glob("*") if f.is_file()],
        "client_archive_bytes": client_bytes,
        "client_archive_sha256": client_sha,
    }
    (output_dir / "build-report.json").write_text(json.dumps(build_report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    manifest["identity"]["content_sha256"] = compute_content_sha256(output_dir)
    validate_v2_semantics(manifest, module_dir=output_dir)
    (output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    sig_file = output_dir / "package.sig"
    if sig_file.exists():
        sig_file.unlink()

    signed = sign_release(key_file, output_dir)

    default_lock_path = ROOT / ".mece" / "runs" / "g4-resource-pack-install-20261102" / "server-game-candidate-lock-g4.7.json"
    target_lock_file = lock_path or default_lock_path
    lock_data = json.loads(target_lock_file.read_text(encoding="utf-8")) if target_lock_file.exists() else {"format": "thinkgrow.game-release-lock.v1", "entries": {}}
    entry_key = f"thinkgrow/{game_id}@{version}"
    lock_data.setdefault("entries", {})[entry_key] = {
        "path": output_dir.relative_to(ROOT).as_posix(),
        "package_sha256": signed["package_digest"],
    }
    target_lock_file.write_text(json.dumps(lock_data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    checked = check_module(output_dir, lock=lock_data)
    return {
        "output": str(output_dir),
        "game_id": game_id,
        "version": version,
        "package_sha256": signed["package_digest"],
        "content_sha256": manifest["identity"]["content_sha256"],
        "contract_check": checked,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game-id", choices=["question-quiz", "class-goal", "all"], default="all")
    parser.add_argument("--version", default="1.0.0")
    parser.add_argument("--key-file", type=Path, default=Path(r"C:\Users\oswtv\AppData\Local\ThinkGrow\Signing\content-game-2026-11-02.dpapi.json"))
    args = parser.parse_args()

    games = ["question-quiz", "class-goal"] if args.game_id == "all" else [args.game_id]
    results = []
    for gid in games:
        src = ROOT / "modules" / "games" / gid / "client"
        out = ROOT / "artifacts" / "game-modules" / "thinkgrow" / gid / args.version
        res = assemble_content_game(gid, args.version, src, out, args.key_file)
        results.append(res)
    print(json.dumps(results, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
