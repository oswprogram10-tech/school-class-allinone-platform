"""Pure response analysis for learning statistics.

Moved unchanged from LearningExtensionsService (W3). These functions read only
the stored problem snapshot and the latest submitted structured answers passed
in; they never touch storage, sessions, classes or the network, and never expose
essay text or student names beyond what the caller supplies. The service keeps
same-named methods that delegate here, and since W4 so does the local server
(서버/essay_features.py), which ships this file in the school package.
"""
import json

try:
    from .question_types import normalize_text
except ImportError:  # pragma: no cover - flat import inside the offline image
    from question_types import normalize_text


def question_config(problem):
    config = problem.get("question_config") or {}
    if isinstance(config, str):
        try:
            config = json.loads(config)
        except Exception:
            config = {}
    return config if isinstance(config, dict) else {}


def choice_options(problem):
    """Return only stored choice metadata; never invent options or an answer key."""
    q_type = problem.get("question_type", "essay") or "essay"
    config = question_config(problem)
    if q_type == "multiple_choice":
        correct_id = config.get("correct_option_id")
        correct_id = correct_id if isinstance(correct_id, str) and correct_id.strip() else ""
        options, seen = [], set()
        raw_options = config.get("options")
        for item in raw_options if isinstance(raw_options, list) else []:
            if not isinstance(item, dict):
                continue
            option_id = item.get("id")
            text = item.get("text")
            if not isinstance(option_id, str) or not option_id.strip() or option_id in seen:
                continue
            if not isinstance(text, str) or not text.strip():
                continue
            seen.add(option_id)
            options.append({
                "id": option_id,
                "text": text,
                "correct": option_id == correct_id if correct_id else None,
            })
        if len(options) < 2:
            return q_type, options, "저장된 선택지 정보가 부족해 분포를 만들지 않습니다."
        return q_type, options, ""
    if q_type == "true_false":
        correct = config.get("correct_answer")
        known = isinstance(correct, bool)
        return q_type, [
            {"id": "true", "text": "참", "correct": (correct is True) if known else None},
            {"id": "false", "text": "거짓", "correct": (correct is False) if known else None},
        ], ""
    if q_type == "matching":
        left = config.get("left_items")
        right = config.get("right_items")
        pairs = config.get("pairs")
        if (not isinstance(left, list) or len(left) < 2 or not isinstance(right, list)
                or len(right) < 2 or not isinstance(pairs, list) or len(pairs) < 2):
            return q_type, [], "연결형 문항의 저장된 항목·정답 쌍이 부족해 집계하지 않습니다."
        return q_type, [], ""
    if q_type == "ordering":
        items = config.get("items")
        if not isinstance(items, list) or len(items) < 2:
            return q_type, [], "배열형 문항의 저장된 항목이 부족해 집계하지 않습니다."
        return q_type, [], ""
    if q_type == "short_answer":
        if not str(config.get("canonical_answer") or "").strip():
            return q_type, [], "단답형 기준 답안이 저장되지 않아 집계하지 않습니다."
        return q_type, [], ""
    if q_type == "fill_in_blank":
        blanks = config.get("blanks")
        if not isinstance(blanks, list) or not blanks:
            return q_type, [], "빈칸형 문항의 저장된 빈칸 정보가 없어 집계하지 않습니다."
        return q_type, [], ""
    if q_type == "essay":
        return q_type, [], ""
    return q_type, [], "이 문항 유형은 응답 분포를 제공하지 않습니다."


def choice_selection(q_type, options, structured_answer):
    """Map one submitted structured answer to a stored option or a non-response."""
    if isinstance(structured_answer, str):
        try:
            structured_answer = json.loads(structured_answer or "{}")
        except Exception:
            structured_answer = {}
    if not isinstance(structured_answer, dict):
        structured_answer = {}
    option_ids = {option["id"] for option in options}
    if q_type == "multiple_choice":
        selected = structured_answer.get("selected_option_id")
        if not isinstance(selected, str) or not selected.strip():
            return None, "non_response"
        selected = selected.strip()
        return (selected, "selected") if selected in option_ids else (None, "unrecognized")
    if q_type == "true_false":
        selected = structured_answer.get("selected")
        if not isinstance(selected, bool):
            return None, "non_response"
        return ("true" if selected else "false", "selected")
    return None, "non_response"


def response_snapshot(problem, structured_answer, body=""):
    """Keep only what is needed to summarize one latest submitted response.

    No answer text is stored for essay responses, and every other value is
    the stored structured answer (already canonicalized on save).
    """
    q_type = problem.get("question_type", "essay") or "essay"
    config = question_config(problem)
    if isinstance(structured_answer, str):
        try:
            structured_answer = json.loads(structured_answer or "{}")
        except Exception:
            structured_answer = {}
    if not isinstance(structured_answer, dict):
        structured_answer = {}
    if q_type in ("multiple_choice", "true_false"):
        _q, options, _reason = choice_options(problem)
        choice_id, state = choice_selection(q_type, options, structured_answer)
        return {"state": state, "choice_id": choice_id}
    if q_type == "matching":
        raw_pairs = structured_answer.get("pairs")
        if not isinstance(raw_pairs, list) or not raw_pairs:
            return {"state": "non_response"}
        valid_left = {str(item.get("id")) for item in config.get("left_items", [])
                      if isinstance(item, dict) and item.get("id")}
        valid_right = {str(item.get("id")) for item in config.get("right_items", [])
                       if isinstance(item, dict) and item.get("id")}
        pairs, seen = [], set()
        for pair in raw_pairs:
            if not isinstance(pair, dict):
                return {"state": "unrecognized"}
            lid, rid = pair.get("left_id"), pair.get("right_id")
            if not isinstance(lid, str) or not isinstance(rid, str):
                return {"state": "unrecognized"}
            if lid not in valid_left or rid not in valid_right:
                return {"state": "unrecognized"}
            if lid in seen:
                continue
            seen.add(lid)
            pairs.append({"left_id": lid, "right_id": rid})
        return {"state": "responded", "pairs": pairs} if pairs else {"state": "non_response"}
    if q_type == "ordering":
        ordered = structured_answer.get("ordered_ids")
        if not isinstance(ordered, list) or not ordered:
            return {"state": "non_response"}
        valid = [str(item.get("id")) for item in config.get("items", [])
                 if isinstance(item, dict) and item.get("id")]
        ids = [value for value in ordered if isinstance(value, str)]
        if not ids:
            return {"state": "non_response"}
        if any(value not in valid for value in ids) or len(set(ids)) != len(ids):
            return {"state": "unrecognized"}
        return {"state": "responded", "ordered_ids": ids}
    if q_type == "short_answer":
        text = str(structured_answer.get("text") or "").strip()
        if not text:
            text = str(body or "").strip()
        return {"state": "responded", "text": text[:500]} if text else {"state": "non_response"}
    if q_type == "fill_in_blank":
        supplied = structured_answer.get("blanks")
        if not isinstance(supplied, dict):
            return {"state": "non_response"}
        valid = {str(blank.get("id")) for blank in config.get("blanks", [])
                 if isinstance(blank, dict) and blank.get("id")}
        values = {}
        for blank_id, value in supplied.items():
            if blank_id in valid and isinstance(value, str) and value.strip():
                values[blank_id] = value.strip()[:500]
        return {"state": "responded", "blanks": values} if values else {"state": "non_response"}
    if q_type == "essay":
        text = str(body or "").strip() or str(structured_answer.get("text") or "").strip()
        return {"state": "responded"} if text else {"state": "non_response"}
    return {"state": "non_response"}


def _choice_summary_choice(summary, options, active):
    """Fills the choice-specific part of the choice summary."""
    counts = {option["id"]: 0 for option in options}
    records = []
    for student_id, item in active.items():
        if item.get("state") == "selected":
            counts[item["choice_id"]] += 1
            summary["response_count"] += 1
            if item.get("graded"):
                summary["graded_count"] += 1
                if item.get("published"):
                    summary["published_count"] += 1
            else:
                summary["ungraded_count"] += 1
            records.append({
                "student_id": student_id,
                "student": item["student"],
                "choice_id": item["choice_id"],
                "at": item["at"],
                "version": item["version"],
            })
        elif item.get("state") == "unrecognized":
            summary["unrecognized_count"] += 1
        else:
            summary["non_response_count"] += 1
    total = sum(counts.values())
    summary["response_count"] = total
    summary["options"] = [{
        **option,
        "selected_count": counts[option["id"]],
        "share": (counts[option["id"]] / total) if total else 0,
    } for option in options]
    records.sort(key=lambda row: (str(row["student"]), row["student_id"]))
    summary["records"] = records


def _choice_summary_matching(summary, config, responded):
    """Fills the matching-specific part of the choice summary."""
    left_items = [item for item in config.get("left_items", [])
                  if isinstance(item, dict) and isinstance(item.get("id"), str)]
    right_items = [item for item in config.get("right_items", [])
                   if isinstance(item, dict) and isinstance(item.get("id"), str)]
    left_text = {item["id"]: str(item.get("text") or item["id"]) for item in left_items}
    right_text = {item["id"]: str(item.get("text") or item["id"]) for item in right_items}
    expected = {pair["left_id"]: pair["right_id"] for pair in config.get("pairs", [])
                if isinstance(pair, dict) and pair.get("left_id") and pair.get("right_id")}
    per_left = {lid: {"counts": {}, "answered": 0, "correct": 0} for lid in left_text}
    exact = 0
    for item in responded.values():
        pairs = {pair["left_id"]: pair["right_id"] for pair in item.get("pairs", [])
                 if isinstance(pair, dict)}
        all_ok = bool(expected) and len(pairs) == len(left_text)
        for lid in left_text:
            rid = pairs.get(lid)
            if not isinstance(rid, str):
                all_ok = False
                continue
            per_left[lid]["answered"] += 1
            per_left[lid]["counts"][rid] = per_left[lid]["counts"].get(rid, 0) + 1
            if expected.get(lid) == rid:
                per_left[lid]["correct"] += 1
            else:
                all_ok = False
        if all_ok:
            exact += 1
    matching = []
    for lid, text in left_text.items():
        answered = per_left[lid]["answered"]
        choices = [{
            "right_id": rid,
            "text": right_text.get(rid, rid),
            "count": count,
            "share": (count / answered) if answered else 0,
            "correct": (expected.get(lid) == rid) if lid in expected else None,
        } for rid, count in sorted(per_left[lid]["counts"].items(),
                                   key=lambda pair: (-pair[1], right_text.get(pair[0], pair[0])))]
        matching.append({
            "left_id": lid,
            "left_text": text,
            "answered_count": answered,
            "correct_count": per_left[lid]["correct"] if lid in expected else None,
            "choices": choices,
        })
    summary["matching"] = matching
    summary["exact_match_count"] = exact
    summary["key_available"] = bool(expected)


def _choice_summary_ordering(summary, config, responded):
    """Fills the ordering-specific part of the choice summary."""
    items = [item for item in config.get("items", [])
             if isinstance(item, dict) and isinstance(item.get("id"), str)]
    item_text = {item["id"]: str(item.get("text") or item["id"]) for item in items}
    expected = [item["id"] for item in items]
    sequences = {}
    positions = [{} for _ in expected]
    exact = 0
    for item in responded.values():
        ids = tuple(item.get("ordered_ids") or [])
        if not ids:
            continue
        sequences[ids] = sequences.get(ids, 0) + 1
        for index, item_id in enumerate(ids):
            if index < len(positions) and item_id in item_text:
                positions[index][item_id] = positions[index].get(item_id, 0) + 1
        if list(ids) == expected:
            exact += 1
    total = sum(sequences.values())
    rows = [{
        "ids": list(ids),
        "texts": [item_text.get(item_id, item_id) for item_id in ids],
        "count": count,
        "share": (count / total) if total else 0,
        "correct": list(ids) == expected if expected else None,
    } for ids, count in sequences.items()]
    rows.sort(key=lambda row: (-row["count"], [str(value) for value in row["ids"]]))
    summary["sequences"] = rows
    summary["correct_sequence"] = [{"id": item_id, "text": item_text[item_id]} for item_id in expected]
    summary["position_rows"] = [{
        "position": index + 1,
        "choices": [{
            "item_id": item_id,
            "text": item_text[item_id],
            "count": count,
            "share": (count / total) if total else 0,
        } for item_id, count in sorted(values.items(),
                                       key=lambda pair: (-pair[1], item_text.get(pair[0], pair[0])))]
    } for index, values in enumerate(positions)]
    summary["exact_match_count"] = exact
    summary["key_available"] = bool(expected)


def _choice_summary_short_answer(summary, config, responded):
    """Fills the short_answer-specific part of the choice summary."""
    case_sensitive = bool(config.get("case_sensitive", False))
    canonical = str(config.get("canonical_answer") or "").strip()
    acceptable = [canonical] + [str(value) for value in config.get("acceptable_answers", [])]
    accepted_norm = {normalize_text(value, case_sensitive=case_sensitive)
                     for value in acceptable if value.strip()}
    groups = {}
    for item in responded.values():
        text = str(item.get("text") or "").strip()
        norm = normalize_text(text, case_sensitive=case_sensitive)
        group = groups.setdefault(norm, {"text": text, "count": 0,
                                         "accepted": norm in accepted_norm})
        group["count"] += 1
    total = sum(group["count"] for group in groups.values())
    answers = [{**group, "share": (group["count"] / total) if total else 0}
               for group in groups.values()]
    answers.sort(key=lambda row: (-row["count"], row["text"]))
    summary["answers"] = answers
    summary["accepted_count"] = sum(row["count"] for row in answers if row["accepted"])
    summary["review_count"] = total - summary["accepted_count"]
    summary["key_available"] = bool(accepted_norm)


def _choice_summary_fill_in_blank(summary, config, responded):
    """Fills the fill_in_blank-specific part of the choice summary."""
    blanks = [blank for blank in config.get("blanks", [])
              if isinstance(blank, dict) and isinstance(blank.get("id"), str)]
    per_blank = {blank["id"]: {} for blank in blanks}
    answered_students = {blank["id"]: 0 for blank in blanks}
    review_students = set()
    exact = 0
    for student_id, item in responded.items():
        supplied = item.get("blanks") or {}
        all_ok = bool(blanks)
        for blank in blanks:
            blank_id = blank["id"]
            value = str(supplied.get(blank_id) or "").strip()
            if not value:
                all_ok = False
                continue
            answered_students[blank_id] += 1
            acceptable = [str(blank.get("canonical_answer") or "")] + [
                str(entry) for entry in blank.get("acceptable_answers", [])]
            accepted_norm = {normalize_text(entry) for entry in acceptable if entry.strip()}
            norm = normalize_text(value)
            matched = norm in accepted_norm
            group = per_blank[blank_id].setdefault(
                norm, {"text": value, "count": 0, "accepted": matched})
            group["count"] += 1
            if not matched:
                all_ok = False
                review_students.add(student_id)
        if all_ok:
            exact += 1
    summary["blanks"] = [{
        "id": blank["id"],
        "answered_count": answered_students[blank["id"]],
        "choices": [{
            **group,
            "share": (group["count"] / answered_students[blank["id"]])
            if answered_students[blank["id"]] else 0,
        } for group in sorted(per_blank[blank["id"]].values(),
                              key=lambda row: (-row["count"], row["text"]))],
    } for blank in blanks]
    summary["exact_match_count"] = exact
    summary["review_count"] = len(review_students)
    summary["key_available"] = bool(blanks)


def choice_summary(problem, raw, members):
    """Aggregate the latest submitted response for one question version.

    Choice questions keep the option distribution. Other stored formats use
    a format-specific view. No diagnosis labels, no cross-version merging,
    and no essay text or student names are exposed.
    """
    q_type, options, unsupported_reason = choice_options(problem)
    config = question_config(problem)
    explanation = config.get("explanation")
    unit = problem.get("unit")
    formats = {
        "multiple_choice": "single_choice", "true_false": "single_choice",
        "matching": "matching", "ordering": "ordering",
        "short_answer": "short_answer", "fill_in_blank": "fill_in_blank",
        "essay": "essay",
    }
    summary = {
        "supported": not unsupported_reason,
        "question_type": q_type,
        "format": formats.get(q_type, "unsupported"),
        "options": [],
        "response_count": 0,
        "non_response_count": 0,
        "unrecognized_count": 0,
        "excluded_inactive_count": 0,
        "graded_count": 0,
        "published_count": 0,
        "ungraded_count": 0,
        "records": [],
        "explanation": explanation if isinstance(explanation, str) else "",
        "unit": unit if isinstance(unit, str) else "",
        "note": ("같은 문항 버전의 최신 제출 응답만 집계합니다. 응답하지 않은 제출은 분포에서 제외하고, "
                 "관찰된 응답만 보여 주며 진단명·자동 모둠 배정을 만들지 않습니다."),
    }
    if unsupported_reason:
        summary["reason"] = unsupported_reason
        return summary

    active = {}
    for student_id, item in raw.items():
        if student_id not in members:
            summary["excluded_inactive_count"] += 1
            continue
        active[student_id] = item

    def count_state(item):
        if item.get("state") == "unrecognized":
            summary["unrecognized_count"] += 1
            return False
        if item.get("state") not in ("responded", "selected"):
            summary["non_response_count"] += 1
            return False
        summary["response_count"] += 1
        if item.get("graded"):
            summary["graded_count"] += 1
            if item.get("published"):
                summary["published_count"] += 1
        else:
            summary["ungraded_count"] += 1
        return True

    if q_type in ("multiple_choice", "true_false"):
        _choice_summary_choice(summary, options, active)
        return summary

    responded = {sid: item for sid, item in active.items() if count_state(item)}

    if q_type == "matching":
        _choice_summary_matching(summary, config, responded)
        return summary

    if q_type == "ordering":
        _choice_summary_ordering(summary, config, responded)
        return summary

    if q_type == "short_answer":
        _choice_summary_short_answer(summary, config, responded)
        return summary

    if q_type == "fill_in_blank":
        _choice_summary_fill_in_blank(summary, config, responded)
        return summary

    # essay: only counts and review state, never the response text.
    summary["review_count"] = summary["ungraded_count"]
    return summary
