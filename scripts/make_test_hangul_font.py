"""Make the small Hangul font the OCR tests draw their synthetic pictures with.

    pip install fonttools   (only to remake the font; the tests themselves need only Pillow)
    python scripts/make_test_hangul_font.py /usr/share/fonts/truetype/nanum/NanumGothic.ttf

Source: NanumGothic, Copyright (c) 2010 NAVER Corporation, SIL Open Font License 1.1, with the
Reserved Font Names Nanum, Naver Nanum, NanumGothic, Naver NanumGothic, ... . A subset is a
Modified Version under the OFL, so it must not carry those names: it is renamed
"ThinkGrow Test Hangul" and keeps the copyright notice; the licence is in tests/fixtures/fonts/OFL.txt.
"""
import sys
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tests" / "fixtures" / "fonts" / "ThinkGrowTestHangul.ttf"
FAMILY = "ThinkGrow Test Hangul"
# Every sentence the OCR tests draw, plus plain ASCII.
TEXT = "햇빛이 비치면 물이 증발합니다." + "테스트 이미지" + "물이 증발합니다" + "".join(chr(c) for c in range(0x20, 0x7f))


def main(source):
    font = TTFont(source)
    options = subset.Options()
    options.name_IDs = ["*"]
    options.name_languages = ["*"]
    options.layout_features = ["*"]
    options.notdef_outline = True
    sub = subset.Subsetter(options)
    sub.populate(text=TEXT)
    sub.subset(font)
    names = font["name"]
    # 0 copyright stays. Family, full, PostScript, unique and typographic names drop the reserved names.
    for record in list(names.names):
        if record.nameID in (1, 4, 16, 18, 21):
            record.string = FAMILY
        elif record.nameID in (6, 20):
            record.string = FAMILY.replace(" ", "") + "-Regular"
        elif record.nameID == 3:
            record.string = FAMILY + " (subset for tests)"
        elif record.nameID in (2, 17, 22):
            record.string = "Regular"
        elif record.nameID == 13:
            record.string = "This Font Software is licensed under the SIL Open Font License, Version 1.1."
        elif record.nameID == 14:
            record.string = "https://openfontlicense.org"
        elif record.nameID != 0:
            names.names.remove(record)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    font.save(OUT)
    left = [r.toUnicode() for r in font["name"].names if r.nameID != 0 and "nanum" in r.toUnicode().lower()]
    if left:
        raise SystemExit("reserved name left in the font: " + repr(left))
    print(OUT, OUT.stat().st_size, "bytes")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/usr/share/fonts/truetype/nanum/NanumGothic.ttf")
