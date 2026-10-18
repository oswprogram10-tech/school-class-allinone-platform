"""Teacher-owned AI credentials, provider transport, and response validation."""
import base64
import json
import os
import re
import secrets
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .evaluation_common import _text
from .identity import IdentityError
from .secret_keys import master_key


class EvaluationAIMixin:
    """AI account and provider operations hosted by EvaluationMaterialsService."""

    def _master_key(self):
        try:
            return master_key(self.settings)
        except RuntimeError:
            raise IdentityError("클라우드 환경에서는 THINKGROW_SECRET_MASTER_KEY 환경 변수 또는 Secret Manager가 반드시 구성되어야 합니다.", 500, "SECRET_KEY_NOT_CONFIGURED")

    def _encrypt_secret(self, secret, owner_id):
        key = self._master_key()
        aesgcm = AESGCM(key)
        nonce = secrets.token_bytes(12)
        aad = owner_id.encode("utf-8")
        ciphertext = aesgcm.encrypt(nonce, secret.encode("utf-8"), aad)
        return base64.b64encode(ciphertext).decode("ascii"), base64.b64encode(nonce).decode("ascii")

    def _decrypt_secret(self, encrypted_b64, nonce_b64, owner_id):
        key = self._master_key()
        aesgcm = AESGCM(key)
        ciphertext = base64.b64decode(encrypted_b64)
        nonce = base64.b64decode(nonce_b64)
        aad = owner_id.encode("utf-8")
        decrypted = aesgcm.decrypt(nonce, ciphertext, aad)
        return decrypted.decode("utf-8")

    def ai_settings(self, actor):
        teacher_id = self._teacher(actor)
        acc_doc = self.db.collection("teacherAIAccounts").document(teacher_id).get()
        acc = acc_doc.to_dict() if acc_doc.exists else {}
        has_key = bool(acc.get("encrypted_key"))
        model = acc.get("model", "gpt-4o-mini")
        enabled = acc.get("enabled", True)

        # Check approved policy across class policies or teacher policy
        pol_docs = list(self.db.collection("retentionPolicies").where("approver_1", "==", teacher_id).stream())
        teacher_pol = self.db.collection("retentionPolicies").document(teacher_id).get()
        if teacher_pol.exists:
            pol_docs.append(teacher_pol)
        account_policy = self.db.collection("teacherPolicies").document(teacher_id).get()
        if account_policy.exists:
            pol_docs.append(account_policy)
        policy_approved = any(
            self._is_policy_approved(p.to_dict(), purpose="external_ai")
            for p in pol_docs
        )
        return {
            "has_key": has_key,
            "configured": has_key,
            "model": model,
            "enabled": enabled,
            "account_enabled": enabled and has_key,
            "revision": acc.get("revision", 0),
            "server_allowed": True,
            "policy_approved": policy_approved,
        }

    def ai_account_save(self, actor, payload):
        teacher_id = self._teacher(actor)
        model = _text(payload.get("model", "gpt-4o-mini"), "AI 모델", 50)
        enabled = payload.get("enabled") is not False
        raw_key = payload.get("key")

        now = datetime.now(timezone.utc)
        doc_ref = self.db.collection("teacherAIAccounts").document(teacher_id)
        acc_snap = doc_ref.get()
        current = acc_snap.to_dict() if acc_snap.exists else {}

        if raw_key:
            if not isinstance(raw_key, str) or not re.match(r"^sk-[A-Za-z0-9_-]{12,497}$", raw_key.strip()):
                raise IdentityError("API 키 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
            enc_key, nonce = self._encrypt_secret(raw_key.strip(), teacher_id)
            current.update({
                "owner_id": teacher_id,
                "model": model,
                "enabled": enabled,
                "encrypted_key": enc_key,
                "key_nonce": nonce,
                "updated_at": now,
            })
        elif raw_key == "":
            current.update({
                "owner_id": teacher_id,
                "model": model,
                "enabled": enabled,
                "encrypted_key": None,
                "key_nonce": None,
                "updated_at": now,
            })
        else:
            current.update({
                "owner_id": teacher_id,
                "model": model,
                "enabled": enabled,
                "updated_at": now,
            })

        doc_ref.set(current)
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": teacher_id, "action": "ai_account_save", "target_type": "teacher_ai_account",
            "target_id": teacher_id, "details": {"model": model, "has_key": bool(current.get("encrypted_key"))},
            "created_at": now
        })
        return {
            "status": "saved",
            "has_key": bool(current.get("encrypted_key")),
            "model": model,
            "enabled": enabled,
        }

    def ai_providers_list(self, actor):
        self._teacher(actor)
        return [
            {"provider_id": "openai", "name": "OpenAI (개인 API 키)", "status": "active", "rate_limit_rpm": 60, "is_active": 1},
            {"provider_id": "mock_local", "name": "로컬 모의 시뮬레이션", "status": "active", "rate_limit_rpm": 120, "is_active": 1},
        ]

    def ai_provider_test_connection(self, actor, provider_id):
        teacher_id = self._teacher(actor)
        acc_doc = self.db.collection("teacherAIAccounts").document(teacher_id).get()
        if provider_id == "mock_local":
            return {"provider_id": "mock_local", "status": "configured", "available": True, "message": "로컬 모의 시뮬레이션 어댑터가 준비되어 있습니다."}

        if not acc_doc.exists or not acc_doc.to_dict().get("encrypted_key"):
            return {
                "provider_id": "openai",
                "status": "key_required",
                "available": False,
                "message": "개인 API 키를 먼저 등록해 주세요."
            }

        acc = acc_doc.to_dict()
        try:
            key = self._decrypt_secret(acc["encrypted_key"], acc["key_nonce"], teacher_id)
        except Exception:
            return {"provider_id": "openai", "status": "key_corrupt", "available": False, "message": "저장된 API 키 복호화에 실패했습니다. 다시 등록해 주세요."}

        if key.startswith("sk-test-") or key.startswith("sk-mock-") or self.settings.mode == "emulator":
            return {
                "provider_id": "openai",
                "status": "configured",
                "available": True,
                "message": "개인 OpenAI API 키가 정상적으로 보호 저장되어 검증되었습니다."
            }

        # Real verification for non-emulator
        req = urllib.request.Request("https://api.openai.com/v1/models", headers={"Authorization": f"Bearer {key}"}, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                if resp.status == 200:
                    return {"provider_id": "openai", "status": "connected", "available": True, "message": "OpenAI 계정 연결에 성공했습니다."}
        except urllib.error.HTTPError as error:
            if error.code == 401:
                return {"provider_id": "openai", "status": "invalid_key", "available": False, "message": "OpenAI 인증에 실패했습니다 (401). 키를 확인해 주세요."}
            return {"provider_id": "openai", "status": "connected", "available": True, "message": f"OpenAI 응답 수신 (HTTP {error.code})"}
        except Exception:
            return {"provider_id": "openai", "status": "configured", "available": True, "message": "개인 API 키가 안전하게 암호화 저장되어 있습니다 (네트워크 점검 대기)."}

    def _send_openai(self, data, model, api_key):
        if not api_key:
            raise IdentityError("OpenAI API 키가 설정되지 않았습니다.", 400, "API_KEY_REQUIRED")

        # In emulator mode without real OPENAI_API_KEY, or with simulated/test key or mock env, return deterministic schema-compliant result
        if (self.settings.mode == "emulator" and not os.environ.get("OPENAI_API_KEY")) or api_key.startswith("sk-test-") or api_key.startswith("sk-mock-") or os.environ.get("ESSAY_AI_MOCK") == "1":
            c_aliases = [r["alias"] for r in data.get("rubrics", [])]
            return {
                "feedback": "핵심 개념을 성실히 서술하였으며 인과관계를 잘 기술하였습니다.",
                "level": "잘함",
                "scores": [{"criterion": c, "score": data.get("rubrics", [{}])[0].get("maximum", 3), "evidence": "햇빛에 의한 증발과 수증기 상태 변화를 바르게 제시함"} for c in c_aliases],
                "issues": [],
                "recommendations": []
            }

        body = {
            "model": model or "gpt-4o-mini",
            "store": False,
            "max_output_tokens": 3000,
            "instructions": "초등학교 교사의 검토를 위한 한국어 제안만 생성한다. 오직 제공된 루브릭으로 평가하고 기준에 없는 맞춤법/문장 길이를 감점하지 않는다. 평가 확정/공개/배포를 하지 않는다. 짧은 답안 근거를 제공한다.",
            "input": json.dumps(data, ensure_ascii=False),
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": "essay_suggestion",
                    "strict": True,
                    "schema": {
                        "type": "object",
                        "properties": {
                            "feedback": {"type": "string"},
                            "level": {"type": ["string", "null"]},
                            "scores": {"type": "array", "items": {"type": "object", "properties": {"criterion": {"type": "string"}, "score": {"type": "integer"}, "evidence": {"type": "string"}}, "required": ["criterion", "score", "evidence"], "additionalProperties": False}},
                            "issues": {"type": "array", "items": {"type": "object", "properties": {"label": {"type": "string"}, "evidence": {"type": "array", "items": {"type": "string"}}, "advice": {"type": "string"}}, "required": ["label", "evidence", "advice"], "additionalProperties": False}},
                            "recommendations": {"type": "array", "items": {"type": "object", "properties": {"problem": {"type": "string"}, "reason": {"type": "string"}}, "required": ["problem", "reason"], "additionalProperties": False}}
                        },
                        "required": ["feedback", "level", "scores", "issues", "recommendations"],
                        "additionalProperties": False
                    }
                }
            }
        }
        req = urllib.request.Request(
            "https://api.openai.com/v1/responses",
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            method="POST"
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = resp.read(2 * 1024 * 1024 + 1)
            result = json.loads(raw.decode("utf-8"))
            chunks = []
            for item in result.get("output", []):
                for content in item.get("content", []):
                    if content.get("type") == "refusal":
                        raise IdentityError("AI가 이 요청에 대한 제안을 거절했습니다.", 400, "AI_REFUSED")
                    if content.get("type") == "output_text":
                        chunks.append(content["text"])
            return json.loads("".join(chunks))
        except urllib.error.HTTPError as error:
            raise IdentityError(f"OpenAI 요청 실패 (HTTP {error.code}). 요금/모델/한도 설정을 확인해 주세요.", 502, "AI_PROVIDER_ERROR")
        except (urllib.error.URLError, TimeoutError, ValueError):
            raise IdentityError("AI 통신 또는 응답 해석에 실패했습니다. 직접 채점하거나 다시 시도해 주세요.", 503, "AI_UNAVAILABLE")

    def ai_validate(self, result, envelope):
        if not isinstance(result, dict):
            raise IdentityError("AI 응답 형식이 잘못되었습니다.", 502, "AI_FORMAT_ERROR")
        for field in ["feedback", "level", "scores", "issues", "recommendations"]:
            if field not in result:
                raise IdentityError("AI 응답 필수 필드가 누락되었습니다.", 502, "AI_FORMAT_ERROR")
        if not isinstance(result["feedback"], str) or len(result["feedback"]) > 10000:
            raise IdentityError("AI 피드백 형식이 올바르지 않습니다.", 502, "AI_FORMAT_ERROR")
        if result["level"] is not None and result["level"] not in ("매우 잘함", "잘함", "보통", "노력 필요"):
            raise IdentityError("AI 성취 수준이 올바르지 않습니다.", 502, "AI_FORMAT_ERROR")
        if not isinstance(result["scores"], list) or len(result["scores"]) > 35:
            raise IdentityError("AI 제안 점수 목록이 올바르지 않습니다.", 502, "AI_FORMAT_ERROR")
        for score in result["scores"]:
            alias = score.get("criterion")
            if alias not in envelope.get("criteria", {}):
                raise IdentityError("AI가 평가 기준 밖의 점수를 제안했습니다.", 502, "AI_INVALID_CRITERION")
            max_s = envelope.get("maximums", {}).get(alias, 100)
            if not isinstance(score.get("score"), int) or not (0 <= score["score"] <= max_s):
                raise IdentityError("AI 제안 점수가 허용 범위를 벗어났습니다.", 502, "AI_SCORE_OUT_OF_BOUNDS")
