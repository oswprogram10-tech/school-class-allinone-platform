"""HTTP route dispatch for classroom voting and roulette APIs."""
from urllib.parse import parse_qs, urlsplit


def dispatch_vote_route(handler, path, *, settings, identity_provider, account_setup_provider, vote_service_provider):
    if not (path.startswith("/api/vote/") or path.startswith("/vote/api/")):
        return False
    norm_path = path.replace("/vote/api/", "/api/vote/")
    query = parse_qs(urlsplit(handler.path).query)
    try:
        actor = None
        if handler.cookie_value():
            try:
                actor = identity_provider().session(handler.cookie_value())
            except Exception:
                actor = None

        service = vote_service_provider()
        if handler.command in {"GET", "HEAD"}:
            if settings.onboarding_required and actor is None:
                account_setup_provider().require_class(query.get("class_id", [""])[0])
            if norm_path == "/api/vote/poll":
                class_id = query.get("class_id", [""])[0]
                poll_id = query.get("poll_id", [None])[0]
                result = service.get_poll(actor, class_id, poll_id)
            elif norm_path == "/api/vote/server-info":
                class_id = query.get("class_id", [""])[0]
                result = service.server_info(actor, class_id)
            elif norm_path == "/api/vote/retention-policy":
                class_id = query.get("class_id", [""])[0]
                result = service.get_retention_policy(actor, class_id)
            else:
                return False
            handler.send_json(200, result)
            return True
        elif handler.command == "POST":
            if handler.headers.get("Origin", "") != settings.public_origin:
                handler.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
                return True
            payload = handler.read_json(max_bytes=64 * 1024)
            if payload is None:
                return True
            if settings.onboarding_required and actor is None:
                account_setup_provider().require_class(payload.get("class_id", ""))
            if norm_path == "/api/vote/verify-code":
                client_ip = handler.client_address[0] if handler.client_address else "local"
                result = service.verify_code(payload.get("class_id", ""), payload.get("code", ""), client_ip=client_ip)
            elif norm_path in {"/api/vote/polls", "/api/vote/create"}:
                result = service.create_poll(actor, payload)
            elif norm_path == "/api/vote/submit":
                if not actor and payload.get("token"):
                    import hashlib
                    t_hash = hashlib.sha256(str(payload["token"]).encode("utf-8")).hexdigest()[:16]
                    actor = {"id": f"anon_{t_hash}", "role": "anonymous"}
                result = service.submit_vote(actor, payload)
            elif norm_path in {"/api/vote/poll/refresh-code", "/api/vote/refresh-code"}:
                result = service.refresh_code(actor, payload)
            elif norm_path in {"/api/vote/poll/close", "/api/vote/close"}:
                result = service.close_poll(actor, payload)
            elif norm_path in {"/api/vote/poll/reopen", "/api/vote/reopen"}:
                result = service.reopen_poll(actor, payload)
            elif norm_path in {"/api/vote/poll/reset", "/api/vote/reset"}:
                result = service.reset_votes(actor, payload)
            elif norm_path in {"/api/vote/poll/adjust", "/api/vote/adjust"}:
                result = service.adjust_vote(actor, payload)
            elif norm_path in {"/api/vote/poll/toggle-results", "/api/vote/toggle-results"}:
                result = service.toggle_show_results(actor, payload)
            elif norm_path == "/api/vote/roulette-spin":
                result = service.roulette_spin(actor, payload)
            elif norm_path == "/api/vote/retention-policy":
                result = service.save_retention_policy(actor, payload)
            elif norm_path == "/api/vote/clear-voter-hashes":
                result = service.clear_voter_hashes(actor, payload)
            elif norm_path == "/api/vote/run-auto-purge":
                result = service.run_auto_purge(actor, payload.get("class_id", ""))
            else:
                return False
            handler.send_json(200, result)
            return True
    except Exception as error:
        handler.identity_error(error)
        return True
    return False
