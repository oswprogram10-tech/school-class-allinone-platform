from urllib.parse import parse_qs, quote, urlsplit

def dispatch_evaluation_materials_route(self, path, *, settings, identity_provider, materials_provider):
    identity = identity_provider
    evaluation_materials = materials_provider
    reads = {
        "/api/essay/attachment",
        "/api/essay/media-download",
        "/api/essay/media-integrity",
        "/api/essay/ocr-available",
        "/api/essay/transcripts",
        "/api/essay/ai-settings",
        "/api/essay/ai-providers",
        "/api/essay/ai-provider-test",
        "/api/essay/ai-cost-observability",
        "/api/essay/ai-proposals",
        "/api/essay/evidence-search",
        "/api/essay/processing-permissions",
        "/api/essay/observations",
        "/api/essay/portfolio",
        "/api/essay/school-record-draft",
        "/api/essay/education-office-csv-preview",
        "/api/essay/education-office-csv-download",
        "/api/essay/export",
        "/api/essay/retention-policy",
        "/api/essay/retention-delete-preview",
    }
    writes = {
        "/api/essay/attachment-add",
        "/api/essay/media-upload",
        "/api/essay/ocr-recognize",
        "/api/essay/transcript-save",
        "/api/essay/ai-account-save",
        "/api/essay/ai-deliberation-preview",
        "/api/essay/ai-deliberation-confirm",
        "/api/essay/ai-batch-propose",
        "/api/essay/ai-batch-preview",
        "/api/essay/ai-preview",
        "/api/essay/ai-propose",
        "/api/essay/ai-review",
        "/api/essay/evidence-register",
        "/api/essay/evidence-revoke",
        "/api/essay/processing-save",
        "/api/essay/observation-create",
        "/api/essay/portfolio-save",
        "/api/essay/school-record-save",
        "/api/essay/retention-policy-save",
        "/api/essay/retention-policy-confirm",
        "/api/essay/retention-delete-execute",
    }
    if (self.command == "GET" and path not in reads) or (self.command == "POST" and path not in writes):
        return False
    if self.command not in {"GET", "POST"}:
        return False
    try:
        payload = {}
        if self.command == "POST":
            if self.headers.get("Origin", "") != settings.public_origin:
                self.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
                return True
            if path == "/api/essay/attachment-add":
                max_bytes = 4 * 1024 * 1024
            elif path == "/api/essay/media-upload":
                max_bytes = 8 * 1024 * 1024
            else:
                max_bytes = 256 * 1024
            payload = self.read_json(max_bytes=max_bytes)
            if payload is None:
                return True

        actor = identity().session(self.cookie_value())
        svc = evaluation_materials()

        if self.command == "GET":
            query = parse_qs(urlsplit(self.path).query)
            if path == "/api/essay/attachment":
                data = svc.attachment(actor, query.get("id", [""])[0], query.get("assignment_id", [None])[0])
                mime = data["mime"]
                disposition = "inline" if mime in {"image/png", "image/jpeg"} else "attachment"
                headers = (
                    ("Content-Disposition", f"{disposition}; filename*=UTF-8''{quote(data['name'])}"),
                    ("Cache-Control", "private, no-store"),
                )
                self.reply(200, data["content"], mime, headers=headers)
                return True
            elif path == "/api/essay/media-download":
                data = svc.get_answer_media(actor, query.get("id", [""])[0], query.get("assignment_id", [None])[0])
                mime = data["mime"]
                safe_raster = {"image/png", "image/jpeg", "image/webp"}
                safe_audio = {"audio/webm", "audio/wav", "audio/ogg", "audio/mp4", "audio/mpeg", "audio/x-wav", "video/webm"}
                disposition = "inline" if (mime in safe_raster or mime in safe_audio) else "attachment"
                headers = (
                    ("Content-Disposition", f"{disposition}; filename*=UTF-8''{quote(data['name'])}"),
                    ("Content-Security-Policy", "default-src 'none'; sandbox"),
                    ("Cache-Control", "private, no-store"),
                )
                self.reply(200, data["content"], mime, headers=headers)
                return True
            elif path == "/api/essay/education-office-csv-download":
                csv_str = svc.export_education_office_csv(actor, query.get("class_id", [""])[0])
                headers = (("Content-Disposition", 'attachment; filename="education-office-prototype.csv"'),)
                self.reply(200, csv_str.encode("utf-8-sig"), "text/csv; charset=utf-8", headers=headers)
                return True
            elif path == "/api/essay/export":
                csv_str = svc.export_csv(actor, query.get("class_id", [""])[0])
                headers = (("Content-Disposition", 'attachment; filename="essay-assessments.csv"'),)
                self.reply(200, csv_str.encode("utf-8-sig"), "text/csv; charset=utf-8", headers=headers)
                return True
            elif path == "/api/essay/media-integrity":
                result = svc.verify_media_integrity(actor, query.get("class_id", [None])[0])
            elif path == "/api/essay/ocr-available":
                result = svc.ocr_available()
            elif path == "/api/essay/transcripts":
                result = svc.list_transcripts(actor, query.get("assignment_id", [""])[0], query.get("student_id", [None])[0])
            elif path == "/api/essay/ai-settings":
                result = svc.ai_settings(actor)
            elif path == "/api/essay/ai-providers":
                result = svc.ai_providers_list(actor)
            elif path == "/api/essay/ai-provider-test":
                result = svc.ai_provider_test_connection(actor, query.get("provider_id", ["openai"])[0])
            elif path == "/api/essay/ai-cost-observability":
                result = svc.get_ai_cost_observability(actor, query.get("class_id", [None])[0])
            elif path == "/api/essay/ai-proposals":
                result = svc.ai_list(actor, query.get("assignment_id", [""])[0])
            elif path == "/api/essay/evidence-search":
                result = svc.search_local_evidence(actor, {"query": query.get("query", [""])[0], "class_id": query.get("class_id", [None])[0], "subject": query.get("subject", [None])[0]})
            elif path == "/api/essay/processing-permissions":
                result = svc.processing_permissions(actor, query.get("class_id", [""])[0])
            elif path == "/api/essay/observations":
                result = svc.list_observations(actor, query.get("class_id", [""])[0], query.get("student_id", [None])[0])
            elif path == "/api/essay/portfolio":
                result = svc.generate_growth_portfolio(actor, query.get("class_id", [""])[0], query.get("student_id", [None])[0] or actor.get("id"))
            elif path == "/api/essay/school-record-draft":
                result = svc.generate_school_record_draft(actor, query.get("class_id", [""])[0], query.get("student_id", [""])[0], query.get("subject", ["과학"])[0])
            elif path == "/api/essay/education-office-csv-preview":
                result = svc.preview_education_office_csv(actor, query.get("class_id", [""])[0])
            elif path == "/api/essay/retention-policy":
                result = svc.get_retention_policy(actor, query.get("class_id", [""])[0])
            elif path == "/api/essay/retention-delete-preview":
                result = svc.preview_retention_deletion(actor, query.get("class_id", [""])[0])
            else:
                return False
        else:
            if path == "/api/essay/attachment-add":
                result = svc.attachment_add(actor, payload)
            elif path == "/api/essay/media-upload":
                result = svc.upload_answer_media(actor, payload)
            elif path == "/api/essay/ocr-recognize":
                result = svc.perform_ocr(actor, payload)
            elif path == "/api/essay/transcript-save":
                result = svc.save_transcript_draft(actor, payload)
            elif path == "/api/essay/ai-account-save":
                result = svc.ai_account_save(actor, payload)
            elif path == "/api/essay/ai-batch-preview":
                result = svc.ai_batch_preview(actor, payload)
            elif path == "/api/essay/ai-deliberation-preview":
                result = svc.ai_deliberation_preview(actor, payload)
            elif path == "/api/essay/ai-deliberation-confirm":
                result = svc.ai_confirm_deliberation(actor, payload)
            elif path == "/api/essay/ai-batch-propose":
                result = svc.ai_batch_propose(actor, payload)
            elif path == "/api/essay/ai-preview":
                result = {k: v for k, v in svc.ai_preview(actor, payload).items() if k != "_envelope"}
            elif path == "/api/essay/ai-propose":
                result = svc.ai_propose(actor, payload)
            elif path == "/api/essay/ai-review":
                result = svc.ai_review(actor, payload)
            elif path == "/api/essay/evidence-register":
                result = svc.register_local_evidence(actor, payload)
            elif path == "/api/essay/evidence-revoke":
                result = svc.revoke_local_evidence(actor, payload.get("evidence_id"))
            elif path == "/api/essay/processing-save":
                result = svc.processing_save(actor, payload)
            elif path == "/api/essay/observation-create":
                result = svc.create_observation(actor, payload)
            elif path == "/api/essay/portfolio-save":
                result = svc.save_growth_portfolio(actor, payload)
            elif path == "/api/essay/school-record-save":
                result = svc.save_school_record_draft(actor, payload)
            elif path == "/api/essay/retention-policy-save":
                result = svc.save_retention_policy(actor, payload)
            elif path == "/api/essay/retention-policy-confirm":
                result = svc.confirm_retention_policy(actor, payload)
            elif path == "/api/essay/retention-delete-preview":
                result = svc.preview_retention_deletion(actor, payload.get("class_id", ""))
            elif path == "/api/essay/retention-delete-execute":
                result = svc.execute_retention_deletion(actor, payload)
            else:
                return False
        status_code = 202 if isinstance(result, dict) and result.get("status") == "cleanup_pending" else 200
        self.send_json(status_code, result)
    except Exception as error:
        self.identity_error(error)
    return True

