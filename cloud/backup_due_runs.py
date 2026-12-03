"""Scheduling section of the backup service (lesson-close and due runs), split out as a mixin.

``BackupService`` in ``cloud/backup_service.py`` inherits ``BackupDueRunsMixin``.
Rule: this module never imports ``cloud.backup_service`` (that module imports this one).
"""
import re
import time
from datetime import timedelta

from .identity import IdentityError, _timestamp
from .backup_shared import (DEFAULT_OPERATOR_DEADLINE, POLICY_COLLECTION, RUN_COLLECTION,
                            RUN_COMPLETE, RUN_STALE, _LOGGER, _now)
from . import core_store


class BackupDueRunsMixin:
    """Scheduled and lesson-close run methods of ``BackupService``."""

    # ------------------------------------------------------------- scheduling
    def run_lesson_backup(self, actor, lesson_id, *, deadline_seconds=3):
        """Advance a durable lesson-close request without reopening the lesson."""
        owner_id = self._teacher(actor)
        if not isinstance(lesson_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", lesson_id):
            raise IdentityError("수업 ID를 확인해 주세요.", 400, "BACKUP_REQUEST_INVALID")
        ref = self.db.collection("lessons").document(lesson_id)
        lesson = ref.get().to_dict() or {}
        room = core_store.class_doc(self.db, str(lesson.get("class_id") or "missing")).get().to_dict() or {}
        if lesson.get("teacher_id") != owner_id or room.get("owner_id") != owner_id:
            raise IdentityError("본인 수업의 백업만 진행할 수 있습니다.", 403, "BACKUP_ACCESS_DENIED")
        result = {"backup": lesson.get("backup_state", "not_created"),
                  "backup_run_id": lesson.get("backup_run_id"),
                  "backup_error": lesson.get("backup_error"),
                  "backup_pending": lesson.get("backup_pending") is True}
        if not lesson.get("closed_at") or lesson.get("backup_pending") is not True:
            return result
        policy = self.get_policy(actor)
        if not policy.get("schedulable") or policy.get("backup_on_lesson_close") is not True:
            return {**result, "backup_error": "BACKUP_POLICY_NOT_CONFIRMED"}
        if self.settings.onboarding_required:
            from .account_setup import AccountSetupService
            AccountSetupService(self.identity).require_owners([owner_id])
        if (_timestamp(lesson.get("backup_retry_after")) or 0) > time.time():
            return result
        key = "lesson-close:" + lesson_id
        run_id = self._run_id_for(owner_id, key)
        state, error_code, pending = "pending", None, True
        try:
            progress = self._run_for_owner(owner_id, source="lesson-close",
                                           deadline=self._deadline(deadline_seconds, 3),
                                           run_id=run_id, idempotency_key=key)
            if progress.get("status") == RUN_COMPLETE:
                state, pending = "saved", False
            elif progress.get("status") == RUN_STALE:
                state, pending, error_code = "failed", False, "BACKUP_STALE"
        except IdentityError as error:
            state, error_code = "failed", error.code
            pending = error.status >= 500 or error.code == "BACKUP_BUSY"
        except Exception:
            state, error_code = "failed", "BACKUP_UNAVAILABLE"

        @self.identity._transactional
        def record(tx):
            current = ref.get(transaction=tx).to_dict() or {}
            run = self.db.collection(RUN_COLLECTION).document(run_id).get(transaction=tx).to_dict() or {}
            # A concurrent worker can complete between our request and this
            # write. The ledger wins; never regress a completed status.
            effective_state, effective_pending, effective_error = state, pending, error_code
            if current.get("backup_state") == "saved" or (run.get("owner_id") == owner_id and run.get("status") == RUN_COMPLETE):
                effective_state, effective_pending, effective_error = "saved", False, None
            attempts = int(current.get("backup_attempts", 0)) + 1
            retry_after = (_now() + timedelta(seconds=min(900, 30 * 2 ** min(attempts - 1, 5)))) if effective_error and effective_pending else None
            tx.update(ref, {"backup_state": effective_state, "backup_pending": effective_pending,
                            "backup_run_id": run_id, "backup_error": effective_error,
                            "backup_attempts": attempts, "backup_retry_after": retry_after,
                            "backup_updated_at": _now()})
            return {"backup": effective_state, "backup_pending": effective_pending,
                    "backup_run_id": run_id, "backup_error": effective_error}
        return record(self.db.transaction())

    def run_due(self, *, deadline_seconds=DEFAULT_OPERATOR_DEADLINE):
        """Operator-only: advance at most one run per teacher's own local period.

        The global scheduler tick is unchanged and runs at least hourly. For each
        enabled policy this rechecks the *current* policy and dispatches only when
        the teacher's own cadence (daily/weekly), timezone and time-of-day say the
        local period is due. Retries in the same period reuse the identical run id
        and resume the same unfinished run; a completed run is skipped. An expired
        snapshot fails closed under the same period key rather than starting
        another snapshot and claiming success.
        """
        try:
            deadline = int(deadline_seconds)
        except (TypeError, ValueError):
            raise IdentityError("정기 실행 기한을 확인해 주세요.", 400, "BACKUP_REQUEST_INVALID")
        deadline = max(1, min(deadline, 55))
        start = time.monotonic()
        started = []
        skipped = []
        lesson_results = []
        # These requests are independent of the teacher's daily/weekly clock.
        # Only outstanding lessons are scanned; completion removes the queue flag.
        for snap in self.db.collection("lessons").where("backup_pending", "==", True).stream():
            remaining = int(deadline - (time.monotonic() - start))
            if remaining < 3:
                break
            row = snap.to_dict() or {}
            try:
                result = self.run_lesson_backup({"id": row.get("teacher_id"), "role": "teacher"},
                                                snap.id, deadline_seconds=min(remaining, 10))
                lesson_results.append({"lesson_id": snap.id, **result})
            except Exception as error:
                lesson_results.append({"lesson_id": snap.id, "backup": "pending",
                                       "backup_error": getattr(error, "code", "BACKUP_UNAVAILABLE")})
        for snap in self.db.collection(POLICY_COLLECTION).where("enabled", "==", True).stream():
            run_id = None
            try:
                owner_id = snap.id
                if int(deadline - (time.monotonic() - start)) < 3:
                    skipped.append({"owner_id": owner_id, "reason": "deadline"})
                    break
                # The listing may be older than a withdrawal/deletion. Gate every
                # tick with the current policy, including retries of existing runs.
                current = self.db.collection(POLICY_COLLECTION).document(owner_id).get()
                policy = self._normalize_policy(current.to_dict() or {}, owner_id)
                if not policy.get("schedulable"):
                    skipped.append({"owner_id": owner_id, "reason": "policy_not_confirmed"})
                    continue
                due, idempotency_key = self._due_period(policy["schedule"])
                if not due:
                    skipped.append({"owner_id": owner_id, "reason": "not_due"})
                    continue
                try:
                    self._teacher_uid(owner_id)
                except IdentityError as error:
                    skipped.append({"owner_id": owner_id, "reason": error.code})
                    continue
                if self.settings.onboarding_required:
                    try:
                        from .account_setup import AccountSetupService
                        AccountSetupService(self.identity).require_owners([owner_id])
                    except IdentityError:
                        skipped.append({"owner_id": owner_id, "reason": "school_confirmation_withdrawn"})
                        continue
                remaining = int(deadline - (time.monotonic() - start))
                if remaining < 3:
                    skipped.append({"owner_id": owner_id, "reason": "deadline"})
                    break
                # Re-read after account/school gates and immediately before deriving
                # the run key. A policy change during those checks must stop dispatch.
                latest = self.db.collection(POLICY_COLLECTION).document(owner_id).get()
                if not latest.exists:
                    skipped.append({"owner_id": owner_id, "reason": "policy_not_confirmed"})
                    continue
                latest_policy = self._normalize_policy(latest.to_dict() or {}, owner_id)
                if not latest_policy.get("schedulable"):
                    skipped.append({"owner_id": owner_id, "reason": "policy_not_confirmed"})
                    continue
                latest_due, latest_key = self._due_period(latest_policy["schedule"])
                if not latest_due:
                    skipped.append({"owner_id": owner_id, "reason": "not_due"})
                    continue
                if latest_key != idempotency_key:
                    skipped.append({"owner_id": owner_id, "reason": "policy_changed"})
                    continue
                policy = latest_policy
                run_id = self._run_id_for(owner_id, idempotency_key)
                existing = self.db.collection(RUN_COLLECTION).document(run_id).get()
                previous = existing.to_dict() or {}
                if previous.get("owner_id") == owner_id and previous.get("status") == RUN_COMPLETE:
                    skipped.append({"owner_id": owner_id, "run_id": run_id, "reason": "already_complete"})
                    continue
                try:
                    started.append(self._run_for_owner(owner_id, source="scheduler", deadline=remaining,
                                                       run_id=run_id, idempotency_key=idempotency_key))
                except IdentityError as error:
                    skipped.append({"owner_id": owner_id, "reason": error.code})
            except Exception as error:
                if isinstance(error, IdentityError):
                    code = error.code
                else:
                    code = "BACKUP_UNAVAILABLE"
                    _LOGGER.exception("Scheduled backup failed owner_id=%s run_id=%s error_class=%s",
                                      owner_id, run_id, type(error).__name__)
                skipped.append({"owner_id": owner_id, "run_id": run_id, "reason": code})
        return {"started": len(started), "runs": started, "skipped": skipped,
                "lesson_backups": lesson_results}
