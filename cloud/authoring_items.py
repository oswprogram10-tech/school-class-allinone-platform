"""AI authoring item normalization shared by the online and local servers (W4).

Moved unchanged from the identical _normalize_authoring_item copies in
cloud/ai_authoring.py and 서버/essay_ai_authoring.py; both keep that name as an
import of normalize_authoring_item. It decodes the provider's JSON-encoded
question config and rubric guides and applies the shared question rules. It
does not call providers, store jobs or touch sessions; each server records a
failure its own way. Golden: tests/test_authoring_items.py.
"""
from __future__ import annotations

import json
from typing import Any

try:
    from .question_types import QuestionValidationError, validate_question_config
except ImportError:  # pragma: no cover - flat import inside the offline image
    from question_types import QuestionValidationError, validate_question_config


def normalize_authoring_item(item: Any, expected_type: str) -> dict[str, Any]:
    """Decode the provider's JSON-encoded config and enforce the app's type rules."""
    if not isinstance(item, dict):
        raise QuestionValidationError("AI 문항 형식이 올바르지 않습니다.")
    if item.get("question_type") != expected_type:
        raise QuestionValidationError("AI가 요청한 문항 유형과 다른 문항을 반환했습니다.")
    config = item.get("question_config")
    if isinstance(config, str):
        try:
            config = json.loads(config)
        except (TypeError, ValueError) as exc:
            raise QuestionValidationError("AI 문항 세부 설정이 JSON 형식이 아닙니다.") from exc
    if not isinstance(config, dict):
        raise QuestionValidationError("AI 문항 세부 설정이 객체 형식이 아닙니다.")
    item["question_config"] = validate_question_config(expected_type, config, item.get("body", ""))
    if not isinstance(item.get("rubrics"), list) or any(not isinstance(row, dict) for row in item["rubrics"]):
        raise QuestionValidationError("AI 평가 기준 형식이 올바르지 않습니다.")
    for rubric in item["rubrics"]:
        guide = rubric.get("level_guide", {})
        if isinstance(guide, str):
            try:
                guide = json.loads(guide)
            except (TypeError, ValueError) as exc:
                raise QuestionValidationError("AI 평가 단계 안내가 JSON 형식이 아닙니다.") from exc
        if not isinstance(guide, dict):
            raise QuestionValidationError("AI 평가 단계 안내가 객체 형식이 아닙니다.")
        rubric["level_guide"] = guide
    return item
