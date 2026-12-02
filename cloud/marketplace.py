"""Unified marketplace search, detail and file-download layer.

Reuses the existing problem-share and game-share contracts. This module never
creates a new storage system: it reads the already-published snapshots, enforces
teacher session / publish state / approval binding on every request, and serves
verified file bytes without exposing internal storage paths.
"""
import copy
import hashlib
import json
import logging
import re
from datetime import datetime, timezone

from urllib.parse import parse_qs, urlsplit

from .identity import IdentityError
from .marketplace_collections import MarketplaceCollectionsMixin
from .marketplace_covers import MarketplaceCovers, MemoryBlobStore
from .marketplace_detail import MarketplaceDetailMixin
from .marketplace_fit import MarketplaceFitMixin
from .marketplace_payments import (has_active_entitlement, require_marketplace_access,
                                   test_price_krw)
from .marketplace_ranking import MarketplaceRankingMixin
from .marketplace_reports import MarketplaceReportsMixin
from .marketplace_search import MarketplaceSearchMixin

from .marketplace_shared import (BUILTIN_GAME_VERSION, COLLECTION_DESCRIPTION_LIMIT,
                                 COLLECTION_ITEM_LIMIT, COLLECTION_KINDS, COLLECTION_NAME_LIMIT,
                                 COLLECTION_SCAN_LIMIT, COPY_JOB_KEY_PATTERN,
                                 COPY_JOB_PENDING_STALE_SECONDS, DEFAULT_PAGE_SIZE,
                                 DURATION_FILTERS, MAX_SCAN_PER_REQUEST, PAGE_SIZES, READY_SOURCES,
                                 REVIEW_FILTERS, _SHARE_TEXT_LIMIT, _duration_bucket,
                                 _game_assignment_visible, _iso_text, _metadata_minutes,
                                 _metadata_text_list, normalize_search_text,
                                 search_blob_from_fields, shared_game_storage_prefix)


class MarketplaceService(MarketplaceFitMixin, MarketplaceSearchMixin, MarketplaceRankingMixin,
                         MarketplaceDetailMixin, MarketplaceReportsMixin,
                         MarketplaceCollectionsMixin):
    """Read-only unified view over existing published shares."""

    def __init__(self, learning_service, game_service, server_game_service=None,
                 payment_service=None, class_materials_service=None, cover_storage=None):
        self.learning = learning_service
        self.games = game_service
        self._server_games = server_game_service
        self.payment_service = payment_service
        self.class_materials = class_materials_service
        self._clock = lambda: datetime.now(timezone.utc)  # tests may replace it
        self._popular_store_value = None
        self._cover_storage = cover_storage
        self._covers_value = None
        # GAME-S1 game content shares need no service here: search and item read the
        # gameContentShares collection directly (public fields only), and a report uses
        # cloud.game_content_shares.report_share, the same rules as the app API.

    def _server_game_service(self):
        if self._server_games is None:
            return None
        return self._server_games() if callable(self._server_games) else self._server_games

    # ---------------------------------------------------------------- helpers
    def _teacher(self, actor):
        teacher_id = self.learning._teacher(actor)  # same guard as both share services
        return teacher_id

    # ------------------------------------------------------------ covers (MKCOVER)
    @property
    def covers(self):
        """Cover documents and bytes. Bytes live in the marketplace materials' bucket when present."""
        if self._covers_value is None:
            storage = self._cover_storage or self.class_materials or MemoryBlobStore()
            self._cover_storage = storage
            self._covers_value = MarketplaceCovers(self.learning.db, storage, self,
                                                   lambda: self._clock())
        return self._covers_value

    def _cover_owner(self, kind, share_id):
        """Owner id of a material that is currently shared (or, for class materials, not withdrawn).

        None when the material does not exist or is not in a shared state. Only used to decide
        who may change a cover; it never reaches a response.
        """
        try:
            share_id = str(share_id or "")
            if kind == "problem":
                return (self._problem_share_doc(share_id) or {}).get("owner_id")
            if kind == "game":
                share = self._game_share_doc(None, share_id)
                if share:
                    return share.get("owner_id")
                service = self._server_game_service()
                if service is not None:
                    snap = service.db.collection("serverGameSubmissions").document(share_id).get()
                    doc = snap.to_dict() if snap.exists else None
                    if doc and doc.get("marketplace_shared") is True:
                        return doc.get("owner_id")
                return None
            if kind == "game_content":
                if not re.fullmatch(r"[0-9a-f]{64}", share_id):
                    return None
                snap = self.learning.db.collection("gameContentShares").document(share_id).get()
                share = snap.to_dict() if snap.exists else None
                return share.get("owner_id") if share and share.get("status") == "published" else None
            if kind == "class_material" and self.class_materials is not None:
                snap = self.class_materials.db.collection("classMaterials").document(share_id).get()
                share = snap.to_dict() if snap.exists else None
                if share and share.get("review_status") != "withdrawn":
                    return share.get("owner_id")
        except IdentityError:
            raise
        except Exception:
            return None
        return None

    def _with_covers(self, rows):
        if getattr(self.learning, "db", None) is None:
            for row in rows:
                if isinstance(row, dict):
                    row["cover"] = None
            return rows
        try:
            self.covers.attach(rows)
        except Exception:
            logging.getLogger(__name__).warning("marketplace_cover_lookup_failed")
        return rows

    def cover_save(self, actor, payload):
        return self.covers.save(actor, payload)

    def cover_read(self, actor, kind, share_id):
        return self.covers.read(actor, kind, share_id)

    def cover_remove(self, actor, payload):
        return self.covers.remove_by_reviewer(actor, payload)

    def covers_mine(self, actor):
        return self.covers.mine(actor)

    def _payment_info(self, actor, kind, share_id, share, owner_id=None):
        teacher_id = self._teacher(actor)
        owner = owner_id or (share.get("owner_id") if isinstance(share, dict) else None)
        if self.payment_service is not None:
            return self.payment_service.access_info(actor, kind, share_id, share, owner)
        price = test_price_krw(share)
        if price is None:
            return {"payment_required": False, "can_access": True,
                    "purchase_available": False, "price_krw": None,
                    "payment_status": "free"}
        entitled = owner == teacher_id or has_active_entitlement(
            self.learning.db, teacher_id, kind, share_id)
        return {"payment_required": owner != teacher_id, "can_access": entitled,
                "purchase_available": False, "price_krw": price,
                "payment_status": "owned" if owner == teacher_id else
                "purchased" if entitled else "test_purchase_required"}

    def _require_share_access(self, actor, kind, share_id):
        teacher_id = self._teacher(actor)
        share = None
        if kind == "problem":
            share = self._problem_share_doc(share_id)
        elif kind == "game":
            share = self._game_share_doc(actor, share_id)
            if share is None:
                snap = self.learning.db.collection("serverGameSubmissions").document(share_id).get()
                share = snap.to_dict() if snap.exists else None
        if share is not None:
            require_marketplace_access(self.learning.db, teacher_id, kind, share_id, share)

    def _problem_share_doc(self, share_id):
        snap = self.learning.db.collection("problemShares").document(share_id).get()
        share = snap.to_dict() if snap.exists else None
        if not share or share.get("status") != "published":
            return None
        return share

    def _game_share_doc(self, actor, share_id):
        """Game shares additionally fail closed on revoked approvals."""
        snap = self.games.db.collection("gameShares").document(share_id).get()
        share = snap.to_dict() if snap.exists else None
        if (not share or share.get("status") != "published"
                or not self.games._share_submission_is_current(share)):
            return None
        return share

    # ------------------------------------------------------- built-in games
    @staticmethod
    def _builtin_game_id(share_id):
        from .game_service import builtin_game_from_market_id
        return builtin_game_from_market_id(share_id)

    @staticmethod
    def _builtin_share(game_id):
        from .game_service import BUILTIN_GAMES, BUILTIN_MARKET_INFO, BUILTIN_MARKET_PUBLISHED_AT
        spec = BUILTIN_GAMES[game_id]
        description, category = BUILTIN_MARKET_INFO.get(game_id, ("", ""))
        tags = ["기본 제공"]
        return {"title": spec["title"], "description": description, "category": category,
                "subject": "", "grade_band": "", "unit": "", "tags": tags,
                "review_status": "approved", "source_type": "builtin",
                "published_at": BUILTIN_MARKET_PUBLISHED_AT,
                "search_blob": search_blob_from_fields(spec["title"], description, "", "", "",
                                                       tags, category)}

    def _builtin_row(self, game_id, library):
        from .game_service import BUILTIN_GAMES, builtin_market_id, builtin_play_kind
        share = self._builtin_share(game_id)
        return {
            "type": "game", "id": builtin_market_id(game_id), "builtin_game_id": game_id,
            "title": share["title"], "description": share["description"],
            "subject": "", "grade_band": "", "category": share["category"],
            "tags": list(share["tags"]), "runtime": "builtin",
            "play_kind": builtin_play_kind(BUILTIN_GAMES[game_id]),
            "source_type": "builtin", "ready_to_run": True, "is_published": True,
            "can_download": False, "can_run": True, "not_ready_reason": None,
            "version": BUILTIN_GAME_VERSION, "package_bytes": None, "file_count": None,
            "published_at": share["published_at"], "is_owner": False, "content_sha256": "",
            "fit": self._fit(share, "game"), "in_library": game_id in library,
            "payment_required": False, "can_access": True, "purchase_available": False,
            "price_krw": None, "payment_status": "free",
        }

    @staticmethod
    def _blob(share):
        stored = share.get("search_blob")
        if isinstance(stored, str) and stored:
            return stored
        # Backward-compatible fallback for documents published before the
        # search-field backfill; computed only from existing public metadata.
        tags = share.get("tags") if isinstance(share.get("tags"), list) else []
        return search_blob_from_fields(
            share.get("title", ""), share.get("description", ""), share.get("subject", ""),
            share.get("grade_band", ""), share.get("unit", ""), tags,
            share.get("category", ""))

    # ------------------------------------------------ A16 copy-and-assign
    @staticmethod
    def _copy_fingerprint(payload):
        keys = ("type", "id", "class_id", "student_id", "starts_at", "due_at",
                "title", "allow_late", "draft", "prompt", "source_version")
        selected = {key: payload.get(key) for key in keys}
        return hashlib.sha256(json.dumps(selected, sort_keys=True, ensure_ascii=False,
                                         separators=(",", ":")).encode("utf-8")).hexdigest()

    @staticmethod
    def _seconds_since(value):
        if isinstance(value, datetime):
            then = value
        elif isinstance(value, str):
            try:
                then = datetime.fromisoformat(value)
            except ValueError:
                return COPY_JOB_PENDING_STALE_SECONDS + 1
        else:
            return COPY_JOB_PENDING_STALE_SECONDS + 1
        if then.tzinfo is None:
            then = then.replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - then).total_seconds()

    def _copy_job_ref(self, teacher_id, key):
        job_id = hashlib.sha256(f"{teacher_id}:{key}".encode("utf-8")).hexdigest()
        return self.learning.db.collection("marketplaceCopyJobs").document(job_id), job_id

    def _claim_copy_job(self, teacher_id, key, fingerprint):
        ref, job_id = self._copy_job_ref(teacher_id, key)
        db = self.learning.db
        now = datetime.now(timezone.utc)

        @self.learning.identity._transactional
        def claim(transaction):
            snap = ref.get(transaction=transaction)
            doc = snap.to_dict() if snap.exists else None
            if doc:
                if doc.get("owner_id") != teacher_id:
                    raise IdentityError("복사 작업 기록을 확인할 수 없습니다.", 409,
                                        "COPY_ASSIGN_CONFLICT")
                if doc.get("request_fingerprint") != fingerprint:
                    raise IdentityError("같은 중복 방지 키로 다른 요청을 보낼 수 없습니다.", 409,
                                        "COPY_ASSIGN_IDEMPOTENCY_CONFLICT")
                if doc.get("status") == "completed":
                    return {"duplicate": True, "result": doc.get("result") or {},
                            "job_id": job_id}
                if (doc.get("status") == "pending"
                        and self._seconds_since(doc.get("updated_at"))
                        < COPY_JOB_PENDING_STALE_SECONDS):
                    return {"in_progress": True, "job_id": job_id}
                transaction.update(ref, {
                    "status": "pending", "updated_at": now, "error_code": None})
                return {"job_id": job_id, "progress": doc.get("progress") or {}}
            transaction.create(ref, {
                "id": job_id, "owner_id": teacher_id, "key": key,
                "request_fingerprint": fingerprint, "status": "pending",
                "progress": {}, "result": None, "error_code": None,
                "created_at": now, "updated_at": now,
            })
            return {"job_id": job_id, "progress": {}}

        outcome = claim(db.transaction())
        if outcome.get("duplicate"):
            result = copy.deepcopy(outcome.get("result") or {})
            result["duplicate"] = True
            return {"duplicate": True, "result": result, "job_id": outcome["job_id"]}
        if outcome.get("in_progress"):
            raise IdentityError("같은 복사·배정 요청을 처리 중입니다. 잠시 후 새로 고쳐 확인해 주세요.",
                                409, "COPY_ASSIGN_IN_PROGRESS")
        return outcome

    def _set_copy_job(self, job_id, **changes):
        changes["updated_at"] = datetime.now(timezone.utc)
        self.learning.db.collection("marketplaceCopyJobs").document(job_id).update(changes)

    def _problem_copy_review(self, teacher_id, problem_ids):
        """Return whether every imported copy can be published without review."""
        review_required = False
        reason = ""
        for problem_id in problem_ids:
            snap = self.learning.db.collection("problems").document(problem_id).get()
            problem = snap.to_dict() if snap.exists else None
            if not problem or problem.get("author_id") != teacher_id:
                raise IdentityError("가져온 사본을 확인할 수 없습니다. 다시 시도해 주세요.", 409,
                                    "COPY_ASSIGN_COPY_MISSING")
            try:
                self.learning.assessment._require_learning_review(problem, teacher_id)
            except IdentityError as error:
                if error.status != 409:
                    raise
                review_required = True
                reason = reason or error.code
        return review_required, reason

    def _copy_problem_and_assign(self, actor, teacher_id, share_id, payload, job, key):
        progress = job.get("progress") or {}
        share = self._problem_share_doc(share_id)
        if not share:
            raise IdentityError("철회되었거나 게시 중이 아닌 문항은 복사할 수 없습니다.", 409,
                                "SHARED_PROBLEM_NOT_FOUND")
        if payload.get("source_version") and payload["source_version"] != share.get("version"):
            raise IdentityError("미리 본 자료 버전과 현재 게시 버전이 다릅니다. 새로 고쳐 주세요.",
                                409, "VERSION_MISMATCH")
        problem_ids = progress.get("problem_ids")
        if not isinstance(problem_ids, list) or not problem_ids:
            detail = self.learning.get_problem_share(actor, share_id)
            package = detail["package"]
            preview = self.learning.preview_problem_package(actor, package)
            imported = self.learning.import_problem_package(actor, {
                "package": package, "preview_hash": preview["preview_hash"],
                "reviewed": True, "share_id": share_id,
                "_migration_key": hashlib.sha256(
                    f"marketplace-copy:{teacher_id}:{key}:problem".encode("utf-8")).hexdigest(),
            })
            if isinstance(imported.get("problems"), list):
                problem_ids = [row.get("id") for row in imported["problems"]
                               if isinstance(row, dict) and row.get("id")]
            else:
                problem_ids = [imported.get("id")]
            problem_ids = [value for value in problem_ids if isinstance(value, str) and value]
            if not problem_ids:
                raise IdentityError("가져온 문항 사본을 확인할 수 없습니다.", 409,
                                    "COPY_ASSIGN_COPY_MISSING")
            now = datetime.now(timezone.utc)
            provenance = {
                "share_id": share_id, "share_version": share.get("version", ""),
                "content_sha256": share.get("content_sha256", ""),
                "imported_at": now, "review_status_at_import": self._review(share, "problem")["status"],
            }
            for problem_id in problem_ids:
                self.learning.db.collection("problems").document(problem_id).update(
                    {"marketplace_source": copy.deepcopy(provenance)})
            progress = {"problem_ids": problem_ids,
                        "problem_count": len(problem_ids),
                        "source": {"title": share.get("title", ""),
                                   "version": share.get("version", ""),
                                   "content_sha256": share.get("content_sha256", "")}}
            self._set_copy_job(job["job_id"], progress=progress)
        else:
            for problem_id in problem_ids:
                snap = self.learning.db.collection("problems").document(problem_id).get()
                if (not snap.exists
                        or (snap.to_dict() or {}).get("author_id") != teacher_id):
                    raise IdentityError("가져온 사본이 삭제되어 다시 가져와야 합니다.", 409,
                                        "COPY_ASSIGN_COPY_MISSING")

        review_required, review_reason = self._problem_copy_review(teacher_id, problem_ids)
        requested_draft = payload.get("draft")
        draft = review_required if requested_draft is None else requested_draft is True
        forced_draft = review_required and requested_draft is False
        if forced_draft:
            draft = True
        assignment_payload = {
            "class_id": payload.get("class_id"),
            "starts_at": payload.get("starts_at"),
            "due_at": payload.get("due_at"),
            "student_id": payload.get("student_id"),
            "allow_late": payload.get("allow_late") is True,
            "draft": draft,
        }
        assignment = progress.get("assignment")
        if not assignment:
            if len(problem_ids) == 1:
                assignment = self.learning.assessment.create_assignment(actor, {
                    **assignment_payload, "problem_id": problem_ids[0],
                    "_migration_key": hashlib.sha256(
                        f"marketplace-copy:{teacher_id}:{key}:assignment".encode("utf-8")).hexdigest(),
                })
            else:
                assignment = self.learning.assessment.create_bundle(actor, {
                    **assignment_payload, "problem_ids": problem_ids,
                    "title": payload.get("title") or share.get("title") or "가져온 문항 묶음",
                    "_migration_key": hashlib.sha256(
                        f"marketplace-copy:{teacher_id}:{key}:bundle".encode("utf-8")).hexdigest(),
                })
                assignment["status"] = "draft" if draft else "published"
            progress["assignment"] = assignment
            self._set_copy_job(job["job_id"], progress=progress)
        return {
            "type": "problem", "share_id": share_id,
            "source": progress.get("source") or {
                "title": share.get("title", ""), "version": share.get("version", ""),
                "content_sha256": share.get("content_sha256", "")},
            "copy": {"problem_ids": problem_ids, "problem_count": len(problem_ids),
                     "bundle": len(problem_ids) > 1},
            "assignment": assignment,
            "review": {
                "required": review_required, "draft": draft,
                "forced_draft": forced_draft,
                "reason": review_reason,
                "source_status": self._review(share, "problem")["status"],
                "message": ("가져온 사본은 교육과정·학생용 문장 검수가 끝나지 않아 초안으로 "
                            "배정했습니다. 검수를 마친 뒤 학생에게 공개해 주세요."
                            if review_required else
                            "검수 조건이 충족되어 선택한 상태로 배정했습니다."),
            },
            "visible_to_students": (assignment.get("status") == "published"),
        }

    def _copy_builtin_and_assign(self, actor, builtin_id, share_id, payload, job):
        """Add a built-in game to the teacher's console, then assign a reflection."""
        from .game_service import BUILTIN_GAMES
        title = BUILTIN_GAMES[builtin_id]["title"]
        if payload.get("source_version") and payload["source_version"] != BUILTIN_GAME_VERSION:
            raise IdentityError("미리 본 자료 버전과 현재 게시 버전이 다릅니다. 새로 고쳐 주세요.",
                                409, "VERSION_MISMATCH")
        progress = job.get("progress") or {}
        if not progress.get("module_id"):
            self.games.set_builtin_in_library(actor, builtin_id, True)
            progress = {"module_id": builtin_id,
                        "source": {"title": title, "version": BUILTIN_GAME_VERSION,
                                   "content_sha256": "", "source_module_id": builtin_id,
                                   "source_type": "builtin"}}
            self._set_copy_job(job["job_id"], progress=progress)
        assignment = progress.get("assignment")
        if not assignment:
            assignment = self.learning.assign_game_reflection(actor, {
                "class_id": payload.get("class_id"), "game_id": builtin_id,
                "title": payload.get("title") or "게임에서 배운 점",
                "prompt": payload.get("prompt") or "게임을 하면서 새롭게 알게 된 사실이나 친구와 협동한 경험을 적어 보세요.",
                "starts_at": payload.get("starts_at"), "due_at": payload.get("due_at"),
                "student_id": payload.get("student_id"),
                "allow_late": payload.get("allow_late") is True,
                "draft": payload.get("draft") is True,
            })
            progress["assignment"] = assignment
            self._set_copy_job(job["job_id"], progress=progress)
        return {
            "type": "game", "share_id": share_id, "source": progress["source"],
            "copy": {"module_id": builtin_id, "status": "installed", "runnable": True,
                     "approval_basis": "builtin", "install_contract": "builtin_library"},
            "assignment": assignment,
            "review": {
                "required": False, "draft": False, "forced_draft": False,
                "source_status": "approved",
                "message": "기본 제공 게임을 게임 관제실에 담고 성찰 활동을 학급에 배정했습니다.",
            },
            "visible_to_students": _game_assignment_visible(assignment),
        }

    def _copy_game_and_assign(self, actor, teacher_id, share_id, payload, job, key):
        builtin_id = self._builtin_game_id(share_id)
        if builtin_id:
            return self._copy_builtin_and_assign(actor, builtin_id, share_id, payload, job)
        share = self._game_share_doc(actor, share_id)
        server_source = None
        if not share:
            raw_snap = self.games.db.collection("gameShares").document(share_id).get()
            raw = raw_snap.to_dict() if raw_snap.exists else None
            if raw:
                if raw.get("status") != "published":
                    raise IdentityError("철회된 공유 게임은 복사할 수 없습니다.", 409,
                                        "SHARED_GAME_WITHDRAWN")
                raise IdentityError("승인이 취소되었거나 변경된 게임은 복사할 수 없습니다.", 409,
                                    "SHARED_GAME_APPROVAL_REVOKED")
            service = self._server_game_service()
            if service is None:
                raise IdentityError("공유 중인 게임을 찾을 수 없습니다.", 404,
                                    "SHARED_GAME_NOT_FOUND")
            # A16: a server game is copied by installing the approved immutable
            # runtime into the teacher's account; the bytes are not duplicated.
            # Revoked/unapproved/unrunnable sources fail here, not at launch.
            server_source = service.marketplace_install_source(actor, share_id)
            share = server_source["share"]
        if payload.get("source_version") and payload["source_version"] != share.get("version"):
            raise IdentityError("미리 본 자료 버전과 현재 게시 버전이 다릅니다. 새로 고쳐 주세요.",
                                409, "VERSION_MISMATCH")
        progress = job.get("progress") or {}
        module_id = progress.get("module_id")

        if server_source is not None:
            if not module_id:
                installed = service.install_server_game(actor, share_id, {"reviewed": True})
                module_id = installed.get("install_id") or installed.get("module_id")
                if not module_id:
                    raise IdentityError("서버형 게임 설치 결과를 확인할 수 없습니다.", 409,
                                        "SERVER_GAME_INSTALL_FAILED")
                progress = {
                    "module_id": module_id,
                    "source": {"title": server_source["submission"].get("title", ""),
                               "version": share.get("version", ""),
                               "content_sha256": share.get("package_hash", ""),
                               "source_module_id": server_source["submission"].get(
                                   "source_module_id"),
                               "source_type": "approved_server_submission"},
                    "approval_basis": "approved_server_submission",
                    "runnable": True,
                }
                self._set_copy_job(job["job_id"], progress=progress)
            else:
                module_snap = self.games.db.collection("gameModules").document(module_id).get()
                module = module_snap.to_dict() if module_snap.exists else {}
                if (not module or module.get("owner_id") != teacher_id
                        or module.get("status") != "installed"):
                    raise IdentityError("설치된 서버형 게임 사본을 확인할 수 없습니다. 다시 시도해 주세요.",
                                        409, "SERVER_GAME_MODULE_MISSING")
            assignment = progress.get("assignment")
            if not assignment:
                assignment = self.learning.assign_game_reflection(actor, {
                    "class_id": payload.get("class_id"), "game_id": module_id,
                    "title": payload.get("title") or "게임에서 배운 점",
                    "prompt": payload.get("prompt") or "게임을 하면서 새롭게 알게 된 사실이나 친구와 협동한 경험을 적어 보세요.",
                    "starts_at": payload.get("starts_at"), "due_at": payload.get("due_at"),
                    "student_id": payload.get("student_id"),
                    "allow_late": payload.get("allow_late") is True,
                    "draft": payload.get("draft") is True,
                })
                progress["assignment"] = assignment
                self._set_copy_job(job["job_id"], progress=progress)
            return {
                "type": "game", "share_id": share_id,
                "source": progress.get("source") or {
                    "title": server_source["submission"].get("title", ""),
                    "version": share.get("version", ""),
                    "content_sha256": share.get("package_hash", "")},
                "copy": {"module_id": module_id, "status": "installed", "runnable": True,
                         "approval_basis": "approved_server_submission",
                         "install_contract": "install_server_game"},
                "assignment": assignment,
                "review": {
                    "required": False, "draft": False, "forced_draft": False,
                    "source_status": "approved_server_submission",
                    "message": ("승인된 서버형 게임을 내 계정에 설치하고 성찰 활동을 학급에 "
                                "배정했습니다. 수업 시작은 기존 게임 운영실의 실행 경로에서 "
                                "이 설치 ID로 진행합니다."),
                },
                "visible_to_students": _game_assignment_visible(assignment),
            }

        if not module_id:
            installed = self.games.install_game_share(actor, share_id, {"reviewed": True})
            module_id = installed.get("module_id")
            progress = {"module_id": module_id,
                        "source": {"title": share.get("title", ""),
                                   "version": share.get("version", ""),
                                   "content_sha256": share.get("package_hash", ""),
                                   "source_module_id": installed.get("source_module_id"),
                                   "source_type": installed.get("source_type")}}
            self._set_copy_job(job["job_id"], progress=progress)
        assignment = progress.get("assignment")
        if not assignment:
            assignment = self.learning.assign_game_reflection(actor, {
                "class_id": payload.get("class_id"), "game_id": module_id,
                "title": payload.get("title") or "게임에서 배운 점",
                "prompt": payload.get("prompt") or "게임을 하면서 새롭게 알게 된 사실이나 친구와 협동한 경험을 적어 보세요.",
                "starts_at": payload.get("starts_at"), "due_at": payload.get("due_at"),
                "student_id": payload.get("student_id"),
                "allow_late": payload.get("allow_late") is True,
                "draft": payload.get("draft") is True,
            })
            progress["assignment"] = assignment
            self._set_copy_job(job["job_id"], progress=progress)
        runnable = bool(share.get("source_type") in READY_SOURCES)
        return {
            "type": "game", "share_id": share_id,
            "source": progress.get("source") or {
                "title": share.get("title", ""), "version": share.get("version", ""),
                "content_sha256": share.get("package_hash", "")},
            "copy": {"module_id": module_id, "status": "installed",
                     "runnable": runnable,
                     "approval_basis": share.get("source_type", "")},
            "assignment": assignment,
            "review": {
                "required": False, "draft": False, "forced_draft": False,
                "source_status": self._review(share, "game")["status"],
                "message": ("승인된 정적 게임을 내 게임 목록에 설치하고 성찰 활동을 "
                            "학급에 배정했습니다." if runnable else
                            "게임 사본을 설치했지만 승인 출처가 확인되지 않아 온라인 실행 "
                            "가능 여부를 보장하지 않습니다."),
            },
            "visible_to_students": _game_assignment_visible(assignment),
        }

    def copy_and_assign(self, actor, payload):
        """A16: copy one published share, then create a class activity immediately.

        The source snapshot, version and review evidence are preserved. An
        imported problem whose learning review is incomplete can only become a
        draft assignment; the response says so instead of claiming it is live.
        """
        teacher_id = self._teacher(actor)
        if not isinstance(payload, dict):
            raise IdentityError("복사·배정 요청을 확인해 주세요.", 400, "INVALID_REQUEST")
        if payload.get("reviewed") is not True:
            raise IdentityError("내용과 출처를 확인한 뒤 복사·배정할 수 있습니다.", 400,
                                "COPY_REVIEW_REQUIRED")
        idempotency_key = payload.get("idempotency_key")
        if not isinstance(idempotency_key, str) or not COPY_JOB_KEY_PATTERN.fullmatch(idempotency_key):
            raise IdentityError("중복 방지 키를 확인해 주세요.", 400, "IDEMPOTENCY_KEY_REQUIRED")
        share_type = payload.get("type")
        share_id = str(payload.get("id") or "")
        if share_type not in {"problem", "game"} or not re.fullmatch(
                r"[A-Za-z0-9_-]{1,200}", share_id):
            raise IdentityError("복사할 자료 유형과 ID를 확인해 주세요.", 400, "INVALID_REQUEST")
        if not isinstance(payload.get("class_id"), str) or not payload["class_id"].strip():
            raise IdentityError("배정할 학급을 선택해 주세요.", 400, "INVALID_REQUEST")
        self._require_share_access(actor, share_type, share_id)
        fingerprint = self._copy_fingerprint(payload)
        job = self._claim_copy_job(teacher_id, idempotency_key, fingerprint)
        if job.get("duplicate"):
            return job["result"]
        try:
            if share_type == "problem":
                result = self._copy_problem_and_assign(
                    actor, teacher_id, share_id, payload, job, idempotency_key)
            else:
                result = self._copy_game_and_assign(
                    actor, teacher_id, share_id, payload, job, idempotency_key)
            result["duplicate"] = False
            self._set_copy_job(job["job_id"], status="completed", result=result,
                               progress=None, error_code=None)
            self._record_usage(teacher_id, share_type, share_id, "copy_assign")
            return result
        except Exception as error:
            try:
                self._set_copy_job(job["job_id"], status="failed",
                                   error_code=getattr(error, "code", "COPY_ASSIGN_FAILED"))
            except Exception:
                pass
            raise


def dispatch_marketplace_route(handler, path, *, settings, identity_provider,
                               marketplace_provider):
    if not path.startswith("/api/marketplace/"):
        return False
    action = path.removeprefix("/api/marketplace/").strip("/")
    is_get = handler.command in {"GET", "HEAD"}
    parts = action.split("/") if action else []
    report_post = (handler.command == "POST" and len(parts) == 3 and (
        (parts[0] == "problem" and parts[2] == "report")
        or (parts[0] == "game" and parts[2] == "report")
        or (parts[0] == "game_content" and parts[2] == "report")
        or (parts[0] == "reports" and parts[2] == "review")))
    collection_post = (handler.command == "POST" and (
        action in {"collections", "copy-and-assign"}
        or (len(parts) == 2 and parts[0] == "collections")
        or (len(parts) == 3 and parts[0] == "collections"
            and parts[2] in {"delete", "items"})
        or (len(parts) == 4 and parts[0] == "collections" and parts[2] == "items"
            and parts[3] in {"remove", "reorder"})))
    featured_post = handler.command == "POST" and action in {"featured/save", "featured/remove"}
    cover_post = handler.command == "POST" and action in {"cover/save", "cover/remove"}
    payment_post = handler.command == "POST" and action in {
        "price", "payments/orders", "payments/complete", "payments/refund"}
    webhook_post = handler.command == "POST" and action == "webhooks/portone"
    matched = ((is_get and action in {"search", "item", "download", "reports",
                                      "collections", "collection", "payments/config",
                                      "payments/orders", "popular", "featured",
                                      "cover", "covers/mine"})
               or report_post or collection_post or payment_post or webhook_post
               or featured_post or cover_post)
    if not matched:
        return False
    try:
        if (handler.command == "POST" and handler.headers.get("Origin", "")
                and handler.headers.get("Origin", "") != settings.public_origin):
            handler.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.",
                                    "code": "ORIGIN_REJECTED"})
            return True
        if payment_post and handler.headers.get("Origin", "") != settings.public_origin:
            handler.send_json(403, {"error": "결제 작업은 생각쑥쑥 사이트에서만 요청할 수 있습니다.",
                                    "code": "ORIGIN_REJECTED"})
            return True
        if webhook_post:
            try:
                length = int(handler.headers.get("Content-Length", "0"))
            except (TypeError, ValueError):
                handler.send_json(400, {"error": "웹훅 요청 크기를 확인할 수 없습니다.",
                                        "code": "PORTONE_WEBHOOK_INVALID"})
                return True
            if length <= 0 or length > 256 * 1024 or handler.headers.get("Transfer-Encoding"):
                handler.send_json(413, {"error": "웹훅 요청 크기가 허용 범위를 넘었습니다.",
                                        "code": "REQUEST_TOO_LARGE"})
                return True
            raw_body = handler.rfile.read(length)
            service = marketplace_provider()
            if service.payment_service is None:
                raise IdentityError("결제 서비스가 준비되지 않았습니다.", 503,
                                    "MARKETPLACE_TEST_PAYMENT_DISABLED")
            headers = {key.lower(): value for key, value in handler.headers.items()}
            handler.send_json(200, service.payment_service.handle_webhook(raw_body, headers))
            return True
        actor = identity_provider().session(handler.cookie_value())
        service = marketplace_provider()
        query = parse_qs(urlsplit(handler.path).query)
        if handler.command == "POST":
            # A cover travels as base64 (300KB of webp), the other bodies stay small.
            payload = handler.read_json(max_bytes=512 * 1024 if action == "cover/save" else 64 * 1024)
            if payload is None:
                return True
            if action == "copy-and-assign":
                handler.send_json(200, service.copy_and_assign(actor, payload))
            elif action == "featured/save":
                handler.send_json(200, service.featured_save(actor, payload))
            elif action == "featured/remove":
                handler.send_json(200, service.featured_remove(actor, payload))
            elif action == "cover/save":
                handler.send_json(200, service.cover_save(actor, payload))
            elif action == "cover/remove":
                handler.send_json(200, service.cover_remove(actor, payload))
            elif action == "price":
                handler.send_json(200, service.payment_service.set_price(actor, payload))
            elif action == "payments/orders":
                handler.send_json(200, service.payment_service.create_order(actor, payload))
            elif action == "payments/complete":
                handler.send_json(200, service.payment_service.complete_order(actor, payload))
            elif action == "payments/refund":
                handler.send_json(200, service.payment_service.refund_order(actor, payload))
            elif action == "collections":
                handler.send_json(200, service.create_collection(actor, payload))
            elif len(parts) == 2 and parts[0] == "collections":
                handler.send_json(200, service.update_collection(actor, parts[1], payload))
            elif len(parts) == 3 and parts[0] == "collections" and parts[2] == "delete":
                handler.send_json(200, service.delete_collection(actor, parts[1]))
            elif len(parts) == 3 and parts[0] == "collections" and parts[2] == "items":
                handler.send_json(200, service.add_collection_item(actor, parts[1], payload))
            elif (len(parts) == 4 and parts[0] == "collections"
                  and parts[2] == "items" and parts[3] == "remove"):
                handler.send_json(200, service.remove_collection_item(
                    actor, parts[1], payload))
            elif (len(parts) == 4 and parts[0] == "collections"
                  and parts[2] == "items" and parts[3] == "reorder"):
                handler.send_json(200, service.reorder_collection_items(
                    actor, parts[1], payload))
            elif len(parts) == 3 and parts[0] == "problem" and parts[2] == "report":
                handler.send_json(200, service.report_problem_share(actor, parts[1], payload))
            elif len(parts) == 3 and parts[0] == "game" and parts[2] == "report":
                handler.send_json(200, service.report_game_share(actor, parts[1], payload))
            elif len(parts) == 3 and parts[0] == "game_content" and parts[2] == "report":
                handler.send_json(200, service.report_game_content_share(actor, parts[1], payload))
            elif len(parts) == 3 and parts[0] == "reports" and parts[2] == "review":
                handler.send_json(200, service.review_problem_share_report(actor, parts[1], payload))
            return True
        if action == "search":
            handler.send_json(200, service.search(actor, query))
        elif action == "popular":
            handler.send_json(200, service.popular(actor))
        elif action == "featured":
            handler.send_json(200, service.featured_list(actor))
        elif action == "covers/mine":
            handler.send_json(200, service.covers_mine(actor))
        elif action == "cover":
            result = service.cover_read(actor, query.get("kind", [""])[0], query.get("id", [""])[0])
            handler.reply(200, result["data"], result["content_type"], headers=(
                ("Cache-Control", "private, max-age=86400"),
                ("Content-Disposition", 'inline; filename="' + result["filename"] + '"'),
            ))
        elif action == "reports":
            handler.send_json(200, service.list_problem_share_reports(actor))
        elif action == "collections":
            handler.send_json(200, service.list_collections(actor))
        elif action == "collection":
            handler.send_json(200, service.get_collection(
                actor, query.get("id", [""])[0]))
        elif action == "payments/config":
            handler.send_json(200, service.payment_service.public_config())
        elif action == "payments/orders":
            handler.send_json(200, service.payment_service.list_orders(actor))
        elif action == "item":
            handler.send_json(200, service.item(
                actor, query.get("type", [""])[0], query.get("id", [""])[0]))
        elif action == "download":
            result = service.download(
                actor, query.get("type", [""])[0], query.get("id", [""])[0],
                query.get("version", [""])[0])
            from urllib.parse import quote as _header_quote
            ascii_fallback = result["filename"].encode("ascii", "ignore").decode("ascii") or "download"
            handler.reply(200, result["data"], result["content_type"], headers=(
                ("Content-Disposition",
                 f'attachment; filename="{ascii_fallback}"; '
                 f"filename*=UTF-8''{_header_quote(result['filename'])}"),
                ("X-Content-SHA256", result["sha256"]),
                ("X-Content-Length", str(result["size"])),
            ))
    except IdentityError as error:
        handler.identity_error(error)
    except Exception as error:
        # Keep user data and raw dependency errors out of responses and logs.
        logging.getLogger(__name__).error(
            "marketplace_request_failed action=%s error_type=%s",
            parts[0], type(error).__name__)
        handler.send_json(503, {
            "error": "자료 마켓플레이스를 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.",
            "code": "MARKETPLACE_UNAVAILABLE",
        })
    return True
