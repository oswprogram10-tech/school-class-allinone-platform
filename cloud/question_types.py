"""Question types configuration, student sanitization, and server-side auto-grading.

Single editing source for question rules. The online service imports this module
directly and the local LAN server re-exports it from 서버/essay_questions.py.
Keep it free of storage, authentication and service imports so the LAN ZIP, the
Cloud Run image and the offline image can all ship it as a standalone file.

Supports:
- essay (default, legacy rubric-based)
- true_false (진위형)
- multiple_choice (선다형 - 단일 선택)
- matching (연결형)
- ordering (배열형)
- short_answer (단답형)
- fill_in_blank (괄호형 빈칸)
"""

from __future__ import annotations

import copy
import hashlib
import hmac
import re
import secrets
import unicodedata
from typing import Any

QUESTION_TYPES = (
    "essay",
    "true_false",
    "multiple_choice",
    "matching",
    "ordering",
    "short_answer",
    "fill_in_blank",
)


class QuestionValidationError(ValueError):
    pass


def normalize_text(text: str, case_sensitive: bool = False) -> str:
    """Conservative text normalization: NFKC, strip whitespace, collapse internal spaces."""
    if not isinstance(text, str):
        return ""
    normalized = unicodedata.normalize("NFKC", text).strip()
    if not case_sensitive:
        normalized = normalized.lower()
    return re.sub(r"\s+", " ", normalized)


def _validated_max_score(config: dict[str, Any]) -> int:
    """Reads and validates the common 1~1000 max_score (default 5)."""
    max_score = config.get("max_score", config.get("points", 5))
    if type(max_score) is not int or not 1 <= max_score <= 1000:
        raise QuestionValidationError("배점은 1~1000점 사이의 정수여야 합니다.")
    return max_score


def _validate_true_false_config(config: dict[str, Any], clean: dict[str, Any]) -> None:
    """Validates true_false config and fills clean."""
    if "correct_answer" not in config or not isinstance(config["correct_answer"], bool):
        raise QuestionValidationError("진위형 문항의 정답(참/거짓)을 선택해 주세요.")
    clean["correct_answer"] = bool(config["correct_answer"])
    clean["explanation"] = str(config.get("explanation", "")).strip()[:5000]
    max_score = _validated_max_score(config)
    clean["max_score"] = max_score


def _validate_multiple_choice_config(config: dict[str, Any], clean: dict[str, Any]) -> None:
    """Validates multiple_choice config and fills clean."""
    options = config.get("options")
    if not isinstance(options, list) or not 2 <= len(options) <= 6:
        raise QuestionValidationError("선다형 보기는 2~6개 사이여야 합니다.")
    clean_options = []
    opt_ids = set()
    for idx, opt in enumerate(options):
        if not isinstance(opt, dict):
            raise QuestionValidationError("보기 형식이 올바르지 않습니다.")
        oid = str(opt.get("id", f"opt_{idx + 1}")).strip()[:64]
        otext = str(opt.get("text", "")).strip()[:2000]
        if not oid or oid in opt_ids:
            raise QuestionValidationError("보기 ID가 중복되었거나 비어 있습니다.")
        if not otext:
            raise QuestionValidationError(f"{idx + 1}번 보기의 내용을 입력해 주세요.")
        opt_ids.add(oid)
        clean_options.append({"id": oid, "text": otext})
    clean["options"] = clean_options

    correct_id = str(config.get("correct_option_id", "")).strip()
    if not correct_id or correct_id not in opt_ids:
        raise QuestionValidationError("올바른 정답 보기를 지정해 주세요.")
    clean["correct_option_id"] = correct_id
    clean["explanation"] = str(config.get("explanation", "")).strip()[:5000]
    max_score = _validated_max_score(config)
    clean["max_score"] = max_score


def _validate_matching_config(config: dict[str, Any], clean: dict[str, Any]) -> None:
    """Validates matching config and fills clean."""
    # Support both structured left_items/right_items and editor pair rows {left_text, right_text}
    if ("left_items" not in config or "right_items" not in config) and isinstance(config.get("pairs"), list):
        raw_pairs = config.get("pairs", [])
        synth_left = []
        synth_right = []
        synth_pairs = []
        for i, p in enumerate(raw_pairs):
            if isinstance(p, dict):
                lid = str(p.get("left_id") or f"ml_{secrets.token_hex(4)}")
                rid = str(p.get("right_id") or f"mr_{secrets.token_hex(4)}")
                synth_left.append({"id": lid, "text": str(p.get("left_text", p.get("left", ""))).strip()})
                synth_right.append({"id": rid, "text": str(p.get("right_text", p.get("right", ""))).strip()})
                synth_pairs.append({"left_id": lid, "right_id": rid})
        config = {
            **config,
            "left_items": synth_left,
            "right_items": synth_right,
            "pairs": synth_pairs,
            "points_per_pair": config.get("points_per_pair", config.get("points", 2)),
        }

    left = copy.deepcopy(config.get("left_items"))
    right = copy.deepcopy(config.get("right_items"))
    pairs = copy.deepcopy(config.get("pairs"))
    if not isinstance(left, list) or not 2 <= len(left) <= 8:
        raise QuestionValidationError("연결형 왼쪽 항목은 2~8개 사이여야 합니다.")
    if not isinstance(right, list) or not 2 <= len(right) <= 8:
        raise QuestionValidationError("연결형 오른쪽 항목은 2~8개 사이여야 합니다.")

    # Anti-leak: Check if left and right item IDs reveal pairwise correlation (e.g. L1/R1, same digits, same suffix)
    correlates = False
    pair_dict = {str(p.get("left_id")): str(p.get("right_id")) for p in (pairs if isinstance(pairs, list) else []) if isinstance(p, dict)}
    for lid_raw, rid_raw in pair_dict.items():
        l_nums = re.findall(r"\d+", lid_raw)
        r_nums = re.findall(r"\d+", rid_raw)
        if (l_nums and r_nums and l_nums == r_nums) or (lid_raw.lower().replace("l", "r") == rid_raw.lower()):
            correlates = True
            break

    if correlates:
        l_map = {}
        r_map = {}
        for it in left:
            if isinstance(it, dict):
                old_lid = str(it.get("id", ""))
                new_lid = f"ml_{secrets.token_hex(4)}"
                l_map[old_lid] = new_lid
                it["id"] = new_lid
        for it in right:
            if isinstance(it, dict):
                old_rid = str(it.get("id", ""))
                new_rid = f"mr_{secrets.token_hex(4)}"
                r_map[old_rid] = new_rid
                it["id"] = new_rid
        for p in pairs:
            if isinstance(p, dict):
                if p.get("left_id") in l_map:
                    p["left_id"] = l_map[p["left_id"]]
                if p.get("right_id") in r_map:
                    p["right_id"] = r_map[p["right_id"]]

    clean_left, left_ids = [], set()
    for i, item in enumerate(left):
        lid = str(item.get("id", f"ml_{secrets.token_hex(4)}")).strip()[:64]
        ltext = str(item.get("text", "")).strip()[:1000]
        if not lid or lid in left_ids or not ltext:
            raise QuestionValidationError(f"왼쪽 {i + 1}번 항목의 내용 또는 ID를 확인해 주세요.")
        left_ids.add(lid)
        clean_left.append({"id": lid, "text": ltext})

    clean_right, right_ids = [], set()
    for i, item in enumerate(right):
        rid = str(item.get("id", f"mr_{secrets.token_hex(4)}")).strip()[:64]
        rtext = str(item.get("text", "")).strip()[:1000]
        if not rid or rid in right_ids or not rtext:
            raise QuestionValidationError(f"오른쪽 {i + 1}번 항목의 내용 또는 ID를 확인해 주세요.")
        right_ids.add(rid)
        clean_right.append({"id": rid, "text": rtext})

    if not isinstance(pairs, list) or len(pairs) < 2:
        raise QuestionValidationError("연결 정답 쌍을 2개 이상 설정해 주세요.")

    clean_pairs, mapped_left = [], set()
    for p in pairs:
        if not isinstance(p, dict):
            raise QuestionValidationError("정답 쌍 형식이 올바르지 않습니다.")
        lid = str(p.get("left_id", "")).strip()
        rid = str(p.get("right_id", "")).strip()
        if lid not in left_ids or rid not in right_ids or lid in mapped_left:
            raise QuestionValidationError("정답 쌍의 연결 대상이 올바르지 않거나 중복되었습니다.")
        mapped_left.add(lid)
        clean_pairs.append({"left_id": lid, "right_id": rid})

    pts = config.get("points_per_pair", config.get("points", 2))
    if type(pts) is not int or not 1 <= pts <= 500:
        raise QuestionValidationError("쌍당 배점은 1~500점 사이의 정수여야 합니다.")

    total_pair_points = len(clean_pairs) * pts
    raw_max = config.get("max_score")
    if raw_max is not None and type(raw_max) is int and raw_max < total_pair_points:
        raise QuestionValidationError(f"연결형 배점({raw_max}점)은 연결 쌍 점수 합계({total_pair_points}점)보다 작을 수 없습니다.")

    clean["left_items"] = clean_left
    clean["right_items"] = clean_right
    clean["pairs"] = clean_pairs
    clean["points_per_pair"] = pts
    clean["max_score"] = raw_max if (raw_max is not None and type(raw_max) is int and raw_max >= total_pair_points) else total_pair_points


def _validate_ordering_config(config: dict[str, Any], clean: dict[str, Any]) -> None:
    """Validates ordering config and fills clean."""
    items = config.get("items")
    if not isinstance(items, list) or not 2 <= len(items) <= 8:
        raise QuestionValidationError("배열형 항목은 2~8개 사이여야 합니다.")
    clean_items, item_ids = [], set()
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            raise QuestionValidationError("항목 형식이 올바르지 않습니다.")
        raw_id = str(item.get("id", "")).strip()
        # If ID is missing or reveals sequence (e.g. item_1, i1, seq_1, 1), generate opaque non-sequential ID
        if not raw_id or re.fullmatch(r"(?:item_?|i_?|seq_?)?\d+", raw_id, re.IGNORECASE):
            while True:
                iid = f"ord_{secrets.token_hex(4)}"
                if iid not in item_ids:
                    break
        else:
            iid = raw_id[:64]
            if iid in item_ids:
                raise QuestionValidationError(f"{i + 1}번 배열 항목의 ID가 중복되었습니다.")
        itext = str(item.get("text", "")).strip()[:1000]
        if not itext:
            raise QuestionValidationError(f"{i + 1}번 배열 항목의 내용을 입력해 주세요.")
        item_ids.add(iid)
        clean_items.append({"id": iid, "text": itext})

    clean["items"] = clean_items
    clean["scoring_mode"] = "exact"
    clean["explanation"] = str(config.get("explanation", "")).strip()[:5000]
    max_score = _validated_max_score(config)
    clean["max_score"] = max_score


def _validate_short_answer_config(config: dict[str, Any], clean: dict[str, Any]) -> None:
    """Validates short_answer config and fills clean."""
    case_sensitive = bool(config.get("case_sensitive", False))
    canonical = str(config.get("canonical_answer", "")).strip()[:200]
    if not canonical:
        raise QuestionValidationError("단답형 기준 정답을 입력해 주세요.")
    raw_acceptable = config.get("acceptable_answers", [])
    if not isinstance(raw_acceptable, list):
        raise QuestionValidationError("허용 답안 목록 형식이 올바르지 않습니다.")
    clean_acceptable = []
    seen = {normalize_text(canonical, case_sensitive=case_sensitive)}
    for a in raw_acceptable:
        text_a = str(a).strip()[:200]
        norm_a = normalize_text(text_a, case_sensitive=case_sensitive)
        if text_a and norm_a not in seen:
            seen.add(norm_a)
            clean_acceptable.append(text_a)

    clean["canonical_answer"] = canonical
    clean["acceptable_answers"] = clean_acceptable
    clean["case_sensitive"] = case_sensitive
    clean["explanation"] = str(config.get("explanation", "")).strip()[:5000]
    max_score = _validated_max_score(config)
    clean["max_score"] = max_score


def _validate_fill_in_blank_config(config: dict[str, Any], clean: dict[str, Any], body: str) -> None:
    """Validates fill_in_blank config and fills clean."""
    blanks = config.get("blanks")
    if not isinstance(blanks, list) or not 1 <= len(blanks) <= 10:
        raise QuestionValidationError("빈칸은 1~10개 사이로 설정해 주세요.")

    clean_blanks, blank_ids = [], set()
    total_score = 0
    for i, b in enumerate(blanks):
        if not isinstance(b, dict):
            raise QuestionValidationError("빈칸 설정 형식이 올바르지 않습니다.")
        bid = str(b.get("id", f"b{i + 1}")).strip()[:64]
        canonical = str(b.get("canonical_answer", "")).strip()[:200]
        if not bid or bid in blank_ids:
            raise QuestionValidationError("빈칸 ID가 중복되었거나 비어 있습니다.")
        if not canonical:
            raise QuestionValidationError(f"{i + 1}번 빈칸의 기준 정답을 입력해 주세요.")
        blank_ids.add(bid)

        b_score = b.get("max_score", b.get("points", 2))
        if type(b_score) is not int or not 1 <= b_score <= 500:
            raise QuestionValidationError(f"{i + 1}번 빈칸의 배점은 1~500점 사이여야 합니다.")
        total_score += b_score

        raw_acc = b.get("acceptable_answers", [])
        clean_acc = []
        seen = {normalize_text(canonical)}
        if isinstance(raw_acc, list):
            for a in raw_acc:
                ta = str(a).strip()[:200]
                na = normalize_text(ta)
                if ta and na not in seen:
                    seen.add(na)
                    clean_acc.append(ta)

        clean_blanks.append({
            "id": bid,
            "canonical_answer": canonical,
            "acceptable_answers": clean_acc,
            "max_score": b_score,
        })

    # Check that blanks exist in body as [[blank:id]] or as (      ) blanks
    missing_tokens = [f"[[blank:{b['id']}]]" for b in clean_blanks if f"[[blank:{b['id']}]]" not in body]
    if missing_tokens:
        paren_matches = list(re.finditer(r"\([ _\s]{2,}\)|（[ _\s]{2,}）|\(\s*\)", body))
        if len(paren_matches) < len(blank_ids):
            raise QuestionValidationError(f"문제 본문에 빈칸 토큰 '{missing_tokens[0]}' 또는 '(      )'가 포함되어야 합니다.")

    clean["blanks"] = clean_blanks
    clean["max_score"] = config.get("max_score", total_score)
    clean["explanation"] = str(config.get("explanation", "")).strip()[:5000]


def validate_question_config(question_type: str, config: dict[str, Any] | None, body: str = "") -> dict[str, Any]:
    """Validates question_config on problem authoring/saving. Raises QuestionValidationError if invalid."""
    if question_type not in QUESTION_TYPES:
        raise QuestionValidationError(f"지원하지 않는 문항 유형입니다: {question_type}")

    if question_type == "essay":
        return {}

    if not isinstance(config, dict):
        raise QuestionValidationError("문항 세부 설정(question_config)이 필요합니다.")

    clean: dict[str, Any] = {}

    # 1. 진위형 (true_false)
    if question_type == "true_false":
        _validate_true_false_config(config, clean)

    # 2. 선다형 (multiple_choice)
    elif question_type == "multiple_choice":
        _validate_multiple_choice_config(config, clean)

    # 3. 연결형 (matching)
    elif question_type == "matching":
        _validate_matching_config(config, clean)

    # 4. 배열형 (ordering)
    elif question_type == "ordering":
        _validate_ordering_config(config, clean)

    # 5. 단답형 (short_answer)
    elif question_type == "short_answer":
        _validate_short_answer_config(config, clean)

    # 6. 괄호형 빈칸 (fill_in_blank)
    elif question_type == "fill_in_blank":
        _validate_fill_in_blank_config(config, clean, body)

    return clean


def _stable_shuffle(items: list[Any], seed_key: str) -> list[Any]:
    """Deterministically shuffles items based on a hash of seed_key and item ID to prevent answer leaks."""
    def sort_key(item: Any) -> str:
        iid = item.get("id", str(item)) if isinstance(item, dict) else str(item)
        return hashlib.sha256(f"{seed_key}:{iid}".encode()).hexdigest()

    return sorted(items, key=sort_key)


def get_matching_student_id_maps(
    config: dict[str, Any],
    student_id: str = "",
    assignment_id: str = "",
    problem_id: str = "",
    id_secret: bytes | str | None = None,
) -> tuple[dict[str, str], dict[str, str], dict[str, str], dict[str, str]]:
    """Generates keyed, deterministic student-facing IDs for matching question items.

    Returns:
        (orig_to_sl, orig_to_sr, sl_to_orig, sr_to_orig)
    """
    if not isinstance(id_secret, (bytes, str)) or not id_secret:
        raise QuestionValidationError("연결형 문항의 보안 설정을 확인할 수 없습니다.")
    key_material = id_secret.encode("utf-8") if isinstance(id_secret, str) else id_secret
    key = hmac.new(key_material, b"thinkgrowing/matching-id-map/v1", hashlib.sha256).digest()
    seed = f"{assignment_id}:{student_id}:{problem_id}"

    def opaque_id(side: str, canonical_id: str) -> str:
        return hmac.new(key, f"{seed}:{side}:{canonical_id}".encode("utf-8"), hashlib.sha256).hexdigest()
    left_items = config.get("left_items", []) if isinstance(config, dict) else []
    right_items = config.get("right_items", []) if isinstance(config, dict) else []

    orig_to_sl: dict[str, str] = {}
    sl_to_orig: dict[str, str] = {}
    used_sl: set[str] = set()
    for item in left_items:
        if isinstance(item, dict) and "id" in item:
            oid = str(item["id"])
            h = opaque_id("left", oid)
            sl_id = f"sl_{h[:10]}"
            idx = 10
            while sl_id in used_sl and idx + 4 <= len(h):
                sl_id = f"sl_{h[:idx+4]}"
                idx += 4
            used_sl.add(sl_id)
            orig_to_sl[oid] = sl_id
            sl_to_orig[sl_id] = oid

    orig_to_sr: dict[str, str] = {}
    sr_to_orig: dict[str, str] = {}
    used_sr: set[str] = set()
    for item in right_items:
        if isinstance(item, dict) and "id" in item:
            oid = str(item["id"])
            h = opaque_id("right", oid)
            sr_id = f"sr_{h[:10]}"
            idx = 10
            while sr_id in used_sr and idx + 4 <= len(h):
                sr_id = f"sr_{h[:idx+4]}"
                idx += 4
            used_sr.add(sr_id)
            orig_to_sr[oid] = sr_id
            sr_to_orig[sr_id] = oid

    return orig_to_sl, orig_to_sr, sl_to_orig, sr_to_orig


def canonicalize_matching_pairs(
    pairs: list[dict[str, Any]] | None,
    config: dict[str, Any],
    student_id: str = "",
    assignment_id: str = "",
    problem_id: str = "",
    allow_canonical_ids: bool = False,
    id_secret: bytes | str | None = None,
) -> list[dict[str, str]]:
    """Maps student-facing IDs back to canonical IDs; canonical input is opt-in for trusted callers."""
    if pairs is None:
        return []
    if not isinstance(pairs, list):
        raise QuestionValidationError("연결형 답안의 연결 목록 형식이 올바르지 않습니다.")
    _, _, sl_to_orig, sr_to_orig = get_matching_student_id_maps(
        config, student_id=student_id, assignment_id=assignment_id, problem_id=problem_id,
        id_secret=id_secret,
    )
    canonical_left_ids = {
        str(item["id"]) for item in config.get("left_items", [])
        if isinstance(item, dict) and "id" in item
    }
    canonical_right_ids = {
        str(item["id"]) for item in config.get("right_items", [])
        if isinstance(item, dict) and "id" in item
    }
    for pair in config.get("pairs", []):
        if isinstance(pair, dict):
            if "left_id" in pair:
                canonical_left_ids.add(str(pair["left_id"]))
            if "right_id" in pair:
                canonical_right_ids.add(str(pair["right_id"]))
    result = []
    for p in pairs:
        if not isinstance(p, dict) or "left_id" not in p or "right_id" not in p:
            raise QuestionValidationError("연결형 답안의 연결 항목 형식이 올바르지 않습니다.")
        lid = str(p["left_id"])
        rid = str(p["right_id"])
        canonical_lid = sl_to_orig.get(lid)
        canonical_rid = sr_to_orig.get(rid)
        if canonical_lid is None and allow_canonical_ids and lid in canonical_left_ids:
            canonical_lid = lid
        if canonical_rid is None and allow_canonical_ids and rid in canonical_right_ids:
            canonical_rid = rid
        if canonical_lid is None or canonical_rid is None:
            raise QuestionValidationError("연결형 답안에 현재 문항에 없는 항목이 포함되어 있습니다.")
        result.append({"left_id": canonical_lid, "right_id": canonical_rid})
    return result


def project_matching_pairs_for_student(
    pairs: list[dict[str, Any]] | None,
    config: dict[str, Any],
    student_id: str = "",
    assignment_id: str = "",
    problem_id: str = "",
    id_secret: bytes | str | None = None,
) -> list[dict[str, str]]:
    """Projects canonical matching pair IDs back to student-facing IDs (sl_*, sr_*) for draft loading."""
    if not isinstance(pairs, list):
        return []
    orig_to_sl, orig_to_sr, _, _ = get_matching_student_id_maps(
        config, student_id=student_id, assignment_id=assignment_id, problem_id=problem_id,
        id_secret=id_secret,
    )
    result = []
    for p in pairs:
        if isinstance(p, dict) and "left_id" in p and "right_id" in p:
            lid = str(p["left_id"])
            rid = str(p["right_id"])
            result.append({
                "left_id": orig_to_sl.get(lid, lid),
                "right_id": orig_to_sr.get(rid, rid),
            })
    return result


def sanitize_question_for_student(problem: dict[str, Any], student_id: str = "", assignment_id: str = "",
                                  matching_id_secret: bytes | str | None = None) -> dict[str, Any]:
    """Strips answer keys, private explanations, and shuffles display options/pairs for student projection."""
    result = copy.deepcopy(problem)
    q_type = result.get("question_type", "essay")
    config = result.get("question_config")

    if q_type == "essay" or not config or not isinstance(config, dict):
        result["question_type"] = "essay"
        result.pop("question_config", None)
        return result

    problem_id = str(result.get("id", ""))
    seed = f"{assignment_id}:{student_id}:{problem_id}"
    safe_config: dict[str, Any] = {"max_score": config.get("max_score", 0)}

    if q_type == "true_false":
        # Strip correct_answer and explanation
        pass

    elif q_type == "multiple_choice":
        # Shuffle options so order does not reflect index; strip correct_option_id
        opts = copy.deepcopy(config.get("options", []))
        safe_config["options"] = _stable_shuffle(opts, seed)

    elif q_type == "matching":
        # Generate opaque non-correlating student IDs and shuffle independently
        orig_to_sl, orig_to_sr, _, _ = get_matching_student_id_maps(
            config, student_id=student_id, assignment_id=assignment_id, problem_id=problem_id,
            id_secret=matching_id_secret,
        )
        lefts = []
        for it in config.get("left_items", []):
            if isinstance(it, dict):
                c_it = copy.deepcopy(it)
                c_it["id"] = orig_to_sl.get(str(it.get("id")), str(it.get("id")))
                lefts.append(c_it)
        rights = []
        for it in config.get("right_items", []):
            if isinstance(it, dict):
                c_it = copy.deepcopy(it)
                c_it["id"] = orig_to_sr.get(str(it.get("id")), str(it.get("id")))
                rights.append(c_it)

        safe_config["left_items"] = _stable_shuffle(lefts, f"{seed}:left")
        safe_config["right_items"] = _stable_shuffle(rights, f"{seed}:right")
        safe_config["points_per_pair"] = config.get("points_per_pair", 1)

    elif q_type == "ordering":
        # Shuffle items so they are NOT in the correct sequence!
        items = copy.deepcopy(config.get("items", []))
        shuffled = _stable_shuffle(items, seed)
        # Verify it does not accidentally match correct order
        orig_ids = [it["id"] for it in items]
        shuffled_ids = [it["id"] for it in shuffled]
        if orig_ids == shuffled_ids and len(shuffled) > 1:
            shuffled[0], shuffled[1] = shuffled[1], shuffled[0]
        safe_config["items"] = shuffled
        safe_config["scoring_mode"] = config.get("scoring_mode", "exact")

    elif q_type == "short_answer":
        safe_config["case_sensitive"] = bool(config.get("case_sensitive", False))

    elif q_type == "fill_in_blank":
        # Strip canonical_answer and acceptable_answers from all blanks
        safe_blanks = []
        for b in config.get("blanks", []):
            safe_blanks.append({"id": b["id"], "max_score": b.get("max_score", 0)})
        safe_config["blanks"] = safe_blanks

    result["question_type"] = q_type
    result["question_config"] = safe_config
    return result


def _grade_true_false(question_config: dict[str, Any], ans: dict[str, Any], body: str, max_score: int) -> dict[str, Any]:
    """Auto-grades a true_false answer."""
    correct = bool(question_config.get("correct_answer"))
    student_val = ans.get("selected")
    if student_val is None:
        norm_b = normalize_text(body)
        if norm_b in {"참", "o", "true", "1"}:
            student_val = True
        elif norm_b in {"거짓", "x", "false", "0"}:
            student_val = False

    is_correct = (student_val is not None and student_val == correct)
    score = max_score if is_correct else 0
    details = {
        "question_type": "true_false",
        "is_correct": is_correct,
        "student_answer": student_val,
        "correct_answer": correct,
    }
    feedback = f"자동 채점 결과: {'정답입니다.' if is_correct else '오답입니다.'} ({score}/{max_score}점)"
    return {
        "score": score,
        "max_score": max_score,
        "is_correct": is_correct,
        "review_needed": False,
        "details": details,
        "feedback": feedback,
    }


def _grade_multiple_choice(question_config: dict[str, Any], ans: dict[str, Any], body: str, max_score: int) -> dict[str, Any]:
    """Auto-grades a multiple_choice answer."""
    correct_id = str(question_config.get("correct_option_id", ""))
    student_id_val = str(ans.get("selected_option_id", "")).strip()
    if not student_id_val and body.strip():
        student_id_val = body.strip()

    is_correct = bool(student_id_val and student_id_val == correct_id)
    score = max_score if is_correct else 0
    details = {
        "question_type": "multiple_choice",
        "is_correct": is_correct,
        "selected_option_id": student_id_val,
        "correct_option_id": correct_id,
    }
    feedback = f"자동 채점 결과: {'정답입니다.' if is_correct else '오답입니다.'} ({score}/{max_score}점)"
    return {
        "score": score,
        "max_score": max_score,
        "is_correct": is_correct,
        "review_needed": False,
        "details": details,
        "feedback": feedback,
    }


def _grade_matching(question_config: dict[str, Any], ans: dict[str, Any], max_score: int, student_id: str,
    assignment_id: str, problem_id: str, allow_canonical_matching_ids: bool,
    matching_id_secret: bytes | str | None) -> dict[str, Any]:
    """Auto-grades a matching answer."""
    correct_pairs = {p["left_id"]: p["right_id"] for p in question_config.get("pairs", [])}
    student_pairs_raw = ans.get("pairs", [])
    if isinstance(student_pairs_raw, list):
        student_pairs_raw = canonicalize_matching_pairs(
            student_pairs_raw,
            question_config,
            student_id=student_id,
            assignment_id=assignment_id,
            problem_id=problem_id,
            allow_canonical_ids=allow_canonical_matching_ids,
            id_secret=matching_id_secret,
        )
    student_pairs = {}
    if isinstance(student_pairs_raw, list):
        for p in student_pairs_raw:
            if isinstance(p, dict) and "left_id" in p and "right_id" in p:
                student_pairs[p["left_id"]] = p["right_id"]

    points_per_pair = int(question_config.get("points_per_pair", 1))
    matched = 0
    pair_results = {}
    for lid, expected_rid in correct_pairs.items():
        got_rid = student_pairs.get(lid)
        ok = (got_rid == expected_rid)
        if ok:
            matched += 1
        pair_results[lid] = {"expected": expected_rid, "actual": got_rid, "correct": ok}

    total_pairs = len(correct_pairs)
    score = min(matched * points_per_pair, max_score)
    is_correct = (matched == total_pairs)
    details = {
        "question_type": "matching",
        "is_correct": is_correct,
        "matched_count": matched,
        "total_pairs": total_pairs,
        "pair_results": pair_results,
    }
    feedback = f"자동 채점 결과: {matched}/{total_pairs}개 일치 ({score}/{max_score}점)"
    return {
        "score": score,
        "max_score": max_score,
        "is_correct": is_correct,
        "review_needed": False,
        "details": details,
        "feedback": feedback,
    }


def _grade_ordering(question_config: dict[str, Any], ans: dict[str, Any], max_score: int) -> dict[str, Any]:
    """Auto-grades an ordering answer."""
    expected_ids = [it["id"] for it in question_config.get("items", [])]
    student_ids = ans.get("ordered_ids", [])
    if not isinstance(student_ids, list):
        student_ids = []

    is_correct = (student_ids == expected_ids)
    score = max_score if is_correct else 0
    details = {
        "question_type": "ordering",
        "is_correct": is_correct,
        "student_order": student_ids,
        "expected_order": expected_ids,
    }
    feedback = f"자동 채점 결과: {'순서가 일치합니다.' if is_correct else '순서가 일치하지 않습니다.'} ({score}/{max_score}점)"
    return {
        "score": score,
        "max_score": max_score,
        "is_correct": is_correct,
        "review_needed": False,
        "details": details,
        "feedback": feedback,
    }


def _grade_short_answer(question_config: dict[str, Any], ans: dict[str, Any], body: str, max_score: int) -> dict[str, Any]:
    """Auto-grades a short_answer answer."""
    case_sensitive = bool(question_config.get("case_sensitive", False))
    canonical = question_config.get("canonical_answer", "")
    acceptables = [canonical] + list(question_config.get("acceptable_answers", []))
    acceptable_set = {normalize_text(a, case_sensitive=case_sensitive) for a in acceptables if str(a).strip()}

    raw_student = str(ans.get("text") or body).strip()
    norm_student = normalize_text(raw_student, case_sensitive=case_sensitive)

    is_correct = (norm_student in acceptable_set) if norm_student else False
    score = max_score if is_correct else 0
    review_needed = not is_correct  # Flagged for teacher review on non-match

    details = {
        "question_type": "short_answer",
        "is_correct": is_correct,
        "student_answer": raw_student,
        "canonical_answer": canonical,
        "review_needed": review_needed,
    }
    feedback = (
        f"자동 채점: 일치 확인 ({score}/{max_score}점)"
        if is_correct
        else f"자동 채점: 기준 답안 불일치 (교사 확인 대기, 현재 {score}/{max_score}점)"
    )
    return {
        "score": score,
        "max_score": max_score,
        "is_correct": is_correct,
        "review_needed": review_needed,
        "details": details,
        "feedback": feedback,
    }


def _grade_fill_in_blank(question_config: dict[str, Any], ans: dict[str, Any], max_score: int) -> dict[str, Any]:
    """Auto-grades a fill_in_blank answer."""
    blanks = question_config.get("blanks", [])
    student_blanks = ans.get("blanks", {})
    if not isinstance(student_blanks, dict):
        student_blanks = {}

    total_score = 0
    blank_results = {}
    all_correct = True

    for b in blanks:
        bid = b["id"]
        b_score = int(b.get("max_score", 1))
        acceptables = [b["canonical_answer"]] + list(b.get("acceptable_answers", []))
        acc_set = {normalize_text(a) for a in acceptables if str(a).strip()}

        raw_val = str(student_blanks.get(bid, "")).strip()
        norm_val = normalize_text(raw_val)
        matched = (norm_val in acc_set) if norm_val else False

        b_awarded = b_score if matched else 0
        total_score += b_awarded
        if not matched:
            all_correct = False

        blank_results[bid] = {
            "expected": b["canonical_answer"],
            "student": raw_val,
            "matched": matched,
            "awarded": b_awarded,
            "max": b_score,
        }

    details = {
        "question_type": "fill_in_blank",
        "is_correct": all_correct,
        "total_score": total_score,
        "blank_results": blank_results,
    }
    feedback = f"자동 채점 결과: 빈칸 채점 {total_score}/{max_score}점"
    return {
        "score": total_score,
        "max_score": max_score,
        "is_correct": all_correct,
        "review_needed": not all_correct,
        "details": details,
        "feedback": feedback,
    }


def auto_grade_answer(
    question_type: str,
    question_config: dict[str, Any],
    structured_answer: dict[str, Any] | None,
    body: str = "",
    student_id: str = "",
    assignment_id: str = "",
    problem_id: str = "",
    allow_canonical_matching_ids: bool = False,
    matching_id_secret: bytes | str | None = None,
) -> dict[str, Any]:
    """Server-side auto grading. Returns score, max_score, is_correct, review_needed, and details."""
    if question_type == "essay" or not question_config:
        return {
            "score": 0,
            "max_score": 0,
            "is_correct": False,
            "review_needed": True,
            "details": {},
            "feedback": "",
        }

    ans = structured_answer if isinstance(structured_answer, dict) else {}
    max_score = int(question_config.get("max_score", 0))

    # 1. 진위형
    if question_type == "true_false":
        return _grade_true_false(question_config, ans, body, max_score)

    # 2. 선다형
    elif question_type == "multiple_choice":
        return _grade_multiple_choice(question_config, ans, body, max_score)

    # 3. 연결형
    elif question_type == "matching":
        return _grade_matching(question_config, ans, max_score, student_id, assignment_id, problem_id,
            allow_canonical_matching_ids, matching_id_secret)

    # 4. 배열형
    elif question_type == "ordering":
        return _grade_ordering(question_config, ans, max_score)

    # 5. 단답형
    elif question_type == "short_answer":
        return _grade_short_answer(question_config, ans, body, max_score)

    # 6. 괄호형 빈칸
    elif question_type == "fill_in_blank":
        return _grade_fill_in_blank(question_config, ans, max_score)

    return {"score": 0, "max_score": max_score, "is_correct": False, "review_needed": False, "details": {}, "feedback": ""}


def format_answer_body(question_type: str, config: dict[str, Any], structured_answer: dict[str, Any] | None = None,
                       matching_id_secret: bytes | str | None = None) -> str:
    """Builds a human-readable text representation of a structured answer for legacy body compatibility."""
    if isinstance(config, dict) and any(k in config for k in ("selected", "selected_option_id", "pairs", "ordered_ids", "text")) and (structured_answer is None or any(k in structured_answer for k in ("options", "left_items", "blanks", "items"))):
        config, structured_answer = structured_answer or {}, config
    if not structured_answer or not isinstance(structured_answer, dict):
        return ""

    if question_type == "true_false":
        sel = structured_answer.get("selected")
        return "참 (True)" if sel is True else "거짓 (False)" if sel is False else ""

    elif question_type == "multiple_choice":
        sel_id = structured_answer.get("selected_option_id")
        for opt in config.get("options", []):
            if opt["id"] == sel_id:
                return f"{opt['text']}"
        return str(sel_id or "")

    elif question_type == "matching":
        lines = []
        l_map = {item["id"]: item["text"] for item in config.get("left_items", [])}
        r_map = {item["id"]: item["text"] for item in config.get("right_items", [])}
        raw_pairs = structured_answer.get("pairs", [])
        if isinstance(raw_pairs, list):
            raw_pairs = canonicalize_matching_pairs(raw_pairs, config, allow_canonical_ids=True,
                                                   id_secret=matching_id_secret)
            for p in raw_pairs:
                if isinstance(p, dict):
                    lt = l_map.get(p.get("left_id"), p.get("left_id"))
                    rt = r_map.get(p.get("right_id"), p.get("right_id"))
                    lines.append(f"{lt} ➔ {rt}")
        return "\n".join(lines)

    elif question_type == "ordering":
        it_map = {item["id"]: item["text"] for item in config.get("items", [])}
        parts = [it_map.get(iid, iid) for iid in structured_answer.get("ordered_ids", [])]
        return " ➔ ".join(parts)

    elif question_type == "short_answer":
        return str(structured_answer.get("text", "")).strip()

    elif question_type == "fill_in_blank":
        parts = []
        b_dict = structured_answer.get("blanks", {})
        for bid, val in b_dict.items():
            parts.append(f"({bid}: {val})")
        return ", ".join(parts)

    return ""
