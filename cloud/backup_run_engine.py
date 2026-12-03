"""Run engine of the backup service (lease, phase loop, documents, verify), split out as a mixin.

``BackupService`` in ``cloud/backup_service.py`` inherits ``BackupRunEngineMixin``.
Rule: this module never imports ``cloud.backup_service`` (that module imports this one).
"""
import hmac
import time
from datetime import timedelta

from . import backup_manifest as M
from .backup_snapshot import MODE as SNAPSHOT_MODE, SnapshotReader, epoch_string
from .identity import IdentityError, _timestamp
from .backup_shared import (LEASE_SECONDS, MAX_QUERY_CHUNK, MAX_SNAPSHOT_RESTARTS, RUN_COMPLETE,
                            RUN_FAILED, RUN_RUNNING, RUN_STALE, _LOGGER, _in_chunks, _now)


class BackupRunEngineMixin:
    """Run engine methods of ``BackupService``."""

    # ------------------------------------------------------------ run engine
    def _patch(self, ref, update):
        update = dict(update)
        update["updated_at"] = _now()
        ref.update(update)
        return ref.get().to_dict() or {}

    def _claim_lease(self, ref):
        now = _now()
        state = {"busy": False, "complete": False}

        @self.identity._transactional
        def claim(transaction):
            snap = ref.get(transaction=transaction)
            if not snap.exists:
                raise IdentityError("백업 실행을 찾을 수 없습니다.", 404, "BACKUP_RUN_NOT_FOUND")
            data = snap.to_dict() or {}
            if data.get("status") == RUN_COMPLETE:
                state["complete"] = True
                return
            lease = _timestamp(data.get("lease_expires_at"))
            if data.get("status") == RUN_RUNNING and lease and lease > time.time():
                state["busy"] = True
                return
            transaction.update(ref, {"lease_expires_at": now + timedelta(seconds=LEASE_SECONDS),
                                     "attempts": int(data.get("attempts", 0)) + 1})

        claim(self.db.transaction())
        if state["busy"]:
            raise IdentityError("다른 백업 작업이 진행 중입니다. 잠시 후 다시 시도해 주세요.", 409, "BACKUP_BUSY")
        return state["complete"]

    def _progress(self, ref, status):
        run = ref.get().to_dict() or {}
        effective = status or run.get("status")
        return {
            "run_id": ref.id,
            "status": effective,
            "phase": run.get("phase"),
            "documents": int((run.get("counts") or {}).get("documents", 0)),
            "media_objects": int((run.get("counts") or {}).get("media_objects", 0)),
            "manifest_sha256": run.get("manifest_sha256"),
            "error_code": run.get("error_code"),
            "resumable": effective == RUN_RUNNING,
        }

    def _advance_run(self, ref, owner_id, deadline):
        start = time.monotonic()
        if self._claim_lease(ref):
            return self._progress(ref, RUN_COMPLETE)
        try:
            while True:
                token = None
                try:
                    snap = ref.get()
                    run = snap.to_dict() or {}
                    consistency = run.get("consistency") or {}
                    epoch = consistency.get("epoch")
                    if consistency.get("mode") != SNAPSHOT_MODE:
                        raise IdentityError("기존 백업은 고정 시점을 보장하지 않습니다. 새 백업을 시작해 주세요.", 409,
                                            "BACKUP_SNAPSHOT_UNAVAILABLE")
                    if not epoch:
                        epoch = epoch_string(getattr(snap, "read_time", None))
                        self._patch(ref, {"consistency": {"mode": SNAPSHOT_MODE, "epoch": epoch, "touched": []}})
                    token = self._source_reader.set(SnapshotReader(self.db, epoch))
                    self._check_current_access(owner_id, run.get("scope", {}).get("owned_classes", []))
                    result = self._advance_loop(ref, owner_id, start, deadline)
                    break
                except IdentityError as error:
                    if error.code == "BACKUP_SNAPSHOT_EXPIRED" and self._restart_plan_snapshot(ref):
                        continue
                    raise
                finally:
                    if token is not None:
                        self._source_reader.reset(token)
        except IdentityError as error:
            self._mark_failed(ref, error.code)
            raise
        except Exception as error:
            phase = None
            try:
                phase = (ref.get().to_dict() or {}).get("phase")
            except Exception:
                pass
            _LOGGER.exception("Backup step failed run_id=%s phase=%s error_class=%s",
                              getattr(ref, "id", None), phase, type(error).__name__)
            # Not marked failed: release the lease so the next tick retries at once.
            try:
                ref.update({"lease_expires_at": None})
            except Exception:
                pass
            raise IdentityError("백업 단계를 처리하지 못했습니다. 잠시 후 다시 시도됩니다.", 503,
                                "BACKUP_STEP_FAILED") from error
        if result.get("status") == RUN_RUNNING:
            # Yield the lease so the same client (or a later scheduler tick) can
            # resume immediately; concurrent workers are still serialized by the
            # atomic transaction in _claim_lease.
            ref.update({"lease_expires_at": None})
        return result

    def _restart_plan_snapshot(self, ref):
        """Re-take the read time when a run expired before writing anything."""
        snap = ref.get()
        run = snap.to_dict() or {}
        consistency = run.get("consistency") or {}
        if run.get("status") != RUN_RUNNING or run.get("phase") != "plan":
            return False
        if (int((run.get("counts") or {}).get("documents", 0)) != 0 or consistency.get("touched")
                or run.get("plan_object") or run.get("plan_sha256") or run.get("fragments")):
            return False
        restarts = int(consistency.get("restarts") or 0)
        if restarts >= MAX_SNAPSHOT_RESTARTS:
            return False
        epoch = epoch_string(getattr(snap, "read_time", None))
        _LOGGER.warning("Backup plan snapshot expired; restarting run_id=%s restart=%d",
                        getattr(ref, "id", None), restarts + 1)
        self._patch(ref, {"consistency": {"mode": SNAPSHOT_MODE, "epoch": epoch, "touched": [],
                                          "restarts": restarts + 1}})
        return True

    def _advance_loop(self, ref, owner_id, start, deadline):
        plan_cache = None
        while True:
            self._source_reader.get().check_age()
            run = ref.get().to_dict() or {}
            if run.get("status") == RUN_STALE:
                return self._progress(ref, RUN_STALE)
            if time.monotonic() - start >= deadline:
                return self._progress(ref, RUN_RUNNING)
            phase = run.get("phase")
            if phase == "plan":
                plan_cache = self._build_plan(ref, run, owner_id)
                self._patch(ref, {"phase": "documents"})
            elif phase == "documents":
                plan_cache = plan_cache or self._load_plan(ref, run)
                if not self._advance_documents(ref, run, plan_cache, start, deadline):
                    return self._progress(ref, RUN_RUNNING)
                if (ref.get().to_dict() or {}).get("status") == RUN_STALE:
                    return self._progress(ref, RUN_STALE)
                self._patch(ref, {"phase": "media"})
            elif phase == "media":
                plan_cache = plan_cache or self._load_plan(ref, run)
                if not self._advance_media(ref, run, plan_cache, start, deadline):
                    return self._progress(ref, RUN_RUNNING)
                self._patch(ref, {"phase": "verify"})
            elif phase == "verify":
                if not self._advance_verify(ref, run, start, deadline):
                    return self._progress(ref, RUN_RUNNING)
                self._patch(ref, {"phase": "manifest"})
            elif phase == "manifest":
                self._finalize_manifest(ref)
                return self._progress(ref, RUN_COMPLETE)
            else:
                raise IdentityError("백업 실행 상태를 확인할 수 없습니다.", 503, "BACKUP_STATE_INVALID")

    def _mark_failed(self, ref, code):
        try:
            ref.update({"status": RUN_FAILED, "error_code": code or "BACKUP_FAILED",
                        "lease_expires_at": None, "updated_at": _now()})
        except Exception:
            pass

    def _fingerprint(self, records):
        return M.sha256_hex(M.canonical_bytes(sorted(records, key=lambda item: item["id"])))

    @staticmethod
    def _chunk_offsets(plan):
        offsets = []
        total = 0
        for task in plan["tasks"]:
            offsets.append(total)
            total += len(list(_in_chunks(task["ids"], MAX_QUERY_CHUNK))) if task.get("ids") else 0
        return offsets, total

    def _advance_documents(self, ref, run, plan, start, deadline):
        tasks = plan["tasks"]
        offsets, _total = self._chunk_offsets(plan)
        cursor = run.get("cursor") or {}
        task_index = int(cursor.get("task", 0))
        chunk_index = int(cursor.get("chunk", 0))
        fragments = {int(entry["seq"]): entry for entry in (run.get("fragments") or [])}
        epoch = (run.get("consistency") or {}).get("epoch")
        touched = list((run.get("consistency") or {}).get("touched") or [])

        while task_index < len(tasks):
            if time.monotonic() - start >= deadline:
                self._persist_documents(ref, task_index, chunk_index, cursor, fragments, epoch, touched)
                return False
            task = tasks[task_index]
            chunks = list(_in_chunks(task["ids"], MAX_QUERY_CHUNK)) if task.get("ids") else []
            if chunk_index >= len(chunks):
                task_index += 1
                chunk_index = 0
                continue
            seq = offsets[task_index] + chunk_index
            if seq not in fragments:
                records = self._records_for_ids(task, chunks[chunk_index])
                _fragment, payload = M.build_fragment(ref.id, seq, "documents", task["collection"], records,
                                                      created_at=plan["epoch"])
                entry = self._write_object_once(self._backup_bucket(), M.fragment_object_path(ref.id, seq), payload,
                                                "application/json")
                entry.update({"seq": seq, "collection": task["collection"], "kind": "documents", "count": len(records)})
                fragments[seq] = entry
                if self._fingerprint(self._records_for_ids(task, chunks[chunk_index])) != self._fingerprint(records):
                    touched.append({"collection": task["collection"], "detected_at": M._iso(_now())})
                    self._persist_documents(ref, task_index, chunk_index, cursor, fragments, epoch, touched)
                    self._patch(ref, {"status": RUN_STALE, "phase": "stale"})
                    return True
            chunk_index += 1
            self._persist_documents(ref, task_index, chunk_index, cursor, fragments, epoch, touched)
        return True

    def _persist_documents(self, ref, task_index, chunk_index, cursor, fragments, epoch, touched):
        ordered = [fragments[key] for key in sorted(fragments)]
        current = ref.get().to_dict() or {}
        media_objects = int((current.get("counts") or {}).get("media_objects", 0))
        consistency = {"mode": SNAPSHOT_MODE, "epoch": epoch, "touched": touched}
        restarts = int((current.get("consistency") or {}).get("restarts") or 0)
        if restarts:
            consistency["restarts"] = restarts
        self._patch(ref, {
            "cursor": {"task": task_index, "chunk": chunk_index,
                       "media": int(cursor.get("media", 0)), "verify": int(cursor.get("verify", 0))},
            "fragments": ordered, "next_seq": len(ordered),
            "counts": {"documents": sum(int(entry["count"]) for entry in ordered),
                       "media_objects": media_objects},
            "consistency": consistency,
        })

    def _advance_verify(self, ref, run, start, deadline):
        entries = []
        for entry in run.get("fragments") or []:
            entries.append(("fragment", entry))
        for entry in run.get("media") or []:
            entries.append(("media", entry))
        verify_cursor = int((run.get("cursor") or {}).get("verify", 0))
        bucket = self._backup_bucket()
        while verify_cursor < len(entries):
            if time.monotonic() - start >= deadline:
                self._patch(ref, {"cursor": {"task": int((run.get("cursor") or {}).get("task", 0)),
                                             "chunk": int((run.get("cursor") or {}).get("chunk", 0)),
                                             "media": int((run.get("cursor") or {}).get("media", 0)),
                                             "verify": verify_cursor}})
                return False
            kind, entry = entries[verify_cursor]
            data, blob = self._read_object(bucket, entry["object"])
            if blob.size != entry["bytes"] or not hmac.compare_digest(M.sha256_hex(data), entry["sha256"]):
                raise IdentityError("백업 조각 검증에 실패했습니다.", 503, "BACKUP_VERIFICATION_FAILED")
            verify_cursor += 1
            self._patch(ref, {"cursor": {"task": int((run.get("cursor") or {}).get("task", 0)),
                                         "chunk": int((run.get("cursor") or {}).get("chunk", 0)),
                                         "media": int((run.get("cursor") or {}).get("media", 0)),
                                         "verify": verify_cursor}})
        return True

    def _finalize_manifest(self, ref):
        run = ref.get().to_dict() or {}
        self._source_reader.get().check_age()
        self._check_current_access(run["owner_id"], run.get("scope", {}).get("owned_classes", []))
        consistency = run.get("consistency") or {"mode": "read_once_and_reverify", "epoch": None, "touched": []}
        fragments = sorted(run.get("fragments") or [], key=lambda entry: int(entry["seq"]))
        media = sorted(run.get("media") or [], key=lambda entry: (entry["collection"], entry["id"]))
        counts_by_collection = {}
        for entry in fragments:
            counts_by_collection[entry["collection"]] = counts_by_collection.get(entry["collection"], 0) + int(entry["count"])
        scope = dict(run.get("scope") or {})
        scope["collections"] = sorted(
            ({"collection": name, "expected_documents": count} for name, count in counts_by_collection.items()),
            key=lambda item: item["collection"])
        manifest = M.build_manifest(ref.id, run["owner_id"], fragments, media,
                                    scope, consistency, run.get("created_at"), _now())
        M.validate_manifest(manifest)
        payload = M.canonical_bytes(manifest)
        entry = self._write_object_once(self._backup_bucket(), M.manifest_object_path(ref.id), payload,
                                        "application/json")
        self._patch(ref, {"manifest_object": entry["object"], "manifest_sha256": entry["sha256"],
                          "status": RUN_COMPLETE, "phase": "done", "completed_at": _now(), "lease_expires_at": None})
