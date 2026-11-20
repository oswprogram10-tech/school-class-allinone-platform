#!/usr/bin/env python3
"""EduWorld 3D 자료 묶음 도구 (GAME-V12).

표준 라이브러리만 쓴다. 이 도구는 파일을 만들고, 비교하고, 확인만 한다.
버킷을 만들거나 올리는 일은 하지 않는다(사용자가 실행 설명서대로 한다).

명령
  build   자료 폴더(assets)에서 올릴 파일 묶음을 만든다. 원본은 읽기만 한다.
  plan    버킷 목록과 비교해 버킷에 없는 파일만 적은 목록을 만든다.
  verify  공개 주소에서 무작위로 받아 해시와 헤더를 확인한다(읽기만).

자세한 사용법: docs/game-modules/runbooks/eduworld-asset-pack.md
"""

import argparse
import gzip
import hashlib
import json
import os
import random
import re
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

PACK_ID = "eduworld-library"
SCHEMA = 1
MAX_FILE_BYTES = 20 * 1024 * 1024          # 파일 하나(압축 전)
MAX_PACK_BYTES = 5 * 1024 * 1024 * 1024    # 묶음 전체(압축 전, 합쳐진 고유 조각 기준)
GZIP_LEVEL = 6
VERSION_RE = re.compile(r"^[A-Za-z0-9._-]{1,32}$")
HASH_RE = re.compile(r"^[a-f0-9]{64}$")
CACHE_IMMUTABLE = "public, max-age=31536000, immutable"
CACHE_PACK = "public, max-age=3600"
CT_GLB = "model/gltf-binary"
CT_JSON = "application/json"
ALLOWED_OUT_EXT = {".glb", ".json"}
VERIFY_PREFIXES = ("https://storage.googleapis.com/",)


class PackError(Exception):
    pass


# ---------------------------------------------------------------- 공통 ----

def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def gz(data: bytes) -> bytes:
    return gzip.compress(data, compresslevel=GZIP_LEVEL, mtime=0)


def dumps(obj, indent=None) -> bytes:
    """키 순서는 넣은 순서 그대로. 같은 입력이면 같은 바이트."""
    if indent is None:
        text = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    else:
        text = json.dumps(obj, ensure_ascii=False, indent=indent)
    return (text + "\n").encode("utf-8")


def fmt_bytes(n: int) -> str:
    return f"{n:,} B ({n / 1048576:.2f} MiB)"


def is_inside(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def blob_rel(hash_hex: str, ext: str) -> str:
    return f"blobs/{hash_hex[:2]}/{hash_hex}{ext}"


def pack_rel(version: str) -> str:
    return f"packs/{PACK_ID}/{version}/pack.json"


def norm_catalog_path(path_field: str) -> str:
    p = str(path_field).replace("\\", "/")
    if p.startswith("assets/"):
        p = p[len("assets/"):]
    parts = p.split("/")
    if not p or p.startswith("/") or ".." in parts or re.match(r"^[A-Za-z]:", p):
        raise PackError(f"목록의 path 값이 안전하지 않다: {path_field!r}")
    return p


# ---------------------------------------------------------------- build ---

def load_catalog(assets: Path):
    cat_path = assets / "asset-catalog.json"
    if not cat_path.is_file():
        raise PackError(f"목록 파일이 없다: {cat_path}")
    cat = json.loads(cat_path.read_bytes().decode("utf-8"))
    fields = cat.get("fields")
    rows = cat.get("assets")
    if not isinstance(fields, list) or not isinstance(rows, list):
        raise PackError("asset-catalog.json에 fields 배열과 assets 배열이 있어야 한다")
    for need in ("assetId", "path"):
        if need not in fields:
            raise PackError(f"목록에 '{need}' 열이 없다")
    if "hash" in fields or "bytes" in fields:
        raise PackError("원래 목록에 이미 hash/bytes 열이 있다")
    for i, row in enumerate(rows):
        if not isinstance(row, list) or len(row) != len(fields):
            raise PackError(f"목록 {i}번째 행의 열 수가 fields와 다르다")
    return cat, fields, rows


def split_column(fields):
    """편집기(map-editor.js)가 모델 종류 선택 상자를 만들 때 쓰는 열은 libraryGroup이다.
    그 열이 없으면 category 열로 나눈다."""
    if "libraryGroup" in fields:
        return "libraryGroup"
    if "category" in fields:
        return "category"
    raise PackError("나눌 열(libraryGroup 또는 category)이 목록에 없다")


def part_key(row, fields, column):
    value = row[fields.index(column)]
    if value in (None, ""):
        if column == "libraryGroup" and "category" in fields:
            value = "category:" + str(row[fields.index("category")])
        else:
            value = "(none)"
    return str(value)


def list_glbs(assets: Path):
    found = []
    for root, dirs, files in os.walk(assets):
        dirs.sort()
        for name in sorted(files):
            if name.lower().endswith(".glb"):
                rel = (Path(root) / name).relative_to(assets).as_posix()
                found.append(rel)
    return sorted(found)


def find_previous(previous: Path):
    base = previous / "packs" / PACK_ID
    versions = sorted(p for p in base.glob("*/pack.json")) if base.is_dir() else []
    if not versions:
        raise PackError(f"--previous 폴더에서 {PACK_ID} pack.json을 찾지 못했다: {previous}")
    if len(versions) > 1:
        raise PackError("--previous 폴더에 pack.json이 둘 이상 있다. 버전 하나만 든 폴더를 준다")
    pack = json.loads(versions[0].read_text(encoding="utf-8"))
    asset_ids = set()
    for part in pack["catalog"]["parts"]:
        raw = gzip.decompress((previous / blob_rel(part["hash"], ".json")).read_bytes())
        if sha256_hex(raw) != part["hash"]:
            raise PackError(f"이전 목록 조각의 해시가 맞지 않다: {part['key']}")
        data = json.loads(raw.decode("utf-8"))
        i = data["fields"].index("assetId")
        asset_ids.update(row[i] for row in data["assets"])
    return pack["version"], asset_ids, set(pack["files"].keys())


def check_previous(previous, version, new_ids, new_files):
    prev_version, prev_ids, prev_files = find_previous(previous)
    if prev_version == version:
        raise PackError(f"새 버전이 이전 버전과 같다: {version}")
    missing_ids = sorted(prev_ids - new_ids)
    missing_files = sorted(prev_files - new_files)
    if missing_ids or missing_files:
        lines = []
        if missing_ids:
            lines.append(f"이전 버전({prev_version})에 있던 assetId {len(missing_ids)}개가 빠졌다:")
            lines += ["  " + i for i in missing_ids[:100]]
            if len(missing_ids) > 100:
                lines.append(f"  … 외 {len(missing_ids) - 100}개")
        if missing_files:
            lines.append(f"이전 버전({prev_version})의 files 경로 {len(missing_files)}개가 빠졌다:")
            lines += ["  " + i for i in missing_files[:100]]
            if len(missing_files) > 100:
                lines.append(f"  … 외 {len(missing_files) - 100}개")
        raise PackError("\n".join(lines))
    return prev_version


def prepare_out(out: Path, force: bool):
    if out.exists():
        if not out.is_dir():
            raise PackError(f"--out이 폴더가 아니다: {out}")
        if any(out.iterdir()):
            if not force:
                raise PackError(f"--out 폴더가 비어 있지 않다: {out} (다시 만들려면 --force)")
            if not (out / "upload-manifest.json").is_file():
                raise PackError("--force: 이 폴더에 upload-manifest.json이 없어서 지우지 않는다 "
                                "(build 출력 폴더가 아닐 수 있다)")
            shutil.rmtree(out)
    out.mkdir(parents=True, exist_ok=True)


def cmd_build(args, log=print):
    t0 = time.perf_counter()
    assets = Path(args.assets)
    out = Path(args.out)
    if not VERSION_RE.match(args.version or ""):
        raise PackError("--version은 [A-Za-z0-9._-] 1~32자여야 한다")
    if not assets.is_dir():
        raise PackError(f"--assets 폴더가 없다: {assets}")
    if is_inside(out, assets):
        raise PackError("--out이 --assets 안에 있다. 원본 폴더 밖으로 정한다")
    game_out = Path(args.game_out) if args.game_out else None
    if game_out and is_inside(game_out, assets):
        raise PackError("--game-out이 --assets 안에 있다")
    if args.previous and not Path(args.previous).is_dir():
        raise PackError(f"--previous 폴더가 없다: {args.previous}")

    cat, fields, rows = load_catalog(assets)
    column = split_column(fields)
    i_path = fields.index("path")
    i_id = fields.index("assetId")

    # 목록의 모든 항목은 파일이 있어야 한다
    row_rel = [norm_catalog_path(r[i_path]) for r in rows]
    all_glbs = list_glbs(assets)
    glb_set = set(all_glbs)
    missing = [(r[i_id], p) for r, p in zip(rows, row_rel) if p not in glb_set]
    if missing:
        lines = [f"목록에 있지만 파일이 없는 항목 {len(missing)}개:"]
        lines += [f"  {a} -> {p}" for a, p in missing[:50]]
        raise PackError("\n".join(lines))
    catalog_paths = set(row_rel)
    extra_files = [p for p in all_glbs if p not in catalog_paths]

    if args.previous:
        prev_version = check_previous(Path(args.previous), args.version,
                                      {r[i_id] for r in rows}, set(extra_files))
        log(f"이전 버전 {prev_version}의 assetId·files가 모두 들어 있다")

    prepare_out(out, args.force)
    try:
        result = _build_into(args, assets, out, game_out, cat, fields, rows, column,
                             row_rel, extra_files, log)
    except BaseException:
        shutil.rmtree(out, ignore_errors=True)
        raise
    result["seconds"] = time.perf_counter() - t0
    print_summary(result, log)
    return result


def _build_into(args, assets, out, game_out, cat, fields, rows, column,
                row_rel, extra_files, log):
    seen = {}            # rel path -> (hash, bytes)
    blobs = {}           # hash -> (raw bytes, stored bytes)
    total_raw = 0
    glb_refs = 0         # 목록 행 수 + files 수

    def process(rel):
        nonlocal total_raw
        if rel in seen:
            return seen[rel]
        path = assets / rel
        size = path.stat().st_size
        if size > MAX_FILE_BYTES:
            raise PackError(f"파일이 한도({MAX_FILE_BYTES:,} B)를 넘는다: {rel} ({size:,} B)")
        data = path.read_bytes()
        h = sha256_hex(data)
        seen[rel] = (h, len(data))
        if h not in blobs:
            if total_raw + len(data) > MAX_PACK_BYTES:
                raise PackError(f"묶음이 한도({MAX_PACK_BYTES:,} B, 압축 전)를 넘는다: {rel}")
            packed = gz(data)
            dest = out / blob_rel(h, ".glb")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(packed)
            blobs[h] = (len(data), len(packed))
            total_raw += len(data)
        return seen[rel]

    new_rows = []
    for row, rel in zip(rows, row_rel):
        h, size = process(rel)
        new_rows.append(row + [h, size])
        glb_refs += 1
    files = {}
    for rel in extra_files:
        h, size = process(rel)
        files[rel] = {"hash": h, "bytes": size}
        glb_refs += 1

    out_fields = fields + ["hash", "bytes"]
    groups = {}
    for row, new_row in zip(rows, new_rows):
        groups.setdefault(part_key(row, fields, column), []).append(new_row)

    parts = []
    part_stats = []
    json_stored = 0
    for key in sorted(groups):
        raw = dumps({"fields": out_fields, "assets": groups[key]})
        h = sha256_hex(raw)
        packed = gz(raw)
        dest = out / blob_rel(h, ".json")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(packed)
        parts.append({"key": key, "count": len(groups[key]), "hash": h, "bytes": len(raw)})
        part_stats.append({"key": key, "count": len(groups[key]), "raw": len(raw), "stored": len(packed)})
        json_stored += len(packed)

    stored_total = sum(s for _, s in blobs.values())
    pack = {
        "schema": SCHEMA,
        "id": PACK_ID,
        "version": args.version,
        "blob_count": len(blobs),
        "raw_bytes": total_raw,
        "stored_bytes": stored_total,
        "catalog": {"fields": out_fields, "parts": parts},
        "files": dict(sorted(files.items())),
    }
    pack_path = out / pack_rel(args.version)
    pack_path.parent.mkdir(parents=True, exist_ok=True)
    pack_bytes = dumps(pack, indent=1)
    pack_path.write_bytes(pack_bytes)

    # 올릴 파일 목록 (upload-manifest.json 자신은 버킷에 올리지 않는다)
    entries = []
    for p in sorted(out.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(out).as_posix()
        ext = p.suffix.lower()
        if ext not in ALLOWED_OUT_EXT:
            raise PackError(f"출력에 허용되지 않은 확장자가 생겼다: {rel}")
        if rel.startswith("blobs/"):
            entries.append({"path": rel,
                            "content_type": CT_GLB if ext == ".glb" else CT_JSON,
                            "content_encoding": "gzip",
                            "cache_control": CACHE_IMMUTABLE,
                            "bytes": p.stat().st_size})
        elif rel.startswith("packs/") and p.name == "pack.json":
            entries.append({"path": rel,
                            "content_type": CT_JSON,
                            "content_encoding": None,
                            "cache_control": CACHE_PACK,
                            "bytes": p.stat().st_size})
        else:
            raise PackError(f"예상하지 못한 출력 파일: {rel}")
    (out / "upload-manifest.json").write_bytes(
        dumps({"schema": SCHEMA, "id": PACK_ID, "version": args.version, "files": entries}, indent=1))

    if game_out:
        game_out.mkdir(parents=True, exist_ok=True)
        full = dict(cat)
        full["fields"] = out_fields
        full["assets"] = new_rows
        (game_out / "asset-catalog.json").write_bytes(dumps(full))
        (game_out / "asset-pack.json").write_bytes(
            dumps({"id": PACK_ID, "version": args.version, "files": pack["files"]}, indent=1))

    return {
        "version": args.version,
        "split_column": column,
        "catalog_rows": len(rows),
        "extra_files": len(files),
        "glb_refs": glb_refs,
        "blob_count": len(blobs),
        "merged": glb_refs - len(blobs),
        "raw_bytes": total_raw,
        "stored_bytes": stored_total,
        "json_stored_bytes": json_stored,
        "parts": part_stats,
        "upload_files": len(entries),
        "pack_json_bytes": len(pack_bytes),
        "game_out": str(game_out) if game_out else None,
    }


def print_summary(r, log=print):
    log("== build 요약 ==")
    log(f"버전: {r['version']}   목록을 나눈 열: {r['split_column']}")
    log(f"GLB 참조 {r['glb_refs']:,}개 = 목록 {r['catalog_rows']:,} + files {r['extra_files']:,}")
    log(f"고유 조각 {r['blob_count']:,}개 (같은 내용이라 합쳐진 것 {r['merged']:,}개)")
    log(f"압축 전 {fmt_bytes(r['raw_bytes'])}")
    ratio = (r["stored_bytes"] / r["raw_bytes"] * 100) if r["raw_bytes"] else 0
    log(f"압축 후 {fmt_bytes(r['stored_bytes'])} ({ratio:.1f}%)")
    log(f"목록 조각 {len(r['parts'])}개:")
    for s in r["parts"]:
        log(f"  {s['key']}: {s['count']:,}개, 압축 전 {s['raw']:,} B, 압축 후 {s['stored']:,} B")
    log(f"올릴 파일 {r['upload_files']:,}개, 걸린 시간 {r.get('seconds', 0):.1f}초")


# ---------------------------------------------------------------- plan ----

def parse_listing(text: str):
    """`gcloud storage ls --recursive gs://<버킷>/` 출력(또는 `-l` 출력)에서 객체 경로를 뽑는다."""
    paths = set()
    for line in text.splitlines():
        line = line.strip()
        if not line or line.endswith(":"):
            continue
        token = line.split()[-1]
        if token.startswith("gs://"):
            rest = token[len("gs://"):]
            if "/" not in rest:
                continue
            path = rest.split("/", 1)[1]
        else:
            path = token.lstrip("/")
        if path and not path.endswith("/"):
            paths.add(path)
    return paths


def cmd_plan(args, log=print):
    out = Path(args.out)
    manifest_path = out / "upload-manifest.json"
    if not manifest_path.is_file():
        raise PackError(f"upload-manifest.json이 없다: {out}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    listing_path = Path(args.bucket_listing)
    if not listing_path.is_file():
        raise PackError(f"버킷 목록 파일이 없다: {listing_path}")
    raw = listing_path.read_bytes()
    for enc in ("utf-8-sig", "utf-16"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeError:
            continue
    else:
        raise PackError("버킷 목록 파일을 읽지 못했다(UTF-8 또는 UTF-16이어야 한다)")
    existing = parse_listing(text)
    todo, present, warnings = [], 0, []
    for e in manifest["files"]:
        if e["path"] in existing:
            present += 1
            if e["path"].startswith("packs/"):
                warnings.append(f"{e['path']}: 버킷에 같은 버전이 이미 있다. 내용은 비교하지 않았다")
        else:
            todo.append(e)
    plan = {
        "schema": SCHEMA, "id": manifest["id"], "version": manifest["version"],
        "total": len(manifest["files"]), "already_in_bucket": present,
        "upload_count": len(todo), "upload_bytes": sum(e["bytes"] for e in todo),
        "warnings": warnings, "upload": todo,
    }
    plan_out = Path(args.plan_out)
    plan_out.parent.mkdir(parents=True, exist_ok=True)
    plan_out.write_bytes(dumps(plan, indent=1))
    log(f"전체 {plan['total']:,}개 중 버킷에 있음 {present:,}개, 올릴 것 {len(todo):,}개 "
        f"({fmt_bytes(plan['upload_bytes'])})")
    for w in warnings:
        log("주의: " + w)
    log(f"계획 파일: {plan_out}")
    return plan


# -------------------------------------------------------------- verify ----

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def check_base(base: str):
    if base.startswith(VERIFY_PREFIXES):
        return
    p = urllib.parse.urlparse(base)
    if p.scheme == "http" and p.hostname == "127.0.0.1":
        return
    raise PackError("--base는 https://storage.googleapis.com/ 으로 시작해야 한다 "
                    "(시험용으로 http://127.0.0.1 만 허용)")


def fetch(url, origin, timeout=30):
    req = urllib.request.Request(url, headers={"Accept-Encoding": "gzip", "User-Agent": "eduworld-asset-pack-verify"})
    if origin:
        req.add_header("Origin", origin)
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(req, timeout=timeout) as resp:
            return resp.status, {k.lower(): v for k, v in resp.headers.items()}, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in e.headers.items()}, b""


def cmd_verify(args, log=print):
    check_base(args.base)
    out = Path(args.out)
    manifest_path = out / "upload-manifest.json"
    if not manifest_path.is_file():
        raise PackError(f"upload-manifest.json이 없다: {out}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    base = args.base if args.base.endswith("/") else args.base + "/"
    blobs = [e for e in manifest["files"] if e["path"].startswith("blobs/")]
    packs = [e for e in manifest["files"] if e["path"].startswith("packs/")]
    rng = random.Random(args.seed)
    n = min(max(args.sample, 0), len(blobs))
    sample = rng.sample(blobs, n) if n else []
    failures = []
    origin = args.origin
    checked = 0
    for e in packs + sample:
        path = e["path"]
        status, headers, body = fetch(base + urllib.parse.quote(path), origin)
        checked += 1
        if status != 200:
            failures.append(f"{path}: HTTP {status}")
            continue
        cc = headers.get("cache-control", "")
        if e["path"].startswith("blobs/"):
            if "immutable" not in cc:
                failures.append(f"{path}: Cache-Control에 immutable이 없다 ({cc!r})")
            enc = headers.get("content-encoding", "").lower()
            if enc != "gzip":
                failures.append(f"{path}: Content-Encoding이 gzip이 아니다 ({enc!r})")
            if enc == "gzip":
                try:
                    body = gzip.decompress(body)
                except OSError:
                    failures.append(f"{path}: gzip을 풀지 못했다")
                    continue
            want = Path(path).stem
            if sha256_hex(body) != want:
                failures.append(f"{path}: 내용의 sha256이 파일 이름과 다르다")
        else:
            if "max-age=3600" not in cc:
                failures.append(f"{path}: Cache-Control이 max-age=3600이 아니다 ({cc!r})")
            if headers.get("content-encoding", "").lower() not in ("", "identity"):
                failures.append(f"{path}: pack.json에 Content-Encoding이 있다")
            if body != (out / path).read_bytes():
                failures.append(f"{path}: 내용이 로컬 파일과 다르다")
        if origin and not headers.get("access-control-allow-origin"):
            failures.append(f"{path}: CORS 헤더(Access-Control-Allow-Origin)가 없다 (Origin: {origin})")
    log(f"{checked}개 확인 (pack.json {len(packs)}개 + 조각 표본 {len(sample)}개), 실패 {len(failures)}건")
    if not origin:
        log("참고: --origin을 주지 않아 CORS는 확인하지 않았다")
    for f in failures:
        log("  실패: " + f)
    return failures


# ----------------------------------------------------------------- main ---

def build_parser():
    p = argparse.ArgumentParser(description="EduWorld 자료 묶음 도구")
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="올릴 파일 묶음 만들기")
    b.add_argument("--assets", required=True)
    b.add_argument("--out", required=True)
    b.add_argument("--version", required=True)
    b.add_argument("--previous")
    b.add_argument("--game-out")
    b.add_argument("--force", action="store_true")
    pl = sub.add_parser("plan", help="버킷에 없는 파일만 적은 목록 만들기")
    pl.add_argument("--out", required=True)
    pl.add_argument("--bucket-listing", required=True)
    pl.add_argument("--plan-out", required=True)
    v = sub.add_parser("verify", help="공개 주소에서 받아 확인하기")
    v.add_argument("--out", required=True)
    v.add_argument("--base", required=True)
    v.add_argument("--sample", type=int, default=50)
    v.add_argument("--seed", type=int, default=1)
    v.add_argument("--origin", help="CORS 확인에 쓸 Origin 값(앱 주소). 없으면 CORS는 건너뛴다")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        if args.cmd == "build":
            cmd_build(args)
        elif args.cmd == "plan":
            cmd_plan(args)
        else:
            return 1 if cmd_verify(args) else 0
    except PackError as e:
        print("오류: " + str(e), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
