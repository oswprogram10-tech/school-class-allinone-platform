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


DROP_SENTENCE = re.compile(r"가리|가려|비워|비우|넣지 않|쓰지 않|써요|드러내지")


def clean_alt(text):
    """Shooting checklist -> a short description for readers and screen readers."""
    text = re.sub(r"^기기: ", "", text.strip())
    sentences = [x for x in re.split(r"(?<=[요다])\.\s*", text) if x.strip()]
    kept = [x.strip() for x in sentences if not DROP_SENTENCE.search(x)]
    out = " ".join(kept) if kept else text
    out = out.replace("합성 ", "")
    out = re.sub(r"\([^)]*(촬영|실제)[^)]*\)", "", out)
    out = re.sub(r"(모습)이 보여야 해요", r"\1", out)
    out = re.sub(r"([이가]) 보여야 해요", r"\1 보이는 화면", out)
    out = re.sub(r"(을|를) 구별할 수 있어야 해요", r"\1 구별해 보여 주는 화면", out)
    out = re.sub(r"보여야 해요", "보이는 화면", out)
    out = re.sub(r"[.\s]+$", "", out)
    return out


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
                    desc = re.sub(r"\s+", " ", clean_alt(match["desc"])).replace("[", "(").replace("]", ")")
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


IMAGE_LINE = re.compile(r"^!\[([^\]]*)\]\((.*assets/shots/.*)\)\s*$")


def clean_existing():
    """Rewrite the alt text of images that are already in the pages."""
    changed = 0
    for mdx in sorted(DOCS.rglob("*.mdx")):
        lines = mdx.read_text(encoding="utf-8").split(chr(10))
        for index, line in enumerate(lines):
            match = IMAGE_LINE.match(line)
            if match:
                alt = re.sub(r"\s+", " ", clean_alt(match[1])).replace("[", "(").replace("]", ")")
                if alt != match[1]:
                    lines[index] = f"![{alt}]({match[2]})"
                    changed += 1
        mdx.write_text(chr(10).join(lines), encoding="utf-8")
    return changed


if __name__ == "__main__":
    print("alt cleaned:", clean_existing())
    replaced, kept = apply()
    print(json.dumps({"replaced": len(replaced), "kept": len(kept)}, ensure_ascii=False))
    for slot in kept:
        print("kept comment:", slot)
