#!/usr/bin/env python3
"""GAME-V0 측정 2: LAN 사본(서버형 게임 5종 후보)을 서버형 패키지 검사에 넣어 본다.

게임 파일은 읽기만 한다. zip은 메모리에서만 만들고 파일로 남기지 않는다.
검사 함수와 상수는 cloud/server_game_package.py에서 가져다 쓴다(복사하지 않는다).

사용법:
  python pkg_check.py [--repo <저장소 루트>] [--out <json 경로>]

기본값:
  --repo  이 스크립트 위치에서 계산한 저장소 루트 (GV0). GV0에 게임 폴더가 없으면
          --repo D:\\ThinkGrow-Work\\thinkgrow-school-apply-GSPLIT 로 돌린다.
  --out   <저장소 루트>/tests/tmp_game_v0/pkg_check.json

zip 구성 규칙
  - 게임 폴더 내용을 그대로 넣는다. node_modules/, .git/은 뺀다.
  - 최상위 폴더 이름만 영문으로 바꾼다: 교사용_프로그램/<게임> -> teacher/,
    학생용_프로그램/<게임> -> student/, experiments/eduworld-3d-prototype -> game/.
    그 아래 파일 이름은 그대로 둔다.
  - eduworld-3d는 자료 폴더 assets/를 뺀다(GV0 작업 폴더에는 assets/가 없으므로 같은 조건).
  - 디렉터리 항목은 넣지 않고 파일 항목만 넣는다. 심볼릭 링크는 링크 항목으로 넣는다.
  - 2번 시험(manifest 넣음): 루트에 최소 manifest.json을 추가한다(고정 템플릿, 아래 참고).
  - 2b번(진단용): 2번에 더해, 중첩된 package-lock.json 사본을 루트에도 넣는다.
    lockfile 검사가 루트 경로만 보기 때문에 생기는 문제를 분리해 보려는 용도이며 본 결과가 아니다.

비밀값 패턴에 걸린 문자열 값은 출력도 저장도 하지 않는다. 파일 경로, 패턴 이름, 줄 번호만 남긴다.
"""

import argparse
import hashlib
import json
import os
import stat
import sys
import time
import zipfile
from io import BytesIO
from pathlib import Path

REPO_DEFAULT = Path(__file__).resolve().parents[4]

# (게임, [(원본 폴더, zip 최상위 이름), ...])
GAMES = [
    ("alley8", [("교사용_프로그램/alley8", "teacher"), ("학생용_프로그램/alley8", "student")]),
    ("donut", [("교사용_프로그램/donut", "teacher"), ("학생용_프로그램/donut", "student")]),
    ("pico", [("교사용_프로그램/pico", "teacher"), ("학생용_프로그램/pico", "student")]),
    ("edu-runner-3d", [("교사용_프로그램/edu-runner-3d", "teacher")]),
    ("eduworld-3d", [("experiments/eduworld-3d-prototype", "game")]),
]
SKIP_DIRS = {"node_modules", ".git"}
# 원본 폴더 바로 아래에서 뺄 항목 (eduworld-3d의 자료 폴더)
EXCLUDE_TOP = {"eduworld-3d": {"assets"}}


def minimal_manifest(game_id: str) -> dict:
    """tests/test_server_game_pipeline.py의 valid_server_manifest 형식을 따른 최소 manifest.

    id만 게임 이름으로 바꾸고, entrypoint는 허용 패턴인 'npm start'로 둔다(파일 존재는 검사하지 않음).
    """
    return {
        "manifest_version": "1.0",
        "id": game_id,
        "name": f"측정용 {game_id}",
        "version": "0.0.1-measure",
        "category": "학습 게임",
        "description": "GAME-V0 측정용 최소 manifest",
        "author": "측정",
        "runtime": {
            "type": "server",
            "engine": "node:20",
            "entrypoint": "npm start",
            "port": 3000,
            "health_path": "/healthz",
        },
        "lockfile": "package-lock.json",
        "resources": {
            "cpu": "1.0",
            "memory": "512Mi",
            "max_concurrency": 80,
            "max_instances": 2,
            "timeout_seconds": 120,
        },
        "permissions": {"network_egress": "none", "allowed_roles": ["teacher", "student"]},
    }


def collect_entries(repo: Path, game: str, sources):
    """원본 폴더를 훑어 (zip 이름, 실제 경로, 링크 여부) 목록을 만든다."""
    entries, missing, skipped = [], [], []
    for rel_src, prefix in sources:
        base = repo / rel_src
        if not base.is_dir():
            missing.append(rel_src)
            continue
        excl = EXCLUDE_TOP.get(game, set())
        for dp, dn, fn in os.walk(base, followlinks=False):
            dpp = Path(dp)
            keep = []
            for d in sorted(dn):
                dpath = dpp / d
                is_top = dpp == base
                if d in SKIP_DIRS or (is_top and d in excl):
                    skipped.append(dpath.relative_to(repo).as_posix())
                    continue
                if dpath.is_symlink():
                    entries.append((prefix + "/" + dpath.relative_to(base).as_posix(), dpath, True))
                    continue
                keep.append(d)
            dn[:] = keep
            for f in sorted(fn):
                p = dpp / f
                rel = p.relative_to(base).as_posix()
                entries.append((prefix + "/" + rel, p, p.is_symlink()))
    return entries, missing, skipped


def build_zip(entries):
    buf = BytesIO()
    names = []
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, path, is_link in entries:
            if is_link:
                info = zipfile.ZipInfo(name)
                info.external_attr = (stat.S_IFLNK | 0o777) << 16
                info.compress_type = zipfile.ZIP_STORED
                zf.writestr(info, os.readlink(path))
            else:
                info = zipfile.ZipInfo(name)
                info.external_attr = (stat.S_IFREG | 0o644) << 16
                info.compress_type = zipfile.ZIP_DEFLATED
                zf.writestr(info, path.read_bytes())
            names.append(name)
    return buf.getvalue(), names


def read_zip_files(zip_bytes):
    """zip을 다시 읽어 (이름, 바이트, 링크 여부) 목록을 돌려준다."""
    out = []
    with zipfile.ZipFile(BytesIO(zip_bytes)) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            is_link = stat.S_ISLNK(info.external_attr >> 16)
            out.append((info.filename, zf.read(info), is_link))
    return out


def scan_rules(spk, files):
    """inspect_server_package와 같은 규칙을 파일별로 전부 센다(첫 번째에서 멈추지 않음)."""
    prohibited, sensitive, secrets = [], [], []
    for name, data, _ in files:
        parts = name.replace("\\", "/").split("/")
        last = parts[-1]
        # inspect_server_package와 같은 확장자 계산식
        suffix = "." + last.split(".")[-1].lower() if "." in last else ""
        if suffix in spk.PROHIBITED_EXTENSIONS:
            prohibited.append({"path": name, "ext": suffix})
        fl = last.lower()
        # inspect_server_package의 민감 파일 조건(literal 조건은 함수 안에 있다)
        if fl in spk.SENSITIVE_FILENAMES or fl.startswith(".env.") or fl.endswith(".pem") or fl.endswith(".key"):
            sensitive.append({"path": name})
        if data:
            text = data.decode("utf-8", errors="ignore")
            for idx, (label, rx) in enumerate(spk.SECRET_SCAN_PATTERNS, start=1):
                lines = [text.count("\n", 0, m.start()) + 1 for m in rx.finditer(text)]
                if lines:
                    # 값은 저장하지 않는다. 패턴 이름과 줄 번호만 남긴다.
                    secrets.append({"path": name, "pattern": label, "pattern_no": idx,
                                    "match_count": len(lines), "lines": lines[:50]})
    return prohibited, sensitive, secrets


def run_inspect(spk, zip_bytes):
    t0 = time.perf_counter()
    try:
        r = spk.inspect_server_package(zip_bytes)
        res = {k: v for k, v in r.items() if k != "_source_bytes"}
        res["outcome"] = "returned"
        res["reasons"] = list(res.get("reasons", []))
        res["archive_files"] = len(res.get("archive_files", []))
        man = res.get("manifest")
        res["manifest"] = None if not man else {"id": man.get("id"), "runtime": man.get("runtime")}
    except spk.IdentityError as e:
        res = {"outcome": "IdentityError", "code": getattr(e, "code", None),
               "status": getattr(e, "status", None), "message": str(e)}
    except Exception as e:  # 예상 밖 예외도 기록한다
        res = {"outcome": "exception", "type": type(e).__name__, "message": str(e)[:300]}
    res["elapsed_seconds"] = round(time.perf_counter() - t0, 4)
    return res


def summarize_result(res: dict) -> str:
    if res.get("outcome") != "returned":
        return f"{res.get('outcome')} code={res.get('code')} msg={str(res.get('message', ''))[:80]}"
    if res.get("valid"):
        return "valid"
    first = (res.get("reasons") or [""])[0]
    return f"rejected reasons={len(res.get('reasons') or [])} first={first[:90]}"


def top_largest(files, n=5):
    rows = sorted(((len(d), name) for name, d, _ in files), reverse=True)[:n]
    return [{"path": name, "bytes": size} for size, name in rows]


def manifest_keys(path: Path):
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        return sorted(d.keys()) if isinstance(d, dict) else ["(객체 아님)"]
    except Exception as e:
        return [f"(읽기 실패: {type(e).__name__})"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=str(REPO_DEFAULT))
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    repo = Path(args.repo).resolve()
    out = Path(args.out) if args.out else repo / "tests" / "tmp_game_v0" / "pkg_check.json"

    # cloud/server_game_package.py는 상대 import(.identity, .game_package)를 쓰므로
    # cloud 폴더가 아니라 저장소 루트를 sys.path에 넣고 패키지로 가져온다.
    sys.path.insert(0, str(repo))
    import cloud.server_game_package as spk  # noqa: E402

    report = {
        "measure": "GAME-V0 측정 2 서버형 패키지 검사",
        "repo": str(repo),
        "limits": {
            "max_files": spk.MAX_SERVER_FILE_COUNT,
            "max_unpacked_bytes": spk.MAX_SERVER_UNPACKED_BYTES,
            "max_package_bytes": spk.MAX_SERVER_PACKAGE_BYTES,
            "max_zip_bomb_ratio": spk.MAX_ZIP_BOMB_RATIO,
        },
        "rules": {
            "PROHIBITED_EXTENSIONS": sorted(spk.PROHIBITED_EXTENSIONS),
            "SENSITIVE_FILENAMES": sorted(spk.SENSITIVE_FILENAMES),
            "SECRET_SCAN_PATTERNS": [label for label, _ in spk.SECRET_SCAN_PATTERNS],
        },
        "games": {},
    }

    t_all = time.perf_counter()
    for game, sources in GAMES:
        entries, missing, skipped = collect_entries(repo, game, sources)
        g = {"sources": [s for s, _ in sources], "missing_sources": missing,
             "skipped_dirs": skipped}
        if not entries:
            g["status"] = "source_missing"
            report["games"][game] = g
            print(f"[{game}] 원본 폴더 없음: {missing}")
            continue

        zip_bytes, names = build_zip(entries)
        files = read_zip_files(zip_bytes)
        unpacked = sum(len(d) for _, d, lk in files if not lk)
        file_count = len(files)
        ratio = unpacked / len(zip_bytes) if zip_bytes else 0.0
        g.update({
            "file_count": file_count,
            "unpacked_bytes": unpacked,
            "zip_bytes": len(zip_bytes),
            "zip_ratio": round(ratio, 3),
            "zip_sha256": hashlib.sha256(zip_bytes).hexdigest(),
            "largest5": top_largest(files),
            "nonascii_names": [n for n in names if any(ord(c) > 127 for c in n.split("/", 1)[-1])][:50],
            "existing_manifest_keys": {
                str(p.relative_to(repo).as_posix()): manifest_keys(p)
                for p in (repo / s / "manifest.json" for s, _ in sources) if p.is_file()
            },
            "limit_check": {
                "file_count_ok": file_count <= spk.MAX_SERVER_FILE_COUNT,
                "unpacked_ok": unpacked <= spk.MAX_SERVER_UNPACKED_BYTES,
                "zip_ok": len(zip_bytes) <= spk.MAX_SERVER_PACKAGE_BYTES,
                "zip_bomb_ratio_ok": not (ratio > spk.MAX_ZIP_BOMB_RATIO and unpacked > 10 * 1024 * 1024),
            },
        })

        prohibited, sensitive, secrets = scan_rules(spk, files)
        g["rule_hits"] = {"prohibited_ext": prohibited, "sensitive_filenames": sensitive,
                          "secret_patterns": secrets}

        # 1. 있는 그대로
        g["as_is"] = run_inspect(spk, zip_bytes)

        # 2. 최소 manifest를 zip에만 넣는다(게임 폴더에는 쓰지 않는다)
        man_bytes = json.dumps(minimal_manifest(game), ensure_ascii=False).encode("utf-8")
        assert "manifest.json" not in names  # 루트 manifest.json이 원본에 없어야 한다
        zf_files = list(files) + [("manifest.json", man_bytes, False)]
        zip_m2 = _rebuild(zf_files)
        g["with_manifest"] = run_inspect(spk, zip_m2)
        g["with_manifest"]["zip_bytes"] = len(zip_m2)

        # 2b. 진단용: 중첩 package-lock.json 사본을 루트에도 넣는다
        lock_nested = [n for n, _, _ in files if n.split("/")[-1] == "package-lock.json"]
        if lock_nested:
            src_name = sorted(lock_nested, key=lambda n: (n.count("/"), n))[0]
            src_data = next(d for n, d, _ in files if n == src_name)
            diag_files = list(zf_files) + [("package-lock.json", src_data, False)]
            zip_d = _rebuild(diag_files)
            g["with_manifest_and_root_lock_diag"] = run_inspect(spk, zip_d)
            g["with_manifest_and_root_lock_diag"]["copied_lock_from"] = src_name
            g["with_manifest_and_root_lock_diag"]["zip_bytes"] = len(zip_d)

        g["status"] = "measured"
        report["games"][game] = g
        print(f"[{game}] files={file_count} unpacked={unpacked} zip={len(zip_bytes)} ratio={ratio:.2f}")
        for label in ("as_is", "with_manifest", "with_manifest_and_root_lock_diag"):
            if label in g:
                print(f"  {label}: {summarize_result(g[label])}")

    report["elapsed_seconds"] = round(time.perf_counter() - t_all, 3)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    # 규칙별 걸린 파일 요약(표준 출력)
    for game, g in report["games"].items():
        if g.get("status") != "measured":
            continue
        rh = g["rule_hits"]
        print(f"\n== {game}")
        for p in rh["prohibited_ext"]:
            print(f"  PROHIBITED  {p['path']}  ({p['ext']})")
        for s in rh["sensitive_filenames"]:
            print(f"  SENSITIVE   {s['path']}")
        for s in rh["secret_patterns"]:
            print(f"  SECRET      {s['path']}  pattern={s['pattern']}#{s['pattern_no']}  lines={s['lines'][:10]}{'...' if s['match_count']>10 else ''}")
    print(f"\n결과 JSON: {out}")
    return 0


def _rebuild(file_tuples):
    """(이름, 바이트, 링크 여부) 목록으로 zip을 다시 만든다(메모리 내)."""
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, data, is_link in file_tuples:
            info = zipfile.ZipInfo(name)
            if is_link:
                info.external_attr = (stat.S_IFLNK | 0o777) << 16
                info.compress_type = zipfile.ZIP_STORED
            else:
                info.external_attr = (stat.S_IFREG | 0o644) << 16
                info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, data)
    return buf.getvalue()


if __name__ == "__main__":
    sys.exit(main())
