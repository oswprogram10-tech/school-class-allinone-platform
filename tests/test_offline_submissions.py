"""Synthetic-only offline submission tests; no Firebase credentials or network."""
import base64
import copy
import hashlib
import json
import os
import threading
import time
import unittest
import uuid
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cloud.assessment_data import AssessmentDataService
from cloud.identity import IdentityError
from cloud.offline_devices import APPS, WEEK, OfflineDeviceService, encode
from cloud.offline_lessons import compact, milliseconds
from cloud.offline_submissions import (
    OFFLINE_LATE_GRACE_MS, OPERATION_DOMAIN, RECEIPT_DOMAIN, receive, verify_operation,
)


class Snapshot:
    def __init__(self, row, doc_id=None):
        self.exists = row is not None
        self.id = doc_id
        self._row = copy.deepcopy(row)

    def to_dict(self):
        return copy.deepcopy(self._row)


class Ref:
    def __init__(self, db, name, doc_id):
        self.db, self.name, self.doc_id = db, name, doc_id

    def get(self, transaction=None):
        with self.db.lock:
            return Snapshot(self.db.rows.get((self.name, self.doc_id)), self.doc_id)


class Query:
    def __init__(self, db, name, filters=()):
        self.db, self.name, self.filters = db, name, filters

    def where(self, field, operator, value):
        if operator != "==":
            raise AssertionError("unsupported synthetic query")
        return Query(self.db, self.name, self.filters + ((field, value),))

    def stream(self):
        with self.db.lock:
            rows = []
            for (name, doc_id), row in self.db.rows.items():
                if name != self.name:
                    continue
                if all(row.get(field) == value for field, value in self.filters):
                    rows.append(Snapshot(row, doc_id))
            return rows


class Collection:
    def __init__(self, db, name):
        self.db, self.name = db, name

    def document(self, doc_id):
        return Ref(self.db, self.name, doc_id)

    def where(self, field, operator, value):
        return Query(self.db, self.name).where(field, operator, value)


class Transaction:
    def __init__(self, db):
        self.db = db

    def create(self, ref, row):
        key = (ref.name, ref.doc_id)
        if key in self.db.rows:
            raise RuntimeError("exists")
        self.db.rows[key] = copy.deepcopy(row)

    def set(self, ref, row, merge=False):
        key = (ref.name, ref.doc_id)
        if merge and key in self.db.rows:
            self.db.rows[key].update(copy.deepcopy(row))
        else:
            self.db.rows[key] = copy.deepcopy(row)

    def update(self, ref, row):
        self.db.rows[(ref.name, ref.doc_id)].update(copy.deepcopy(row))


class Database:
    def __init__(self):
        self.rows, self.lock = {}, threading.RLock()

    def collection(self, name):
        return Collection(self, name)

    def transaction(self):
        return Transaction(self)

    def transactional(self, function):
        def run(tx):
            with self.lock:
                before = copy.deepcopy(self.rows)
                try:
                    return function(tx)
                except Exception:
                    self.rows = before
                    raise
        return run


class Identity:
    def __init__(self):
        self.db = Database()
        self.firestore = self.db
        self.settings = SimpleNamespace(onboarding_required=False)
        self.db.rows[("classes", "class-a")] = {"school_id": "school-a"}

    @property
    def _transactional(self):
        return self.db.transactional

    def _student_profile(self, subject):
        if subject != "student-a":
            raise IdentityError("inactive", 403, "CLASS_ACCESS_DENIED")
        return {"id": subject, "role": "student"}, "student-uid"

    def _teacher_profile(self, uid):
        raise IdentityError("inactive", 403, "CLASS_ACCESS_DENIED")

    def _guardian_profile(self, uid):
        raise IdentityError("inactive", 403, "CLASS_ACCESS_DENIED")

    def authorize_student_class(self, student_id, class_id):
        if student_id != "student-a" or class_id != "class-a":
            raise IdentityError("not assigned", 403, "CLASS_ACCESS_DENIED")


class OfflineSubmissionTests(unittest.TestCase):
    def setUp(self):
        self.identity = Identity()
        self.assessment = AssessmentDataService(self.identity)
        self.assessment._matching_id_secret = b"synthetic-private-id-key"
        self.problem = {
            "id": "problem-a", "title": "Public title", "prompt": "Question?",
            "hint": "hint", "question_type": "essay", "question_config": {},
        }
        self.assignment = {
            "id": "assignment-a", "class_id": "class-a", "status": "published",
            "snapshot": copy.deepcopy(self.problem), "due_at": None, "starts_at": None,
            "allow_late": False,
        }
        self.identity.db.rows[("assignments", "assignment-a")] = copy.deepcopy(self.assignment)
        self.credential_seed = bytes([93]) * 32
        self.receipt_seed = bytes([94]) * 32
        self.service = self.build_service()
        self.actor = {"role": "student", "id": "student-a"}
        self.device = Ed25519PrivateKey.from_private_bytes(bytes([72]) * 32)
        code = self.service.issue_code(
            self.actor, {"app_id": APPS["student"], "assignment_ids": ["assignment-a"]}
        )["registration_code"]
        request = {
            "protocol": 1, "app_id": APPS["student"], "registration_code": code,
            "request_id": str(uuid.uuid4()), "device_id": str(uuid.uuid4()),
            "device_public_key": base64.b64encode(
                self.device.public_key().public_bytes(
                    serialization.Encoding.Raw, serialization.PublicFormat.Raw)
            ).decode(),
        }
        self.credential = self.service.redeem(request)["credential"]
        self.grant = json.loads(self.credential["payload"])

    def build_service(self, receipt=True):
        env = {
            "THINKGROW_OFFLINE_ENROLLMENT_ENABLED": "true",
            "THINKGROW_OFFLINE_CREDENTIAL_KEY_ID": "synthetic-credential",
            "THINKGROW_OFFLINE_CREDENTIAL_KEY": base64.b64encode(self.credential_seed).decode(),
            "THINKGROW_OFFLINE_RECEIPT_KEY_ID": "synthetic-receipt" if receipt else "",
            "THINKGROW_OFFLINE_RECEIPT_KEY": base64.b64encode(self.receipt_seed).decode() if receipt else "",
        }
        with patch.dict(os.environ, env, clear=False):
            service = OfflineDeviceService(
                self.identity, lambda: self.assessment, lambda: self.identity, lambda: self.identity)
        service.enabled = True
        return service

    # ------------------------------------------------------------------ helpers
    def set_assignment(self, **changes):
        self.assignment.update(changes)
        self.identity.db.rows[("assignments", "assignment-a")] = copy.deepcopy(self.assignment)

    def revision(self):
        from cloud.offline_lessons import project_question
        question = project_question(self.problem, self.actor, "assignment-a",
                                    self.assessment.matching_id_secret())
        public = {
            "school_id": "school-a", "class_id": "class-a", "assignment_id": "assignment-a",
            **question,
            "starts_ms": milliseconds(self.assignment.get("starts_at")),
            "due_ms": milliseconds(self.assignment.get("due_at")),
            "allow_late": self.assignment.get("allow_late") is True,
        }
        return hashlib.sha256(compact(public).encode("utf-8")).hexdigest()

    def operation(self, *, protocol=2, created_ms=None, assignment_id="assignment-a",
                  body="frozen answer", structured_answer=None, package_revision=None,
                  payload_hash=None, **overrides):
        if created_ms is None and protocol == 2:
            created_ms = int(time.time() * 1000)
        answer = {
            "school_id": "school-a", "class_id": "class-a", "assignment_id": assignment_id,
            "package_revision": package_revision or self.revision(),
            "base_answer_revision": 0,
            "body": compact({"format": 1, "body": body, "structured_answer": structured_answer}),
            "blobs": [],
        }
        operation = {
            "protocol": protocol,
            "operation_id": str(uuid.uuid4()),
            "origin_device_id": self.grant["device_id"],
            "device_seq": 1,
            "subject_id": self.grant["subject_id"],
            "app_id": self.grant["app_id"],
            "credential_epoch": self.grant["epoch"],
            "kind": "submission",
            "answer": answer,
            "draft_revision": 1,
            "payload_hash": payload_hash or hashlib.sha256(compact(answer).encode("utf-8")).hexdigest(),
        }
        if protocol == 2:
            operation["created_ms"] = created_ms
        operation.update(overrides)
        return operation

    def envelope(self, operation):
        proof = self.device.sign(OPERATION_DOMAIN + compact(operation).encode("utf-8"))
        return {"operation": operation, "proof": base64.b64encode(proof).decode()}

    def make_credential(self, issued_ms, expires_ms):
        grant = {**self.grant, "issued_ms": issued_ms, "expires_ms": expires_ms}
        raw = compact(grant)
        return {
            "key_id": self.service.key_id,
            "payload": raw,
            "signature": encode(self.service.signer.sign(b"thinkgrow.credential.v1\0" + raw.encode("utf-8"))),
        }

    def submit(self, operation, credential=None):
        return receive(self.service, {
            "credential": credential or self.credential,
            "envelope": self.envelope(operation),
        })

    def answers(self):
        return self.identity.db.rows.get(("answers", "assignment-a__student-a"))

    def versions(self):
        return [
            row for (name, _), row in self.identity.db.rows.items()
            if name == "answerVersions" and row.get("answer_id") == "assignment-a__student-a"
        ]

    def ledger(self, operation):
        key = ("offlineSubmissionOperations", f"{self.grant['device_id']}__{operation['operation_id']}")
        return self.identity.db.rows.get(key)

    # -------------------------------------------------------------------- tests
    def test_receives_protocol2_submission_and_signs_receipt(self):
        operation = self.operation(created_ms=int(time.time() * 1000) - 1000)
        result = self.submit(operation)
        signed = result["receipt"]
        self.assertEqual(set(signed), {"key_id", "payload", "signature"})
        self.service.receipt_signer.public_key().verify(
            base64.b64decode(signed["signature"]), RECEIPT_DOMAIN + signed["payload"].encode("utf-8"))
        receipt = json.loads(signed["payload"])
        self.assertEqual(list(receipt), [
            "protocol", "operation_id", "origin_device_id", "subject_id", "payload_hash",
            "destination", "receipt_id", "server_received_ms"])
        self.assertEqual(receipt["protocol"], 1)
        self.assertEqual(receipt["operation_id"], operation["operation_id"])
        self.assertEqual(receipt["origin_device_id"], self.grant["device_id"])
        self.assertEqual(receipt["subject_id"], self.grant["subject_id"])
        self.assertEqual(receipt["payload_hash"], operation["payload_hash"])
        self.assertEqual(receipt["destination"], "online")
        uuid.UUID(receipt["receipt_id"])
        self.assertIs(type(receipt["server_received_ms"]), int)
        versions = self.versions()
        self.assertEqual(len(versions), 1)
        self.assertEqual(versions[0]["input_mode"], "student_offline")
        answer = self.answers()
        self.assertEqual(answer["submission_status"], "submitted")
        self.assertIsNotNone(answer["offline_submitted_at"])
        self.assertFalse(answer["offline_arrived_late"])
        self.assertEqual(self.ledger(operation)["receipt"], signed)

    def test_retry_returns_identical_receipt(self):
        operation = self.operation()
        first = self.submit(operation)
        second = self.submit(operation)
        self.assertEqual(first, second)
        self.assertEqual(len(self.versions()), 1)

    def test_same_operation_different_payload_conflicts(self):
        operation = self.operation()
        self.submit(operation)
        changed = copy.deepcopy(operation)
        changed["answer"]["body"] = compact({"format": 1, "body": "different", "structured_answer": None})
        changed["payload_hash"] = hashlib.sha256(compact(changed["answer"]).encode("utf-8")).hexdigest()
        with self.assertRaises(IdentityError) as caught:
            self.submit(changed)
        self.assertEqual(caught.exception.status, 409)
        self.assertEqual(caught.exception.code, "OFFLINE_CONFLICT")
        self.assertIn("remote_snapshot", caught.exception.__dict__)
        self.assertEqual(len(self.versions()), 1)

    def test_protocol1_operation_without_created_ms_is_accepted(self):
        operation = self.operation(protocol=1)
        self.assertNotIn("created_ms", operation)
        result = self.submit(operation)
        receipt = json.loads(result["receipt"]["payload"])
        self.assertEqual(receipt["protocol"], 1)
        self.assertEqual(len(self.versions()), 1)
        self.assertIsNone(self.answers()["offline_submitted_at"])
        self.assertFalse(self.answers()["offline_arrived_late"])

    def test_unknown_or_reordered_fields_and_bad_proof_rejected(self):
        extra = self.operation()
        extra["extra"] = 1
        with self.assertRaises(IdentityError) as caught:
            self.submit(extra)
        self.assertEqual(caught.exception.status, 400)

        operation = self.operation()
        envelope = self.envelope(operation)
        envelope["proof"] = base64.b64encode(b"\x00" * 64).decode()
        with self.assertRaises(IdentityError) as caught:
            receive(self.service, {"credential": self.credential, "envelope": envelope})
        self.assertEqual(caught.exception.code, "OFFLINE_DEVICE_PROOF_REJECTED")

        mismatch = self.operation(payload_hash="0" * 64)
        with self.assertRaises(IdentityError) as caught:
            self.submit(mismatch)
        self.assertEqual(caught.exception.code, "OFFLINE_DEVICE_PROOF_REJECTED")

        ordered = self.operation()
        reordered = dict(reversed(list(ordered.items())))
        proof = self.device.sign(OPERATION_DOMAIN + compact(reordered).encode("utf-8"))
        with self.assertRaises(IdentityError) as caught:
            receive(self.service, {"credential": self.credential,
                                   "envelope": {"operation": reordered,
                                                "proof": base64.b64encode(proof).decode()}})
        self.assertEqual(caught.exception.code, "OFFLINE_DEVICE_PROOF_REJECTED")
        self.assertEqual(self.versions(), [])

    def test_revoked_device_and_out_of_scope_assignment_rejected(self):
        row = self.identity.db.rows[("offlineDevices", self.grant["device_id"])]
        row["revoked"] = True
        with self.assertRaises(IdentityError) as caught:
            self.submit(self.operation())
        self.assertEqual(caught.exception.code, "OFFLINE_DEVICE_REVOKED")
        row["revoked"] = False

        with self.assertRaises(IdentityError) as caught:
            self.submit(self.operation(assignment_id="assignment-b"))
        self.assertEqual(caught.exception.code, "OFFLINE_SCOPE_DENIED")

        cross_school = self.operation()
        cross_school["answer"]["school_id"] = "other-school"
        cross_school["payload_hash"] = hashlib.sha256(
            compact(cross_school["answer"]).encode("utf-8")).hexdigest()
        with self.assertRaises(IdentityError) as caught:
            self.submit(cross_school)
        self.assertEqual(caught.exception.code, "OFFLINE_SCOPE_DENIED")
        self.assertEqual(self.versions(), [])

    def test_late_arrival_within_grace_is_on_time(self):
        now = int(time.time() * 1000)
        due = now - 30_000
        created = now - 60_000
        issued = created - 60_000
        self.set_assignment(due_at=datetime.fromtimestamp(due / 1000, tz=timezone.utc).isoformat())
        credential = self.make_credential(issued, issued + WEEK)
        self.submit(self.operation(created_ms=created), credential=credential)
        answer = self.answers()
        self.assertTrue(answer["offline_arrived_late"])
        self.assertIsNotNone(answer["offline_submitted_at"])
        self.assertEqual(len(self.versions()), 1)

    def test_late_arrival_after_grace_is_rejected(self):
        now = int(time.time() * 1000)
        due = now - OFFLINE_LATE_GRACE_MS - 3600_000
        created = due - 60_000
        issued = created - 60_000
        self.set_assignment(due_at=datetime.fromtimestamp(due / 1000, tz=timezone.utc).isoformat())
        credential = self.make_credential(issued, issued + WEEK)
        with self.assertRaises(IdentityError) as caught:
            self.submit(self.operation(created_ms=created), credential=credential)
        self.assertEqual(caught.exception.code, "DEADLINE_EXCEEDED")
        self.assertIn("remote_snapshot", caught.exception.__dict__)
        self.assertEqual(self.versions(), [])

    def test_created_after_due_is_rejected(self):
        now = int(time.time() * 1000)
        issued = now - 60_000
        self.set_assignment(due_at=datetime.fromtimestamp((now - 30_000) / 1000, tz=timezone.utc).isoformat())
        credential = self.make_credential(issued, issued + WEEK)
        with self.assertRaises(IdentityError) as caught:
            self.submit(self.operation(created_ms=now), credential=credential)
        self.assertEqual(caught.exception.code, "DEADLINE_EXCEEDED")
        self.assertEqual(self.versions(), [])

    def test_retry_returns_receipt_after_assignment_closed(self):
        operation = self.operation()
        first = self.submit(operation)
        self.set_assignment(status="closed")
        self.assertEqual(self.submit(operation), first)
        self.assertEqual(len(self.versions()), 1)

    def test_retry_returns_receipt_after_late_grace_expires(self):
        now = int(time.time() * 1000)
        due = now + 60_000
        self.set_assignment(due_at=datetime.fromtimestamp(due / 1000, tz=timezone.utc).isoformat())
        operation = self.operation(created_ms=now)
        first = self.submit(operation)
        later = (due + OFFLINE_LATE_GRACE_MS + 3_600_000) / 1000
        with patch("cloud.offline_submissions.time.time", return_value=later):
            self.assertEqual(self.submit(operation), first)
        self.assertEqual(len(self.versions()), 1)

    def test_retry_returns_receipt_after_package_revision_changes(self):
        operation = self.operation()
        first = self.submit(operation)
        self.set_assignment(snapshot={**self.problem, "prompt": "Changed question"})
        self.assertEqual(self.submit(operation), first)
        self.assertEqual(len(self.versions()), 1)

    def test_closed_assignment_accepts_frozen_submission_before_due(self):
        now = int(time.time() * 1000)
        due = now - 30_000
        created = now - 60_000
        issued = created - 60_000
        self.set_assignment(status="closed",
                            due_at=datetime.fromtimestamp(due / 1000, tz=timezone.utc).isoformat())
        credential = self.make_credential(issued, issued + WEEK)
        self.submit(self.operation(created_ms=created), credential=credential)
        self.assertEqual(len(self.versions()), 1)
        self.assertTrue(self.answers()["offline_arrived_late"])

    def test_teacher_roster_shows_offline_markers(self):
        now = int(time.time() * 1000)
        due = now - 30_000
        created = now - 60_000
        issued = created - 60_000
        self.set_assignment(due_at=datetime.fromtimestamp(due / 1000, tz=timezone.utc).isoformat())
        credential = self.make_credential(issued, issued + WEEK)
        self.submit(self.operation(created_ms=created), credential=credential)
        self.identity.db.rows[("classMemberships", "m-a")] = {
            "class_id": "class-a", "active": True, "student_id": "student-a", "number": 1}
        self.identity.db.rows[("students", "student-a")] = {"name": "Synthetic"}
        teacher = {"role": "teacher", "id": "teacher-a"}
        with patch.object(self.assessment, "_authorize_teacher_assignment",
                          return_value=(copy.deepcopy(self.assignment), copy.deepcopy(self.problem))):
            report = self.assessment.submissions(teacher, "assignment-a")
        row = next(s for s in report["students"] if s["student_id"] == "student-a")
        self.assertEqual(row["version"]["input_mode"], "student_offline")
        self.assertTrue(row["offline_arrived_late"])
        self.assertEqual(
            row["offline_submitted_at"],
            datetime.fromtimestamp(created / 1000, tz=timezone.utc).isoformat())

    def test_later_web_version_clears_offline_markers(self):
        self.submit(self.operation())
        self.identity.db.rows[("answers", "assignment-a__student-a")]["submission_status"] = "revision_allowed"
        self.assessment.save_answer(self.actor, {
            "assignment_id": "assignment-a", "body": "web rewrite", "structured_answer": None,
            "submit": True, "expected_version": 1,
        })
        answer = self.answers()
        self.assertIsNone(answer["offline_submitted_at"])
        self.assertFalse(answer["offline_arrived_late"])
        self.assertEqual(answer["current_version"], 2)

    def test_closed_assignment_rejects_frozen_submission_after_due(self):
        now = int(time.time() * 1000)
        due = now - 60_000
        created = now - 30_000
        issued = created - 60_000
        self.set_assignment(status="closed",
                            due_at=datetime.fromtimestamp(due / 1000, tz=timezone.utc).isoformat())
        credential = self.make_credential(issued, issued + WEEK)
        with self.assertRaises(IdentityError) as caught:
            self.submit(self.operation(created_ms=created), credential=credential)
        self.assertEqual(caught.exception.code, "DEADLINE_EXCEEDED")
        self.assertEqual(self.versions(), [])

    def test_device_registration_time_is_the_clock_lower_bound(self):
        now = int(time.time() * 1000)
        registration = now - 2 * 86_400_000
        self.identity.db.rows[("offlineDevices", self.grant["device_id"])]["created_ms"] = registration

        issued = registration - 86_400_000
        credential = self.make_credential(issued, issued + WEEK)
        with self.assertRaises(IdentityError) as caught:
            self.submit(self.operation(created_ms=registration - 600_000), credential=credential)
        self.assertEqual(caught.exception.code, "OFFLINE_CLOCK_REJECTED")
        self.assertEqual(self.versions(), [])

        issued = registration + 86_400_000
        credential = self.make_credential(issued, issued + WEEK)
        self.submit(self.operation(created_ms=registration + 3_600_000), credential=credential)
        self.assertEqual(len(self.versions()), 1)

    def test_existing_web_submission_conflicts(self):
        self.assessment.save_answer(self.actor, {
            "assignment_id": "assignment-a", "body": "web answer",
            "structured_answer": None, "submit": True, "expected_version": 0,
        })
        with self.assertRaises(IdentityError) as caught:
            self.submit(self.operation(body="offline answer"))
        self.assertEqual(caught.exception.code, "ALREADY_SUBMITTED")
        self.assertEqual(len(self.versions()), 1)

        operation = self.operation(body="web answer")
        result = self.submit(operation)
        self.assertIn("receipt", result)
        self.assertEqual(len(self.versions()), 1)
        self.assertIsNotNone(self.ledger(operation))

    def test_missing_receipt_key_returns_503(self):
        service = self.build_service(receipt=False)
        self.assertEqual(service.capabilities()["online_receipt_keys"], {})
        with self.assertRaises(IdentityError) as caught:
            receive(service, {"credential": self.credential,
                              "envelope": self.envelope(self.operation())})
        self.assertEqual(caught.exception.status, 503)
        self.assertEqual(caught.exception.code, "OFFLINE_NOT_CONFIGURED")
        self.assertEqual(self.versions(), [])

    def test_capabilities_lists_online_receipt_key(self):
        public = self.service.receipt_signer.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        self.assertEqual(self.service.capabilities()["online_receipt_keys"],
                         {self.service.receipt_key_id: encode(public)})
        self.assertNotIn(base64.b64encode(self.receipt_seed).decode(),
                         json.dumps(self.service.capabilities()))

    def test_rust_fixture_operation_verifies(self):
        fixture = json.loads((Path(__file__).parent / "fixtures" / "offline-signed-v1.json")
                             .read_text(encoding="utf-8"))
        credential = fixture["credential"]
        Ed25519PublicKey.from_public_bytes(base64.b64decode(fixture["issuer_public_key"])).verify(
            base64.b64decode(credential["signature"]),
            b"thinkgrow.credential.v1\0" + credential["payload"].encode("utf-8"))
        grant = json.loads(credential["payload"])
        operation = verify_operation(fixture["envelope"], grant, now=20_000)
        self.assertEqual(compact(operation), compact(fixture["envelope"]["operation"]))
        self.assertNotIn("created_ms", operation)
        self.assertEqual(operation["payload_hash"],
                         hashlib.sha256(compact(operation["answer"]).encode("utf-8")).hexdigest())


if __name__ == "__main__":
    unittest.main()
