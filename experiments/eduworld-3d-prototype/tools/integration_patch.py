"""Generate a reviewable registration patch; never modify existing platform files."""
import argparse
import difflib
import json
from pathlib import Path

GAME = Path(__file__).resolve().parents[1]
REPO = GAME.parents[1]
PREFIX = "experiments/eduworld-3d-prototype/"
RUNTIME_BASE = ["home.html", "index.html", "teacher.html", "student.html", "room.html", "performance.html", "map-lab.html", "styles.css", "classroom.css", "assets/asset-catalog.json", "server.cjs", "server/store.cjs", "server/classroom.cjs","server/spaces.cjs", "server/platform.cjs", "server/tasks.cjs", "src/core.js", "src/terrain.js", "src/process.js", "src/map.js", "src/map-editor.js", "src/map-lab.js", "src/assets.js","src/spaces.js","src/interior-view.js","src/entry-controls.js","src/entry-editor.js", "src/lessons.js", "src/app.js", "src/api.js", "src/teacher.js", "src/student.js", "src/room.js", "src/glb-loader.js", "src/view.js", "src/performance.js", "vendor/three.min.js", "vendor/THREE_LICENSE.txt"]


def glb_assets(root=GAME):
    """Discover every packageable GLB under assets/, including future subfolders."""
    root = Path(root).resolve()
    asset_root = root / "assets"
    if asset_root.is_symlink():
        raise RuntimeError("EduWorld asset directory must not be a symlink")
    if not asset_root.is_dir():
        return []
    files = []
    for item in asset_root.rglob("*"):
        if item.suffix.lower() != ".glb":
            continue
        if item.is_symlink() or not item.is_file():
            raise RuntimeError("EduWorld GLB must be a regular file: " + item.relative_to(root).as_posix())
        resolved = item.resolve()
        try:
            resolved.relative_to(root)
        except ValueError:
            continue
        files.append(item.relative_to(root).as_posix())
    return sorted(files)


RUNTIME = RUNTIME_BASE + glb_assets()


def replace_once(source, old, new):
    if source.count(old) != 1:
        raise RuntimeError("Platform baseline changed; review the integration point: " + old[:80])
    return source.replace(old, new, 1)


def changes(repo=REPO):
    result = {}
    name = "cloud/games_runtime.js"
    source = (repo / name).read_text(encoding="utf-8")
    changed = replace_once(source, "'edu-runner-3d':{port:13001,file:'교사용_프로그램/edu-runner-3d/server.js'}};", "'edu-runner-3d':{port:13001,file:'교사용_프로그램/edu-runner-3d/server.js'},'eduworld-3d':{port:13866,file:'experiments/eduworld-3d-prototype/server.cjs'}};")
    changed = replace_once(changed, "function rewriteHtml(raw,engine,origin,hostingOrigin){", "function rewriteHtml(raw,engine,origin,hostingOrigin){\n if(engine.id==='eduworld-3d')return raw; // Relative URLs and signed identity; no legacy inline bootstrap required.")
    result[name] = (source, changed)
    name = "cloud/engine_bridge.py"
    source = (repo / name).read_text(encoding="utf-8")
    result[name] = (source, replace_once(source, '    "edu-runner-3d": {"teacher": "/teacher.html", "student": "/"},', '    "edu-runner-3d": {"teacher": "/teacher.html", "student": "/"},\n    "eduworld-3d": {"teacher": "/teacher.html", "student": "/student.html"},'))
    name = "cloud/game_service.py"
    source = (repo / name).read_text(encoding="utf-8")
    result[name] = (source, replace_once(source, '    "fraction_blitz": {', '    "eduworld-3d": {"id": "eduworld-3d", "title": "EduWorld 3D", "runtime_type": "bundled-engine",\n        "student_path": "/play/eduworld-3d/student.html", "teacher_path": "/play/eduworld-3d/teacher.html", "is_builtin": True},\n    "fraction_blitz": {'))
    for name in ("cloud/site/game-entry.js", "cloud/site/cloud-games.js"):
        source = (repo / name).read_text(encoding="utf-8")
        result[name] = (source, replace_once(source, "new Set(['alley8','donut','pico','edu-runner-3d'])", "new Set(['alley8','donut','pico','edu-runner-3d','eduworld-3d'])"))
    name = "scripts/firebase_deploy.py"
    source = (repo / name).read_text(encoding="utf-8")
    addition = (
        "    names = set(SOURCE_FILES)\n"
        "    # EduWorld runtime only: explicit app files, plus future GLBs under assets/.\n"
        "    names.update(" + repr(tuple(PREFIX + file for file in RUNTIME_BASE)) + ")\n"
        "    eduworld_assets = ROOT / \"experiments/eduworld-3d-prototype/assets\"\n"
        "    if eduworld_assets.is_symlink():\n"
        "        raise RuntimeError(\"EduWorld asset directory must not be a symlink\")\n"
        "    if eduworld_assets.is_dir():\n"
        "        asset_root = eduworld_assets.resolve()\n"
        "        for file in sorted(eduworld_assets.rglob(\"*\")):\n"
        "            if file.is_symlink():\n"
        "                raise RuntimeError(\"EduWorld asset tree must not contain symlinks: \" + str(file.relative_to(ROOT)))\n"
        "            if file.is_dir():\n"
        "                continue\n"
        "            if file.suffix.lower() != \".glb\":\n"
        "                continue\n"
        "            if not file.is_file() or not file.resolve().is_relative_to(asset_root):\n"
        "                raise RuntimeError(\"EduWorld GLB must be a regular in-assets file: \" + str(file.relative_to(ROOT)))\n"
        "            names.add(file.relative_to(ROOT).as_posix())"
    )
    result[name] = (source, replace_once(source, "    names = set(SOURCE_FILES)", addition))
    name = "cloud/Dockerfile"
    source = (repo / name).read_text(encoding="utf-8")
    result[name] = (source, replace_once(source, "COPY version.json /app/version.json", 'COPY version.json /app/version.json\nCOPY ["experiments/eduworld-3d-prototype/", "/app/experiments/eduworld-3d-prototype/"]'))
    name = ".dockerignore"
    source = (repo / name).read_text(encoding="utf-8")
    addition = "\n# EduWorld runtime; deployment source selection remains an explicit file allowlist.\n!experiments/\n!experiments/eduworld-3d-prototype/\n"
    for directory in ("server", "src", "vendor", "assets"):
        addition += "!" + PREFIX + directory + "/\n"
    addition += "!" + PREFIX + "assets/*.glb\n!" + PREFIX + "assets/**/*.glb\n"
    addition += "".join("!" + PREFIX + file + "\n" for file in RUNTIME)
    result[name] = (source, source + addition)
    return result


def generate(destination):
    patch = "".join("".join(difflib.unified_diff(before.splitlines(True), after.splitlines(True), fromfile="a/" + name, tofile="b/" + name)) for name, (before, after) in changes().items())
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(patch, encoding="utf-8", newline="\n")
    return destination


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=GAME / "integration/thinkgrow-registration.patch")
    print(generate(parser.parse_args().output))
