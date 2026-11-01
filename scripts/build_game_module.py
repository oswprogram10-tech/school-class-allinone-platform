"""Run a repository-owned game build recipe; never executes manifest-supplied commands."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]
RECIPES = ROOT / "scripts" / "game_build_recipes.json"
ALLOWED_PREPARE_ARGS = ["ci", "--offline", "--no-audit", "--no-fund"]
ALLOWED_BUILD_ARGS = ["run", "build"]


def npm_command(args: list[str]) -> list[str]:
    executable = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not executable:
        raise ValueError("npm을 PATH에서 찾지 못했습니다.")
    if os.name == "nt" and executable.lower().endswith((".cmd", ".bat")):
        return [os.environ.get("COMSPEC", "cmd.exe"), "/d", "/c", executable, *args]
    return [executable, *args]


def repo_path(relative: str, label: str) -> Path:
    if not isinstance(relative, str) or not relative or "\\" in relative or ":" in relative:
        raise ValueError(f"{label} 경로가 올바르지 않습니다: {relative!r}")
    candidate = (ROOT / Path(*relative.split("/"))).resolve()
    try:
        candidate.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise ValueError(f"{label} 경로가 저장소 밖을 가리킵니다: {relative!r}") from exc
    return candidate


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game_id", help="game_build_recipes.json에 등록된 게임 ID")
    parser.add_argument("--prepare", action="store_true", help="npm ci --offline 후 빌드")
    args = parser.parse_args()

    recipes = json.loads(RECIPES.read_text(encoding="utf-8"))
    recipe = recipes.get("recipes", {}).get(args.game_id)
    if not isinstance(recipe, dict):
        parser.error(f"등록된 build recipe가 없습니다: {args.game_id}")

    try:
        source = repo_path(recipe["source_dir"], "source_dir")
        installed = repo_path(recipe["installed_dir"], "installed_dir")
        output = repo_path(f"{recipe['source_dir']}/{recipe['output_dir']}", "output_dir")
        if not source.is_dir() or not installed.is_dir():
            raise ValueError("source_dir 또는 installed_dir가 없습니다.")
        package_file = source / "package.json"
        lock_file = source / "package-lock.json"
        manifest_file = installed / "manifest.json"
        if not package_file.is_file() or not lock_file.is_file() or not manifest_file.is_file():
            raise ValueError("package.json, package-lock.json, installed manifest가 모두 필요합니다.")
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
        if manifest.get("id") != args.game_id:
            raise ValueError(f"installed manifest id가 recipe와 다릅니다: {manifest.get('id')!r}")
        package = json.loads(package_file.read_text(encoding="utf-8"))
        if "build" not in package.get("scripts", {}):
            raise ValueError("package.json에 build script가 없습니다.")
        if recipe.get("prepare_args") != ALLOWED_PREPARE_ARGS or recipe.get("build_args") != ALLOWED_BUILD_ARGS:
            raise ValueError("recipe 명령은 승인된 npm ci --offline 및 npm run build만 허용됩니다.")
        if recipe.get("entry_file") != "index.html":
            raise ValueError("현재 정적 Vite recipe는 index.html만 지원합니다.")
        if not args.prepare and not (source / "node_modules").is_dir():
            raise ValueError("node_modules가 없습니다. --prepare로 offline npm ci를 먼저 실행하세요.")

        if args.prepare:
            subprocess.run(npm_command(ALLOWED_PREPARE_ARGS), cwd=source, check=True)
        subprocess.run(npm_command(ALLOWED_BUILD_ARGS), cwd=source, check=True)
        output_root = output.resolve(strict=True)
        output_root.relative_to(source.resolve())
        entry = output_root / recipe["entry_file"]
        if not entry.is_file():
            raise ValueError(f"빌드 출력에 index.html이 없습니다: {entry}")
        output_files = [path for path in output_root.rglob("*") if path.is_file()]
        if not output_files:
            raise ValueError("빌드 출력 디렉터리가 비어 있습니다.")
        print(f"PASS {args.game_id}: {len(output_files)} files -> {output_root.relative_to(ROOT).as_posix()}")
        print("설치본과 다른 게임 패키지는 동기화하거나 삭제하지 않았습니다.")
        return 0
    except (OSError, json.JSONDecodeError, subprocess.CalledProcessError, ValueError) as exc:
        print(f"FAIL {args.game_id}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())