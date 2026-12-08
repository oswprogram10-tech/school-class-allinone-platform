"""Build the static documentation site and stamp the source content hash."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
WIKI = ROOT / "wiki"
DIST = WIKI / "dist"
EXCLUDED_DIRECTORIES = {"node_modules", "dist", ".astro"}
NPM = "npm.cmd" if sys.platform == "win32" else "npm"


def source_hash(wiki_root: Path = WIKI) -> tuple[str, int]:
    """Return a stable hash of wiki sources, excluding generated directories."""
    wiki_root = Path(wiki_root).resolve()
    digest = hashlib.sha256()
    count = 0
    paths = []
    for path in wiki_root.rglob("*"):
        relative = path.relative_to(wiki_root)
        if any(part in EXCLUDED_DIRECTORIES for part in relative.parts):
            continue
        if path.is_symlink():
            raise ValueError(f"위키 원본의 심볼릭 링크는 허용하지 않습니다: {relative}")
        if path.is_file():
            paths.append((relative.as_posix(), path))
    for name, path in sorted(paths):
        digest.update(name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
        count += 1
    return digest.hexdigest(), count


def build() -> dict[str, object]:
    if not WIKI.is_dir():
        raise FileNotFoundError(f"위키 폴더가 없습니다: {WIKI}")
    subprocess.run([NPM, "ci"], cwd=WIKI, check=True)
    subprocess.run([NPM, "run", "build"], cwd=WIKI, check=True)
    digest, count = source_hash(WIKI)
    marker = {
        "algorithm": "sha256",
        "source_hash": digest,
        "source_files": count,
    }
    (DIST / ".source-hash").write_text(
        json.dumps(marker, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return marker


if __name__ == "__main__":
    print(json.dumps(build(), ensure_ascii=False))
