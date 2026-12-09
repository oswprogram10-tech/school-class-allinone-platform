"""Writes wiki/shots/contact-sheet.html: every photo id, description and picture on one page (for review)."""
from pathlib import Path
import html
import re

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "wiki/src/content/docs"
SHOTS = ROOT / "wiki/src/assets/shots"
IMAGE = re.compile(r"!\[([^\]]*)\]\([^)]*assets/shots/([a-z0-9-]+?)(--phone)?\.webp\)")
SLOT = re.compile(r"\{/\* 사진: ([a-z0-9-]+) \| ([^|]+?) \| (.+?) \*/\}")

rows = []
for mdx in sorted(DOCS.rglob("*.mdx")):
    text = mdx.read_text(encoding="utf-8")
    rel = mdx.relative_to(DOCS).as_posix()
    for m in IMAGE.finditer(text):
        file = m.group(2) + (m.group(3) or "") + ".webp"
        rows.append((m.group(2), rel, m.group(1), file))
    for m in SLOT.finditer(text):
        rows.append((m.group(1), rel, m.group(3), None))
rows.sort()
out = ["<!doctype html><meta charset=utf-8><title>위키 사진 목록</title><style>body{font:14px sans-serif;margin:16px}.c{display:inline-block;vertical-align:top;width:420px;margin:0 12px 24px 0}.c img{max-width:100%;border:1px solid #888}.s{background:#fee;border:2px dashed #c00;padding:30px 8px}</style>",
       f"<h1>위키 사진 {sum(1 for r in rows if r[3])}장 / 못 찍음 {sum(1 for r in rows if not r[3])}</h1>"]
for shot_id, page, desc, file in rows:
    body = f'<img src="../src/assets/shots/{file}">' if file else '<div class="s">못 찍음 (skipped.json 참고)</div>'
    out.append(f'<div class="c"><b>{html.escape(shot_id)}</b><br><small>{html.escape(page)}</small><br>{html.escape(desc)}<br>{body}</div>')
(ROOT / "wiki/shots/contact-sheet.html").write_text("\n".join(out), encoding="utf-8")
print(len(rows), "entries")
