"""Vendor pinned, previously downloaded PDF.js assets; no network or execution.

Source: npm.cmd install --prefix tmp/stage2-pdfjs --ignore-scripts
        --omit=optional --save-exact pdfjs-dist@6.4.299
"""
import hashlib
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
VERSION = "6.4.299"


def vendor():
    package = ROOT / "tmp/stage2-pdfjs/node_modules/pdfjs-dist"
    lock = json.loads((ROOT / "tmp/stage2-pdfjs/package-lock.json").read_text(encoding="utf-8"))
    meta = lock["packages"]["node_modules/pdfjs-dist"]
    if meta["version"] != VERSION or json.loads((package / "package.json").read_text())["version"] != VERSION:
        raise ValueError("Unexpected PDF.js package version")
    if meta["resolved"] != f"https://registry.npmjs.org/pdfjs-dist/-/pdfjs-dist-{VERSION}.tgz":
        raise ValueError("Unexpected PDF.js package source")
    selections = [("build/pdf.mjs", "pdf.mjs"), ("build/pdf.worker.mjs", "pdf.worker.mjs"), ("LICENSE", "LICENSE.txt")]
    for folder in ("cmaps", "standard_fonts", "wasm"):
        for path in sorted((package / folder).iterdir()):
            if path.name.startswith("quickjs") or path.suffix == ".map":
                continue  # No PDF scripting interpreter or source maps.
            if path.suffix in {".bcmap", ".pfb", ".ttf", ".wasm", ".js"} or path.name.startswith("LICENSE"):
                name = folder + "/" + path.name
                selections.append((name, name + ".txt" if path.name.startswith("LICENSE") else name))
    target = ROOT / "cloud/site/vendor/pdfjs"
    records = []
    for original, name in selections:
        source, destination = package / original, target / name
        if source.is_symlink() or destination.is_symlink() or not destination.resolve().is_relative_to(target.resolve()):
            raise ValueError("Linked or escaped vendor path")
        data = source.read_bytes()
        if destination.exists() and destination.read_bytes() != data:
            raise ValueError("Existing vendor file differs; review before replacing: " + name)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
        records.append({"path": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()})
    provenance = {"package": "pdfjs-dist", "version": VERSION, "source": meta["resolved"],
                  "npm_integrity": meta["integrity"], "license": "Apache-2.0 and bundled font/codec notices",
                  "runtime_network": "same-origin only", "scripting": "not enabled; quickjs excluded", "files": records}
    (target / "PROVENANCE.json").write_text(json.dumps(provenance, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"vendor_files": len(records), "bytes": sum(row["bytes"] for row in records), "version": VERSION}))


if __name__ == "__main__":
    vendor()
