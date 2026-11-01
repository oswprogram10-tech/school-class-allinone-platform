"""Validate installed game modules and v2 contract examples without mutating packages."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from packages.contracts.checker import (
    INSTALLED_DIR,
    ModuleCheckError,
    _load_lock,
    check_module,
    validate_contract_file,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", type=Path, help="모듈 디렉터리 또는 contract-only manifest JSON")
    parser.add_argument("--all", action="store_true", help="설치된 모든 모듈을 release lock과 비교")
    parser.add_argument("--contract-only", action="store_true", help="manifest/schema만 검사; 설치 가능성은 판정하지 않음")
    parser.add_argument("--json", action="store_true", help="결과를 JSON으로 출력")
    args = parser.parse_args()

    try:
        if args.contract_only:
            if args.path is None or args.all:
                parser.error("--contract-only에는 JSON 파일 경로 하나가 필요합니다.")
            results = [validate_contract_file(args.path)]
        else:
            if args.path is not None and args.all:
                parser.error("경로와 --all은 함께 사용할 수 없습니다.")
            paths = [args.path] if args.path else (
                sorted(path for path in INSTALLED_DIR.iterdir() if path.is_dir() and (path / "manifest.json").is_file())
                if args.all else []
            )
            if not paths:
                parser.error("모듈 경로를 주거나 --all을 지정하세요.")
            lock = _load_lock()
            results = []
            for path in paths:
                row = check_module(path, lock)
                row["path"] = Path(path).resolve().relative_to(ROOT).as_posix()
                results.append(row)
    except (ModuleCheckError, OSError, ValueError) as exc:
        if args.json:
            print(json.dumps({"valid": False, "error": str(exc)}, ensure_ascii=False))
        else:
            print(f"FAIL: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps({"valid": True, "modules": results}, ensure_ascii=False, indent=2))
    else:
        for row in results:
            print(f"PASS {row.get('path', '')} {row.get('id', '')}@{row.get('version', '')} [{row['contract']}]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())