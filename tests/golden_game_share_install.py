"""Synthetic cases and a replay harness for the game share install golden (plan 4-5, step a3).

tests/fixtures/game_share_install_golden_4_5.json was recorded from
GameSharesMixin.install_game_share (cloud/game_service_shares.py) BEFORE that method was split
into smaller private methods, and is replayed afterwards. It reuses the harness of the publish
golden (tests/golden_game_share_publish.py): synthetic worlds in the in-memory Firestore and
bucket fakes of the existing game service tests, ONE ordered list of every Firestore call
(including the reads and writes inside the transaction) mixed with every bucket call, the
result or error of each step, and the storage state each step changed. The clock, ``uuid4``
and the malware scan are fixed the same way (every ``cloud.game_service*`` module that binds
them; see the publish golden for why patching ``cloud.game_service_shares`` alone is not
enough). A step may set environment variables (the storage quota) or add one name to the
built-in game table (to reach the install id conflict check). Synthetic data only.

Regenerate the fixture ONLY from the pre-split code (never from the split code), from the
repository root, with one line:

    python -B -c "import sys; sys.path[:0] = ['.', 'tests']; from golden_game_share_install import record; record()"

``record()`` is never called while the tests run; the tests only replay.
"""
import contextlib
import hashlib
import json
import os
from pathlib import Path
from unittest import mock

from cloud.game_service_shared import BUILTIN_GAMES, _product_id, _shared_game_id, _shared_install_id
from cloud.marketplace import shared_game_storage_prefix
from cloud.marketplace_payments import entitlement_id

try:
    from golden_game_share_publish import (
        ACTORS, DROP, NOW_ISO, TEACHERS, World, args_digest, inspect_submission, jsonable, package_bytes, pkg,
        run_case, submission,
    )
except ImportError:
    from tests.golden_game_share_publish import (
        ACTORS, DROP, NOW_ISO, TEACHERS, World, args_digest, inspect_submission, jsonable, package_bytes, pkg,
        run_case, submission,
    )

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "game_share_install_golden_4_5.json"
HEX_ZERO = "0" * 64


class InstallWorld(World):
    """The publish world plus fully formed shares (document, snapshot object, submission binding)."""

    def add_share_full(self, label, owner_key, spec_pkg, fields=None, submission_id=None, snapshot="same"):
        raw = package_bytes(spec_pkg)
        package_hash = hashlib.sha256(raw).hexdigest()
        data = inspect_submission(raw)
        inspection = data["inspection"]
        share_id = _shared_game_id(self.owner(owner_key), spec_pkg["id"], package_hash)
        path = shared_game_storage_prefix(share_id, package_hash) + "package.zip"
        doc = {
            "id": share_id, "owner_id": self.owner(owner_key), "source_module_id": spec_pkg["id"],
            "status": "published", "title": "공유 게임", "description": "공유 설명", "category": "합성",
            "version": spec_pkg["version"], "runtime_type": "static", "entry_file": data["entry_file"],
            "package_hash": package_hash, "package_bytes": len(raw),
            "unpacked_bytes": inspection.get("unpacked_size"), "file_count": inspection.get("file_count"),
            "content_hash": data["content_hash"], "source_type": "trusted_signature",
            "signature_status": data["signature_status"], "storage_layout": "share-archive-v1",
            "archive_object": path, "source_submission_id": None, "published_at": NOW_ISO,
        }
        if submission_id:
            doc.update({"source_type": "approved_submission", "source_submission_id": submission_id,
                        "submission_package_hash": package_hash, "submission_content_hash": data["content_hash"]})
        for key, value in (fields or {}).items():
            if value == DROP:
                doc.pop(key, None)
            else:
                doc[key] = value
        self.put("gameShares", share_id, doc)
        self.paths["share:" + label] = share_id
        if snapshot != "absent":
            content = {"same": raw, "swap": raw[:-1] + bytes([raw[-1] ^ 1])}[snapshot]
            self.bucket.files[path] = (content, "application/zip")
            self.paths["snapshot:" + label] = path

    def add_share_plain(self, doc_id, fields):
        self.put("gameShares", doc_id, fields)


def sid(spec_pkg, owner="a"):
    raw = package_bytes(spec_pkg)
    return _shared_game_id(TEACHERS[owner][0], spec_pkg["id"], hashlib.sha256(raw).hexdigest())


def local_id(spec_pkg, actor="b", owner="a"):
    return _shared_install_id(TEACHERS[actor][0], TEACHERS[owner][0], spec_pkg["id"])


def stage_path(spec_pkg, name="__package.zip", actor="b", owner="a"):
    raw = package_bytes(spec_pkg)
    return (f"game-modules/{local_id(spec_pkg, actor, owner)}/versions/{spec_pkg['version']}/"
            f"{hashlib.sha256(raw).hexdigest()}/{name}")


def install_call(service, step):
    actor = ACTORS[step["actor"]]
    with contextlib.ExitStack() as stack:
        if step.get("env"):
            stack.enter_context(mock.patch.dict(os.environ, step["env"]))
        if step.get("builtin_conflict"):
            stack.enter_context(mock.patch.dict(BUILTIN_GAMES, {step["builtin_conflict"]: {"id": "synthetic"}}))
        if "payload" not in step:
            return service.install_game_share(actor, step["share_id"])
        return service.install_game_share(actor, step["share_id"], step["payload"])


def run_install_case(case_args):
    return run_case(case_args, install_call, world_cls=InstallWorld)


def record():
    """Write the fixture from the CURRENT code. Run it only on the pre-split code."""
    cases = []
    for case in CASES():
        cases.append({"name": case["name"], "args_digest": args_digest(case["args"]),
                      "expected": run_install_case(case["args"])})
    FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    text = "{\"cases\":[\n" + ",\n".join(json.dumps(case, ensure_ascii=False, sort_keys=True,
                                                    separators=(",", ":")) for case in cases) + "\n]}\n"
    FIXTURE.write_text(text, encoding="utf-8")


# ---------------------------------------------------------------- case builders
REVIEWED = {"reviewed": True}


def share(label, spec_pkg, owner="a", snapshot="same", submission_id=None, **fields):
    return ["share_full", label, owner, spec_pkg, fields, submission_id, snapshot]


def step(share_id, actor="b", payload=REVIEWED, **extra):
    out = {"actor": actor, "share_id": share_id, "scan": "clean", **extra}
    if payload is not DROP:
        out["payload"] = payload
    return out


def sub_public(sub_id, spec_pkg, **kwargs):
    return submission(sub_id, spec_pkg, visibility="public", rights_confirmed=True, **kwargs)


def CASES():
    cases = []

    def add(name, setup, steps):
        cases.append({"name": name, "args": jsonable({"setup": setup, "steps": steps})})

    pk1 = pkg("mod-a", "1.0.0")
    pk2 = pkg("mod-a", "2.0.0")
    pk1x = pkg("mod-a", "1.0.0", body="다른 본문")
    price = {"test_price_krw": 500}

    # 1. Review confirmation, share lookup and marketplace access, in order.
    pk_wd, pk_ns, pk_deny, pk_paid, pk_wdp = pkg("w-1"), pkg("w-2"), pkg("w-3"), pkg("w-4"), pkg("w-5")
    add("review_lookup_and_access", [
        share("wd", pk_wd, status="withdrawn"), share("ns", pk_ns, status=DROP),
        share("wdp", pk_wdp, status="withdrawn", **price),
        share("deny", pk_deny, version="bad ver!", **price), share("paid", pk_paid, version="bad ver!", **price),
        ["raw", "marketplaceEntitlements", entitlement_id("t_cloud_2", "game", sid(pk_paid)),
         {"buyer_id": "t_cloud_2", "type": "game", "share_id": sid(pk_paid), "status": "active"}],
    ], [
        step(sid(pk_wd), payload=None), step(sid(pk_wd), payload={}), step(sid(pk_wd), payload={"reviewed": False}),
        step(sid(pk_wd), payload={"reviewed": "yes"}), step(sid(pk_wd), payload=DROP),
        step(sid(pk_wd), actor="student"), step(sid(pk_wd), actor="nobody"), step(sid(pk_wd), actor="no_uid"),
        step("bad id!"), step("missing-share"), step(sid(pk_wd)), step(sid(pk_ns)),
        step(sid(pk_wdp)), step(sid(pk_deny)), step(sid(pk_paid)), step(sid(pk_deny), actor="a"),
    ])

    # 2. Version, hash and source id checks on the share record.
    pk_f = [pkg(f"f-{i}") for i in range(8)]
    add("share_field_checks", [
        share("f0", pk_f[0], source_module_id=DROP), share("f1", pk_f[1], source_module_id="bad id!"),
        share("f2", pk_f[2], source_module_id="a" * 201), share("f3", pk_f[3], package_hash="xyz"),
        share("f4", pk_f[4], package_hash=DROP), share("f5", pk_f[5], version="bad ver!"),
        share("f6", pk_f[6], version=DROP), share("f7", pk_f[7], package_hash="A" * 64),
        ["share_plain", "plain-id", {"status": "published", "package_hash": "1" * 64, "version": "1.0.0",
                                     "source_module_id": "mod-p", "owner_id": "t_cloud_1"}],
    ], [step(sid(item)) for item in pk_f] + [step("plain-id")])

    # 3. The saved snapshot: bucket, path, existence, metadata, download, size and hash.
    pk_s = [pkg(f"s-{i}") for i in range(9)]
    add("snapshot_checks", [
        share("s0", pk_s[0]), share("s1", pk_s[1], archive_object="other/package.zip"),
        share("s2", pk_s[2], snapshot="absent"),
        share("s3", pk_s[3]), ["fault", "snapshot:s3", "reload_error"],
        share("s4", pk_s[4]), ["fault", "snapshot:s4", "generation0"],
        share("s5", pk_s[5]), ["fault", "snapshot:s5", "size", 50 * 1024 * 1024 + 1],
        share("s6", pk_s[6]), ["fault", "snapshot:s6", "download_error"],
        share("s7", pk_s[7]), ["fault", "snapshot:s7", "size_delta", 1],
        share("s8", pk_s[8], snapshot="swap"),
    ], [step(sid(pk_s[0]), bucket="none")] + [step(sid(item)) for item in pk_s[1:]])

    # 4. Shares backed by an approved submission, copied because there is no product version yet.
    pk_ok = pkg("mod-s", kind="plain")
    add("submission_backed_copy", [
        sub_public("s-ok", pk_ok), sub_public("s-bad-hash", pkg("mod-h", kind="plain"), package_hash="e" * 64),
        sub_public("s-bad-content", pkg("mod-c", kind="plain"), content_hash="e" * 64),
        sub_public("s-pend", pkg("mod-p", kind="plain"), status="pending_review"),
        sub_public("s-other-id", pkg("mod-i", kind="plain"), id="other-id"),
        share("ok", pk_ok, submission_id="s-ok"),
        share("bad-hash", pkg("mod-h", kind="plain"), submission_id="s-bad-hash"),
        share("bad-content", pkg("mod-c", kind="plain"), submission_id="s-bad-content"),
        share("pend", pkg("mod-p", kind="plain"), submission_id="s-pend"),
        share("gone", pkg("mod-g", kind="plain"), submission_id="s-gone"),
        share("bad-sid", pkg("mod-b", kind="plain"), submission_id="bad id!"),
        share("other-id", pkg("mod-i", kind="plain"), submission_id="s-other-id"),
    ], [step(sid(pkg(name, kind="plain"))) for name in ("mod-h", "mod-c", "mod-p", "mod-g", "mod-b", "mod-i")]
        + [step(sid(pk_ok)), step(sid(pk_ok))])

    # 5. Shares that are on product versions are installed as pointers.
    product = _product_id("t_cloud_1", "mod-s")
    data = inspect_submission(package_bytes(pk_ok))
    add("pointer_install", [
        sub_public("s-ok", pk_ok), share("ok", pk_ok, submission_id="s-ok"),
        ["raw", "gameVersions", f"{product}__1.0.0", {
            "product_id": product, "status": "approved", "version": "1.0.0", "submission_id": "s-ok",
            "package_hash": data["package_hash"], "content_hash": data["content_hash"], "entry_file": "index.html",
            "artifact_prefix": "game-artifacts/p/1.0.0/c/", "package_bytes": 100, "owner_id": "t_cloud_1"}],
    ], [step(sid(pk_ok), builtin_conflict=local_id(pk_ok)), step(sid(pk_ok)), step(sid(pk_ok))])

    # 6. Source policy, manifest identity and recorded package facts.
    pk_m = [pkg(f"m-{i}") for i in range(9)]
    add("source_and_manifest_checks", [
        share("m0", pkg("m-plain", kind="plain")),
        share("m1", pk_m[1], source_module_id="other-id"), share("m2", pk_m[2], version="2.0.0"),
        share("m3", pk_m[3], entry_file="main.html"), share("m4", pk_m[4], package_bytes=1),
        share("m5", pk_m[5], file_count=99), share("m6", pk_m[6], unpacked_bytes=1),
        share("m7", pk_m[7], content_hash="d" * 64),
        share("m8", pk_m[8], package_bytes=DROP, file_count=DROP, unpacked_bytes=DROP, content_hash=DROP,
              signature_status=DROP, archive_object=DROP, title=DROP, category=DROP, description=DROP),
    ], [step(sid(pkg("m-plain", kind="plain")))] + [step(sid(item)) for item in pk_m[1:]])

    # 7. Install id conflict, storage quota and staging failure.
    add("conflict_quota_and_staging", [
        share("ok", pk1), ["fault", stage_path(pk1), "upload_error"],
    ], [
        step(sid(pk1), builtin_conflict=local_id(pk1)),
        step(sid(pk1), env={"THINKGROW_GAME_STORAGE_QUOTA_BYTES": "1"}),
        step(sid(pk1), env={"THINKGROW_GAME_STORAGE_QUOTA_BYTES": "-5"}),
        step(sid(pk1)),
    ])

    # 8. Installing, again, an update, and a different file under the same version.
    add("install_sequence", [share("v1", pk1), share("v1x", pk1x), share("v2", pk2)], [
        step(sid(pk1)), step(sid(pk1x)), step(sid(pk1)), step(sid(pk2)), step(sid(pk2))
    ])

    # 9. The receiving teacher already has a module under the same install id.
    local = local_id(pk2)
    old = {"id": local, "install_id": local, "owner_id": "t_cloud_2", "version": "1.0.0",
           "package_hash": hashlib.sha256(package_bytes(pk1)).hexdigest(), "package_bytes": 10, "status": "installed",
           "storage_layout": "versioned"}
    for label, extra, who in (
            ("owned_by_someone_else", [["raw", "gameModules", local, {**old, "owner_id": "t_cloud_1"}]], "b"),
            ("in_use", [["raw", "gameRooms", "room-1", {"game_id": local, "status": "running"}]], "b"),
            ("room_closed", [["raw", "gameRooms", "room-1", {"game_id": local, "status": "closed"}]], "b"),
            ("backup_conflict", [["raw", "gameModules", local, old],
                                 ["raw", "gameModuleBackups", f"{local}__1.0.0", {**old, "package_hash": "c" * 64}]], "b"),
            ("backup_exists", [["raw", "gameModules", local, old],
                               ["raw", "gameModuleBackups", f"{local}__1.0.0", old]], "b"),
            ("update_with_backup", [["raw", "gameModules", local, old]], "b")):
        add("existing_module_" + label, [share("v2", pk2)] + extra, [step(sid(pk2), actor=who)])

    # 10. The share or its approval changes while the install is running.
    sub_args = [sub_public("s-ok", pk_ok), share("ok", pk_ok, submission_id="s-ok")]
    big = {"id": "big-other", "install_id": "big-other", "owner_id": "t_cloud_2", "version": "9.9.9",
           "package_hash": "b" * 64, "package_bytes": 10 ** 9, "status": "installed", "storage_layout": "versioned"}
    for label, setup in (
            ("share_withdrawn", [share("v1", pk1), ["hook", f"gameShares/{sid(pk1)}", 1, {"status": "withdrawn"}]]),
            ("share_changed", [share("v1", pk1), ["hook", f"gameShares/{sid(pk1)}", 1, {"package_hash": "f" * 64}]]),
            ("approval_revoked", sub_args + [["hook", "gameSubmissions/s-ok", 2, {"status": "revoked"}]]),
            ("quota_guard", [share("v1", pk1), ["hook", f"gameModules/{local_id(pk1)}", 1, big, "gameModules/big-other"]])):
        target = pk_ok if label == "approval_revoked" else pk1
        add("in_flight_" + label, setup, [step(sid(target))])
    return cases
