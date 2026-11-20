#!/usr/bin/env python3
"""GAME-V0 측정 3: EduWorld GLB 파일의 gzip 압축률 측정.

표준 라이브러리만 사용한다. 원본 자료 폴더는 읽기만 한다.

사용법:
  python glb_gzip.py [--assets <assets 폴더>] [--out <json 경로>]

기본값:
  --assets  D:\\ThinkGrow-Work\\thinkgrow-school-apply\\experiments\\eduworld-3d-prototype\\assets
  --out     <저장소 루트>/tests/tmp_game_v0/glb_gzip.json

방법:
  - asset-catalog.json의 assets 배열에서 category(종류: nature, building, prop, terrain)와
    path(assets/library/... 형식, assets 폴더 기준 상대 경로)를 얻는다.
  - 종류별 GLB 경로를 정렬한 뒤 random.Random(20261120).sample로 50개를 뽑는다.
    terrain은 25개뿐이므로 전부 쓴다.
  - 파일마다 원본 크기, gzip 레벨 6·9 크기와 걸린 시간을 잰다(mtime=0으로 결정적 출력).
  - asset-catalog.json 자체도 gzip 6·9 크기를 잰다.
"""

import argparse
import gzip
import json
import os
import random
import statistics
import sys
import time
from pathlib import Path

SEED = 20261120
PER_FAMILY = 50
FAMILIES = ["nature", "building", "prop", "terrain"]
DEFAULT_ASSETS = r"D:\ThinkGrow-Work\thinkgrow-school-apply\experiments\eduworld-3d-prototype\assets"
REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_OUT = REPO_ROOT / "tests" / "tmp_game_v0" / "glb_gzip.json"


def gz(data: bytes, level: int):
    t0 = time.perf_counter()
    out = gzip.compress(data, compresslevel=level, mtime=0)
    return len(out), time.perf_counter() - t0


def load_catalog(assets: Path):
    cat_path = assets / "asset-catalog.json"
    raw = cat_path.read_bytes()
    cat = json.loads(raw.decode("utf-8"))
    fields = cat["fields"]
    i_cat = fields.index("category")
    i_path = fields.index("path")
    rows = []
    for row in cat["assets"]:
        rows.append((row[i_cat], row[i_path]))
    return raw, rows


def rel_to_assets(path_field: str) -> str:
    p = path_field.replace("\\", "/")
    if p.startswith("assets/"):
        p = p[len("assets/"):]
    return p


def pct(vals, q):
    s = sorted(vals)
    if not s:
        return None
    k = (len(s) - 1) * q
    lo = int(k)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--assets", default=DEFAULT_ASSETS)
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()

    assets = Path(args.assets)
    out = Path(args.out)
    if not (assets / "asset-catalog.json").is_file():
        print(f"asset-catalog.json을 찾지 못했다: {assets}", file=sys.stderr)
        return 2

    t_all = time.perf_counter()
    cat_raw, rows = load_catalog(assets)
    by_family = {f: [] for f in FAMILIES}
    other = {}
    for fam, pth in rows:
        if not pth:
            continue
        if fam in by_family:
            by_family[fam].append(rel_to_assets(pth))
        else:
            other[fam] = other.get(fam, 0) + 1

    rng = random.Random(SEED)
    result = {
        "measure": "GAME-V0 측정 3 GLB gzip",
        "seed": SEED,
        "per_family": PER_FAMILY,
        "assets_dir": str(assets),
        "catalog_families_not_sampled": other,
        "families": {},
        "total": {},
        "catalog": {},
        "files": [],
    }

    all_files = []
    for fam in FAMILIES:
        paths = sorted(set(by_family.get(fam, [])))
        n_pool = len(paths)
        if fam == "terrain" or n_pool <= PER_FAMILY:
            chosen = paths
        else:
            chosen = rng.sample(paths, PER_FAMILY)
        chosen = sorted(chosen)

        sizes_orig, sizes6, sizes9, ratios = [], [], [], []
        t6_total = t9_total = 0.0
        missing = []
        for rel in chosen:
            fp = assets / rel
            if not fp.is_file():
                missing.append(rel)
                continue
            data = fp.read_bytes()
            s6, t6 = gz(data, 6)
            s9, t9 = gz(data, 9)
            t6_total += t6
            t9_total += t9
            n = len(data)
            sizes_orig.append(n)
            sizes6.append(s6)
            sizes9.append(s9)
            ratios.append(s6 / n if n else 0.0)
            all_files.append({"family": fam, "path": rel, "orig": n, "gz6": s6, "gz9": s9, "ratio6": s6 / n if n else 0.0})

        o, g6, g9 = sum(sizes_orig), sum(sizes6), sum(sizes9)
        result["families"][fam] = {
            "pool_size": n_pool,
            "files": len(sizes_orig),
            "missing": missing,
            "orig_bytes": o,
            "gz6_bytes": g6,
            "gz9_bytes": g9,
            "ratio6": g6 / o if o else None,
            "ratio9": g9 / o if o else None,
            "per_file_ratio6_min": min(ratios) if ratios else None,
            "per_file_ratio6_median": statistics.median(ratios) if ratios else None,
            "per_file_ratio6_max": max(ratios) if ratios else None,
            "gz6_seconds": round(t6_total, 4),
            "gz9_seconds": round(t9_total, 4),
        }

    # 전체
    o_all = sum(f["orig"] for f in all_files)
    g6_all = sum(f["gz6"] for f in all_files)
    g9_all = sum(f["gz9"] for f in all_files)
    r_all = [f["ratio6"] for f in all_files]
    result["total"] = {
        "files": len(all_files),
        "orig_bytes": o_all,
        "gz6_bytes": g6_all,
        "gz9_bytes": g9_all,
        "ratio6": g6_all / o_all if o_all else None,
        "ratio9": g9_all / o_all if o_all else None,
        "per_file_ratio6_min": min(r_all) if r_all else None,
        "per_file_ratio6_p50": pct(r_all, 0.5),
        "per_file_ratio6_max": max(r_all) if r_all else None,
        "gz6_seconds": round(sum(v["gz6_seconds"] for v in result["families"].values()), 4),
        "gz9_seconds": round(sum(v["gz9_seconds"] for v in result["families"].values()), 4),
    }

    # 카탈로그 JSON
    c6, tc6 = gz(cat_raw, 6)
    c9, tc9 = gz(cat_raw, 9)
    result["catalog"] = {
        "file": "asset-catalog.json",
        "orig_bytes": len(cat_raw),
        "gz6_bytes": c6,
        "gz9_bytes": c9,
        "ratio6": c6 / len(cat_raw),
        "ratio9": c9 / len(cat_raw),
        "gz6_seconds": round(tc6, 4),
        "gz9_seconds": round(tc9, 4),
    }
    result["elapsed_seconds"] = round(time.perf_counter() - t_all, 3)
    result["files"] = all_files

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    # 표준 출력 요약
    print(f"assets: {assets}")
    print(f"{'종류':<10}{'파일':>6}{'원본(MB)':>12}{'gz6(MB)':>12}{'gz9(MB)':>12}{'gz6비율':>9}{'최소':>8}{'중앙':>8}{'최대':>8}{'gz6초':>8}{'gz9초':>8}")
    for fam in FAMILIES:
        v = result["families"][fam]
        if not v["files"]:
            print(f"{fam:<10}  (파일 없음)")
            continue
        print(f"{fam:<10}{v['files']:>6}{v['orig_bytes']/1e6:>12.2f}{v['gz6_bytes']/1e6:>12.2f}{v['gz9_bytes']/1e6:>12.2f}"
              f"{v['ratio6']:>9.3f}{v['per_file_ratio6_min']:>8.3f}{v['per_file_ratio6_median']:>8.3f}{v['per_file_ratio6_max']:>8.3f}"
              f"{v['gz6_seconds']:>8.3f}{v['gz9_seconds']:>8.3f}")
    t = result["total"]
    print(f"{'전체':<10}{t['files']:>6}{t['orig_bytes']/1e6:>12.2f}{t['gz6_bytes']/1e6:>12.2f}{t['gz9_bytes']/1e6:>12.2f}"
          f"{t['ratio6']:>9.3f}{t['per_file_ratio6_min']:>8.3f}{t['per_file_ratio6_p50']:>8.3f}{t['per_file_ratio6_max']:>8.3f}"
          f"{t['gz6_seconds']:>8.3f}{t['gz9_seconds']:>8.3f}")
    c = result["catalog"]
    print(f"catalog: {c['orig_bytes']} B -> gz6 {c['gz6_bytes']} B ({c['ratio6']:.3f}), gz9 {c['gz9_bytes']} B ({c['ratio9']:.3f})")
    print(f"결과 JSON: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
