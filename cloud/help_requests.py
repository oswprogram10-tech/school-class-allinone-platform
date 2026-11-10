"""Pure rules for the class-time help-request queue (W3 step 4).

Moved out of LearningExtensionsService without changing behavior. This module
only validates and shapes data: the opaque request id, the stored request key,
status labels, the public request view, the queue order and counts, the latest
need_help reflection per student, the read-only request synthesized from a
legacy reflection, and the next document for a student request or a teacher
status change. Everything with side effects stays in the service: student and
teacher checks, class, assignment and activity authorization, running game
lookups, every helpRequests/selfReflections/assignments read, both
transactions and audit. The current time is always passed in.

Status order: requested -> acknowledged -> resolved. A resolved request is
reopened by the same student's next request; an active one is left as is.
"""
import base64
import json

from .identity import IdentityError
from .learning_common import iso as _iso, text as _text

# One stable request document per student and activity context; a resolved
# request is reopened by the same student's next explicit request instead of
# creating a second list entry.
HELP_CONTEXT_TYPES = frozenset({"assignment", "inquiry", "game"})
HELP_ACTIVE_STATUSES = frozenset({"requested", "acknowledged"})
HELP_STATUS_LABELS = {
    "requested": "도움 요청",
    "acknowledged": "확인함",
    "resolved": "지원 완료",
}
# Request ids are an opaque, collision-free encoding of
# (context_type, context_id, student_id). The old ``type__id__student`` form was
# ambiguous whenever an id itself contained ``__``, so it is never parsed.
HELP_ID_PREFIX = "hr1_"
STATUS_TARGETS = frozenset({"acknowledged", "resolved"})
_REF_CHARS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"


def request_id(context_type, context_id, student_id):
    """Opaque, collision-free id; no component may be recovered by splitting."""
    raw = json.dumps(
        [context_type, context_id, student_id],
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    return HELP_ID_PREFIX + base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def request_key(value):
    """Decode a new-format id back to its exact components, or return None.

    Stored legacy-format ids are always read by exact document id, never by
    splitting on a delimiter; this decoder is only used to materialize a
    synthesized reflection request that has no stored document yet.
    """
    if not isinstance(value, str) or not value.startswith(HELP_ID_PREFIX):
        return None
    body = value[len(HELP_ID_PREFIX):]
    try:
        raw = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))
        values = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    if not isinstance(values, list) or len(values) != 3:
        return None
    if not all(isinstance(item, str) and item for item in values):
        return None
    context_type, context_id, student_id = values
    if context_type not in HELP_CONTEXT_TYPES:
        return None
    return context_type, context_id, student_id


def request_identity(doc):
    """Logical request key read from stored fields, never parsed from the id."""
    context_type = doc.get("context_type")
    context_id = doc.get("context_id")
    student_id = doc.get("student_id")
    if context_type not in HELP_CONTEXT_TYPES:
        return None
    if not isinstance(context_id, str) or not context_id:
        return None
    if not isinstance(student_id, str) or not student_id:
        return None
    return context_type, context_id, student_id


def request_ref(value):
    """Validate an opaque request document id; components are never parsed."""
    ref = _text(value, "도움 요청 ID", 512)
    if any(char not in _REF_CHARS for char in ref):
        raise IdentityError("도움 요청 ID을(를) 확인해 주세요.", 400, "INVALID_REQUEST")
    return ref


def context_type_from(value):
    context_type = str(value or "").strip()
    if context_type not in HELP_CONTEXT_TYPES:
        raise IdentityError("도움 요청 활동 종류를 확인해 주세요.", 400, "INVALID_REQUEST")
    return context_type


def status_target_from(value):
    target = str(value or "").strip()
    if target not in STATUS_TARGETS:
        raise IdentityError("도움 요청 상태는 확인 또는 지원 완료만 선택할 수 있습니다.", 400, "INVALID_REQUEST")
    return target


def status_label(status):
    return HELP_STATUS_LABELS.get(status, "도움 요청")


def public_view(doc, class_name=None, student_name=None):
    status = doc.get("status")
    history = []
    for entry in doc.get("history") or []:
        if not isinstance(entry, dict):
            continue
        history.append({
            "status": entry.get("status"),
            "status_label": status_label(entry.get("status")),
            "at": _iso(entry.get("at")),
            "by": entry.get("by"),
            "by_id": entry.get("by_id"),
            "source": entry.get("source"),
        })
    return {
        "id": doc.get("id"),
        "class_id": doc.get("class_id"),
        "class_name": class_name,
        "student_id": doc.get("student_id"),
        "student_name": student_name or doc.get("student_name") or "학생",
        "context_type": doc.get("context_type"),
        "context_id": doc.get("context_id"),
        "context_title": doc.get("context_title") or "활동",
        "status": status,
        "status_label": status_label(status),
        "active": status in HELP_ACTIVE_STATUSES,
        "source": doc.get("source") or "request",
        "requested_at": _iso(doc.get("requested_at")),
        "updated_at": _iso(doc.get("updated_at")),
        "request_count": int(doc.get("request_count") or 1),
        "acknowledged_at": _iso(doc.get("acknowledged_at")),
        "acknowledged_by": doc.get("acknowledged_by"),
        "resolved_at": _iso(doc.get("resolved_at")),
        "resolved_by": doc.get("resolved_by"),
        "history": history,
    }


def queue_view(items):
    """Active requests first, then oldest request; counts per status."""
    items.sort(key=lambda item: (
        0 if item.get("active") else 1,
        str(item.get("requested_at") or ""),
        str(item.get("id") or ""),
    ))
    counts = {status: 0 for status in HELP_STATUS_LABELS}
    for item in items:
        if item.get("status") in counts:
            counts[item["status"]] += 1
    return {
        "items": items,
        "counts": counts,
        "active_count": counts["requested"] + counts["acknowledged"],
    }


def latest_need_help(reflections):
    """Latest reflection per student, retained only when that latest choice is need_help.

    ``reflections`` yields (document id, document). A later ``confident`` or
    ``confused`` reflection supersedes an earlier explicit help request,
    matching the local backend. Ties on created_at are broken by document id.
    """
    latest = {}
    for doc_id, doc in reflections:
        student_id = doc.get("student_id")
        if not student_id:
            continue
        key = (str(doc.get("created_at") or ""), doc_id)
        current = latest.get(student_id)
        if not current or key > current[0]:
            latest[student_id] = (key, doc)
    return {
        student_id: entry[1]
        for student_id, entry in latest.items()
        if entry[1].get("understanding") == "need_help"
    }


def legacy_assignment_usable(assignment, class_id):
    return bool(assignment) and assignment.get("class_id") == class_id and assignment.get("status") != "draft"


def legacy_request(assignment_id, student_id, class_id, assignment, reflection, student_name, now):
    """Read-only request synthesized from an explicit legacy need_help reflection.

    Nothing is written while reading. The reflection note never leaves here.
    """
    requested_at = reflection.get("created_at") or now
    return {
        "id": request_id("assignment", assignment_id, student_id),
        "class_id": class_id,
        "student_id": student_id,
        "student_name": student_name,
        "context_type": "assignment",
        "context_id": assignment_id,
        "context_title": ((assignment.get("snapshot") or {}).get("title") or "과제"),
        "status": "requested",
        "source": "reflection",
        "requested_at": requested_at,
        "updated_at": requested_at,
        "request_count": 1,
        "acknowledged_at": None,
        "acknowledged_by": None,
        "acknowledged_by_id": None,
        "resolved_at": None,
        "resolved_by": None,
        "resolved_by_id": None,
        "history": [{
            "status": "requested",
            "at": requested_at,
            "by": student_name,
            "by_id": student_id,
            "source": "reflection",
        }],
    }


def student_request(existing, request_doc_id, context, student_name, now):
    """Next document and response for a student's request.

    Returns (document to write or None, response). An active request is
    returned unchanged; a resolved one is reopened; anything else is refused.
    """
    student_id = context["student_id"]
    if existing:
        existing["id"] = request_doc_id
        if existing.get("class_id") != context["class_id"]:
            raise IdentityError("도움 요청의 학급 정보가 일치하지 않습니다.", 403, "CLASS_ACCESS_DENIED")
        status = existing.get("status")
        if status in HELP_ACTIVE_STATUSES:
            return None, {
                "created": False,
                "reopened": False,
                "message": "이미 접수된 도움 요청이 있습니다. 선생님이 확인하면 알려드릴게요.",
                "request": public_view(existing),
            }
        if status != "resolved":
            raise IdentityError("도움 요청 상태를 확인할 수 없습니다.", 409, "HELP_STATUS_INVALID")
        doc = dict(existing)
        doc["status"] = "requested"
        doc["requested_at"] = now
        doc["updated_at"] = now
        doc["request_count"] = int(doc.get("request_count") or 1) + 1
        doc["source"] = "request"
        doc["acknowledged_at"] = None
        doc["acknowledged_by"] = None
        doc["acknowledged_by_id"] = None
        doc["resolved_at"] = None
        doc["resolved_by"] = None
        doc["resolved_by_id"] = None
        history = list(doc.get("history") or [])
        history.append({"status": "requested", "at": now, "by": student_name,
                        "by_id": student_id, "source": "request"})
        doc["history"] = history
        return doc, {
            "created": False,
            "reopened": True,
            "message": "도움 요청을 다시 보냈습니다. 선생님이 확인하면 알려드릴게요.",
            "request": public_view(doc),
        }

    doc = {
        "id": request_doc_id,
        **context,
        "student_name": student_name,
        "status": "requested",
        "source": "request",
        "requested_at": now,
        "updated_at": now,
        "request_count": 1,
        "acknowledged_at": None,
        "acknowledged_by": None,
        "acknowledged_by_id": None,
        "resolved_at": None,
        "resolved_by": None,
        "resolved_by_id": None,
        "history": [{"status": "requested", "at": now, "by": student_name,
                     "by_id": student_id, "source": "request"}],
    }
    return doc, {
        "created": True,
        "reopened": False,
        "message": "도움 요청을 보냈습니다. 선생님이 확인하면 알려드릴게요.",
        "request": public_view(doc),
    }


def status_change(doc, request_doc_id, class_id, target, teacher_id, teacher_name, class_name, now):
    """Next document and response for a teacher status change.

    Returns (document to write or None, response). Changing to the current
    status is a no-op; any other step out of order is refused.
    """
    if doc.get("class_id") != class_id:
        raise IdentityError("이 학급의 도움 요청이 아닙니다.", 403, "CLASS_ACCESS_DENIED")
    current = doc.get("status")
    if current == target:
        return None, public_view(doc, class_name=class_name)
    expected = "requested" if target == "acknowledged" else "acknowledged"
    if current != expected:
        raise IdentityError(
            "도움 요청은 '확인' 후 '지원 완료' 순서로 처리해 주세요.",
            409,
            "HELP_STATUS_ORDER",
        )
    doc = dict(doc)
    doc["id"] = request_doc_id
    doc["status"] = target
    doc["updated_at"] = now
    history = list(doc.get("history") or [])
    history.append({"status": target, "at": now, "by": teacher_name,
                    "by_id": teacher_id, "source": "teacher"})
    doc["history"] = history
    if target == "acknowledged":
        doc["acknowledged_at"] = now
        doc["acknowledged_by"] = teacher_name
        doc["acknowledged_by_id"] = teacher_id
    else:
        doc["resolved_at"] = now
        doc["resolved_by"] = teacher_name
        doc["resolved_by_id"] = teacher_id
    return doc, public_view(doc, class_name=class_name)
