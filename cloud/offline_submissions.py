"""Authenticated, idempotent receipt for a device-fixed student submission.

The device signs the frozen Operation with its registered key. This module
rebuilds the exact Rust field order before verifying, then hands the decoded
answer to the existing `AssessmentDataService.save_answer` path. A per-device
operation ledger makes retries return the original signed receipt.
"""
import base64
import hashlib
import json
import time
import uuid
from datetime import datetime, timezone
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from .identity import IdentityError
from .offline_devices import APPS, WEEK, encode
from .offline_lessons import compact, milliseconds, package_public, package_revision, project_question

OFFLINE_LATE_GRACE_MS = 72 * 3600 * 1000
CLOCK_SKEW_MS = 5 * 60 * 1000
MAX_TEXT = 2 * 1024 * 1024
OPERATION_DOMAIN = b"thinkgrow.operation.v1\0"
RECEIPT_DOMAIN = b"thinkgrow.receipt.v1\0"

_BASE_FIELDS = ("protocol", "operation_id", "origin_device_id", "device_seq", "subject_id",
                "app_id", "credential_epoch", "kind", "answer", "draft_revision", "payload_hash")
_ANSWER_FIELDS = ("school_id", "class_id", "assignment_id", "package_revision",
                  "base_answer_revision", "body", "blobs")
_GRANT_FIELDS = {"protocol", "app_id", "subject_id", "device_id", "device_public_key",
                 "epoch", "issued_ms", "expires_ms", "scopes"}
_SCOPE_FIELDS = {"school_id", "class_id", "assignment_id"}


def _invalid():
    return IdentityError("제출 형식을 확인해 주세요.", 400, "INVALID_REQUEST")


def _auth():
    return IdentityError("기기 자격과 시간을 확인해 주세요.", 401, "OFFLINE_AUTH_REQUIRED")


def _proof():
    return IdentityError("기기 서명을 확인해 주세요.", 403, "OFFLINE_DEVICE_PROOF_REJECTED")


def _revoked():
    return IdentityError("기기 등록을 갱신해 주세요.", 403, "OFFLINE_DEVICE_REVOKED")


def _scope_denied():
    return IdentityError("등록한 수업만 제출할 수 있습니다.", 403, "OFFLINE_SCOPE_DENIED")


def _attachment():
    return IdentityError("첨부가 있는 제출은 아직 받을 수 없습니다.", 400, "OFFLINE_ATTACHMENT_UNSUPPORTED")


def _clock():
    return IdentityError("기기 시각을 확인해 주세요.", 400, "OFFLINE_CLOCK_REJECTED")


def _conflict(code, message=None, version=None):
    error = IdentityError(message or "제출 내용을 확인해 주세요.", 409, code)
    snapshot = {"code": code, "status": 409}
    if version is not None:
        snapshot["version"] = version
    error.remote_snapshot = compact(snapshot)
    return error


def _integer(value, minimum=0):
    if type(value) is not int or value < minimum or value > 9223372036854775807:
        raise _invalid()
    return value


def _identifier(value):
    if not isinstance(value, str) or not value or len(value.encode("utf-8")) > 160 or any(ord(c) < 32 for c in value):
        raise _invalid()
    return value


def _text(value, limit):
    if not isinstance(value, str) or len(value.encode("utf-8")) > limit or "\0" in value:
        raise _invalid()
    return value


def _uuid(value):
    try:
        if not isinstance(value, str) or str(uuid.UUID(value)) != value:
            raise ValueError()
    except (ValueError, TypeError, AttributeError):
        raise _invalid() from None
    return value


def _hash(value):
    if not isinstance(value, str) or len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
        raise _invalid()
    return value


def _answer(value):
    if not isinstance(value, dict) or set(value) != set(_ANSWER_FIELDS):
        raise _invalid()
    blobs = value["blobs"]
    if not isinstance(blobs, list):
        raise _invalid()
    if blobs:
        raise _attachment()
    return {
        "school_id": _identifier(value["school_id"]),
        "class_id": _identifier(value["class_id"]),
        "assignment_id": _identifier(value["assignment_id"]),
        "package_revision": _identifier(value["package_revision"]),
        "base_answer_revision": _integer(value["base_answer_revision"], 0),
        "body": _text(value["body"], MAX_TEXT),
        "blobs": [],
    }


def _operation(value):
    """Rebuild the contract order without trusting received JSON ordering."""
    if not isinstance(value, dict):
        raise _invalid()
    protocol = value.get("protocol")
    if type(protocol) is not int or protocol not in (1, 2):
        raise _invalid()
    expected = set(_BASE_FIELDS) | ({"created_ms"} if protocol == 2 else set())
    if set(value) != expected:
        raise _invalid()
    if value["kind"] != "submission":
        raise _invalid()
    operation = {
        "protocol": protocol,
        "operation_id": _uuid(value["operation_id"]),
        "origin_device_id": _identifier(value["origin_device_id"]),
        "device_seq": _integer(value["device_seq"], 1),
        "subject_id": _identifier(value["subject_id"]),
        "app_id": _identifier(value["app_id"]),
        "credential_epoch": _integer(value["credential_epoch"], 0),
        "kind": "submission",
        "answer": _answer(value["answer"]),
        "draft_revision": _integer(value["draft_revision"], 1),
        "payload_hash": _hash(value["payload_hash"]),
    }
    if protocol == 2:
        operation["created_ms"] = _integer(value["created_ms"], 0)
    return operation


def verify_operation(envelope, grant, now=None):
    """Validate proof, payload hash and grant binding for one frozen envelope."""
    if not isinstance(envelope, dict) or set(envelope) != {"operation", "proof"}:
        raise _invalid()
    operation = _operation(envelope["operation"])
    try:
        proof = base64.b64decode(envelope["proof"], validate=True)
        key = base64.b64decode(grant["device_public_key"], validate=True)
        if len(proof) != 64 or len(key) != 32:
            raise ValueError()
        Ed25519PublicKey.from_public_bytes(key).verify(
            proof, OPERATION_DOMAIN + compact(operation).encode("utf-8"))
    except Exception:
        raise _proof() from None
    if operation["payload_hash"] != hashlib.sha256(compact(operation["answer"]).encode("utf-8")).hexdigest():
        raise _proof()
    if (operation["origin_device_id"] != grant["device_id"] or operation["subject_id"] != grant["subject_id"]
            or operation["app_id"] != grant["app_id"] or operation["credential_epoch"] > grant["epoch"]):
        raise _proof()
    return operation


def _grant(signed, devices, now):
    if (not isinstance(signed, dict) or set(signed) != {"key_id", "payload", "signature"}
            or signed.get("key_id") != devices.key_id):
        raise _auth()
    try:
        raw = signed["payload"]
        if not isinstance(raw, str) or len(raw.encode("utf-8")) > 100000:
            raise ValueError()
        signature = base64.b64decode(signed["signature"], validate=True)
        if len(signature) != 64:
            raise ValueError()
        devices.signer.public_key().verify(signature, b"thinkgrow.credential.v1\0" + raw.encode("utf-8"))
        grant = json.loads(raw)
        if not isinstance(grant, dict) or set(grant) != _GRANT_FIELDS:
            raise ValueError()
        if (type(grant["protocol"]) is not int or grant["protocol"] != 1
                or grant["app_id"] != APPS["student"]):
            raise ValueError()
        _identifier(grant["subject_id"])
        _identifier(grant["device_id"])
        public = grant["device_public_key"]
        public_raw = base64.b64decode(public, validate=True)
        if len(public_raw) != 32 or encode(public_raw) != public:
            raise ValueError()
        epoch = grant["epoch"]
        issued = grant["issued_ms"]
        expires = grant["expires_ms"]
        if (type(epoch) is not int or not 1 <= epoch <= 9223372036854775807
                or type(issued) is not int or type(expires) is not int
                or not issued <= now < expires or not 0 < expires - issued <= WEEK):
            raise ValueError()
        scopes = grant["scopes"]
        if not isinstance(scopes, list):
            raise ValueError()
        for scope in scopes:
            if not isinstance(scope, dict) or set(scope) != _SCOPE_FIELDS:
                raise ValueError()
            for field in _SCOPE_FIELDS:
                _identifier(scope[field])
    except IdentityError:
        raise _auth() from None
    except Exception:
        raise _auth() from None
    return grant


def _decode_body(value):
    try:
        decoded = json.loads(value)
    except (ValueError, TypeError):
        raise _invalid() from None
    if (not isinstance(decoded, dict) or set(decoded) != {"format", "body", "structured_answer"}
            or type(decoded["format"]) is not int or decoded["format"] != 1
            or not isinstance(decoded["body"], str)
            or not (decoded["structured_answer"] is None or isinstance(decoded["structured_answer"], dict))):
        raise _invalid()
    return decoded


def _effective_at(created_ms, due_value, now):
    due_ms = milliseconds(due_value)
    if (created_ms is not None and due_ms is not None and created_ms <= due_ms
            and now <= due_ms + OFFLINE_LATE_GRACE_MS):
        return datetime.fromtimestamp(created_ms / 1000, tz=timezone.utc)
    return datetime.fromtimestamp(now / 1000, tz=timezone.utc)


def _receipt_builder(devices, grant, operation):
    def build(server_received_ms):
        receipt = {
            "protocol": 1,
            "operation_id": operation["operation_id"],
            "origin_device_id": grant["device_id"],
            "subject_id": grant["subject_id"],
            "payload_hash": operation["payload_hash"],
            "destination": "online",
            "receipt_id": uuid.uuid4().hex,
            "server_received_ms": int(server_received_ms),
        }
        payload = compact(receipt)
        return {"key_id": devices.receipt_key_id, "payload": payload,
                "signature": encode(devices.receipt_signer.sign(RECEIPT_DOMAIN + payload.encode("utf-8")))}
    return build


def receive(devices, payload):
    """Receive one signed student submission and return a signed online receipt."""
    devices.ready()
    devices.receipt_ready()
    if not isinstance(payload, dict) or set(payload) != {"credential", "envelope"}:
        raise _invalid()
    now = int(time.time() * 1000)
    grant = _grant(payload["credential"], devices, now)
    operation = verify_operation(payload["envelope"], grant)

    snap = devices.db.collection("offlineDevices").document(grant["device_id"]).get()
    device = snap.to_dict() if snap.exists else {}
    if (device.get("revoked") or any(device.get(key) != value for key, value in {
            "app_id": grant["app_id"], "subject_id": grant["subject_id"],
            "public_key": grant["device_public_key"], "epoch": grant["epoch"]}.items())):
        raise _revoked()

    # Answer the retry before anything that can change later: the package
    # revision, assignment authorization and deadline. A device that lost the
    # first response must still get the stored receipt even after the teacher
    # edits the lesson or closes the assignment. The save_answer transaction
    # checks the same ledger again for concurrent first deliveries.
    ledger_snap = devices.db.collection("offlineSubmissionOperations").document(
        f"{grant['device_id']}__{operation['operation_id']}").get()
    ledger = ledger_snap.to_dict() if ledger_snap.exists else None
    if ledger:
        if ledger.get("payload_hash") == operation["payload_hash"]:
            return {"receipt": ledger["receipt"]}
        raise _conflict("OFFLINE_CONFLICT", "같은 제출 ID로 다른 내용이 도착했습니다.")

    actor = devices.current("student", grant["subject_id"])
    answer = operation["answer"]
    assignment_id = answer["assignment_id"]
    if not any(isinstance(scope, dict) and scope.get("assignment_id") == assignment_id for scope in grant["scopes"]):
        raise _scope_denied()
    assessment = devices.assessment()
    assignment, problem = assessment._authorize_student_assignment(actor, assignment_id)
    scope = devices.scopes(actor, [assignment_id])[0]
    if scope != {"school_id": answer["school_id"], "class_id": answer["class_id"],
                 "assignment_id": assignment_id}:
        raise _scope_denied()

    question = project_question(problem, actor, assignment_id, assessment.matching_id_secret())
    if answer["package_revision"] != package_revision(package_public(scope, question, assignment)):
        raise _conflict("OFFLINE_CONFLICT", "수업 자료가 바뀌었습니다. 선생님께 다시 준비를 요청해 주세요.")

    decoded = _decode_body(answer["body"])
    created_ms = operation.get("created_ms")
    if operation["protocol"] == 2:
        # The lower bound is the device enrollment time, not the current
        # credential issue time: a submission frozen offline before a later
        # re-login is still valid. Older device rows fall back to the grant.
        lower_ms = device.get("created_ms")
        if type(lower_ms) is not int:
            lower_ms = grant["issued_ms"]
        if not (lower_ms - CLOCK_SKEW_MS <= created_ms <= now + CLOCK_SKEW_MS):
            raise _clock()
    exception = devices.db.collection("assignmentExceptions").document(
        f"{assignment_id}__{actor['id']}").get()
    exception = exception.to_dict() if exception.exists else None
    due = exception.get("due_at") if exception and exception.get("due_at") else assignment.get("due_at")
    effective_at = _effective_at(created_ms if operation["protocol"] == 2 else None, due, now)

    offline = {
        "device_id": grant["device_id"],
        "operation_id": operation["operation_id"],
        "epoch": grant["epoch"],
        "payload_hash": operation["payload_hash"],
        "created_ms": created_ms if operation["protocol"] == 2 else None,
        "effective_at": effective_at,
        "receipt_builder": _receipt_builder(devices, grant, operation),
    }
    try:
        saved = assessment.save_answer(actor, {
            "assignment_id": assignment_id,
            "body": decoded["body"],
            "structured_answer": decoded["structured_answer"],
            "submit": True,
        }, offline=offline)
    except IdentityError as error:
        if error.status == 409 and not getattr(error, "remote_snapshot", None):
            error.remote_snapshot = compact({"code": error.code, "status": 409})
        raise
    return {"receipt": saved["receipt"]}
