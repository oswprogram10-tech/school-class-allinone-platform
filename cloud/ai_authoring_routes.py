"""HTTP route dispatcher for AI Question Authoring in Cloud Firestore."""
from __future__ import annotations

import json
from urllib.parse import parse_qs, urlsplit
from typing import Any

from .identity import IdentityError


def dispatch_ai_authoring_route(handler, path: str, svc, identity_svc) -> bool:
    """Dispatches /api/essay/ai-authoring* HTTP routes."""
    if not (path.startswith("/api/essay/ai-authoring-") or path.startswith("/api/essay/ai-authoring/")):
        return False

    cookie = handler.cookie_value()
    actor = identity_svc.session(cookie)

    try:
        # 1. Preview
        if path in {"/api/essay/ai-authoring-preview", "/api/essay/ai-authoring/preview"}:
            if handler.command != "POST":
                handler.send_json(405, {"error": "Method not allowed"})
                return True
            payload = handler.read_json()
            result = svc.preview(actor, payload)
            handler.send_json(200, result)
            return True

        # 2. Generate
        if path in {"/api/essay/ai-authoring-generate", "/api/essay/ai-authoring/generate"}:
            if handler.command != "POST":
                handler.send_json(405, {"error": "Method not allowed"})
                return True
            payload = handler.read_json()
            result = svc.generate(actor, payload)
            handler.send_json(200, result)
            return True

        # 3. List jobs
        if path in {"/api/essay/ai-authoring-jobs", "/api/essay/ai-authoring/jobs"}:
            if handler.command != "GET":
                handler.send_json(405, {"error": "Method not allowed"})
                return True
            parsed = urlsplit(handler.path)
            query = parse_qs(parsed.query)
            limit = int(query.get("limit", [20])[0]) if query.get("limit") else 20
            result = svc.list_jobs(actor, limit)
            handler.send_json(200, result)
            return True

        # 4. Get job detail
        if path in {"/api/essay/ai-authoring-job", "/api/essay/ai-authoring/job"}:
            if handler.command != "GET":
                handler.send_json(405, {"error": "Method not allowed"})
                return True
            parsed = urlsplit(handler.path)
            query = parse_qs(parsed.query)
            job_id = query.get("id", [""])[0] or query.get("job_id", [""])[0]
            result = svc.get_job(actor, job_id)
            handler.send_json(200, result)
            return True

        # 5. Delete job
        if path in {"/api/essay/ai-authoring-job-delete", "/api/essay/ai-authoring/job-delete"}:
            if handler.command != "POST":
                handler.send_json(405, {"error": "Method not allowed"})
                return True
            payload = handler.read_json()
            job_id = payload.get("job_id") or payload.get("id") or ""
            result = svc.delete_job(actor, job_id)
            handler.send_json(200, result)
            return True

        return False
    except IdentityError as exc:
        handler.identity_error(exc)
        return True
    except Exception as exc:
        handler.send_json(500, {"error": str(exc), "code": "INTERNAL_SERVER_ERROR"})
        return True
