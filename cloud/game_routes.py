"""HTTP dispatch for cloud game and game-module routes.

Authentication, request parsing, JSON/error responses, and service behavior are
provided by the existing API handler and are deliberately kept unchanged.
"""
import re
from urllib.parse import parse_qs, urlsplit

_ORIGIN = re.compile(r"^https?://[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?(?::[0-9]{1,5})?$")


def game_content_headers(app_origin):
    """Response headers for uploaded game content under /api/games/{id}/content/*.

    The same strong policy as the game site: opaque-origin sandbox, own-file scripts only,
    no network from the game. ``frame-ancestors`` is the app origin; a value that is not a
    plain http(s) origin falls back to ``'none'`` (the safe side).
    """
    origin = app_origin if isinstance(app_origin, str) and _ORIGIN.fullmatch(app_origin) else "'none'"
    csp = ("sandbox allow-scripts allow-forms; default-src 'self' data: blob:; script-src 'self'; "
           "style-src 'self' 'unsafe-inline'; connect-src 'none'; "
           f"frame-ancestors {origin}; object-src 'none'; base-uri 'none'")
    return (
        ("Content-Security-Policy", csp),
        ("Cache-Control", "no-store"),
        ("X-Content-Type-Options", "nosniff"),
        ("Referrer-Policy", "no-referrer"),
        # The sandboxed page has an opaque origin, so its module scripts are CORS requests.
        ("Access-Control-Allow-Origin", "*"),
    )


def dispatch_game_route(handler, path, *, settings, identity_provider, game_service_provider, engine_provider, server_game_service_provider=None):
    if not (path.startswith("/api/games") or path.startswith("/api/game-modules")):
        return False
    norm_path = path.replace("/api/game-modules", "/api/games")

    if norm_path.startswith("/api/games/server-submissions") or norm_path.startswith("/api/games/server-sessions"):
        from .server_game_routes import dispatch_server_game_route
        srv_provider = server_game_service_provider or (lambda: (
            __import__("cloud.server_game_service", fromlist=["ServerGameService"]).ServerGameService(
                game_service_provider().db, getattr(game_service_provider(), "bucket", None)
            )
        ))
        return dispatch_server_game_route(
            handler, norm_path, settings=settings, identity_provider=identity_provider,
            server_game_service_provider=srv_provider
        )

    query = parse_qs(urlsplit(handler.path).query)
    parts = norm_path.strip("/").split("/")

    is_get = handler.command in {"GET", "HEAD"}
    is_post = handler.command == "POST"
    share_path = len(parts) >= 3 and parts[0] == "api" and parts[1] == "games" and parts[2] == "shares"
    submission_path = len(parts) >= 3 and parts[0] == "api" and parts[1] == "games" and parts[2] == "submissions"
    report_path = len(parts) >= 3 and parts[0] == "api" and parts[1] == "games" and parts[2] == "reports"

    if is_get:
        matched = (
            norm_path in {"/api/games/status", "/api/games/participation", "/api/games/catalog", "/api/games/report"}
            or norm_path == "/api/games/usage"
            or norm_path == "/api/games/reports"
            or (share_path and len(parts) in {3, 4})
            or (submission_path and len(parts) in {3, 4})
            or (len(parts) >= 5 and parts[0] == "api" and parts[1] == "games" and parts[3] == "content")
            or (len(parts) == 4 and parts[0] == "api" and parts[1] == "games" and parts[3] in {"state", "room-status", "data", "status", "versions", "mini-session", "mini-scores", "play-session", "sdk-results"})
        )
    elif is_post:
        matched = (
            norm_path in {"/api/games/inspect", "/api/games/install"}
            or (share_path and ((len(parts) == 4 and parts[3] in {"publish", "withdraw"})
                                 or (len(parts) == 5 and parts[4] in {"install", "report"})))
            or (report_path and len(parts) == 5 and parts[4] == "review")
            or (submission_path and (
                (len(parts) == 3)
                or (len(parts) == 4 and parts[3] == "inspect")
                or (len(parts) == 5 and parts[4] in {"approve", "reject", "revoke", "install", "publish-share", "withdraw-share"})
            ))
            or (len(parts) == 4 and parts[0] == "api" and parts[1] == "games" and parts[3] in {"start", "stop", "release", "join", "sync", "leave", "rollback", "version", "uninstall", "engine-ticket", "mini-score", "content-grant", "library-add", "library-remove", "sdk-progress", "sdk-result"})
        )
    else:
        matched = False

    if not matched:
        return False

    try:
        actor = None
        if handler.cookie_value():
            try:
                actor = identity_provider().session(handler.cookie_value())
            except Exception:
                actor = None

        svc = game_service_provider()

        if len(parts) == 4 and parts[3] in {"mini-session", "mini-scores", "mini-score"}:
            from .minigame_service import MiniGameService
            mini = MiniGameService(identity_provider(), svc)
            if is_get and parts[3] in {"mini-session", "mini-scores"}:
                method = mini.session if parts[3] == "mini-session" else mini.scores
                handler.send_json(200, method(actor, parts[2], query.get("class_id", [None])[0]))
                return True
            if handler.headers.get("Origin") != settings.public_origin:
                handler.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
                return True
            payload = handler.read_json(max_bytes=8 * 1024)
            if payload is not None:
                handler.send_json(200, mini.submit(actor, parts[2], payload))
            return True

        if handler.command in {"GET", "HEAD"}:
            if norm_path == "/api/games/reports":
                result = svc.list_game_share_reports(actor)
                handler.send_json(200, result)
                return True
            if norm_path == "/api/games/usage":
                handler.send_json(200, svc.get_game_usage(actor))
                return True
            if submission_path:
                if len(parts) == 3:
                    result = svc.list_my_submissions(actor)
                    handler.send_json(200, result)
                    return True
                elif len(parts) == 4 and parts[3] == "review":
                    result = svc.list_pending_submissions(actor)
                    handler.send_json(200, result)
                    return True
                elif len(parts) == 4:
                    result = svc.get_submission(actor, parts[3])
                    handler.send_json(200, result)
                    return True
                return False
            if share_path:
                if len(parts) == 3:
                    result = svc.list_game_shares(actor)
                    handler.send_json(200, {"shares": result})
                    return True
                elif len(parts) == 4 and parts[3] == "mine":
                    result = svc.list_my_game_shares(actor)
                    handler.send_json(200, {"shares": result})
                    return True
                elif len(parts) == 4:
                    result = svc.get_game_share(actor, parts[3])
                    handler.send_json(200, result)
                    return True
                return False
            elif norm_path == "/api/games/status":
                class_id = query.get("class_id", [None])[0]
                result = svc.get_status(actor, class_id)
                handler.send_json(200, result)
                return True
            elif norm_path == "/api/games/participation":
                result = svc.get_participation(actor)
                handler.send_json(200, result)
                return True
            elif norm_path == "/api/games/report":
                class_id = query.get("class_id", [None])[0]
                result = svc.get_class_game_report(actor, class_id)
                handler.send_json(200, result)
                return True
            elif norm_path == "/api/games/catalog":
                result = svc.get_catalog()
                handler.send_json(200, {"catalog": result})
                return True
            elif len(parts) >= 5 and parts[0] == "api" and parts[1] == "games" and parts[3] == "content":
                game_id = parts[2]
                subpath = "/".join(parts[4:])
                data, content_type = svc.serve_module_content(
                    game_id, subpath, record_download=handler.command != "HEAD")
                handler.send_response(200)
                handler.send_header("Content-Type", content_type)
                handler.send_header("Content-Length", str(len(data)))
                for header_name, header_value in game_content_headers(settings.public_origin):
                    handler.send_header(header_name, header_value)
                handler.end_headers()
                if handler.command != "HEAD":
                    handler.wfile.write(data)
                return True
            elif len(parts) == 4 and parts[0] == "api" and parts[1] == "games":
                game_id, action = parts[2], parts[3]
                if action == "state":
                    class_id = query.get("class_id", [""])[0]
                    result = svc.get_room_state(actor, game_id, class_id)
                    handler.send_json(200, result)
                    return True
                elif action == "room-status":
                    class_id = query.get("class_id", [""])[0]
                    handler.send_json(200, svc.get_room_status(actor, game_id, class_id))
                    return True
                elif action == "play-session":
                    class_id = query.get("class_id", [""])[0]
                    handler.send_json(200, svc.get_play_session(actor, game_id, class_id))
                    return True
                elif action == "sdk-results":
                    class_id = query.get("class_id", [""])[0]
                    handler.send_json(200, svc.get_sdk_results(actor, game_id, class_id))
                    return True
                elif action == "data":
                    result = svc.get_module_data(actor, game_id)
                    handler.send_json(200, result)
                    return True
                elif action == "versions":
                    handler.send_json(200, svc.list_module_versions(actor, game_id))
                    return True
                elif action == "status":
                    class_id = query.get("class_id", [None])[0]
                    result = svc.get_status(actor, class_id)
                    handler.send_json(200, result)
                    return True
            return False

        elif handler.command == "POST":
            if handler.headers.get("Origin", "") and handler.headers.get("Origin", "") != settings.public_origin:
                handler.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
                return True

            if submission_path:
                if len(parts) == 3:
                    payload = handler.read_json(max_bytes=70 * 1024 * 1024)
                    if payload is None:
                        return True
                    if isinstance(payload, dict) and (payload.get("package_type") == "server" or payload.get("runtime_type") == "server"):
                        srv_svc = (server_game_service_provider() if server_game_service_provider else
                                   __import__("cloud.server_game_service", fromlist=["ServerGameService"]).ServerGameService(svc.db, getattr(svc, "bucket", None)))
                        result = srv_svc.submit_server_game(actor, payload)
                        handler.send_json(200, result)
                        return True
                    result = svc.submit_game_package(actor, payload)
                    handler.send_json(200, result)
                    return True
                if len(parts) == 4 and parts[3] == "inspect":
                    payload = handler.read_json(max_bytes=70 * 1024 * 1024)
                    if payload is None:
                        return True
                    if isinstance(payload, dict) and (payload.get("package_type") == "server" or payload.get("runtime_type") == "server"):
                        srv_svc = (server_game_service_provider() if server_game_service_provider else
                                   __import__("cloud.server_game_service", fromlist=["ServerGameService"]).ServerGameService(svc.db, getattr(svc, "bucket", None)))
                        result = srv_svc.inspect_server_game(actor, payload)
                        handler.send_json(200, result)
                        return True
                    result = svc.inspect_submission(actor, payload)
                    handler.send_json(200, result)
                    return True
                if len(parts) == 5 and parts[4] in {"approve", "reject", "revoke", "install", "publish-share", "withdraw-share"}:
                    payload = handler.read_json(max_bytes=64 * 1024) or {}
                    if parts[4] == "approve":
                        result = svc.approve_submission(actor, parts[3])
                    elif parts[4] == "reject":
                        result = svc.reject_submission(actor, parts[3], payload)
                    elif parts[4] == "revoke":
                        result = svc.revoke_submission(actor, parts[3], payload)
                    elif parts[4] == "install":
                        result = svc.install_submission(actor, parts[3], payload)
                    elif parts[4] == "publish-share":
                        result = svc.publish_game_share(actor, {**payload, "submission_id": parts[3]})
                    elif parts[4] == "withdraw-share":
                        result = svc.withdraw_game_share(actor, {**payload, "submission_id": parts[3]})
                    handler.send_json(200, result)
                    return True
                return False

            if share_path:
                if len(parts) == 5 and parts[4] == "report":
                    payload = handler.read_json(max_bytes=16 * 1024)
                    if payload is None:
                        return True
                    result = svc.report_game_share(actor, parts[3], payload)
                    handler.send_json(200, result)
                    return True
                if len(parts) == 5 and parts[4] == "install":
                    payload = handler.read_json(max_bytes=16 * 1024)
                    if payload is None:
                        return True
                    result = svc.install_game_share(actor, parts[3], payload)
                    handler.send_json(200, result)
                    return True
                if len(parts) == 4 and parts[3] in {"publish", "withdraw"}:
                    payload = handler.read_json(max_bytes=64 * 1024)
                    if payload is None:
                        return True
                    if parts[3] == "publish":
                        result = svc.publish_game_share(actor, payload)
                    else:
                        result = svc.withdraw_game_share(actor, payload)
                    handler.send_json(200, result)
                    return True
                return False

            if report_path and len(parts) == 5 and parts[4] == "review":
                payload = handler.read_json(max_bytes=16 * 1024)
                if payload is None:
                    return True
                result = svc.review_game_share_report(actor, parts[3], payload)
                handler.send_json(200, result)
                return True

            if norm_path == "/api/games/inspect":
                content_type = handler.headers.get("Content-Type", "")
                if "application/json" in content_type:
                    payload = handler.read_json(max_bytes=10 * 1024 * 1024)
                    if payload is None:
                        return True
                    result = svc.inspect_package(payload)
                else:
                    try:
                        length = int(handler.headers.get("Content-Length", "0"))
                    except ValueError:
                        handler.send_json(400, {"error": "요청 형식을 확인해 주세요.", "code": "INVALID_REQUEST"})
                        return True
                    if length <= 0 or length > 50 * 1024 * 1024:
                        handler.send_json(413, {"error": "요청 크기가 허용 범위를 넘었습니다.", "code": "REQUEST_TOO_LARGE"})
                        return True
                    raw_bytes = handler.rfile.read(length)
                    result = svc.inspect_package(raw_bytes)
                if isinstance(result, dict):
                    result = {k: v for k, v in result.items() if not k.startswith("_")}
                handler.send_json(200, result)
                return True

            elif norm_path == "/api/games/install":
                payload = handler.read_json(max_bytes=10 * 1024 * 1024)
                if payload is None:
                    return True
                result = svc.install_module(actor, payload)
                handler.send_json(200, result)
                return True

            elif len(parts) == 4 and parts[0] == "api" and parts[1] == "games":
                game_id, action = parts[2], parts[3]
                payload = handler.read_json(max_bytes=64 * 1024)
                if payload is None:
                    return True
                if action == "start":
                    result = svc.start_game(actor, game_id, payload)
                elif action == "stop":
                    result = svc.stop_game(actor, game_id, payload)
                elif action == "release":
                    result = svc.release_game(actor, game_id, payload)
                elif action == "join":
                    client_ip = handler.client_address[0] if handler.client_address else "local"
                    result = svc.join_room(actor, game_id, payload, client_ip=client_ip)
                elif action == "content-grant":
                    result = svc.issue_content_grant(actor, game_id, payload)
                elif action == "sync":
                    result = svc.sync_room(actor, game_id, payload)
                elif action == "leave":
                    result = svc.leave_room(actor, game_id, payload)
                elif action == "rollback":
                    result = svc.rollback_module(actor, game_id, payload)
                elif action == "version":
                    result = svc.set_module_version(actor, game_id, payload)
                elif action == "uninstall":
                    result = svc.uninstall_module(actor, game_id, payload)
                elif action == "engine-ticket":
                    result = engine_provider().issue(actor, game_id, payload, handler.cookie_value())
                elif action == "sdk-progress":
                    result = svc.save_sdk_progress(actor, game_id, payload)
                elif action == "sdk-result":
                    result = svc.save_sdk_result(actor, game_id, payload)
                elif action == "library-add":
                    result = svc.set_builtin_in_library(actor, game_id, True)
                elif action == "library-remove":
                    result = svc.set_builtin_in_library(actor, game_id, False)
                else:
                    return False
                handler.send_json(200, result)
                return True
            return False
    except Exception as error:
        handler.identity_error(error)
        return True
    return False
