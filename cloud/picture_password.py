"""Fixed, non-photographic picture set for the optional student picture password.

The catalog is static and public. Only a salted hash of the ordered selection is
stored. This module never accepts camera frames, uploaded photos, or biometric
data, and it is deliberately separate from the numeric access code so that the
numeric code remains the primary recovery path.
"""
import json

CATALOG_VERSION = 1
SEQUENCE_LENGTH = 5


class PicturePasswordError(ValueError):
    """Raised when a picture sequence cannot be used as a credential."""


# Sixteen fixed glyphs. They are descriptions, not personal images, and are
# rendered by the browser without any upload or camera permission.
ICONS = (
    {"id": "apple", "label": "사과", "glyph": "🍎"},
    {"id": "banana", "label": "바나나", "glyph": "🍌"},
    {"id": "grapes", "label": "포도", "glyph": "🍇"},
    {"id": "strawberry", "label": "딸기", "glyph": "🍓"},
    {"id": "sun", "label": "해", "glyph": "☀️"},
    {"id": "moon", "label": "달", "glyph": "🌙"},
    {"id": "star", "label": "별", "glyph": "⭐"},
    {"id": "cloud", "label": "구름", "glyph": "☁️"},
    {"id": "tree", "label": "나무", "glyph": "🌳"},
    {"id": "flower", "label": "꽃", "glyph": "🌷"},
    {"id": "cat", "label": "고양이", "glyph": "🐱"},
    {"id": "dog", "label": "강아지", "glyph": "🐶"},
    {"id": "rabbit", "label": "토끼", "glyph": "🐰"},
    {"id": "fish", "label": "물고기", "glyph": "🐟"},
    {"id": "car", "label": "자동차", "glyph": "🚗"},
    {"id": "rocket", "label": "로켓", "glyph": "🚀"},
)

_ICON_IDS = frozenset(item["id"] for item in ICONS)


def catalog():
    """Return the public, fixed catalog. No student data is included."""
    return {
        "version": CATALOG_VERSION,
        "length": SEQUENCE_LENGTH,
        "icons": [dict(item) for item in ICONS],
    }


def normalize_sequence(value):
    """Validate an ordered selection and return a defensive copy."""
    if not isinstance(value, list) or len(value) != SEQUENCE_LENGTH:
        raise PicturePasswordError(f"그림 비밀번호는 그림 {SEQUENCE_LENGTH}개를 순서대로 선택해 주세요.")
    sequence = []
    for item in value:
        if not isinstance(item, str) or item not in _ICON_IDS:
            raise PicturePasswordError("그림 비밀번호에 사용할 수 없는 그림이 있습니다.")
        sequence.append(item)
    if len(set(sequence)) < 2:
        raise PicturePasswordError("서로 다른 그림을 두 개 이상 골라 주세요.")
    return sequence


def secret(sequence):
    """Domain-separated canonical value that is hashed with PBKDF2 and a salt."""
    return "thinkgrow/picture-password/v1:" + json.dumps(
        sequence, ensure_ascii=False, separators=(",", ":"))
