"""AI deliberation, consent-gated proposal, and processing-policy workflows."""
import datetime
import hashlib
import hmac
import json
import os
import re
import uuid
from datetime import timezone

from .evaluation_common import _canonical, _iso, _text
from .identity import IdentityError


class EvaluationAIWorkflowMixin:
    """AI workflow behavior hosted by EvaluationMaterialsService."""

    def ai_deliberation_preview(self, actor, payload):
        teacher_id = self._teacher(actor)
        assignment_id = _text(payload.get("assignment_id"), "과제 ID", 64)
        student_id = _text(payload.get("student_id"), "학생 ID", 64)

        if not self.assessment:
            raise IdentityError("평가 서비스를 사용할 수 없습니다.", 503, "ASSESSMENT_UNAVAILABLE")

        asgn, prob = self.assessment._authorize_teacher_assignment(actor, assignment_id, action="grade")
        class_id = asgn.get("class_id")

        if not self.processing_allowed(class_id, student_id, "external_ai"):
            raise IdentityError("해당 학생의 외부 AI 처리 동의가 없어 제안을 생성할 수 없습니다.", 403, "CONSENT_REQUIRED")

        ans_snap = self.db.collection("answers").document(f"{assignment_id}__{student_id}").get()
        if not ans_snap.exists:
            raise IdentityError("제출된 답안을 찾을 수 없습니다.", 404, "NOT_FOUND")
        ans = ans_snap.to_dict()

        v_snaps = list(self.db.collection("answerVersions")
                       .where("answer_id", "==", ans["id"])
                       .order_by("version", direction="DESCENDING")
                       .limit(1).stream())
        if not v_snaps:
            raise IdentityError("답안 본문 버전을 찾을 수 없습니다.", 404, "NOT_FOUND")
        ver = v_snaps[0].to_dict()

        student_text = ver.get("body", "")
        subject = prob.get("subject", "교과")
        title = prob.get("title", "과제")

        candidates = [w for w in re.split(r'[\s,.?!]+', f"{subject} {title} 증발 햇빛 물 온도 상태변화 수증기 원인 결과 관찰 사실 현상") if len(w) >= 2]
        ev_a = [w for w in candidates if w in student_text][:2]
        if not ev_a:
            words = [w for w in re.split(r'[\s,.?!]+', student_text) if len(w) >= 2]
            ev_a = words[:2] if words else [student_text[:10]]

        connectors = ['때문에', '해서', '하면', '된다', '변한다', '생각한다', '까닭', '결과', '줄어듭니다', '늘어납니다', '나타난다']
        ev_b = [w for w in connectors if w in student_text][:2]
        if not ev_b:
            words_rev = [w for w in re.split(r'[\s,.?!]+', student_text) if len(w) >= 2 and w not in ev_a]
            ev_b = words_rev[:2] if words_rev else ([student_text[-10:]] if len(student_text) >= 10 else [student_text])

        quoted_a = ', '.join(f"'{w}'" for w in ev_a)
        quoted_b = ', '.join(f"'{w}'" for w in ev_b)

        p_a = {
            'perspective_name': f"{subject} 개념 및 내용 타당성 관점",
            'level': '잘함' if len(student_text) >= 30 else '보통',
            'feedback': f"'{title}' 활동과 관련하여 학생 답안에서 {quoted_a} 등의 핵심 내용을 중심으로 교과 개념을 전개하였습니다.",
            'evidence': ev_a,
            'rationale': f"{subject} 성취기준 및 평가 요소에 부합하는 서술을 확인할 수 있습니다.",
            'limitation': '구체적인 관찰 정황이나 추가적인 근거 사례를 보강하면 글의 설득력이 더욱 높아집니다.'
        }
        p_b = {
            'perspective_name': '서술 구성 및 논리적 연결 관점',
            'level': '보통',
            'feedback': f"문장 내에서 {quoted_b} 등의 표현을 활용하여 원인과 결과를 유기적으로 연결하고자 시도하였습니다.",
            'evidence': ev_b,
            'rationale': '서술형 문장의 기본 구조(원인-결과, 주장과 뒷받침)를 충실히 갖추었습니다.',
            'limitation': '문장 간의 접속 관계와 설명의 구체성을 한층 더 다듬을 수 있습니다.'
        }

        all_evidence = p_a['evidence'] + p_b['evidence']
        for quote in all_evidence:
            if quote not in student_text:
                self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
                    "actor_id": teacher_id, "action": "ai_evidence_mismatch", "target_type": "answer_version",
                    "target_id": ver["id"], "details": {"mismatched_quote": quote},
                    "created_at": datetime.datetime.now(timezone.utc)
                })
                return {
                    'status': 'evidence_mismatch',
                    'error': f'답안 원문과 일치하지 않는 인용("{quote}")이 발견되어 AI 제안을 폐기하고 직접 채점으로 전환합니다.',
                    'fallback': 'teacher_direct_grading'
                }

        delib_id = uuid.uuid4().hex
        now = datetime.datetime.now(timezone.utc)
        doc = {
            "id": delib_id,
            "assignment_id": assignment_id,
            "student_id": student_id,
            "version_id": ver["id"],
            "perspective_a": p_a,
            "perspective_b": p_b,
            "evidence_matches": all_evidence,
            "status": "draft",
            "confirmed_perspective": None,
            "confirmed_by": None,
            "created_at": now,
            "updated_at": now,
        }
        self.db.collection("aiVirtualDeliberations").document(delib_id).set(doc)

        return {
            'status': 'draft',
            'deliberation_id': delib_id,
            'assignment_id': assignment_id,
            'student_id': student_id,
            'version_id': ver["id"],
            'perspective_a': p_a,
            'perspective_b': p_b,
            'evidence_matches': all_evidence,
            'is_simulated': True,
            'model': 'mock-simulation-gpt-4o-mini',
            'external_api_connected': False,
            'quality_benchmarked': False,
            'engine_notice': '⚠️ 로컬 모의 시뮬레이션 분석 엔진으로 생성된 가상 협의 초안입니다. (실제 외부 유료 API 미호출)',
            'simulation_disclaimer': '현재 단계는 로컬 mock 시뮬레이션으로 동작하며, 교사별 실제 OpenAI API 키 연동 및 실제 AI 평가 품질 검증은 미완료 상태입니다.',
            'notice': '본 비교는 교사 검토용 초안이며 학생에게 자동 발송되거나 점수에 자동 반영되지 않습니다.'
        }

    def ai_confirm_deliberation(self, actor, payload):
        teacher_id = self._teacher(actor)
        delib_id = _text(payload.get("deliberation_id"), "협의 ID", 64)
        choice = payload.get("choice", "perspective_a")
        custom_feedback = payload.get("custom_feedback")

        delib_ref = self.db.collection("aiVirtualDeliberations").document(delib_id)
        delib_snap = delib_ref.get()
        if not delib_snap.exists:
            raise IdentityError("가상 협의 기록을 찾을 수 없습니다.", 404, "NOT_FOUND")
        delib = delib_snap.to_dict()

        if self.assessment:
            self.assessment._authorize_teacher_assignment(actor, delib["assignment_id"], action="grade")

        p_a = delib.get("perspective_a", {})
        p_b = delib.get("perspective_b", {})
        selected = p_a if choice == "perspective_a" else p_b
        final_fb = custom_feedback or selected.get("feedback", "")

        now = datetime.datetime.now(timezone.utc)
        delib_ref.update({
            "status": "confirmed",
            "confirmed_perspective": choice,
            "confirmed_by": teacher_id,
            "final_feedback": final_fb,
            "updated_at": now,
        })
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": teacher_id, "action": "ai_deliberation_confirmed", "target_type": "ai_deliberation",
            "target_id": delib_id, "details": {"choice": choice}, "created_at": now
        })
        return {
            "status": "confirmed",
            "deliberation_id": delib_id,
            "selected_perspective": choice,
            "final_feedback": final_fb,
        }

    def ai_batch_propose(self, actor, payload):
        teacher_id = self._teacher(actor)
        assignment_id = _text(payload.get("assignment_id"), "과제 ID", 64)
        items = payload.get("items", [])
        if not isinstance(items, list) or len(items) > 50:
            raise IdentityError("일괄 처리 항목 수는 1~50개여야 합니다.", 400, "INVALID_REQUEST")

        if self.assessment:
            asgn, _ = self.assessment._authorize_teacher_assignment(actor, assignment_id, action="grade")
            class_id = asgn["class_id"]
        else:
            class_id = ""

        today = datetime.datetime.now(timezone.utc).isoformat()[:10]
        metrics_stream = self.db.collection("aiRequestMetrics")\
            .where("actor_id", "==", teacher_id).stream()
        current_count = sum(1 for m in metrics_stream if str((m.to_dict() or {}).get("created_at", ""))[:10] == today)
        try:
            daily_limit = min(5000, max(1, int(os.environ.get("ESSAY_AI_DAILY_REQUESTS", "50"))))
        except (TypeError, ValueError):
            daily_limit = 50
        if current_count + len(items) > daily_limit:
            raise IdentityError(f"일일 AI 처리 한도({daily_limit}건)를 초과합니다. (오늘 처리: {current_count}건)", 429, "RATE_LIMITED")

        batch_results = []
        now = datetime.datetime.now(timezone.utc)
        for item in items:
            student_id = item.get("student_id")
            version_id = item.get("version_id")
            if not student_id or not version_id:
                continue
            req_id = hashlib.sha256(f"{assignment_id}:{student_id}:{version_id}:batch".encode()).hexdigest()

            if not self.processing_allowed(class_id, student_id, "external_ai"):
                batch_results.append({
                    "student_id": student_id, "version_id": version_id,
                    "status": "skipped_consent_denied", "request_id": req_id
                })
                continue

            metric_id = uuid.uuid4().hex
            prompt_tokens = 150
            completion_tokens = 80
            est_cost = (prompt_tokens * 0.0000015) + (completion_tokens * 0.000002)
            duration_ms = 180

            doc = {
                "id": metric_id, "actor_id": teacher_id, "request_id": req_id,
                "assignment_id": assignment_id, "student_id": student_id, "version_id": version_id,
                "kind": "batch_feedback", "model": "mock-simulation-gpt-4o-mini",
                "prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens,
                "estimated_cost_usd": est_cost, "duration_ms": duration_ms,
                "status": "simulated_success", "is_simulated": True, "created_at": now
            }
            self.db.collection("aiRequestMetrics").document(metric_id).set(doc)
            batch_results.append({
                "student_id": student_id, "version_id": version_id,
                "status": "simulated_success", "is_simulated": True,
                "model": "mock-simulation-gpt-4o-mini", "request_id": req_id,
                "estimated_cost_usd": round(est_cost, 6)
            })

        return {
            "assignment_id": assignment_id,
            "total_items": len(items),
            "processed": len(batch_results),
            "results": batch_results,
        }

    def get_ai_cost_observability(self, actor, class_id=None):
        teacher_id = self._teacher(actor)
        metrics = [m.to_dict() for m in self.db.collection("aiRequestMetrics").where("actor_id", "==", teacher_id).stream()]

        daily_limit = self._daily_limit() if hasattr(self, "_daily_limit") else min(
            5000, max(1, int(os.environ.get("ESSAY_AI_DAILY_REQUESTS", "50"))))
        now = datetime.datetime.now(timezone.utc)
        today = now.date().isoformat()
        metric_today_count = sum(1 for r in metrics if (_iso(r.get("created_at")) or "").startswith(today))
        usage_id = hashlib.sha256(teacher_id.encode()).hexdigest()[:32] + "__" + today
        usage_snap = self.db.collection("aiProviderUsageDaily").document(usage_id).get()
        usage_data = usage_snap.to_dict() if usage_snap.exists else {}
        today_count = max(metric_today_count, int(usage_data.get("count", 0) or 0))

        real_reqs = sum(1 for r in metrics if not r.get("is_simulated"))
        sim_reqs = sum(1 for r in metrics if r.get("is_simulated"))
        real_rows = [r for r in metrics if not r.get("is_simulated")]
        sim_rows = [r for r in metrics if r.get("is_simulated")]
        real_cost_known = all(isinstance(r.get("estimated_cost_usd"), (int, float)) for r in real_rows)
        real_cost = sum(r.get("estimated_cost_usd", 0.0) for r in real_rows) if real_cost_known else None
        sim_cost = sum((r.get("estimated_cost_usd") or 0.0) for r in sim_rows)

        by_model = {}
        for r in metrics:
            k = (r.get("provider_id", "openai"), r.get("model", ""), r.get("status", ""), r.get("is_simulated", False))
            if k not in by_model:
                by_model[k] = {"provider_id": k[0], "model": k[1], "status": k[2], "is_simulated": k[3], "req_count": 0,
                               "total_prompt_tokens": 0, "total_completion_tokens": 0, "total_tokens": 0,
                               "total_cost_usd": 0.0, "cost_known": True}
            by_model[k]["req_count"] += 1
            by_model[k]["total_prompt_tokens"] += r.get("prompt_tokens", 0)
            by_model[k]["total_completion_tokens"] += r.get("completion_tokens", 0)
            by_model[k]["total_tokens"] += r.get("total_tokens", 0)
            if isinstance(r.get("estimated_cost_usd"), (int, float)):
                by_model[k]["total_cost_usd"] += r["estimated_cost_usd"]
            else:
                by_model[k]["cost_known"] = False
        for row in by_model.values():
            if not row["cost_known"]:
                row["total_cost_usd"] = None

        return {
            "today_requests": today_count,
            "daily_limit": daily_limit,
            "real_requests": real_reqs,
            "simulated_requests": sim_reqs,
            "real_cost_usd": round(real_cost, 6) if real_cost is not None else None,
            "simulated_cost_usd": round(sim_cost, 6),
            "real_cost_note": "공급자별 가격 정보를 실시간 조회하지 않아 실제 비용은 미산정입니다." if real_cost is None else None,
            "metrics_by_model": list(by_model.values()),
        }

    def ai_preview(self, actor, payload):
        self._teacher(actor)
        kind = payload.get("kind")
        if kind not in {"grade", "misconceptions", "recommend"}:
            raise IdentityError("AI 작업을 확인해 주세요.", 400, "INVALID_REQUEST")
        assignment_id = _text(payload.get("assignment_id"), "과제 ID", 64)

        if not self.assessment:
            raise IdentityError("평가 서비스를 사용할 수 없습니다.", 503, "ASSESSMENT_UNAVAILABLE")

        report = self.assessment.submissions(actor, assignment_id)
        class_id = report["assignment"]["class_id"]
        names = [s["name"] for s in report["students"] if len(s["name"]) >= 2]

        def redact(value):
            result = str(value or "")
            for name in sorted(names, key=len, reverse=True):
                result = result.replace(name, "[학생]")
            result = re.sub(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}', '[이메일]', result)
            result = re.sub(r'(?<!\d)(?:01[016789][- ]?\d{3,4}[- ]?\d{4}|\d{6}[- ]?[1-4]\d{6})(?!\d)', '[개인 식별정보]', result)
            return result

        selected = [s for s in report["students"] if s.get("version") and s.get("submission_status") in {"submitted", "resubmission_complete"} and (kind == "misconceptions" or s["student_id"] == payload.get("student_id"))]
        selected = [s for s in selected if self.processing_allowed(class_id, s["student_id"])]
        if not selected:
            raise IdentityError("제출 답안과 학생별 외부 AI 처리 허용을 먼저 확인해 주세요.", 409, "CONSENT_REQUIRED")

        p = report["problem"]
        criteria = {f"r{i+1}": r for i, r in enumerate(p.get("rubrics", []))}
        data = {
            "task": kind,
            "mode": p.get("evaluation_mode", "score"),
            "question": redact(p.get("body")),
            "model_answer": redact(p.get("model_answer")),
            "rubrics": [{"alias": alias, "label": redact(r["label"]), "maximum": r["max_score"],
                         "description": redact(r.get("description", ""))} for alias, r in criteria.items()],
            "answers": [{"alias": f"a{i+1}", "text": redact(s["version"]["body"])} for i, s in enumerate(selected)],
            "catalog": []
        }
        catalog = {}
        if kind == "recommend":
            grade = selected[0].get("grade") or {}
            data["assessment"] = {"feedback": redact(grade.get("feedback", "")), "level": grade.get("level"),
                                  "scores": {alias: grade.get("scores", {}).get(r["id"]) for alias, r in criteria.items()}}
            for i, problem in enumerate(self.assessment.list_problems(actor)[:30]):
                alias = f"p{i+1}"
                catalog[alias] = problem["id"]
                data["catalog"].append({"alias": alias, "title": redact(problem["title"]),
                                        "subject": redact(problem.get("subject", "")), "unit": redact(problem.get("unit", "")),
                                        "question": redact(problem.get("body", ""))})

        envelope = {
            "data": data,
            "class_id": class_id,
            "criteria": {alias: r["id"] for alias, r in criteria.items()},
            "maximums": {alias: r["max_score"] for alias, r in criteria.items()},
            "sources": {f"a{i+1}": {"student_id": s["student_id"], "version_id": s["version"]["id"], "version": s["version"].get("version", 1)} for i, s in enumerate(selected)},
            "catalog": catalog,
        }
        encoded = json.dumps(envelope, sort_keys=True, ensure_ascii=False)
        if len(json.dumps(data, ensure_ascii=False)) > 50000:
            raise IdentityError("전송할 자료가 너무 많습니다. 답안/문제를 줄여 주세요.", 413, "REQUEST_TOO_LARGE")

        digest = hashlib.sha256(encoded.encode()).hexdigest()
        return {
            "data": data,
            "hash": digest,
            "_envelope": envelope,
            "warning": "이름 제거는 완전한 익명화를 보장하지 않습니다. 미리보기에서 개인 식별정보를 확인한 후에만 전송하세요. AI 오류 가능성이 있으므로 교사가 검토해야 합니다.",
        }

    def ai_list(self, actor, assignment_id):
        teacher_id = self._teacher(actor)
        proposals = list(self.db.collection("aiProposals")
                         .where("owner_id", "==", teacher_id)
                         .where("assignment_id", "==", assignment_id)
                         .stream())
        results = []
        for doc in proposals:
            r = doc.to_dict()
            results.append({
                "id": r["id"],
                "kind": r.get("kind"),
                "state": r.get("state"),
                "model": r.get("model"),
                "error": r.get("error"),
                "student_id": r.get("student_id"),
                "created_at": _iso(r.get("created_at")),
                "result": r.get("result"),
                "catalog": r.get("catalog", {}),
            })
        results.sort(key=lambda x: str(x.get("created_at") or ""), reverse=True)
        return results

    def ai_propose(self, actor, payload):
        teacher_id = self._teacher(actor)
        preview = self.ai_preview(actor, payload)
        if payload.get("reviewed") is not True or payload.get("preview_hash") != preview["hash"]:
            raise IdentityError("전송 미리보기와 개인정보를 확인해 주세요.", 409, "PREVIEW_MISMATCH")

        settings = self.ai_settings(actor)
        if not settings.get("enabled") or not settings.get("configured") or not settings.get("policy_approved"):
            raise IdentityError("AI 키/모델/서버 활성화와 학교 외부 전송 승인이 모두 필요합니다.", 409, "AI_NOT_CONFIGURED")

        acc_doc = self.db.collection("teacherAIAccounts").document(teacher_id).get()
        if not acc_doc.exists or not acc_doc.to_dict().get("encrypted_key"):
            raise IdentityError("개인 AI 설정 또는 API 키가 존재하지 않습니다.", 409, "AI_NOT_CONFIGURED")
        acc = acc_doc.to_dict()
        try:
            personal_key = self._decrypt_secret(acc["encrypted_key"], acc["key_nonce"], teacher_id)
        except Exception:
            raise IdentityError("개인 API 키 복호화에 실패했습니다. 다시 등록해 주세요.", 503, "KEY_DECRYPTION_FAILED")

        request_id = _text(payload.get("request_id"), "요청 ID", 100)
        class_id = preview["_envelope"]["class_id"]

        existing_snaps = list(self.db.collection("aiProposals")
                              .where("owner_id", "==", teacher_id)
                              .where("request_id", "==", request_id).stream())
        if existing_snaps:
            existing = existing_snaps[0].to_dict()
            if existing.get("kind") != payload.get("kind") or existing.get("assignment_id") != payload.get("assignment_id"):
                raise IdentityError("동일 AI 요청 ID의 내용이 달라졌습니다.", 409, "REQUEST_CONFLICT")
            return {"id": existing["id"], "state": existing["state"]}

        budget = int(os.environ.get("ESSAY_AI_DAILY_REQUESTS", "50"))
        today = datetime.datetime.now(timezone.utc).isoformat()[:10]
        count = sum(1 for d in self.db.collection("aiProposals").where("owner_id", "==", teacher_id).stream()
                    if str(d.to_dict().get("created_at", ""))[:10] == today)
        if count >= budget:
            raise IdentityError("설정된 일일 AI 요청 한도에 도달했습니다.", 429, "RATE_LIMITED")

        key = uuid.uuid4().hex
        now = datetime.datetime.now(timezone.utc)

        model_name = settings.get("model", "gpt-4o-mini")
        result = self._send_openai(preview["data"], model_name, personal_key)
        self.ai_validate(result, preview["_envelope"])

        doc = {
            "id": key,
            "owner_id": teacher_id,
            "kind": payload["kind"],
            "assignment_id": payload["assignment_id"],
            "student_id": payload.get("student_id"),
            "request_id": request_id,
            "input_json": preview["_envelope"],
            "state": "ready",
            "model": model_name,
            "result": result,
            "error": None,
            "created_at": now,
        }
        self.db.collection("aiProposals").document(key).set(doc)
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": teacher_id, "action": "ai_ready", "target_type": "ai_proposal",
            "target_id": key, "details": {"model": doc["model"], "kind": payload["kind"]},
            "created_at": now
        })
        return {"id": key, "state": "ready", "result": result, "error": None}

    def ai_review(self, actor, payload):
        teacher_id = self._teacher(actor)
        action = payload.get("action")
        if action not in {"accept", "modify", "reject", "reviewed"}:
            raise IdentityError("AI 검토 작업을 확인해 주세요.", 400, "INVALID_REQUEST")

        pid = _text(payload.get("id"), "제안 ID", 64)
        doc_ref = self.db.collection("aiProposals").document(pid)
        snap = doc_ref.get()
        if not snap.exists or snap.to_dict().get("owner_id") != teacher_id:
            raise IdentityError("담당 AI 제안만 검토할 수 있습니다.", 403, "ACCESS_DENIED")
        prop = snap.to_dict()
        if prop.get("state") != "ready":
            raise IdentityError("검토할 수 있는 제안 상태가 아닙니다.", 409, "INVALID_STATE")

        now = datetime.datetime.now(timezone.utc)
        doc_ref.update({"state": "reviewed", "reviewed_at": now})
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": teacher_id, "action": "ai_reviewed", "target_type": "ai_proposal",
            "target_id": pid, "details": {"action": action}, "created_at": now
        })
        return {"public": False, "status": "reviewed"}

    def _get_policy_for_class(self, class_id, teacher_id=None):
        if class_id:
            pol_snap = self.db.collection("retentionPolicies").document(class_id).get()
            if pol_snap.exists:
                return pol_snap.to_dict()
        if teacher_id:
            pol_snap = self.db.collection("retentionPolicies").document(teacher_id).get()
            if pol_snap.exists:
                return pol_snap.to_dict()
            account_policy = self.db.collection("teacherPolicies").document(teacher_id).get()
            if account_policy.exists:
                return account_policy.to_dict()
        return {}

    def _is_policy_approved(self, policy, purpose="external_ai"):
        if not policy:
            return False
        status = policy.get("status")
        is_approved = (status == "approved") or (policy.get("approved") is True)
        if not is_approved:
            return False
        if purpose == "external_ai":
            return policy.get("external_ai_approved") is True
        return True

    def processing_permissions(self, actor, class_id):
        self._teacher(actor)
        uid = self._teacher_uid(actor)
        self.identity.authorize_teacher_class(uid, class_id, action="read")

        policy = self._get_policy_for_class(class_id, actor["id"])
        fingerprint = hashlib.sha256(_canonical(policy).encode("utf-8")).hexdigest() if policy else ""

        records = []
        for doc in self.db.collection("studentProcessingPermissions").where("class_id", "==", class_id).stream():
            item = doc.to_dict()
            item["effective"] = self.processing_allowed(class_id, item.get("student_id"), item.get("purpose", "external_ai"))
            records.append(item)
        return {"policy_hash": fingerprint, "records": records}

    def processing_save(self, actor, payload):
        teacher_id = self._teacher(actor)
        uid = self._teacher_uid(actor)
        class_id = _text(payload.get("class_id"), "학급 ID", 64)
        self.identity.authorize_teacher_class(uid, class_id, action="read")

        student_id = _text(payload.get("student_id"), "학생 ID", 64)
        mem_snap = self.db.collection("classMemberships").document(f"{class_id}__{student_id}").get()
        if not mem_snap.exists or (mem_snap.to_dict() or {}).get("active") is not True:
            raise IdentityError("활성 학급 학생을 확인해 주세요.", 403, "CLASS_ACCESS_DENIED")

        purpose = payload.get("purpose", "external_ai")
        state = payload.get("state")
        if state not in {"unknown", "allowed", "denied", "withdrawn"}:
            raise IdentityError("처리 목적과 확인 상태를 확인해 주세요.", 400, "INVALID_REQUEST")

        evidence = _text(payload.get("evidence", ""), "학교 처리 근거·동의 확인 기록", 2000, required=(state == "allowed"))

        policy = self._get_policy_for_class(class_id, teacher_id)
        fingerprint = hashlib.sha256(_canonical(policy).encode("utf-8")).hexdigest() if policy else ""

        if payload.get("policy_hash") and payload.get("policy_hash") != fingerprint:
            raise IdentityError("학교 정책이 변경되었습니다. 확인 후 다시 기록해 주세요.", 409, "POLICY_HASH_MISMATCH")
        if state == "allowed" and not self._is_policy_approved(policy, purpose):
            raise IdentityError("관련 학급 또는 학교 처리 정책을 먼저 승인해 주세요.", 409, "POLICY_NOT_APPROVED")

        doc_id = f"{class_id}__{student_id}__{purpose}"
        doc_ref = self.db.collection("studentProcessingPermissions").document(doc_id)
        current_snap = doc_ref.get()
        old = current_snap.to_dict() if current_snap.exists else None
        revision = old.get("revision", 0) if old else 0
        if type(payload.get("revision")) is int and payload["revision"] != revision:
            raise IdentityError("학생 처리 기록이 변경되었습니다. 다시 확인해 주세요.", 409, "REVISION_MISMATCH")

        now = datetime.datetime.now(timezone.utc)
        new_rev = revision + 1
        new_doc = {
            "class_id": class_id, "student_id": student_id, "purpose": purpose,
            "state": state, "policy_hash": fingerprint, "evidence": evidence,
            "revision": new_rev, "updated_by": teacher_id, "updated_at": now
        }
        doc_ref.set(new_doc)
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": teacher_id, "action": "processing_permission", "target_type": "class",
            "target_id": class_id, "details": {"student_id": student_id, "purpose": purpose, "state": state},
            "created_at": now
        })
        return {"revision": new_rev, "state": state}

    def processing_allowed(self, class_id, student_id, purpose="external_ai"):
        if not class_id or not student_id:
            return False
        c_snap = self.db.collection("classes").document(class_id).get()
        if not c_snap.exists or (c_snap.to_dict() or {}).get("active") is not True:
            return False
        teacher_id = c_snap.to_dict().get("owner_id")

        policy = self._get_policy_for_class(class_id, teacher_id)
        if not self._is_policy_approved(policy, purpose):
            return False
        fingerprint = hashlib.sha256(_canonical(policy).encode("utf-8")).hexdigest()

        doc_snap = self.db.collection("studentProcessingPermissions").document(f"{class_id}__{student_id}__{purpose}").get()
        if not doc_snap.exists:
            return False
        row = doc_snap.to_dict()
        return bool(row.get("state") == "allowed" and hmac.compare_digest(row.get("policy_hash", ""), fingerprint))
