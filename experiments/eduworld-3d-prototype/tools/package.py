"""Package only the isolated prototype; no install, network, or deployment."""
import argparse
from pathlib import Path
import re
import zipfile

ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.2.0"
FILES = [
    "index.html", "styles.css", "src/core.js", "src/app.js", "vendor/three.min.js",
    "vendor/THREE_LICENSE.txt", "README.md", "Open game.cmd", "tests/core.test.cjs", "tools/package.py",
]


def build(output):
    output.mkdir(parents=True, exist_ok=True)
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    css = (ROOT / "styles.css").read_text(encoding="utf-8")
    html = html.replace('<link rel="stylesheet" href="./styles.css">', "<style>\n" + css + "\n</style>")
    for filename in ["vendor/three.min.js", "src/core.js", "src/app.js"]:
        source = (ROOT / filename).read_text(encoding="utf-8")
        source = re.sub(r"</script", r"<\\/script", source, flags=re.IGNORECASE)
        html = html.replace(f'<script src="./{filename}"></script>', "<script>\n" + source + "\n</script>")
    license_text = (ROOT / "vendor/THREE_LICENSE.txt").read_text(encoding="utf-8")
    html = html.replace("</head>", "<!--\n" + license_text + "\n-->\n</head>")
    standalone = output / f"EduWorld_3D_Standalone_{VERSION}.html"
    standalone.write_text(html, encoding="utf-8")
    archive = output / f"EduWorld_3D_Source_{VERSION}.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
        for name in FILES:
            bundle.write(ROOT / name, "eduworld-3d/" + name)
    return standalone, archive


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    for result in build(args.output.resolve()):
        print(result)
