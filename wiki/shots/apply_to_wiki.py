"""Replace photo-slot comments in the wiki mdx files with real images.

Run after capture.mjs. A slot whose webp does not exist keeps its comment (it is listed in skipped.json).
  {/* 사진: <id> | <기기> | <무엇이 보여야 하는지> */}  ->  ![<설명>](<상대 경로>/assets/shots/<id>[--phone].webp)
"""
from pathlib import Path
import json
import re

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "wiki/src/content/docs"
SHOTS = ROOT / "wiki/src/assets/shots"
SLOT = re.compile(r"^\{/\* 사진: (?P<id>[a-z0-9-]+) \| (?P<device>[^|]+?) \| (?P<desc>.+?) \*/\}\s*$")


def shot_file(shot_id, device):
    phone = "휴대폰" in device
    return SHOTS / (shot_id + ("--phone" if phone else "") + ".webp")


def relative(path, target):
    depth = len(path.relative_to(DOCS).parts) - 1
    return "../" * (depth + 2) + "assets/shots/" + target.name


def apply():
    replaced, kept = [], []
    for mdx in sorted(DOCS.rglob("*.mdx")):
        lines = mdx.read_text(encoding="utf-8").split("\n")
        out = []
        changed = False
        for line in lines:
            match = SLOT.match(line)
            if match:
                target = shot_file(match["id"], match["device"])
                if target.exists():
                    desc = re.sub(r"^기기: ", "", match["desc"]).strip()
                    desc = re.sub(r"\s+", " ", desc).replace("[", "(").replace("]", ")")
                    if out and out[-1].strip():
                        out.append("")
                    out.append(f"![{desc}]({relative(mdx, target)})")
                    out.append("")
                    replaced.append(match["id"])
                    changed = True
                    continue
                kept.append(match["id"])
            out.append(line)
        if changed:
            text = "\n".join(out)
            text = re.sub(r"\n{3,}", "\n\n", text)
            mdx.write_text(text, encoding="utf-8")
    return replaced, kept


if __name__ == "__main__":
    replaced, kept = apply()
    print(json.dumps({"replaced": len(replaced), "kept": len(kept)}, ensure_ascii=False))
    for slot in kept:
        print("kept comment:", slot)
