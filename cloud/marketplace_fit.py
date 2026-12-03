"""Classroom-fit metadata section of the marketplace service, split out as a mixin.

``MarketplaceService`` in ``cloud/marketplace.py`` inherits ``MarketplaceFitMixin``.
Rule: this module never imports ``cloud.marketplace`` (that module imports this one).
"""
from .assessment_data import REVIEW_KEYS
from .marketplace_shared import (READY_SOURCES, _duration_bucket, _iso_text, _metadata_minutes,
                                 _metadata_text_list)


class MarketplaceFitMixin:
    """Classroom-fit metadata methods of ``MarketplaceService``."""

    # ------------------------------------------------------ classroom-fit metadata
    @staticmethod
    def _learning_specs(share, kind):
        if kind != "problem":
            return []
        package = share.get("package") or {}
        items = (package.get("problems") if package.get("format") == "think-grow-problem-bundle/v1"
                 else [package])
        specs = []
        for item in items if isinstance(items, list) else []:
            spec = item.get("learning_spec") if isinstance(item, dict) else None
            if isinstance(spec, dict):
                specs.append(spec)
        return specs

    @classmethod
    def _standards(cls, share, kind):
        """Exact standard identities only, taken from stored package snapshots."""
        rows, seen = [], set()
        for spec in cls._learning_specs(share, kind):
            standards = spec.get("standards")
            for standard in standards if isinstance(standards, list) else []:
                if not isinstance(standard, dict):
                    continue
                standard_id = standard.get("id")
                code = standard.get("code")
                standard_id = standard_id.strip() if isinstance(standard_id, str) else ""
                code = code.strip() if isinstance(code, str) else ""
                key = (standard_id.casefold(), code.casefold())
                if not standard_id and not code:
                    continue
                if key in seen:
                    continue
                seen.add(key)
                rows.append({"id": standard_id, "code": code})
        # Publisher/reviewer metadata that is not part of the frozen package.
        for container in ("confirmed_metadata", "author_metadata"):
            meta = share.get(container)
            ids = meta.get("standard_ids") if isinstance(meta, dict) else None
            for standard_id in ids if isinstance(ids, list) else []:
                if isinstance(standard_id, str) and standard_id.strip():
                    key = (standard_id.strip().casefold(), "")
                    if key not in seen:
                        seen.add(key)
                        rows.append({"id": standard_id.strip(), "code": ""})
        # A few older shares stored flat metadata instead of a package snapshot.
        flat_ids = share.get("standard_ids")
        for standard_id in flat_ids if isinstance(flat_ids, list) else []:
            if isinstance(standard_id, str) and standard_id.strip():
                key = (standard_id.strip().casefold(), "")
                if key not in seen:
                    seen.add(key)
                    rows.append({"id": standard_id.strip(), "code": ""})
        rows.sort(key=lambda row: (row["code"].casefold(), row["id"].casefold()))
        return rows

    @staticmethod
    def _safe_review_history(value):
        if not isinstance(value, list):
            return []
        rows = []
        for entry in value[:50]:
            if not isinstance(entry, dict):
                continue
            row = {}
            for key in ("action", "kind", "decision", "version"):
                item = entry.get(key)
                if isinstance(item, str) and item.strip() and len(item.strip()) <= 80:
                    row[key] = item.strip()
            at = entry.get("at") or entry.get("reviewed_at")
            if at is not None:
                row["at"] = _iso_text(at)
            if row.get("at") or row.get("action") or row.get("decision"):
                rows.append(row)
        return rows

    @classmethod
    def _review(cls, share, kind):
        """Describe review evidence without inventing a reviewer or a verdict.

        Marketplace shares do not all carry a formal review field. We therefore
        report the evidence that exists (publisher checks, learning review flags,
        source approval) and use ``unknown`` when nothing was recorded.
        """
        explicit = share.get("review_status")
        status, basis = None, "recorded"
        if isinstance(explicit, str):
            normalized = explicit.strip().lower()
            status = {"pending": "partial"}.get(normalized, normalized)
            if status not in {"reviewed", "approved", "partial", "unreviewed",
                              "rejected", "revoked", "unknown"}:
                status = None
        checks = {}
        if kind == "problem":
            publish_known = any(key in share for key in ("rights_confirmed", "privacy_reviewed"))
            publish_ok = (share.get("rights_confirmed") is True
                          and share.get("privacy_reviewed") is True)
            checks["publish_review"] = ("complete" if publish_ok else
                                        "pending" if publish_known else "unknown")
            specs = cls._learning_specs(share, kind)
            learning_complete = None
            if specs:
                verdicts = []
                for spec in specs:
                    review = spec.get("review")
                    if not isinstance(review, dict):
                        verdicts.append(None)
                    else:
                        verdicts.append(all(review.get(key) is True for key in REVIEW_KEYS))
                learning_complete = (False if False in verdicts
                                     else True if verdicts and None not in verdicts else None)
            checks["learning_review"] = ("complete" if learning_complete is True else
                                         "incomplete" if learning_complete is False else
                                         "not_recorded" if specs else "not_applicable")
            if status is None:
                if publish_ok and learning_complete is True:
                    status, basis = "reviewed", "publish_and_learning_review"
                elif publish_ok and learning_complete is None and not specs:
                    status, basis = "reviewed", "publish_review"
                elif publish_ok and learning_complete is None:
                    status, basis = "partial", "publish_review_only"
                elif publish_ok and learning_complete is False:
                    status, basis = "partial", "learning_review_incomplete"
                elif publish_known or learning_complete is True:
                    status, basis = "partial", "review_incomplete"
                elif learning_complete is False:
                    status, basis = "unreviewed", "no_review_evidence"
                else:
                    status, basis = "unknown", "no_review_evidence"
        else:
            checks["source_approval"] = ("approved"
                                         if share.get("source_type") in READY_SOURCES
                                         else "not_recorded")
            if status is None:
                if share.get("source_type") in READY_SOURCES:
                    status, basis = "approved", "source_approval"
                else:
                    status, basis = "unknown", "no_review_evidence"
        history = cls._safe_review_history(share.get("review_history"))
        if kind == "problem":
            for key, label in (("rights_confirmed_at", "rights_confirmed"),
                               ("privacy_reviewed_at", "privacy_reviewed")):
                if share.get(key) is not None:
                    history.append({"action": label, "at": _iso_text(share.get(key))})
        else:
            for key in ("approved_at", "reviewed_at"):
                if share.get(key) is not None:
                    history.append({"action": key, "at": _iso_text(share.get(key))})
        history.sort(key=lambda row: row.get("at", ""), reverse=True)
        return {
            "status": status or "unknown",
            "basis": basis,
            "checks": checks,
            "history": history[:20],
            "history_count": len(history),
            "last_reviewed_at": history[0]["at"] if history else "",
        }

    @classmethod
    def _fit(cls, share, kind):
        standards = cls._standards(share, kind)
        author = share.get("author_metadata") if isinstance(share.get("author_metadata"), dict) else {}
        confirmed = (share.get("confirmed_metadata")
                     if isinstance(share.get("confirmed_metadata"), dict) else {})

        def pick(field):
            """Reviewer-confirmed value first; publisher input stays separate."""
            if field in confirmed:
                return confirmed.get(field), "reviewer"
            if field in author:
                return author.get(field), "author"
            if field in share and share.get(field) is not None:
                return share.get(field), "author"
            return None, "unrecorded"

        minutes_raw, minutes_source = pick("estimated_minutes")
        if minutes_source == "unrecorded" and share.get("duration_minutes") is not None:
            minutes_raw, minutes_source = share.get("duration_minutes"), "author"
        devices_raw, devices_source = pick("required_devices")
        materials_raw, materials_source = pick("required_materials")
        minutes = _metadata_minutes(minutes_raw)
        devices = _metadata_text_list(devices_raw)
        materials = _metadata_text_list(materials_raw)
        standards_source = "reviewer" if "standard_ids" in confirmed else (
            "author" if standards else "unrecorded")
        provenance = {
            "estimated_minutes": minutes_source,
            "standard_ids": standards_source,
            "required_devices": devices_source,
            "required_materials": materials_source,
        }
        sources = set(provenance.values())
        metadata_source = ("reviewer" if "reviewer" in sources else
                           "author" if "author" in sources else "unrecorded")
        return {
            "standards": standards,
            "standard_ids": [row["id"] for row in standards if row["id"]],
            "standard_codes": [row["code"] for row in standards if row["code"]],
            "estimated_minutes": minutes,
            "minutes_recorded": minutes_source != "unrecorded",
            "duration_bucket": _duration_bucket(minutes),
            "required_devices": devices,
            "required_materials": materials,
            "devices_recorded": devices is not None,
            "materials_recorded": materials is not None,
            "metadata_source": metadata_source,
            "metadata_provenance": provenance,
            "author_metadata": cls._safe_metadata(author),
            "confirmed_metadata": cls._safe_metadata(confirmed),
            "review": cls._review(share, kind),
        }

    @staticmethod
    def _safe_metadata(value):
        """Expose only published metadata fields, never internal identity fields."""
        if not isinstance(value, dict):
            return {}
        safe = {}
        if type(value.get("estimated_minutes")) is int:
            safe["estimated_minutes"] = value["estimated_minutes"]
        for field in ("standard_ids", "required_devices", "required_materials"):
            items = value.get(field)
            if isinstance(items, list):
                safe[field] = [item for item in items
                               if isinstance(item, str) and item.strip()][:50]
        return safe

    @staticmethod
    def _fit_matches(fit, filters):
        standard = filters.get("standard", "")
        if standard:
            wanted = standard.casefold()
            if wanted not in {row["id"].casefold() for row in fit["standards"]} \
                    and wanted not in {row["code"].casefold() for row in fit["standards"]}:
                return False
        duration = filters.get("duration", "")
        if duration == "unknown":
            if fit["estimated_minutes"] is not None:
                return False
        elif duration:
            if fit["duration_bucket"] != duration:
                return False
        for key, filter_key in (("required_devices", "device"),
                                ("required_materials", "material")):
            wanted = filters.get(filter_key, "")
            if not wanted:
                continue
            recorded = fit[key]
            if wanted == "unknown":
                if recorded is not None:
                    return False
                continue
            if recorded is None:
                return False
            normalized = wanted.casefold()
            if normalized not in {" ".join(value.split()).casefold() for value in recorded}:
                return False
        review = filters.get("review", "")
        if review:
            status = fit["review"]["status"]
            if review == "reviewed" and status not in {"reviewed", "approved"}:
                return False
            if review == "not_reviewed" and status in {"reviewed", "approved", "unknown"}:
                return False
            if review == "unknown" and status != "unknown":
                return False
        return True
