"""Pure transforms for teacher problem sharing, packages and rubric templates.

Moved from ``LearningExtensionsService`` (W3 step 2) without behaviour changes.
These functions only shape and validate dictionaries: they never read or write
Firestore or Storage, never check sessions, class ownership or marketplace
access, and never write audit records. The service keeps those boundaries and
calls in here for the transform in between:

* ``publish_author_metadata`` - publisher-entered classroom-fit metadata
* ``build_problem_package`` / ``package_rubrics`` - one problem to a signed package
* ``build_problem_bundle`` - several packages to a signed bundle
* ``validate_problem_package`` - integrity and content checks behind the preview
* ``share_attachment_groups`` - stored attachment reference layouts
* ``import_save_payload`` - the problem save payload built from a checked package
* ``rubric_templates`` - built-in rubric level templates

Golden contract: tests/test_problem_packages.py.
"""
import copy
import hashlib
import json
import re

from .identity import IdentityError
from .learning_common import text as _text
from .assessment_data import REVIEW_KEYS
try:
    from .question_types import QUESTION_TYPES, validate_question_config, QuestionValidationError
except ImportError:  # pragma: no cover - flat import inside the offline image
    from question_types import QUESTION_TYPES, validate_question_config, QuestionValidationError

PROBLEM_PACKAGE_FORMAT = "think-grow-package/v1"
PROBLEM_BUNDLE_FORMAT = "think-grow-problem-bundle/v1"
PROBLEM_BUNDLE_MAX_ITEMS = 30
PROBLEM_SHARE_MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024

LEVEL_TEMPLATES = {
    "3_level": [
        {"score": 0, "label": "미도달", "description": "현상을 관찰하지 못하거나 오개념을 보임"},
        {"score": 1, "label": "보통", "description": "현상을 관찰했으나 까닭 설명이 불완전함"},
        {"score": 2, "label": "우수", "description": "관찰 근거를 바탕으로 상태 변화 까닭을 바르게 설명함"},
    ],
    "4_level": [
        {"score": 0, "label": "미노력", "description": "답안을 작성하지 않거나 관련 없는 내용 작성"},
        {"score": 1, "label": "기본 이해", "description": "물의 양이 줄어든 사실만 기술함"},
        {"score": 2, "label": "적용/설명", "description": "증발로 물이 공기 중으로 이동한 까닭을 기술함"},
        {"score": 3, "label": "심화/종합", "description": "조건 비교 및 관찰 근거를 종합하여 인과관계를 완성도 높게 설명함"},
    ],
}


def canonical_json(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def rubric_templates():
    return copy.deepcopy(LEVEL_TEMPLATES)


def publish_author_metadata(payload, teacher_id, now):
    """Validates publisher-entered classroom-fit metadata.

    Omitted fields stay unrecorded (``None``). An explicit empty list means
    the publisher recorded "none required", so the two states never merge.
    Reviewer-confirmed metadata is never accepted from this payload.
    """
    author = {}
    raw_minutes = payload.get("estimated_minutes")
    if raw_minutes not in (None, ""):
        if isinstance(raw_minutes, bool):
            raise IdentityError("예상 소요 시간은 1~600분의 정수로 입력해 주세요.",
                                400, "INVALID_REQUEST")
        try:
            minutes = int(str(raw_minutes).strip())
        except (TypeError, ValueError):
            raise IdentityError("예상 소요 시간은 1~600분의 정수로 입력해 주세요.",
                                400, "INVALID_REQUEST")
        if not 1 <= minutes <= 600:
            raise IdentityError("예상 소요 시간은 1~600분의 정수로 입력해 주세요.",
                                400, "INVALID_REQUEST")
        author["estimated_minutes"] = minutes

    raw_standards = payload.get("standard_ids")
    if raw_standards is not None:
        if not isinstance(raw_standards, list) or len(raw_standards) > 50:
            raise IdentityError("성취기준 ID는 50개까지 입력할 수 있습니다.",
                                400, "INVALID_REQUEST")
        standards, seen = [], set()
        for value in raw_standards:
            if not isinstance(value, str) or not value.strip():
                raise IdentityError("성취기준 ID를 확인해 주세요.", 400, "INVALID_REQUEST")
            value = " ".join(value.split()).strip()
            if len(value) > 100:
                raise IdentityError("성취기준 ID는 100자 이내로 입력해 주세요.",
                                    400, "INVALID_REQUEST")
            key = value.casefold()
            if key in seen:
                continue
            seen.add(key)
            standards.append(value)
        author["standard_ids"] = standards

    for field, label, limit in (("required_devices", "필요 기기", 30),
                                ("required_materials", "준비물", 30)):
        raw = payload.get(field)
        if raw is None:
            continue
        if not isinstance(raw, list) or len(raw) > limit:
            raise IdentityError(f"{label}은 {limit}개까지 입력할 수 있습니다.",
                                400, "INVALID_REQUEST")
        cleaned, seen = [], set()
        for value in raw:
            if not isinstance(value, str) or not value.strip():
                raise IdentityError(f"{label} 항목을 확인해 주세요.", 400, "INVALID_REQUEST")
            value = " ".join(value.split()).strip()
            if len(value) > 100:
                raise IdentityError(f"{label} 항목은 100자 이내로 입력해 주세요.",
                                    400, "INVALID_REQUEST")
            key = value.casefold()
            if key in seen:
                continue
            seen.add(key)
            cleaned.append(value)
        author[field] = cleaned

    if author:
        author["submitted_at"] = now
        author["submitted_by"] = teacher_id
    return author


def build_problem_bundle(raw_title, packages):
    """Signs several already-exported problem packages as one bundle."""
    bundle_title = _text(raw_title or f"문제 묶음 ({len(packages)}문항)", "묶음 제목", 200)
    unsigned = {"format": PROBLEM_BUNDLE_FORMAT, "title": bundle_title, "problems": packages}
    return {**unsigned, "manifest": {
        "sha256": hashlib.sha256(canonical_json(unsigned).encode("utf-8")).hexdigest(),
        "schema_version": 1,
    }}


def package_rubrics(rubrics):
    """Rubric rows as they travel inside a problem package."""
    rows = []
    for r in rubrics:
        guide = r.get("level_guide", {})
        if isinstance(guide, str):
            try:
                guide = json.loads(guide)
            except Exception:
                guide = {}
        rows.append({
            "label": r.get("label", ""),
            "max_score": r.get("max_score", 0),
            "description": r.get("description", ""),
            "level_guide": guide if isinstance(guide, dict) else {},
            "student_description": r.get("student_description", ""),
        })
    return rows


def build_problem_package(p, attachment_rows=None):
    """One stored problem to a signed ``think-grow-package/v1`` package.

    ``attachment_rows`` are the already-verified public attachment rows; the
    service reads and checks the attachment files before calling this.
    """
    q_type = p.get("question_type", "essay") or "essay"
    if q_type not in QUESTION_TYPES:
        q_type = "essay"
    raw_cfg = p.get("question_config") or {}
    if isinstance(raw_cfg, str):
        try:
            raw_cfg = json.loads(raw_cfg)
        except Exception:
            raw_cfg = {}

    package_problem = {
        "title": p.get("title", ""),
        "subject": p.get("subject", ""),
        "unit": p.get("unit", ""),
        "grade_band": p.get("grade_band", p.get("grade", "")),
        "grade": p.get("grade", p.get("grade_band", "")),
        "char_limit": p.get("char_limit"),
        "model_answer": p.get("model_answer", ""),
        "body": p.get("body", ""),
        "hint": p.get("hint", ""),
        "show_hint": bool(p.get("show_hint")),
        "evaluation_mode": p.get("evaluation_mode", "score"),
        "question_type": q_type,
        "question_config": copy.deepcopy(raw_cfg) if q_type != "essay" else {},
    }
    if attachment_rows is not None:
        package_problem["attachments"] = attachment_rows

    # Keep the same problem version byte-for-byte stable so re-publishing an
    # unchanged share is idempotent instead of tripping the immutability guard
    # on a fresh wall-clock timestamp.
    exported_at = p.get("created_at") or p.get("updated_at")
    if hasattr(exported_at, "isoformat"):
        exported_at = exported_at.isoformat()
    elif not isinstance(exported_at, str) or not exported_at:
        exported_at = "1970-01-01T00:00:00+00:00"
    package = {
        "format": PROBLEM_PACKAGE_FORMAT,
        "exported_at": exported_at,
        "problem": package_problem,
        "rubrics": package_rubrics(p.get("rubrics", [])),
        "learning_spec": p.get("learning"),
    }
    digest = hashlib.sha256(canonical_json(package).encode("utf-8")).hexdigest()
    package["manifest"] = {"sha256": digest, "schema_version": 7}
    return package


def _check_package_integrity(package):
    """Format, manifest and sha256 integrity checks of a package or bundle."""
    if (not isinstance(package, dict)
            or package.get("format") not in {PROBLEM_PACKAGE_FORMAT, PROBLEM_BUNDLE_FORMAT}):
        raise IdentityError("올바른 생각쑥쑥 문제 공유 패키지가 아닙니다.", 400, "INVALID_REQUEST")

    manifest = package.get("manifest")
    if not isinstance(manifest, dict) or not manifest.get("sha256"):
        raise IdentityError("패키지 무결성 검증 정보(manifest.sha256)가 누락되었습니다.", 400, "INVALID_REQUEST")

    schema_ver = manifest.get("schema_version")
    if schema_ver is not None:
        if not isinstance(schema_ver, int) or schema_ver < 1 or schema_ver > 7:
            raise IdentityError("지원하지 않는 패키지 버전입니다.", 400, "UNSUPPORTED_PACKAGE_VERSION")

    copy_pkg = copy.deepcopy(package)
    copy_pkg.pop("manifest", None)
    expected_digest = hashlib.sha256(canonical_json(copy_pkg).encode("utf-8")).hexdigest()
    if expected_digest.lower() != str(manifest["sha256"]).lower():
        raise IdentityError("패키지 내용이 손상되었거나 위·변조되었습니다. 무결성 검증에 실패했습니다.", 400, "INVALID_REQUEST")


def _validate_bundle_package(package, actor_id):
    """Preview for a PROBLEM_BUNDLE_FORMAT package (recurses per problem)."""
    title = _text(package.get("title"), "묶음 제목", 200)
    items = package.get("problems")
    if not isinstance(items, list) or not 2 <= len(items) <= PROBLEM_BUNDLE_MAX_ITEMS:
        raise IdentityError("문제 묶음은 서로 다른 문제 2~30개여야 합니다.", 400, "INVALID_PROBLEM_BUNDLE")
    previews = [validate_problem_package(item, actor_id) for item in items]
    attachments_bytes = sum(
        attachment.get("bytes", 0)
        for item in items for attachment in item.get("problem", {}).get("attachments", [])
    )
    if attachments_bytes > 20 * 1024 * 1024:
        raise IdentityError("문제 묶음의 첨부 자료는 전체 20MB까지입니다.", 413, "SHARED_PROBLEM_TOO_LARGE")
    return {
        "title": title, "subject": "문제 묶음", "question_count": len(items),
        "attachment_count": sum(p.get("attachment_count", 0) for p in previews),
        "has_learning_spec": any(p.get("has_learning_spec") for p in previews),
        "preview_hash": hashlib.sha256((actor_id + canonical_json(package)).encode("utf-8")).hexdigest(),
        "package": package, "problems": previews,
    }


def _check_package_attachments(problem):
    """Validates problem attachments and returns the attachment list."""
    attachments = problem.get("attachments", [])
    if not isinstance(attachments, list) or len(attachments) > 5:
        raise IdentityError("문제 첨부 목록이 올바르지 않습니다.", 400, "PROBLEM_ATTACHMENT_INVALID")
    attachment_total = 0
    for attachment in attachments:
        if (not isinstance(attachment, dict)
                or not isinstance(attachment.get("name"), str) or not attachment["name"].strip()
                or any(ch in attachment["name"] for ch in "/\\\r\n\x00")
                or attachment.get("mime") not in {"image/png", "image/jpeg", "application/pdf", "text/plain"}
                or not isinstance(attachment.get("sha256"), str)
                or not re.fullmatch(r"[0-9a-f]{64}", attachment["sha256"])
                or type(attachment.get("bytes")) is not int
                or not 1 <= attachment["bytes"] <= 2 * 1024 * 1024):
            raise IdentityError("문제 첨부의 이름·형식·크기·해시를 확인해 주세요.", 400, "PROBLEM_ATTACHMENT_INVALID")
        attachment_total += attachment["bytes"]
    if attachment_total > PROBLEM_SHARE_MAX_ATTACHMENT_BYTES:
        raise IdentityError("공유 첨부 전체 용량은 10MB까지입니다.", 413, "SHARED_PROBLEM_TOO_LARGE")
    return attachments


def _check_package_question_config(problem, body):
    """Validates question_type/question_config and returns (q_type, clean_q_config)."""
    # Validate question_type & question_config
    q_type = problem.get("question_type")
    if q_type is None or q_type == "":
        q_type = "essay"
        clean_q_config = {}
    else:
        if not isinstance(q_type, str) or q_type not in QUESTION_TYPES:
            raise IdentityError(f"지원하지 않는 문항 유형입니다: {q_type}", 400, "UNSUPPORTED_QUESTION_TYPE")
        if q_type == "essay":
            clean_q_config = {}
        else:
            raw_cfg = copy.deepcopy(problem.get("question_config"))
            if not isinstance(raw_cfg, dict):
                raise IdentityError("문항 세부 설정(question_config)이 올바르지 않습니다.", 400, "INVALID_QUESTION_CONFIG")
            try:
                clean_q_config = validate_question_config(q_type, raw_cfg, body)
            except QuestionValidationError as e:
                raise IdentityError(f"문항 설정 검증 실패: {e}", 400, "INVALID_QUESTION_CONFIG")
    return q_type, clean_q_config


def validate_problem_package(package, actor_id):
    """Integrity and content checks behind the import preview.

    The caller has already confirmed a teacher session; ``actor_id`` only
    personalises ``preview_hash``.
    """
    _check_package_integrity(package)

    if package.get("format") == PROBLEM_BUNDLE_FORMAT:
        return _validate_bundle_package(package, actor_id)

    problem = package.get("problem")
    rubrics = package.get("rubrics")
    if not isinstance(problem, dict) or not isinstance(rubrics, list):
        raise IdentityError("패키지에 유효한 문제 내용과 루브릭이 포함되어야 합니다.", 400, "INVALID_REQUEST")
    attachments = _check_package_attachments(problem)

    title = _text(problem.get("title"), "문제 제목", 200)
    subject = _text(problem.get("subject"), "교과", 100)
    body = _text(problem.get("body"), "문제 내용", 20000)

    for t_val in (title, subject, body):
        if "<script" in t_val.lower() or "javascript:" in t_val.lower():
            raise IdentityError("패키지에 허용되지 않는 스크립트 코드가 포함되어 있습니다.", 400, "INVALID_REQUEST")

    q_type, clean_q_config = _check_package_question_config(problem, body)

    if q_type == "essay" and not rubrics:
        raise IdentityError("패키지에 유효한 문제 내용과 루브릭이 포함되어야 합니다.", 400, "INVALID_REQUEST")

    if clean_q_config:
        q_cfg_str = canonical_json(clean_q_config).lower()
        if "<script" in q_cfg_str or "javascript:" in q_cfg_str:
            raise IdentityError("패키지에 허용되지 않는 스크립트 코드가 포함되어 있습니다.", 400, "INVALID_REQUEST")

    max_score = clean_q_config.get("max_score", sum(int(r.get("max_score", 0)) for r in rubrics)) if q_type != "essay" else sum(int(r.get("max_score", 0)) for r in rubrics)
    q_type_labels = {
        "essay": "서술형 (기본)",
        "true_false": "진위형 (O/X)",
        "multiple_choice": "선다형 (단일 선택)",
        "matching": "연결형",
        "ordering": "배열형",
        "short_answer": "단답형",
        "fill_in_blank": "괄호형 빈칸",
    }

    preview_hash = hashlib.sha256((actor_id + canonical_json(package)).encode("utf-8")).hexdigest()
    return {
        "title": title,
        "subject": subject,
        "question_type": q_type,
        "question_type_label": q_type_labels.get(q_type, q_type),
        "max_score": max_score,
        "rubrics_count": len(rubrics),
        "has_learning_spec": bool(package.get("learning_spec")),
        "attachment_count": len(attachments),
        "preview_hash": preview_hash,
        "package": package,
    }


def share_attachment_groups(share, count):
    """Read map-wrapped groups and legacy flat/mock-array snapshots losslessly."""
    rows = share.get("attachment_source_refs", [])
    if not isinstance(rows, list):
        raise IdentityError("공유 첨부 목록을 확인할 수 없습니다.", 409, "PROBLEM_ATTACHMENT_MISSING")
    if not rows and count == 1:
        groups = [[]]  # Original attachment-free single problem.
    elif rows and all(isinstance(row, dict) and "attachments" not in row and "id" in row for row in rows):
        groups = [rows]  # Original single-problem flat-reference format.
    else:
        groups = [row.get("attachments") if isinstance(row, dict) else row for row in rows]
    if len(groups) != count or any(not isinstance(group, list) for group in groups):
        raise IdentityError("공유 첨부 목록을 확인할 수 없습니다.", 409, "PROBLEM_ATTACHMENT_MISSING")
    return groups


def import_save_payload(preview, pkg, payload):
    """The problem save payload for one checked single-problem package.

    Exported standards are not carried over: the importer reconnects their own
    standards and reviews again, and an imported scaffold starts unapproved.
    """
    prob_data = pkg["problem"]
    rubrics_data = pkg["rubrics"]
    q_type = preview.get("question_type", prob_data.get("question_type", "essay")) or "essay"
    if q_type not in QUESTION_TYPES:
        raise IdentityError(f"지원하지 않는 문항 유형입니다: {q_type}", 400, "UNSUPPORTED_QUESTION_TYPE")

    if q_type != "essay":
        raw_cfg = copy.deepcopy(prob_data.get("question_config") or {})
        try:
            q_config = validate_question_config(q_type, raw_cfg, prob_data.get("body", ""))
        except QuestionValidationError as err:
            raise IdentityError(str(err), 400, "INVALID_QUESTION_CONFIG")
    else:
        q_config = {}

    problem = {k: copy.deepcopy(v) for k, v in prob_data.items() if k not in {"id", "author_id"}}
    problem.setdefault("grade", prob_data.get("grade_band", ""))
    problem["question_type"] = q_type
    problem["question_config"] = q_config

    save_payload = {"problem": problem, "rubrics": copy.deepcopy(rubrics_data)}
    if isinstance(payload.get("_migration_key"), str):
        save_payload["_migration_key"] = payload["_migration_key"]
    spec = pkg.get("learning_spec")
    if spec is not None and not isinstance(spec, dict):
        raise IdentityError("학습 연결 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
    if spec is not None or any(isinstance(r, dict) and r.get("student_description") for r in rubrics_data):
        # Exported standards are snapshots owned by the exporter. The importer
        # must reconnect their own standards and perform a fresh review.
        learning = {"standard_ids": [], "review": {key: False for key in REVIEW_KEYS}}
        if spec and "scaffold" in spec:
            scaffold = copy.deepcopy(spec["scaffold"])
            if not isinstance(scaffold, dict):
                raise IdentityError("글쓰기 비계 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
            scaffold["approved"] = False
            learning["scaffold"] = scaffold
        save_payload["learning"] = learning
    return save_payload
