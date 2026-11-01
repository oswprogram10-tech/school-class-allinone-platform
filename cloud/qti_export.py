"""QTI 3.0 content-package export for teacher-authored problems.

This is a format-level export only. It does not launch a tool in an LMS,
exchange single sign-on data, or send grades back to an LMS. The generated
package is intentionally marked as unverified for LMS import compatibility.

The exporter treats problem bodies and option text as plain text. XML
escaping is delegated to ElementTree, so HTML-looking input is exported as
text instead of becoming executable markup.
"""
from __future__ import annotations

import hashlib
import io
import json
import random
import re
import zipfile
from datetime import datetime, timezone
from typing import Any
from xml.etree import ElementTree as ET

try:
    from .question_types import QUESTION_TYPES
except ImportError:  # pragma: no cover - local script style import
    from question_types import QUESTION_TYPES


QTI_NS = "http://www.imsglobal.org/xsd/imsqtiasi_v3p0"
CP_NS = "http://www.imsglobal.org/xsd/qti/qtiv3p0/imscp_v1p1"
XSI_NS = "http://www.w3.org/2001/XMLSchema-instance"
XML_NS = "http://www.w3.org/XML/1998/namespace"

QTI_SCHEMA = (
    "https://purl.imsglobal.org/spec/qti/v3p0/schema/xsd/"
    "imsqti_asiv3p0p1_v1p0.xsd"
)
CP_SCHEMA = (
    "https://purl.imsglobal.org/spec/qti/v3p0/schema/xsd/"
    "imsqtiv3p0_imscp_v1p2_v1p0.xsd"
)
MATCH_CORRECT = "https://purl.imsglobal.org/spec/qti/v3p0/rptemplates/match_correct"
MAP_RESPONSE = "https://purl.imsglobal.org/spec/qti/v3p0/rptemplates/map_response"

BLANK_TOKEN_RE = re.compile(r"\[\[blank:([A-Za-z0-9_-]{1,64})\]\]")
PAREN_BLANK_RE = re.compile(r"\([ _\s]{2,}\)|（[ _\s]{2,}）|\(\s*\)")

MAX_WARNINGS = 30


def _qti(tag: str) -> str:
    return f"{{{QTI_NS}}}{tag}"


def _cp(tag: str) -> str:
    return f"{{{CP_NS}}}{tag}"


def _text(value: Any, limit: int | None = None) -> str:
    if value is None:
        return ""
    result = str(value).strip()
    return result[:limit] if limit is not None else result


def _add(parent: ET.Element, tag: str, **attrs: Any) -> ET.Element:
    clean = {key.replace("_", "-"): str(value) for key, value in attrs.items() if value is not None}
    return ET.SubElement(parent, _qti(tag), clean)


def _append_text(parent: ET.Element, value: str) -> None:
    if not value:
        return
    children = list(parent)
    if children:
        last = children[-1]
        last.tail = (last.tail or "") + value
    else:
        parent.text = (parent.text or "") + value


def _add_paragraphs(parent: ET.Element, value: str) -> None:
    normalized = (value or "").replace("\r\n", "\n").replace("\r", "\n")
    for paragraph in re.split(r"\n{2,}", normalized):
        if not paragraph.strip():
            continue
        node = ET.SubElement(parent, _qti("p"))
        for index, line in enumerate(paragraph.split("\n")):
            if index:
                ET.SubElement(node, _qti("br"))
            _append_text(node, line)


def _warning_once(state: dict[str, Any], message: str) -> None:
    warnings = state.setdefault("warnings", [])
    if message not in warnings and len(warnings) < MAX_WARNINGS:
        warnings.append(message)


def _warn_hint_loss(problem: dict[str, Any], state: dict[str, Any]) -> None:
    if problem.get("hint") and problem.get("show_hint"):
        _warning_once(
            state,
            "표시용 힌트는 QTI 3 상호작용 안에 안전하게 배치할 수 없어 이 패키지에서 제외했습니다.",
        )


def _add_rubric_block(
    body: ET.Element,
    problem: dict[str, Any],
    rubrics: list[dict[str, Any]],
    state: dict[str, Any],
) -> bool:
    model_answer = _text(problem.get("model_answer"), 20000)
    explanation = _text(problem.get("explanation"), 5000)
    config_explanation = _text(_config(problem).get("explanation"), 5000)
    if config_explanation and config_explanation != explanation:
        explanation = (explanation + "\n" + config_explanation).strip()
    rows = [row for row in rubrics if isinstance(row, dict)]
    if not model_answer and not explanation and not rows:
        return False

    block = ET.SubElement(body, _qti("qti-rubric-block"), {"view": "scorer"})
    if model_answer:
        paragraph = ET.SubElement(block, _qti("p"))
        paragraph.text = "예시 답안: " + model_answer
    if explanation:
        paragraph = ET.SubElement(block, _qti("p"))
        paragraph.text = "해설: " + explanation
    for row in rows:
        label = _text(row.get("label"), 200) or "평가 기준"
        score = row.get("max_score", 0)
        description = _text(row.get("description"), 2000)
        student_description = _text(row.get("student_description"), 2000)
        detail = description or student_description
        paragraph = ET.SubElement(block, _qti("p"))
        paragraph.text = f"{label} ({score}점)" + (f": {detail}" if detail else "")
        guide = row.get("level_guide")
        if isinstance(guide, str):
            try:
                guide = json.loads(guide)
            except Exception:
                guide = {}
        if isinstance(guide, dict):
            for level, text in sorted(guide.items(), key=lambda item: int(item[0]) if str(item[0]).isdigit() else 0):
                if _text(text):
                    level_paragraph = ET.SubElement(block, _qti("p"))
                    level_paragraph.text = f"- {level}점: {_text(text, 2000)}"
    if rows:
        _warning_once(
            state,
            "평가 기준·예시 답안·해설은 QTI의 scorer 보기 rubric block으로만 포함했습니다. "
            "가져온 LMS가 보기 범위를 무시할 수 있으므로 학생 공개 설정을 직접 확인하세요.",
        )
    return True


def _new_item(problem: dict[str, Any]) -> tuple[ET.Element, ET.Element]:
    title = _text(problem.get("title"), 200) or "문항"
    item = ET.Element(
        _qti("qti-assessment-item"),
        {
            "identifier": "TG_ITEM_1",
            "title": title,
            "adaptive": "false",
            "time-dependent": "false",
            f"{{{XML_NS}}}lang": "ko",
        },
    )
    body = ET.SubElement(item, _qti("qti-item-body"))
    return item, body


def _finalize_item(item: ET.Element, body: ET.Element) -> None:
    """Move the built body after declarations and before response processing."""
    item.remove(body)
    index = len(item)
    for position, child in enumerate(item):
        if child.tag == _qti("qti-response-processing"):
            index = position
            break
    item.insert(index, body)


def _add_outcome(item: ET.Element) -> None:
    outcome = _add(item, "qti-outcome-declaration", identifier="SCORE", cardinality="single", base_type="float")
    default = ET.SubElement(outcome, _qti("qti-default-value"))
    ET.SubElement(default, _qti("qti-value")).text = "0"


def _add_correct_response(declaration: ET.Element, values: list[str]) -> None:
    if not values:
        return
    correct = ET.SubElement(declaration, _qti("qti-correct-response"))
    for value in values:
        ET.SubElement(correct, _qti("qti-value")).text = value


def _add_mapping(declaration: ET.Element, entries: list[tuple[str, int]]) -> None:
    clean: list[tuple[str, int]] = []
    seen: set[str] = set()
    for key, score in entries:
        key = _text(key)
        if not key or key in seen:
            continue
        seen.add(key)
        clean.append((key, int(score)))
    if not clean:
        return
    mapping = ET.SubElement(declaration, _qti("qti-mapping"), {"default-value": "0"})
    for key, score in clean:
        ET.SubElement(mapping, _qti("qti-map-entry"), {"map-key": key, "mapped-value": str(score)})


def _add_template(item: ET.Element, template: str) -> None:
    ET.SubElement(item, _qti("qti-response-processing"), {"template": template})


def _max_score(config: dict[str, Any], default: int = 5) -> int:
    value = config.get("max_score", config.get("points", default))
    return value if type(value) is int and 1 <= value <= 1000 else default


def _add_exact_score_processing(item: ET.Element, max_score: int) -> None:
    """All-or-nothing scoring for interactions whose order matters."""
    processing = ET.SubElement(item, _qti("qti-response-processing"))
    condition = ET.SubElement(processing, _qti("qti-response-condition"))
    response_if = ET.SubElement(condition, _qti("qti-response-if"))
    match = ET.SubElement(response_if, _qti("qti-match"))
    ET.SubElement(match, _qti("qti-variable"), {"identifier": "RESPONSE"})
    ET.SubElement(match, _qti("qti-correct"), {"identifier": "RESPONSE"})
    award = ET.SubElement(response_if, _qti("qti-set-outcome-value"), {"identifier": "SCORE"})
    ET.SubElement(award, _qti("qti-base-value"), {"base-type": "float"}).text = str(max_score)
    response_else = ET.SubElement(condition, _qti("qti-response-else"))
    zero = ET.SubElement(response_else, _qti("qti-set-outcome-value"), {"identifier": "SCORE"})
    ET.SubElement(zero, _qti("qti-base-value"), {"base-type": "float"}).text = "0"


def _config(problem: dict[str, Any]) -> dict[str, Any]:
    raw = problem.get("question_config")
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except Exception:
            raw = {}
    return raw if isinstance(raw, dict) else {}


def _option_rows(config: dict[str, Any]) -> list[dict[str, str]]:
    rows = []
    options = config.get("options") if isinstance(config.get("options"), list) else []
    for index, option in enumerate(options):
        if not isinstance(option, dict):
            continue
        text = _text(option.get("text"), 2000)
        if not text:
            continue
        rows.append({"id": _text(option.get("id")) or f"opt_{index + 1}", "text": text})
    return rows


def _valid_type(problem: dict[str, Any], source_type: str, state: dict[str, Any]) -> str:
    config = _config(problem)
    if source_type == "true_false":
        if not isinstance(config.get("correct_answer"), bool):
            _warning_once(state, "진위형 정답이 없어 서술형으로 대체했습니다.")
            return "essay"
    elif source_type == "multiple_choice":
        rows = _option_rows(config)
        if len(rows) < 2:
            _warning_once(state, "선다형 보기가 2개 미만이어서 서술형으로 대체했습니다.")
            return "essay"
        correct = _text(config.get("correct_option_id"))
        if not correct or correct not in {row["id"] for row in rows}:
            _warning_once(state, "선다형 정답 보기를 찾지 못해 서술형으로 대체했습니다.")
            return "essay"
    elif source_type == "matching":
        left = config.get("left_items") if isinstance(config.get("left_items"), list) else []
        right = config.get("right_items") if isinstance(config.get("right_items"), list) else []
        pairs = config.get("pairs") if isinstance(config.get("pairs"), list) else []
        if len(left) < 2 or len(right) < 2 or len(pairs) < 2:
            _warning_once(state, "연결형 항목·정답 쌍이 부족해 서술형으로 대체했습니다.")
            return "essay"
    elif source_type == "ordering":
        items = config.get("items") if isinstance(config.get("items"), list) else []
        if len(items) < 2:
            _warning_once(state, "배열형 항목이 2개 미만이어서 서술형으로 대체했습니다.")
            return "essay"
    elif source_type == "short_answer":
        if not _text(config.get("canonical_answer")):
            _warning_once(state, "단답형 기준 정답이 없어 서술형으로 대체했습니다.")
            return "essay"
    elif source_type == "fill_in_blank":
        blanks = config.get("blanks") if isinstance(config.get("blanks"), list) else []
        if not blanks:
            _warning_once(state, "빈칸 설정이 없어 서술형으로 대체했습니다.")
            return "essay"
    return source_type


def _add_true_false(
    item: ET.Element, body: ET.Element, problem: dict[str, Any], config: dict[str, Any], state: dict[str, Any]
) -> None:
    correct = "T" if bool(config.get("correct_answer")) else "F"
    declaration = _add(item, "qti-response-declaration", identifier="RESPONSE", cardinality="single", base_type="identifier")
    _add_correct_response(declaration, [correct])
    _add_mapping(declaration, [(correct, _max_score(config))])
    _add_outcome(item)
    interaction = _add(body, "qti-choice-interaction", response_identifier="RESPONSE", max_choices="1", min_choices="1")
    ET.SubElement(interaction, _qti("qti-simple-choice"), {"identifier": "T"}).text = "참"
    ET.SubElement(interaction, _qti("qti-simple-choice"), {"identifier": "F"}).text = "거짓"
    _add_template(item, MAP_RESPONSE)
    _warning_once(state, "진위형은 참/거짓 두 선택지의 단일 선택 문항으로 변환했습니다.")


def _add_multiple_choice(
    item: ET.Element, body: ET.Element, problem: dict[str, Any], config: dict[str, Any], state: dict[str, Any]
) -> None:
    rows = _option_rows(config)
    correct_source = _text(config.get("correct_option_id"))
    correct_index = next((index for index, row in enumerate(rows) if row["id"] == correct_source), -1)
    declaration = _add(item, "qti-response-declaration", identifier="RESPONSE", cardinality="single", base_type="identifier")
    if correct_index >= 0:
        correct_id = f"OPT_{correct_index + 1}"
        _add_correct_response(declaration, [correct_id])
        _add_mapping(declaration, [(correct_id, _max_score(config))])
    _add_outcome(item)
    interaction = _add(body, "qti-choice-interaction", response_identifier="RESPONSE", max_choices="1", min_choices="1")
    for index, row in enumerate(rows):
        ET.SubElement(interaction, _qti("qti-simple-choice"), {"identifier": f"OPT_{index + 1}"}).text = row["text"]
    _add_template(item, MAP_RESPONSE)


def _add_matching(
    item: ET.Element, body: ET.Element, problem: dict[str, Any], config: dict[str, Any], state: dict[str, Any]
) -> None:
    left_rows = [
        {"id": _text(row.get("id")), "text": _text(row.get("text"), 1000)}
        for row in config.get("left_items", [])
        if isinstance(row, dict) and _text(row.get("id")) and _text(row.get("text"))
    ]
    right_rows = [
        {"id": _text(row.get("id")), "text": _text(row.get("text"), 1000)}
        for row in config.get("right_items", [])
        if isinstance(row, dict) and _text(row.get("id")) and _text(row.get("text"))
    ]
    left_id = {row["id"]: f"L{index + 1}" for index, row in enumerate(left_rows)}
    right_id = {row["id"]: f"R{index + 1}" for index, row in enumerate(right_rows)}
    pairs: list[tuple[str, str]] = []
    for pair in config.get("pairs", []):
        if not isinstance(pair, dict):
            continue
        left = left_id.get(_text(pair.get("left_id")))
        right = right_id.get(_text(pair.get("right_id")))
        if left and right and (left, right) not in pairs:
            pairs.append((left, right))

    points = config.get("points_per_pair", 1)
    if type(points) is not int or not 1 <= points <= 500:
        points = 1
    declaration = _add(
        item, "qti-response-declaration", identifier="RESPONSE", cardinality="multiple", base_type="directedPair"
    )
    _add_correct_response(declaration, [f"{left} {right}" for left, right in pairs])
    _add_mapping(declaration, [(f"{left} {right}", points) for left, right in pairs])
    _add_outcome(item)

    interaction = _add(body, "qti-match-interaction", response_identifier="RESPONSE",
                       shuffle="true", max_associations=str(len(pairs)))
    left_set = ET.SubElement(interaction, _qti("qti-simple-match-set"))
    for index, row in enumerate(left_rows):
        ET.SubElement(
            left_set, _qti("qti-simple-associable-choice"),
            {"identifier": f"L{index + 1}", "match-max": "1"},
        ).text = row["text"]
    right_set = ET.SubElement(interaction, _qti("qti-simple-match-set"))
    shuffled_right = list(enumerate(right_rows))
    random.Random(f"qti-right:{_text(problem.get('id')) or _text(problem.get('title'))}").shuffle(shuffled_right)
    for index, row in shuffled_right:
        ET.SubElement(
            right_set, _qti("qti-simple-associable-choice"),
            {"identifier": f"R{index + 1}", "match-max": str(max(1, len(pairs)))},
        ).text = row["text"]
    _add_template(item, MAP_RESPONSE)

    max_score = config.get("max_score")
    if type(max_score) is int and max_score != len(pairs) * points:
        _warning_once(
            state,
            f"연결형 배점 {max_score}점 중 연결 쌍 합계 {len(pairs) * points}점만 QTI 매핑에 반영했습니다.",
        )
    _warning_once(state, "연결형은 QTI match interaction과 쌍별 부분 점수 매핑으로 변환했습니다.")


def _add_ordering(
    item: ET.Element, body: ET.Element, problem: dict[str, Any], config: dict[str, Any], state: dict[str, Any]
) -> None:
    rows = [
        {"id": _text(row.get("id")), "text": _text(row.get("text"), 1000)}
        for row in config.get("items", [])
        if isinstance(row, dict) and _text(row.get("id")) and _text(row.get("text"))
    ]
    ids = [f"ORD_{index + 1}" for index in range(len(rows))]
    declaration = _add(item, "qti-response-declaration", identifier="RESPONSE", cardinality="ordered", base_type="identifier")
    _add_correct_response(declaration, ids)
    _add_outcome(item)

    interaction = _add(body, "qti-order-interaction", response_identifier="RESPONSE", shuffle="true")
    display = list(enumerate(rows))
    random.Random(f"qti-order:{_text(problem.get('id')) or _text(problem.get('title'))}").shuffle(display)
    if len(display) > 1 and [index for index, _ in display] == list(range(len(rows))):
        display[0], display[1] = display[1], display[0]
    for index, row in display:
        ET.SubElement(interaction, _qti("qti-simple-choice"), {"identifier": ids[index]}).text = row["text"]
    _add_exact_score_processing(item, _max_score(config))
    _warning_once(state, "배열형은 전체 순서가 정확히 일치할 때만 정답이 되도록 변환했습니다.")


def _add_short_answer(
    item: ET.Element, body: ET.Element, problem: dict[str, Any], config: dict[str, Any], state: dict[str, Any]
) -> None:
    canonical = _text(config.get("canonical_answer"), 200)
    max_score = _max_score(config)
    declaration = _add(item, "qti-response-declaration", identifier="RESPONSE", cardinality="single", base_type="string")
    _add_correct_response(declaration, [canonical])
    entries = [(canonical, max_score)]
    for answer in config.get("acceptable_answers", []) if isinstance(config.get("acceptable_answers"), list) else []:
        if _text(answer):
            entries.append((_text(answer), max_score))
    _add_mapping(declaration, entries)
    _add_outcome(item)

    _add(body, "qti-text-entry-interaction", response_identifier="RESPONSE")
    _add_template(item, MAP_RESPONSE)
    _warning_once(
        state,
        "단답형의 공백·대소문자·유니코드 정규화 규칙은 LMS마다 다를 수 있으므로 가져온 뒤 채점을 확인하세요.",
    )


def _normalize_blank_body(body: str, blanks: list[dict[str, Any]], state: dict[str, Any]) -> str:
    if BLANK_TOKEN_RE.search(body):
        return body
    matches = list(PAREN_BLANK_RE.finditer(body))
    if not matches:
        return body
    if len(matches) != len(blanks):
        _warning_once(state, "빈칸 괄호 수와 빈칸 설정 수가 달라 일부 빈칸을 본문에 배치하지 못했습니다.")
        return body
    pieces = []
    cursor = 0
    for match, blank in zip(matches, blanks):
        pieces.append(body[cursor:match.start()])
        pieces.append(f"[[blank:{_text(blank.get('id'))}]]")
        cursor = match.end()
    pieces.append(body[cursor:])
    return "".join(pieces)


def _add_fill_in_blank(
    item: ET.Element, body: ET.Element, problem: dict[str, Any], config: dict[str, Any], state: dict[str, Any]
) -> None:
    blanks = [row for row in config.get("blanks", []) if isinstance(row, dict)]
    specs = []
    seen = set()
    for index, row in enumerate(blanks):
        blank_id = _text(row.get("id")) or f"b{index + 1}"
        if blank_id in seen:
            _warning_once(state, f"중복 빈칸 ID({blank_id})는 첫 번째 항목만 내보냈습니다.")
            continue
        seen.add(blank_id)
        score = row.get("max_score", row.get("points", 1))
        if type(score) is not int or score < 0:
            score = 1
        specs.append({
            "id": blank_id,
            "response_id": f"BLANK_{len(specs) + 1}",
            "score": score,
            "canonical": _text(row.get("canonical_answer"), 200),
            "acceptable": [
                _text(value, 200)
                for value in (row.get("acceptable_answers", []) if isinstance(row.get("acceptable_answers"), list) else [])
                if _text(value)
            ],
        })

    for spec in specs:
        declaration = _add(
            item, "qti-response-declaration", identifier=spec["response_id"], cardinality="single", base_type="string"
        )
        _add_correct_response(declaration, [spec["canonical"]])
        _add_mapping(
            declaration,
            [(spec["canonical"], spec["score"])] + [(value, spec["score"]) for value in spec["acceptable"]],
        )
    _add_outcome(item)

    body_text = _normalize_blank_body(_text(problem.get("body")), specs, state)
    by_id = {spec["id"]: spec for spec in specs}
    used: set[str] = set()
    normalized = body_text.replace("\r\n", "\n").replace("\r", "\n")
    for paragraph in re.split(r"\n{2,}", normalized):
        if not paragraph.strip():
            continue
        node = ET.SubElement(body, _qti("p"))
        for part in re.split(r"(\[\[blank:[^\]]+\]\])", paragraph):
            token = BLANK_TOKEN_RE.fullmatch(part)
            if token:
                blank_id = token.group(1)
                spec = by_id.get(blank_id)
                if spec and blank_id not in used:
                    ET.SubElement(node, _qti("qti-text-entry-interaction"), {"response-identifier": spec["response_id"]})
                    used.add(blank_id)
                else:
                    _append_text(node, part)
                    _warning_once(state, f"본문의 빈칸 토큰({blank_id})을 한 번만 배치했습니다.")
                continue
            for index, line in enumerate(part.split("\n")):
                if index:
                    ET.SubElement(node, _qti("br"))
                _append_text(node, line)

    for spec in specs:
        if spec["id"] in used:
            continue
        paragraph = ET.SubElement(body, _qti("p"))
        paragraph.text = f"빈칸 {spec['response_id'].split('_')[-1]}: "
        ET.SubElement(paragraph, _qti("qti-text-entry-interaction"), {"response-identifier": spec["response_id"]})
        _warning_once(state, "본문에서 찾지 못한 빈칸은 문항 끝에 별도 입력란으로 배치했습니다.")

    processing = ET.SubElement(item, _qti("qti-response-processing"))
    setter = ET.SubElement(processing, _qti("qti-set-outcome-value"), {"identifier": "SCORE"})
    total = ET.SubElement(setter, _qti("qti-sum"))
    for spec in specs:
        ET.SubElement(total, _qti("qti-map-response"), {"identifier": spec["response_id"]})
    _warning_once(
        state,
        "빈칸형의 공백·대소문자 정규화는 LMS마다 다를 수 있습니다. 빈칸별 배점은 QTI 매핑 합계로 변환했습니다.",
    )


def _add_essay(
    item: ET.Element, body: ET.Element, problem: dict[str, Any], state: dict[str, Any]
) -> None:
    _add(item, "qti-response-declaration", identifier="RESPONSE", cardinality="single", base_type="string")
    _add_outcome(item)
    attrs = {"response-identifier": "RESPONSE"}
    char_limit = problem.get("char_limit")
    if type(char_limit) is int and 1 <= char_limit <= 50000:
        attrs["expected-length"] = str(char_limit)
    ET.SubElement(body, _qti("qti-extended-text-interaction"), attrs)
    _warning_once(state, "서술형은 자동 채점 규칙 없이 내보냈으며, 교사가 직접 채점해야 합니다.")


def _add_body_text(body: ET.Element, problem: dict[str, Any]) -> None:
    value = _text(problem.get("body"), 20000)
    if value:
        _add_paragraphs(body, value)
    else:
        _add_paragraphs(body, _text(problem.get("title"), 200) or "문항")


def _manifest(problem_id: str, item_filename: str, report_filename: str) -> bytes:
    root = ET.Element(
        _cp("manifest"),
        {
            "identifier": "TG_MANIFEST_" + hashlib.sha256(problem_id.encode("utf-8")).hexdigest()[:16],
            f"{{{XSI_NS}}}schemaLocation": f"{CP_NS} {CP_SCHEMA}",
        },
    )
    metadata = ET.SubElement(root, _cp("metadata"))
    ET.SubElement(metadata, _cp("schema")).text = "QTI Package"
    ET.SubElement(metadata, _cp("schemaversion")).text = "3.0.0"
    ET.SubElement(root, _cp("organizations"))
    resources = ET.SubElement(root, _cp("resources"))

    item_resource = ET.SubElement(
        resources, _cp("resource"),
        {"identifier": "TG_ITEM_1", "type": "imsqti_item_xmlv3p0", "href": item_filename},
    )
    ET.SubElement(item_resource, _cp("file"), {"href": item_filename})

    test_resource = ET.SubElement(
        resources, _cp("resource"),
        {"identifier": "TG_TEST", "type": "imsqti_test_xmlv3p0", "href": "assessment.xml"},
    )
    ET.SubElement(test_resource, _cp("file"), {"href": "assessment.xml"})
    ET.SubElement(test_resource, _cp("dependency"), {"identifierref": "TG_ITEM_1"})

    report_resource = ET.SubElement(
        resources, _cp("resource"),
        {"identifier": "TG_EXPORT_REPORT", "type": "webcontent", "href": report_filename},
    )
    ET.SubElement(report_resource, _cp("file"), {"href": report_filename})
    ET.indent(root, space="  ")
    return _serialize(root, CP_NS)


def _test(item_filename: str, title: str) -> bytes:
    root = ET.Element(
        _qti("qti-assessment-test"),
        {
            "identifier": "TG_TEST",
            "title": title or "문항",
            f"{{{XML_NS}}}lang": "ko",
            f"{{{XSI_NS}}}schemaLocation": f"{QTI_NS} {QTI_SCHEMA}",
        },
    )
    part = ET.SubElement(
        root, _qti("qti-test-part"),
        {"identifier": "TG_PART_1", "navigation-mode": "nonlinear", "submission-mode": "individual"},
    )
    section = ET.SubElement(
        part, _qti("qti-assessment-section"),
        {"identifier": "TG_SECTION_1", "title": "문항", "visible": "true"},
    )
    ET.SubElement(section, _qti("qti-assessment-item-ref"), {"identifier": "TG_ITEM_1", "href": item_filename})
    ET.indent(root, space="  ")
    return _serialize(root, QTI_NS)


def _serialize(root: ET.Element, namespace: str) -> bytes:
    # ElementTree forbids unqualified attributes when default_namespace is set,
    # so register explicit prefixes instead. Prefixes are namespace-equivalent.
    ET.register_namespace("qti", QTI_NS)
    ET.register_namespace("imscp", CP_NS)
    ET.register_namespace("xsi", XSI_NS)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def _zip_bytes(files: list[tuple[str, bytes]]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in files:
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o600 << 16
            archive.writestr(info, data)
    return buffer.getvalue()


def build_qti3_package(
    problem: dict[str, Any],
    rubrics: list[dict[str, Any]] | None = None,
    *,
    problem_id: str = "",
) -> dict[str, Any]:
    """Build a one-item QTI 3.0 package from a stored problem document.

    The return value contains the ZIP bytes plus a short, non-secret summary.
    It never includes the problem body, answer key, or student data in the
    summary.
    """
    if not isinstance(problem, dict):
        raise ValueError("problem must be an object")
    problem = dict(problem)
    rubrics = rubrics if isinstance(rubrics, list) else []
    identifier = _text(problem.get("id"), 128) or _text(problem_id, 128) or "problem"
    title = _text(problem.get("title"), 200) or "문항"

    source_type = _text(problem.get("question_type")) or "essay"
    if source_type not in QUESTION_TYPES:
        source_type = "essay"

    state: dict[str, Any] = {"warnings": []}
    warnings = state["warnings"]
    warnings.append(
        "QTI 3.0 형식 내보내기입니다. 실제 LMS 가져오기·실행·성적 전송은 검증되지 않았습니다."
    )
    warnings.append(
        "가져온 LMS에서 문항 유형, 정답, 배점, 한글 표시를 직접 확인하세요. "
        "첨부 파일·성취기준 연결·비계는 이 패키지에 포함하지 않았습니다."
    )
    effective_type = _valid_type(problem, source_type, state)
    if effective_type != source_type:
        _warning_once(state, f"원래 문항 유형({source_type})은 서술형으로 대체되었습니다.")

    item, body = _new_item(problem)
    _add_rubric_block(body, problem, rubrics, state)
    # fill_in_blank renders the body itself because blank tokens must become
    # qti-text-entry-interaction elements in place.
    if effective_type != "fill_in_blank":
        _add_body_text(body, problem)
    _warn_hint_loss(problem, state)

    if effective_type == "true_false":
        _add_true_false(item, body, problem, _config(problem), state)
    elif effective_type == "multiple_choice":
        _add_multiple_choice(item, body, problem, _config(problem), state)
    elif effective_type == "matching":
        _add_matching(item, body, problem, _config(problem), state)
    elif effective_type == "ordering":
        _add_ordering(item, body, problem, _config(problem), state)
    elif effective_type == "short_answer":
        _add_short_answer(item, body, problem, _config(problem), state)
    elif effective_type == "fill_in_blank":
        _add_fill_in_blank(item, body, problem, _config(problem), state)
    else:
        effective_type = "essay"
        _add_essay(item, body, problem, state)

    if effective_type == "essay" and not problem.get("model_answer") and not rubrics:
        _warning_once(state, "서술형 예시 답안과 평가 기준이 비어 있어 가져온 LMS에서 채점 기준을 다시 작성해야 합니다.")

    _finalize_item(item, body)
    item_bytes = _serialize(item, QTI_NS)
    test_bytes = _test("items/item-1.xml", title)
    manifest_bytes = _manifest(identifier, "items/item-1.xml", "export-report.json")
    report = {
        "format": "qti3",
        "format_version": "3.0.0",
        "generator": "ThinkGrow",
        "lms_import_verified": False,
        "source_question_type": source_type,
        "exported_question_type": effective_type,
        "item_count": 1,
        "warnings": warnings,
        "exported_at": datetime.now(timezone.utc).isoformat(),
    }
    report_bytes = json.dumps(report, ensure_ascii=False, indent=2).encode("utf-8")
    files = [
        ("imsmanifest.xml", manifest_bytes),
        ("assessment.xml", test_bytes),
        ("items/item-1.xml", item_bytes),
        ("export-report.json", report_bytes),
    ]
    data = _zip_bytes(files)
    safe_name = re.sub(r"[^A-Za-z0-9_-]+", "-", identifier).strip("-_") or "problem"
    return {
        "data": data,
        "filename": f"thinkgrow-qti3-{safe_name}.zip",
        "format": "QTI 3.0",
        "format_version": "3.0.0",
        "lms_import_verified": False,
        "warnings": warnings,
        "item_count": 1,
        "source_question_type": source_type,
        "exported_question_type": effective_type,
        "sha256": hashlib.sha256(data).hexdigest(),
    }
