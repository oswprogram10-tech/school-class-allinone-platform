"""Account-owned first-run settings and recorded school decisions."""
import copy
import math
import re
import uuid
from datetime import datetime, timedelta, timezone

from .identity import IdentityError, _field
from .ai_provider_client import PROVIDERS
from . import core_store

POLICY_FIELDS = ("purpose", "items", "retention", "contact", "deletion_procedure",
                 "backup_retention", "consent_procedure", "confirmation_note", "ai_review")
DECISIONS = ("school_processing", "overseas_storage", "public_endpoint")


def defaults():
    return {"school": "", "devices": {"pc": 1, "phone": 0, "chromebook": 0, "tablet": 0},
            "device_test": {"status": "not_tested", "date": "", "notes": ""},
            "network": {"name": "", "status": "not_tested", "date": "", "tested_devices": 0, "notes": ""},
            "login_target_seconds": 3.0, "acknowledged": False}


def normalize_document(value):
    if not isinstance(value, dict):
        raise IdentityError("개인 운영 설정을 확인해 주세요.")
    clean = defaults()
    clean["school"] = _field(value.get("school", ""), "학교 표시 이름", 100, False)
    devices = value.get("devices", clean["devices"])
    if not isinstance(devices, dict):
        raise IdentityError("기기 수를 확인해 주세요.")
    for key in clean["devices"]:
        n = devices.get(key, 0)
        if type(n) is not int or not 0 <= n <= 100:
            raise IdentityError("기기 수는 0~100대의 정수로 입력해 주세요.")
        clean["devices"][key] = n
    today = (datetime.now(timezone.utc) + timedelta(hours=9)).date()
    for key in ("device_test", "network"):
        entry = value.get(key, clean[key])
        if not isinstance(entry, dict) or entry.get("status", "not_tested") not in {"not_tested", "passed", "needs_attention"}:
            raise IdentityError("시험 상태를 확인해 주세요.")
        day = _field(entry.get("date", ""), "시험일", 10, False)
        if day:
            try:
                parsed = datetime.strptime(day, "%Y-%m-%d")
                if parsed.strftime("%Y-%m-%d") != day or parsed.date() > today:
                    raise ValueError()
            except ValueError:
                raise IdentityError("시험일은 오늘 또는 이전의 유효한 날짜여야 합니다.") from None
        notes = _field(entry.get("notes", ""), "시험 확인 내용", 3000, False)
        state = entry.get("status", "not_tested")
        if state != "not_tested" and (not day or not notes):
            raise IdentityError("시험한 날짜와 확인 내용을 기록해 주세요.")
        clean[key] = {"status": state, "date": day, "notes": notes}
        if key == "device_test" and state != "not_tested" and not sum(clean["devices"].values()):
            raise IdentityError("시험한 실물 기기를 등록해 주세요.")
        if key == "network":
            n = entry.get("tested_devices", 0)
            if type(n) is not int or not 0 <= n <= 100 or (state != "not_tested" and n < 1):
                raise IdentityError("학교망 시험에 사용한 기기 수를 확인해 주세요.")
            clean[key].update(name=_field(entry.get("name", ""), "학교망 이름", 300, False), tested_devices=n)
    target = value.get("login_target_seconds", 3)
    if type(target) not in {int, float} or not math.isfinite(target) or not .5 <= target <= 30:
        raise IdentityError("로그인 목표는 0.5~30초로 입력해 주세요.")
    clean.update(login_target_seconds=float(target), acknowledged=value.get("acknowledged") is True)
    return clean


def normalize_policy(value):
    if not isinstance(value, dict):
        raise IdentityError("개인정보 처리 정책을 확인해 주세요.")
    approved = value.get("approved") is True
    clean = {key: _field(value.get(key, ""), key, 3000,
                         approved and key not in {"ai_review"}) for key in POLICY_FIELDS}
    clean.update(approved=approved, external_ai_approved=approved and value.get("external_ai_approved") is True)
    if clean["external_ai_approved"] and not clean["ai_review"]:
        raise IdentityError("외부 AI 전송에 필요한 학교 확인 기록을 입력해 주세요.")
    return clean


def normalize_approvals(value):
    if not isinstance(value, dict):
        raise IdentityError("학교 확인 사항을 확인해 주세요.")
    clean = {}
    for key in DECISIONS:
        state = value.get(key, "pending")
        if state not in {"pending", "approved", "denied"}:
            raise IdentityError("학교 확인 상태를 확인해 주세요.")
        clean[key] = state
    clean["approver"] = _field(value.get("approver", ""), "학교 확인 담당자", 200, False)
    clean["reference"] = _field(value.get("reference", ""), "학교 확인 근거", 2000, False)
    if "approved" in clean.values() and (not clean["approver"] or not clean["reference"]):
        raise IdentityError("확인 담당자와 학교 승인·확인 근거를 함께 기록해 주세요.")
    return clean


def data_allowed(row, policy):
    approvals = row.get("cloud_approvals", {})
    return bool(row.get("completed_at") and row.get("document", {}).get("school")
                and row.get("document", {}).get("acknowledged") is True
                and policy.get("approved") is True
                and all(approvals.get(key) == "approved" for key in DECISIONS)
                and approvals.get("approver") and approvals.get("reference"))


class AccountSetupService:
    def __init__(self, identity, materials=None):
        self.identity, self.db, self.materials = identity, identity.db, materials

    def _teacher(self, actor):
        if not isinstance(actor, dict) or actor.get("role") != "teacher":
            raise IdentityError("교사 계정으로 설정해 주세요.", 403, "TEACHER_REQUIRED")
        snap = self.db.collection("teachers").document(actor["id"]).get()
        if not snap.exists:
            raise IdentityError("교사 계정을 확인해 주세요.", 403, "ACCOUNT_INACTIVE")
        self.identity._teacher_profile(snap.to_dict()["uid"])
        return actor["id"]

    def get(self, actor):
        owner = self._teacher(actor)
        snap = self.db.collection("teacherSetups").document(owner).get()
        row = snap.to_dict() if snap.exists else {}
        pol = self.db.collection("teacherPolicies").document(owner).get()
        policy = pol.to_dict() if pol.exists else {"approved": False, "external_ai_approved": False}
        doc = row.get("document", defaults())
        # Stage 4: If active school membership is confirmed, prioritize server-verified school name.
        # For legacy_unassigned existing teachers, preserve existing user-entered display name.
        if actor.get("membership_status") == "active" and actor.get("school_name"):
            doc["school"] = actor["school_name"]
        samples = row.get("login_measurements", [])[-20:]
        times = sorted(s["elapsed_ms"] for s in samples)
        p95 = times[max(0, math.ceil(len(times) * .95) - 1)] if times else None
        return {"document": doc, "revision": row.get("revision", 0), "completed": bool(row.get("completed_at")),
                "policy": policy, "cloud_approvals": row.get("cloud_approvals", {}),
                "cloud": {"storage_location": "us-central1 (미국)", "auth_location": "Firebase 관리 위치",
                          "hosting_location": "전 세계 CDN", "public_endpoint": True,
                          "data_access_allowed": data_allowed(row, policy), "policy_version": 1},
                "standard_target_seconds": 3, "standard_concurrent_students": 35,
                "readiness_source": "teacher_self_reported", "school_35_device_verified": False,
                "measurements": {"samples": samples, "count": len(times), "p95_ms": p95,
                                 "personal_target_met": p95 <= doc["login_target_seconds"] * 1000 if times else None,
                                 "standard_three_seconds_met": p95 <= 3000 if times else None,
                                 "source": "teacher_browser_reported", "school_35_device_verified": False}}

    def save(self, actor, payload):
        owner = self._teacher(actor)
        document = normalize_document(payload.get("document"))
        # Stage 4: If active school membership is confirmed, ensure authoritative school name is maintained.
        if actor.get("membership_status") == "active" and actor.get("school_name"):
            document["school"] = actor["school_name"]
        policy = normalize_policy(payload.get("policy", {}))
        approvals = normalize_approvals(payload.get("cloud_approvals", {}))
        revision = payload.get("revision")
        if type(revision) is not int or revision < 0:
            raise IdentityError("설정 버전을 확인해 주세요.")
        complete = payload.get("complete") is True
        if complete and not document["acknowledged"]:
            raise IdentityError("개인 입력과 학교 확인 절차의 차이를 확인해 주세요.")
        now = datetime.now(timezone.utc)
        setup_ref = self.db.collection("teacherSetups").document(owner)
        policy_ref = self.db.collection("teacherPolicies").document(owner)
        ai_ref = self.db.collection("teacherAIAccounts").document(owner)
        account = payload.get("ai_account")
        encrypted = None
        provider = "openai"
        if account is not None:
            if not isinstance(account, dict) or type(account.get("revision")) is not int:
                raise IdentityError("AI 계정 설정 버전을 확인해 주세요.")
            raw_key = account.get("api_key", "")
            if not isinstance(raw_key, str) or len(raw_key) > 500:
                raise IdentityError("API 키 형식을 확인해 주세요.")
            provider = account.get("provider_id", "openai")
            if provider not in PROVIDERS:
                raise IdentityError("지원하는 AI 제공자는 OpenAI, Claude, Gemini입니다.")
            if raw_key:
                if not 12 <= len(raw_key.strip()) <= 500 or re.search(r"\s|[^\x21-\x7e]", raw_key):
                    raise IdentityError("API 키 형식을 확인해 주세요.")
                encrypted = self.materials()._encrypt_secret(raw_key.strip(), owner, provider)
            model = _field(account.get("model", PROVIDERS[provider]["default_model"]), "AI 모델", 120)
            if account.get("remove_key") is True and account.get("enabled") is True:
                raise IdentityError("키를 제거하려면 AI 사용도 꺼 주세요.")
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,119}", model):
                raise IdentityError("AI 모델 이름을 확인해 주세요.")
        tx = self.db.transaction()

        @self.identity._transactional
        def commit(transaction):
            snap = setup_ref.get(transaction=transaction)
            previous = snap.to_dict() if snap.exists else {}
            old_ai = ai_ref.get(transaction=transaction) if account is not None else None
            ai = old_ai.to_dict() if old_ai is not None and old_ai.exists else {}
            if previous.get("revision", 0) != revision:
                raise IdentityError("다른 창에서 설정이 변경되었습니다. 다시 열어 주세요.", 409, "REVISION_CONFLICT")
            if account is not None and ai.get("revision", 0) != account["revision"]:
                raise IdentityError("AI 계정 설정이 변경되었습니다. 다시 열어 주세요.", 409, "REVISION_CONFLICT")
            if account is not None:
                ai = copy.deepcopy(ai)
                keys = ai.get("provider_keys") if isinstance(ai.get("provider_keys"), dict) else {}
                keys = dict(keys)
                if account.get("remove_key") is True:
                    keys.pop(provider, None)
                    if provider == "openai":
                        ai.update(encrypted_key=None, key_nonce=None)
                elif encrypted:
                    keys[provider] = {"encrypted_key": encrypted[0], "key_nonce": encrypted[1],
                                      "model": model, "aad_version": 2, "updated_at": now}
                    if provider == "openai":
                        legacy = self.materials()._encrypt_secret(raw_key.strip(), owner)
                        ai.update(encrypted_key=legacy[0], key_nonce=legacy[1])
                has_key = bool(keys.get(provider, {}).get("encrypted_key") or
                               (provider == "openai" and ai.get("encrypted_key")))
                if account.get("enabled") is True and not has_key:
                    raise IdentityError("API 키를 입력하거나 AI 사용을 꺼 주세요.")
                ai.update(owner_id=owner, provider=provider, provider_keys=keys,
                          model=model if provider == "openai" else ai.get("model", "gpt-4o-mini"),
                          enabled=account.get("enabled") is True,
                          revision=ai.get("revision", 0) + 1, updated_at=now)
            row = {"owner_id": owner, "document": document, "cloud_approvals": approvals,
                   "revision": revision + 1, "completed_at": now if complete else None,
                   "updated_at": now, "login_measurements": previous.get("login_measurements", []),
                   "policy_version": 1, "approval_source": "account_user_reported"}
            policy.update(owner_id=owner, updated_at=now, status="approved" if policy["approved"] else "unconfigured")
            transaction.set(setup_ref, row)
            transaction.set(policy_ref, policy)
            if account is not None:
                transaction.set(ai_ref, ai)
            transaction.set(core_store.audit_log_doc(self.db, uuid.uuid4().hex), {
                "actor_id": owner, "action": "teacher_setup_save", "target_id": owner,
                "details": {"revision": revision + 1, "completed": complete,
                            "data_access_allowed": data_allowed(row, policy), "approval_source": "account_user_reported"},
                "created_at": now})
        commit(tx)
        return self.get(actor)

    def measurement(self, actor, payload):
        owner = self._teacher(actor)
        value = payload.get("elapsed_ms")
        if type(value) not in {int, float} or not math.isfinite(value) or not 1 <= value <= 300000:
            raise IdentityError("로그인 측정 시간을 확인해 주세요.")
        ref = self.db.collection("teacherSetups").document(owner)
        tx = self.db.transaction()

        @self.identity._transactional
        def save(transaction):
            snap = ref.get(transaction=transaction)
            row = snap.to_dict() if snap.exists else {}
            samples = row.get("login_measurements", [])[-19:] + [{"elapsed_ms": float(value),
                        "source": "teacher_browser_reported", "created_at": datetime.now(timezone.utc).isoformat()}]
            transaction.set(ref, {"login_measurements": samples}, merge=True)
        save(tx)
        return {"saved": True}

    def policy_notice(self, actor):
        if actor.get("role") == "teacher":
            return self.get(actor)["policy"]
        if actor.get("role") != "student":
            raise IdentityError("로그인이 필요합니다.", 401, "AUTH_REQUIRED")
        fields = ("purpose", "items", "retention", "contact", "deletion_procedure", "backup_retention", "consent_procedure")
        result = {key: [] for key in fields}; approved = True; count = 0
        for member in self.db.collection("classMemberships").where("student_id", "==", actor["id"]).stream():
            data = member.to_dict()
            if data.get("active") is not True:
                continue
            room = self.db.collection("classes").document(data["class_id"]).get()
            if not room.exists or room.to_dict().get("active") is not True:
                continue
            record = room.to_dict(); count += 1
            policy = self.db.collection("teacherPolicies").document(record["owner_id"]).get()
            row = policy.to_dict() if policy.exists else {}
            approved = approved and row.get("approved") is True
            for key in fields:
                if row.get(key):
                    result[key].append(record.get("name", "소속 학급") + ": " + row[key])
        return {**{key: "\n".join(values) for key, values in result.items()}, "approved": bool(count and approved),
                "notice": "자료는 미국 us-central1에 저장되며 인증과 웹 전송은 제공자가 관리합니다. 열람·정정·삭제는 위 담당자에게 문의해 주세요."}

    def require_access(self, actor):
        owners = []
        if actor.get("role") == "teacher":
            owners = [actor["id"]]
        elif actor.get("role") == "student":
            for member in self.db.collection("classMemberships").where("student_id", "==", actor["id"]).stream():
                row = member.to_dict()
                if row.get("active") is True:
                    room = self.db.collection("classes").document(row["class_id"]).get()
                    if room.exists and room.to_dict().get("active") is True:
                        owners.append(room.to_dict().get("owner_id"))
        if not owners:
            raise IdentityError("소속 학급을 확인해 주세요.", 403, "CLASS_ACCESS_DENIED")
        self.require_owners(owners)

    def require_class(self, class_id):
        if not isinstance(class_id, str) or not class_id or "/" in class_id:
            raise IdentityError("학급을 확인해 주세요.", 400, "INVALID_REQUEST")
        room = self.db.collection("classes").document(class_id).get()
        if not room.exists or room.to_dict().get("active") is not True:
            raise IdentityError("학급을 확인해 주세요.", 403, "CLASS_ACCESS_DENIED")
        self.require_owners([room.to_dict().get("owner_id")])

    def require_owners(self, owners):
        for owner in set(owners):
            if not isinstance(owner, str) or not owner:
                raise IdentityError("학급의 교사 계정을 확인해 주세요.", 403, "CLASS_ACCESS_DENIED")
            setup = self.db.collection("teacherSetups").document(owner).get()
            policy = self.db.collection("teacherPolicies").document(owner).get()
            if not data_allowed(setup.to_dict() if setup.exists else {}, policy.to_dict() if policy.exists else {}):
                raise IdentityError("교사의 최초 운영 설정과 학교 확인 사항을 완료해 주세요.", 409, "ACCOUNT_SETUP_REQUIRED")
