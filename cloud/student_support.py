"""Pure rules for the reflection summary and student support profiles (W3 step 5).

Moved out of LearningExtensionsService without changing behavior. This module
only validates and shapes data: the latest reflection per student and the
summary counts, the clinical-label and response-mode checks, the stored
support profile document, and the profile a student or teacher reads.
Everything with side effects stays in the service: teacher and student checks,
assignment and class authorization, reading memberships, reflections, student
names and profiles, saving the profile, audit and the current time.
"""
from .identity import IdentityError
from .learning_common import iso as _iso, text as _text

ALLOWED_RESPONSE_MODES = {"text", "drawing", "mixed", "voice_alternative"}
FORBIDDEN_CLINICAL_TERMS = ("adhd", "자폐", "장애", "난독", "우울", "진단", "disorder", "syndrome", "deficit")
UNDERSTANDING_CHOICES = ("confident", "confused", "need_help")


# ---------------------------------------------------------------- reflections
def latest_reflection_per_student(reflections):
    """Latest reflection per student by created_at text; on a tie the first one read stays."""
    student_refs = {}
    for r_doc in reflections:
        sid = r_doc.get("student_id")
        if not sid:
            continue
        cur = student_refs.get(sid)
        if not cur or str(r_doc.get("created_at") or "") > str(cur.get("created_at") or ""):
            student_refs[sid] = r_doc
    return student_refs


def reflection_summary(total_students, student_refs, student_names):
    """Counts and rows for the teacher; student_names maps each answering student to a name."""
    counts = {choice: 0 for choice in UNDERSTANDING_CHOICES}
    items = []
    for sid, r in student_refs.items():
        und = r.get("understanding", "")
        if und in counts:
            counts[und] += 1
        items.append({
            "student_id": sid,
            "student_name": student_names[sid],
            "understanding": und,
            "note": r.get("note", ""),
            "created_at": _iso(r.get("created_at")),
        })

    answered = len(student_refs)
    unanswered = max(0, total_students - answered)
    return {
        "total_students": total_students,
        "answered_count": answered,
        "unanswered_count": unanswered,
        "confident_count": counts["confident"],
        "confused_count": counts["confused"],
        "need_help_count": counts["need_help"],
        "items": items,
    }


# ----------------------------------------------------------- support profiles
def profile_id(class_id, student_id):
    return f"{class_id}__{student_id}"


def check_no_clinical_label(payload):
    """Rejects diagnostic or medical labels anywhere in the request values."""
    combined = " ".join(str(v) for v in payload.values()).lower()
    if any(term in combined for term in FORBIDDEN_CLINICAL_TERMS):
        raise IdentityError("의학적·임상적 진단명은 기록할 수 없습니다. 교수학습 지원 설정만 기록해 주세요.", 400, "CLINICAL_LABEL_FORBIDDEN")


def response_mode_from(payload):
    response_mode = payload.get("preferred_response_mode", "text")
    if response_mode not in ALLOWED_RESPONSE_MODES:
        raise IdentityError("지원되는 응답 방식은 text, drawing, mixed, voice_alternative 중 하나여야 합니다.", 400, "INVALID_REQUEST")
    return response_mode


def profile_document(payload, class_id, student_id, response_mode, teacher_id, now):
    """The stored profile; the hint is checked here, after the caller's authorization."""
    extended_due = payload.get("extended_due_at")
    approved_hint = _text(payload.get("approved_hint_id", ""), "힌트 ID", 64, required=False)
    tts = bool(payload.get("tts_enabled"))
    dictionary = bool(payload.get("dictionary_enabled"))
    doc_id = profile_id(class_id, student_id)
    return {
        "id": doc_id,
        "class_id": class_id,
        "student_id": student_id,
        "preferred_response_mode": response_mode,
        "extended_due_at": extended_due,
        "approved_hint_id": approved_hint,
        "tts_enabled": tts,
        "dictionary_enabled": dictionary,
        "configured_by": teacher_id,
        "updated_at": now,
    }


def saved_response(student_id, response_mode):
    return {"status": "saved", "ok": True, "student_id": student_id, "preferred_response_mode": response_mode}


def profile_view(stored, class_id, student_id):
    """The profile a reader sees: the stored one when it matches, otherwise the text default."""
    if stored is not None:
        d = stored
        if d.get("class_id") != class_id or d.get("student_id") != student_id:
            raise IdentityError("지원 프로필 접근 권한이 없습니다.", 403, "SUPPORT_ACCESS_DENIED")
        d["updated_at"] = _iso(d.get("updated_at"))
        return d
    return {"student_id": student_id, "class_id": class_id, "preferred_response_mode": "text"}
