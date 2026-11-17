"""Move existing approved games onto products/versions/shared artifacts (GAME-P1).

Dry-run by default; nothing is written without ``--apply``. Running it twice gives
the same result: records that already exist are skipped, never rewritten.

What it does
1. Every ``approved`` or ``revoked`` ``gameSubmissions`` row gets a ``gameProducts``
   record, a ``gameVersions`` record and a shared artifact under
   ``game-artifacts/{product_id}/{version}/{content_hash}/`` (the same code the
   approval path uses). The submission gets ``product_id`` / ``version_id``.
2. Every static ``gameModules`` copy that came from such a submission (directly or
   through a share) becomes a ``product-pointer-v1`` pointer **pinned to the version
   it has installed now**, so the teacher's screen does not change on its own.
   The old per-teacher files are left in Storage untouched.

It only reads game records (submissions, shares, modules, products, versions). It
never reads or prints student names, answers or other class data, and the report
lists ids and counts only.

Safety (GAME-P2)
- ``--apply`` keeps the old per-copy fields it removes in the pointer's ``legacy_copy``.
- ``--revert`` (dry run unless ``--apply`` is also given) restores those old documents from
  ``legacy_copy``. Products, versions and shared artifacts are left in place.
- Writing to a real project (``--apply`` without ``FIRESTORE_EMULATOR_HOST``) needs
  ``--project-confirm <project id>`` equal to ``GCLOUD_PROJECT``; otherwise exit code 2.

It runs only against the Firebase emulator (``FIRESTORE_EMULATOR_HOST``) or when
``GCLOUD_PROJECT`` is set explicitly.
"""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cloud import game_service as gs  # noqa: E402
from cloud.identity import IdentityError  # noqa: E402

MIGRATED_STATUSES = ("approved", "revoked")
LEGACY_COPY_FIELDS = ("storage_layout", "storage_prefix", "package_bytes", "package_hash",
                      "version", "entry_file", "endpoints")
REVERT_DROP_FIELDS = ("product_ref", "migrated_from_layout", "migrated_at", "legacy_copy")


def _skip(report, section, doc_id, reason):
    report[section]["skipped"].append({"id": doc_id, "reason": reason})


def _sort_key(doc):
    return (str(doc.get("created_at") or ""), str(doc.get("id") or ""))


def _migrate_submissions(service, apply, report, plan):
    """Create product, version and artifact records; fills ``plan`` for the module pass."""
    rows = []
    for status in MIGRATED_STATUSES:
        for snap in service.db.collection("gameSubmissions").where("status", "==", status).stream():
            doc = snap.to_dict() or {}
            doc["id"] = snap.id
            rows.append((snap, doc))
    rows.sort(key=lambda pair: _sort_key(pair[1]))
    now_iso = datetime.now(timezone.utc).isoformat()
    products = {}
    for snap, doc in rows:
        section = report["submissions"]
        owner_id, source_module_id, version = doc.get("owner_id"), doc.get("source_module_id"), doc.get("version")
        if (doc.get("storage_layout") != "submission-archive-v1" or not owner_id or not source_module_id
                or not isinstance(version, str) or not gs._VERSION_RE.fullmatch(version)
                or not doc.get("package_hash") or not doc.get("content_hash")):
            _skip(report, "submissions", snap.id, "submission_record_incomplete")
            continue
        product_id = gs._product_id(owner_id, source_module_id)
        version_id = gs._version_doc_id(product_id, version)
        existing = service.db.collection(gs.GAME_VERSIONS).document(version_id).get()
        existing_doc = existing.to_dict() if existing.exists else None
        if version_id in plan["version_owner"] and plan["version_owner"][version_id] != snap.id:
            _skip(report, "submissions", snap.id, "same_version_other_submission")
            continue
        if existing_doc and existing_doc.get("submission_id") != snap.id:
            _skip(report, "submissions", snap.id, "same_version_other_submission")
            continue
        plan["version_owner"][version_id] = snap.id
        plan["by_submission"][snap.id] = {"product_id": product_id, "version_id": version_id,
                                          "version": version, "package_hash": doc.get("package_hash")}
        products.setdefault(product_id, doc)
        done = bool(existing_doc and existing_doc.get("status") == doc.get("status")
                    and (existing_doc.get("artifact_prefix") or doc.get("status") != "approved")
                    and doc.get("product_id") == product_id and doc.get("version_id") == version_id)
        if done:
            section["already_migrated"] += 1
            continue
        section["to_migrate"] += 1
        if not apply:
            continue
        try:
            raw = service._read_submission_archive(snap.id, doc)
            data = service._inspect_submission_bytes(raw)
            if data["content_hash"] != doc.get("content_hash") or data["package_hash"] != doc.get("package_hash"):
                raise IdentityError("package differs from the submission record", 409, "SUBMISSION_PACKAGE_TAMPERED")
            prefix, count = service._write_game_artifact(
                product_id, version, doc["content_hash"], raw, doc.get("entry_file"))
        except IdentityError as exc:
            section["to_migrate"] -= 1
            plan["by_submission"].pop(snap.id, None)
            plan["version_owner"].pop(version_id, None)
            _skip(report, "submissions", snap.id, f"artifact_failed:{exc.code}")
            continue
        version_doc = service._new_version_doc(
            product_id, snap.id, doc, service._manifest_runtime_fields(data["inspection"].get("manifest")), now_iso)
        version_doc.update({
            "status": doc["status"], "approval": doc.get("approval"), "artifact_prefix": prefix,
            "artifact_files": count, "revoked_at": doc.get("revoked_at"),
            "revoke_reason": doc.get("revoke_reason"),
            "created_at": doc.get("created_at") or now_iso,
        })
        service.db.collection(gs.GAME_VERSIONS).document(version_id).set(version_doc)
        service.db.collection("gameSubmissions").document(snap.id).update(
            {"product_id": product_id, "version_id": version_id})
        section["migrated"] += 1
    return products


def _settle_products(service, apply, report, products):
    """Create missing products and point each at its newest approved version."""
    now_iso = datetime.now(timezone.utc).isoformat()
    for product_id, sub_doc in sorted(products.items()):
        product_ref = service.db.collection(gs.GAME_PRODUCTS).document(product_id)
        product_snap = product_ref.get()
        product = product_snap.to_dict() if product_snap.exists else None
        approved = []
        if apply or product_snap.exists:
            for row in (service.db.collection(gs.GAME_VERSIONS).where("product_id", "==", product_id)
                        .where("status", "==", "approved").stream()):
                approved.append(row.to_dict() or {})
        approved.sort(key=lambda row: str((row.get("approval") or {}).get("approved_at") or ""), reverse=True)
        latest = approved[0] if approved else None
        wanted = {"latest_version": latest.get("version") if latest else None,
                  "latest_version_id": latest.get("id") if latest else None}
        if product and all(product.get(key) == value for key, value in wanted.items()):
            report["products"]["already_migrated"] += 1
            continue
        report["products"]["to_migrate"] += 1
        if not apply:
            continue
        if product:
            product_ref.update({**wanted, "updated_at": now_iso})
        else:
            product_ref.set({**service._new_product_doc(
                sub_doc.get("owner_id"), sub_doc.get("source_module_id"), product_id,
                sub_doc.get("title"), sub_doc.get("category"), now_iso), **wanted})
        report["products"]["migrated"] += 1


def _migrate_modules(service, apply, report, plan):
    now_iso = datetime.now(timezone.utc).isoformat()
    section = report["modules"]
    for snap in service.db.collection("gameModules").stream():
        module = snap.to_dict() or {}
        if module.get("runtime_type", "static") != "static" or module.get("is_builtin") is True:
            continue
        if gs._is_pointer(module):
            section["already_migrated"] += 1
            continue
        if (not module.get("submission_id") and not module.get("shared_from")) or module.get("legacy_private"):
            section["catalog_copies" if (module.get("source_type") == "approved_catalog"
                                       or module.get("catalog_id"))
                    else "legacy_private"] += 1
        submission_id = module.get("submission_id")
        shared_from = module.get("shared_from") if isinstance(module.get("shared_from"), dict) else {}
        if not submission_id and shared_from.get("share_id"):
            share = service.db.collection("gameShares").document(str(shared_from["share_id"])).get()
            submission_id = (share.to_dict() or {}).get("source_submission_id") if share.exists else None
        if not submission_id:
            _skip(report, "modules", snap.id, "not_from_a_submission")
            continue
        target = plan["by_submission"].get(submission_id)
        if not target:
            _skip(report, "modules", snap.id, "submission_not_migrated")
            continue
        if module.get("package_hash") != target["package_hash"] or module.get("version") != target["version"]:
            _skip(report, "modules", snap.id, "installed_version_differs_from_submission")
            continue
        if module.get("status") != "installed":
            _skip(report, "modules", snap.id, "not_installed")
            continue
        section["to_migrate"] += 1
        if not apply:
            continue
        pointer = {key: value for key, value in module.items()
                   if key not in {"storage_prefix", "package_bytes"}}
        legacy_copy = {key: module[key] for key in LEGACY_COPY_FIELDS if key in module}
        pointer.update({
            "legacy_copy": legacy_copy,
            "storage_layout": gs.PRODUCT_POINTER_LAYOUT,
            "product_ref": {"product_id": target["product_id"], "follow": "pinned",
                            "pinned_version": target["version"]},
            "migrated_from_layout": module.get("storage_layout"),
            "migrated_at": now_iso,
        })
        service.db.collection("gameModules").document(snap.id).set(pointer)
        section["migrated"] += 1


def _count_legacy_shares(service, report):
    ids = sorted(snap.id for snap in service.db.collection("gameShares").stream()
                 if not (snap.to_dict() or {}).get("source_submission_id"))
    report["shares"]["legacy_without_submission"] = {"count": len(ids), "ids": ids}


def revert(service, apply=False):
    """Restore pre-migration module documents from ``legacy_copy``; count-only report."""
    report = {
        "mode": "revert-apply" if apply else "revert-dry-run",
        "modules": {"to_revert": 0, "reverted": 0, "skipped": []},
        "kept": "products, versions and shared artifacts are left in place (reused by a later migration)",
    }
    for snap in service.db.collection("gameModules").stream():
        module = snap.to_dict() or {}
        if not gs._is_pointer(module) or not module.get("migrated_from_layout"):
            continue
        legacy = module.get("legacy_copy")
        if not isinstance(legacy, dict) or not legacy:
            _skip(report, "modules", snap.id, "no_legacy_copy")
            continue
        report["modules"]["to_revert"] += 1
        if not apply:
            continue
        restored = {key: value for key, value in module.items() if key not in REVERT_DROP_FIELDS}
        restored.update(legacy)
        if "storage_layout" not in legacy:
            restored.pop("storage_layout", None)
        service.db.collection("gameModules").document(snap.id).set(restored)
        report["modules"]["reverted"] += 1
    if apply:
        gs._clear_pointer_cache()
    return report


def run(service, apply=False):
    """Plan (and with ``apply`` perform) the migration; returns a count-only report."""
    report = {
        "mode": "apply" if apply else "dry-run",
        "shares": {},
        "submissions": {"to_migrate": 0, "already_migrated": 0, "migrated": 0, "skipped": []},
        "products": {"to_migrate": 0, "already_migrated": 0, "migrated": 0},
        "modules": {"to_migrate": 0, "already_migrated": 0, "migrated": 0, "legacy_private": 0,
                    "catalog_copies": 0, "skipped": []},
    }
    plan = {"version_owner": {}, "by_submission": {}}
    products = _migrate_submissions(service, apply, report, plan)
    _settle_products(service, apply, report, products)
    _migrate_modules(service, apply, report, plan)
    _count_legacy_shares(service, report)
    if apply:
        gs._clear_pointer_cache()
    return report


def _require_explicit_target():
    if os.environ.get("FIRESTORE_EMULATOR_HOST") or os.environ.get("GCLOUD_PROJECT"):
        return True
    print("Refusing to run: set FIRESTORE_EMULATOR_HOST (emulator) or GCLOUD_PROJECT (explicit project).",
          file=sys.stderr)
    return False


def _confirm_real_project(project_confirm):
    """True unless this would write to a real project without a matching confirmation."""
    if os.environ.get("FIRESTORE_EMULATOR_HOST"):
        return True
    project = os.environ.get("GCLOUD_PROJECT")
    if project and project_confirm == project:
        return True
    print("Refusing to write: pass --project-confirm <project id> equal to GCLOUD_PROJECT "
          "when writing to a real project.", file=sys.stderr)
    return False


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--apply", action="store_true",
                        help="write the changes (default is a dry run that writes nothing)")
    parser.add_argument("--revert", action="store_true",
                        help="restore pre-migration module documents from legacy_copy "
                             "(dry run unless --apply is also given)")
    parser.add_argument("--project-confirm", default=None, metavar="PROJECT_ID",
                        help="required with --apply on a real project; must equal GCLOUD_PROJECT")
    args = parser.parse_args(argv)
    if not _require_explicit_target():
        return 2
    if args.apply and not _confirm_real_project(args.project_confirm):
        return 2
    from cloud.config import Settings
    from cloud.identity import IdentityService
    service = gs.GameService(IdentityService(Settings.load()))
    report = revert(service, apply=args.apply) if args.revert else run(service, apply=args.apply)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
