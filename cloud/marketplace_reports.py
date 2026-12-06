"""Problem-reports section of the marketplace service, split out as a mixin.

``MarketplaceService`` in ``cloud/marketplace.py`` inherits ``MarketplaceReportsMixin``.
Rule: this module never imports ``cloud.marketplace`` (that module imports this one).
"""
import hashlib
import re
from datetime import datetime, timezone

from .identity import IdentityError
from .marketplace_covers import drop_quietly
from .marketplace_shared import _iso_text
from . import core_store


class MarketplaceReportsMixin:
    """Problem-report methods of ``MarketplaceService``."""

    # ---------------------------------------------------------- problem reports
    def report_problem_share(self, actor, share_id, payload):
        reporter_id = self._teacher(actor)
        share_id = str(share_id or "")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,200}", share_id):
            raise IdentityError("공유 자료 ID를 확인해 주세요.", 400, "INVALID_REQUEST")
        reason = payload.get("reason") if isinstance(payload, dict) else None
        if not isinstance(reason, str) or not reason.strip() or len(reason.strip()) > 500:
            raise IdentityError("신고 사유는 1~500자로 입력해 주세요.", 400, "INVALID_REPORT_REASON")
        db = self.learning.db
        share_ref = db.collection("problemShares").document(share_id)
        report_id = hashlib.sha256(f"{reporter_id}:problem:{share_id}".encode("utf-8")).hexdigest()
        report_ref = db.collection("problemShareReports").document(report_id)
        audit_ref = core_store.audit_log_doc(db, hashlib.sha256(
            f"problem-report:{report_id}".encode("utf-8")).hexdigest()[:32])
        now = datetime.now(timezone.utc)

        @self.learning.identity._transactional
        def submit(transaction):
            share_snap = share_ref.get(transaction=transaction)
            share = share_snap.to_dict() if share_snap.exists else None
            if not share or share.get("status") != "published":
                raise IdentityError("신고할 수 있는 게시 중인 문항을 찾을 수 없습니다.", 404,
                                    "SHARED_PROBLEM_NOT_FOUND")
            if share.get("owner_id") == reporter_id:
                raise IdentityError("본인이 게시한 문항은 신고할 수 없습니다. 게시 철회를 이용해 주세요.",
                                    400, "CANNOT_REPORT_OWN_PROBLEM")
            existing_snap = report_ref.get(transaction=transaction)
            existing = existing_snap.to_dict() if existing_snap.exists else None
            if existing:
                if (existing.get("reporter_id") != reporter_id
                        or existing.get("share_id") != share_id):
                    raise IdentityError("기존 신고 기록을 확인할 수 없습니다.", 409,
                                        "PROBLEM_REPORT_OWNER_MISMATCH")
                return {"id": report_id, "status": existing.get("status"), "already_reported": True}
            transaction.create(report_ref, {
                "id": report_id, "owner_id": reporter_id, "reporter_id": reporter_id,
                "reported_owner_id": share.get("owner_id"), "share_id": share_id,
                "share_title": share.get("title", ""), "reason": reason.strip(),
                "status": "open", "created_at": now, "updated_at": now,
                "reviewed_at": None, "reviewer_uid": None, "review_note": None,
            })
            transaction.create(audit_ref, {
                "actor_id": reporter_id, "action": "problem_share_report",
                "target_type": "problem_share", "target_id": share_id,
                "details": {"report_id": report_id}, "created_at": now,
            })
            return {"id": report_id, "status": "open", "already_reported": False}

        return submit(db.transaction())

    def list_problem_share_reports(self, actor):
        self._teacher(actor)
        try:
            self.games._reviewer_uid(actor)
        except IdentityError:
            return {"reports": [], "reviewer": False}
        rows = []
        for snap in (self.learning.db.collection("problemShareReports")
                     .where("status", "in", ["open", "dismissed", "withdrawn"])
                     .limit(200).stream()):
            row = snap.to_dict() or {}
            row["id"] = snap.id
            row["report_type"] = "problem"
            rows.append(row)
        for snap in (self.learning.db.collection("serverGameShareReports")
                     .where("status", "in", ["open", "dismissed", "withdrawn"])
                     .limit(200).stream()):
            row = snap.to_dict() or {}
            row["id"] = snap.id
            row["report_type"] = "server_game"
            rows.append(row)
        for snap in (self.learning.db.collection("gameContentShareReports")
                     .where("status", "in", ["open", "dismissed", "withdrawn"])
                     .limit(200).stream()):
            row = snap.to_dict() or {}
            row["id"] = snap.id
            row["report_type"] = "game_content"
            rows.append(row)
        for row in self.games.list_game_share_reports(actor).get("reports", []):
            rows.append({**row, "report_type": "game"})
        rows.sort(key=lambda row: _iso_text(row.get("created_at")), reverse=True)
        return {"reports": rows, "reviewer": True}

    def report_game_share(self, actor, share_id, payload):
        static_share = self._game_share_doc(actor, str(share_id or ""))
        if static_share:
            return self.games.report_game_share(actor, share_id, payload)
        service = self._server_game_service()
        if service is None:
            raise IdentityError("신고할 수 있는 게시 중인 게임을 찾을 수 없습니다.", 404,
                                "SHARED_GAME_NOT_FOUND")
        reporter_id = self._teacher(actor)
        record = service.marketplace_share_record(actor, share_id)
        doc, metadata = record["submission"], record["share"]
        if doc.get("owner_id") == reporter_id:
            raise IdentityError("본인이 게시한 게임은 신고할 수 없습니다. 게시 철회를 이용해 주세요.",
                                400, "CANNOT_REPORT_OWN_GAME")
        reason = payload.get("reason") if isinstance(payload, dict) else None
        if not isinstance(reason, str) or not reason.strip() or len(reason.strip()) > 500:
            raise IdentityError("신고 사유는 1~500자로 입력해 주세요.", 400, "INVALID_REPORT_REASON")
        db = self.learning.db
        report_id = hashlib.sha256(f"{reporter_id}:server_game:{share_id}".encode("utf-8")).hexdigest()
        report_ref = db.collection("serverGameShareReports").document(report_id)
        audit_ref = core_store.audit_log_doc(db, hashlib.sha256(
            f"server-game-report:{report_id}".encode("utf-8")).hexdigest()[:32])
        now = datetime.now(timezone.utc)

        @self.learning.identity._transactional
        def submit(transaction):
            share_ref = db.collection("serverGameSubmissions").document(share_id)
            share_snap = share_ref.get(transaction=transaction)
            current = share_snap.to_dict() if share_snap.exists else None
            if not current or not service._marketplace_share_is_current(current):
                raise IdentityError("신고할 수 있는 게시 중인 게임을 찾을 수 없습니다.", 404,
                                    "SHARED_GAME_NOT_FOUND")
            existing_snap = report_ref.get(transaction=transaction)
            existing = existing_snap.to_dict() if existing_snap.exists else None
            if existing:
                if existing.get("reporter_id") != reporter_id or existing.get("share_id") != share_id:
                    raise IdentityError("기존 신고 기록을 확인할 수 없습니다.", 409,
                                        "GAME_REPORT_OWNER_MISMATCH")
                return {"id": report_id, "status": existing.get("status"), "already_reported": True}
            transaction.create(report_ref, {
                "id": report_id, "owner_id": reporter_id, "reporter_id": reporter_id,
                "reported_owner_id": current.get("owner_id"), "share_id": share_id,
                "share_type": "server_game", "share_title": current.get("title", ""),
                "reason": reason.strip(), "status": "open", "created_at": now,
                "updated_at": now, "reviewed_at": None, "reviewer_uid": None,
                "review_note": None,
            })
            transaction.create(audit_ref, {
                "actor_id": reporter_id, "action": "server_game_share_report",
                "target_type": "server_game_share", "target_id": share_id,
                "details": {"report_id": report_id}, "created_at": now,
            })
            return {"id": report_id, "status": "open", "already_reported": False}

        return submit(db.transaction())

    def report_game_content_share(self, actor, share_id, payload):
        """Same rules as the app API report (one report per teacher and share)."""
        reporter_id = self._teacher(actor)
        from .game_content_shares import report_share
        return report_share(self.learning.db, self.learning.identity._transactional,
                            reporter_id, share_id, payload)

    def review_problem_share_report(self, actor, report_id, payload):
        reviewer_uid = self.games._reviewer_uid(actor)
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,200}", str(report_id or "")):
            raise IdentityError("신고 ID를 확인해 주세요.", 400, "INVALID_REQUEST")
        if not isinstance(payload, dict) or payload.get("decision") not in {"dismissed", "withdrawn"}:
            raise IdentityError("검토 결과를 선택해 주세요.", 400, "INVALID_REPORT_DECISION")
        note = payload.get("note", "")
        if not isinstance(note, str) or len(note.strip()) > 500:
            raise IdentityError("검토 메모는 500자 이내로 입력해 주세요.", 400, "INVALID_REPORT_NOTE")
        db = self.learning.db
        report_ref = db.collection("problemShareReports").document(report_id)
        server_report_ref = db.collection("serverGameShareReports").document(report_id)
        game_report_ref = db.collection("gameShareReports").document(report_id)
        content_report_ref = db.collection("gameContentShareReports").document(report_id)
        audit_ref = core_store.audit_log_doc(db, hashlib.sha256(
            f"problem-report-review:{report_id}:{reviewer_uid}".encode("utf-8")).hexdigest()[:32])
        now = datetime.now(timezone.utc)
        decided = {}

        @self.learning.identity._transactional
        def decide(transaction):
            report_snap = report_ref.get(transaction=transaction)
            report_collection = "problemShareReports"
            if not report_snap.exists:
                report_snap = server_report_ref.get(transaction=transaction)
                report_ref_local = server_report_ref
                report_collection = "serverGameShareReports"
            else:
                report_ref_local = report_ref
            if not report_snap.exists:
                report_snap = game_report_ref.get(transaction=transaction)
                report_collection = "gameShareReports"
                report_ref_local = game_report_ref
            if not report_snap.exists:
                report_snap = content_report_ref.get(transaction=transaction)
                report_collection = "gameContentShareReports"
                report_ref_local = content_report_ref
            report = report_snap.to_dict() if report_snap.exists else None
            if not report:
                raise IdentityError("신고 기록을 찾을 수 없습니다.", 404, "MARKETPLACE_REPORT_NOT_FOUND")
            if report.get("status") != "open":
                raise IdentityError("이미 검토가 끝난 신고입니다.", 409, "MARKETPLACE_REPORT_ALREADY_REVIEWED")
            share_type = report.get("share_type") or (
                "server_game" if report_collection == "serverGameShareReports" else
                "game" if report_collection == "gameShareReports" else
                "game_content" if report_collection == "gameContentShareReports" else "problem")
            if (share_type == "game_content") != (report_collection == "gameContentShareReports"):
                raise IdentityError("신고 자료 유형을 확인할 수 없습니다.", 409,
                                    "MARKETPLACE_REPORT_TARGET_CHANGED")
            share_collection = {"problem": "problemShares", "game": "gameShares",
                                "server_game": "serverGameSubmissions",
                                "game_content": "gameContentShares"}.get(share_type)
            if not share_collection:
                raise IdentityError("신고 자료 유형을 확인할 수 없습니다.", 409,
                                    "MARKETPLACE_REPORT_TARGET_CHANGED")
            decided["kind"] = {"server_game": "game"}.get(share_type, share_type)
            share_ref = db.collection(share_collection).document(report.get("share_id", ""))
            share_snap = share_ref.get(transaction=transaction)
            share = share_snap.to_dict() if share_snap.exists else None
            current_share_status = None
            if share:
                current_share_status = ((share.get("marketplace_share") or {}).get("status")
                                        if share_type == "server_game" else share.get("status"))
            if not share or share.get("owner_id") != report.get("reported_owner_id"):
                raise IdentityError("신고 대상 공유 기록을 확인할 수 없습니다.", 409,
                                    "MARKETPLACE_REPORT_TARGET_CHANGED")
            if share_type == "game_content":
                # "withdrawn" from the reviewer hides game content: it leaves the lists and
                # the detail, the publisher sees it as hidden, and it cannot be published again.
                if payload["decision"] == "withdrawn" and current_share_status in {"published", "withdrawn"}:
                    transaction.update(share_ref, {"status": "hidden", "hidden_at": now,
                        "withdrawn_reason": "moderated_report", "updated_at": now})
            elif payload["decision"] == "withdrawn" and current_share_status == "published":
                if share_type == "server_game":
                    metadata = share.get("marketplace_share") or {}
                    transaction.update(share_ref, {"marketplace_share": {**metadata,
                        "status": "withdrawn", "withdrawn_at": now},
                        "marketplace_shared": False, "updated_at": now})
                else:
                    transaction.update(share_ref, {"status": "withdrawn", "withdrawn_at": now,
                        "withdrawn_reason": "moderated_report", "updated_at": now})
            transaction.update(report_ref_local, {
                "status": payload["decision"], "reviewer_uid": reviewer_uid,
                "reviewed_at": now, "review_note": note.strip(), "updated_at": now,
            })
            transaction.create(audit_ref, {
                "actor_id": actor["id"], "action": "marketplace_share_report_review",
                "target_type": "marketplace_share_report", "target_id": report_id,
                "details": {"decision": payload["decision"], "share_id": report["share_id"]},
                "created_at": now,
            })
            return {"id": report_id, "status": payload["decision"],
                    "share_id": report["share_id"]}

        result = decide(db.transaction())
        if payload["decision"] == "withdrawn" and decided.get("kind"):
            # The material left the lists, so its cover goes too. A failure never blocks the decision.
            drop_quietly(lambda kind, share_id: self.covers.drop(kind, share_id), decided["kind"],
                         result.get("share_id"))
        return result
