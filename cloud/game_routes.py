"""HTTP dispatch for cloud game and game-module routes.

Authentication, request parsing, JSON/error responses, and service behavior are
provided by the existing API handler and are deliberately kept unchanged.
"""
from urllib.parse import parse_qs, urlsplit


def dispatch_game_route(handler, path, *, settings, identity_provider, game_service_provider, engine_provider):
    if not (path.startswith("/api/games") or path.startswith("/api/game-modules")):
        return False
    norm_path = path.replace("/api/game-modules", "/api/games")
    query = parse_qs(urlsplit(handler.path).query)
    parts = norm_path.strip("/").split("/")

    is_get = handler.command in {"GET", "HEAD"}
    is_post = handler.command == "POST"

    if is_get:
        matched = (
            norm_path in {"/api/games/status", "/api/games/participation", "/api/games/catalog"}
            or (len(parts) >= 5 and parts[0] == "api" and parts[1] == "games" and parts[3] == "content")
            or (len(parts) == 4 and parts[0] == "api" and parts[1] == "games" and parts[3] in {"state", "data", "status"})
        )
    elif is_post:
        matched = (
            norm_path in {"/api/games/inspect", "/api/games/install"}
            or (len(parts) == 4 and parts[0] == "api" and parts[1] == "games" and parts[3] in {"start", "stop", "release", "join", "sync", "leave", "rollback", "uninstall", "engine-ticket"})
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

        if handler.command in {"GET", "HEAD"}:
            if norm_path == "/api/games/status":
                class_id = query.get("class_id", [None])[0]
                result = svc.get_status(actor, class_id)
                handler.send_json(200, result)
                return True
            elif norm_path == "/api/games/participation":
                result = svc.get_participation(actor)
                handler.send_json(200, result)
                return True
            elif norm_path == "/api/games/catalog":
                result = svc.get_catalog()
                handler.send_json(200, {"catalog": result})
                return True
            elif len(parts) >= 5 and parts[0] == "api" and parts[1] == "games" and parts[3] == "content":
                game_id = parts[2]
                subpath = "/".join(parts[4:])
                data, content_type = svc.serve_module_content(game_id, subpath)
                handler.send_response(200)
                handler.send_header("Content-Type", content_type)
                handler.send_header("Content-Length", str(len(data)))
                handler.send_header("Content-Security-Policy", "sandbox allow-scripts allow-forms")
                # The active module version is selected by Firestore; avoid stale
                # cached files after an atomic version-pointer switch.
                handler.send_header("Cache-Control", "no-store")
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
                elif action == "data":
                    result = svc.get_module_data(actor, game_id)
                    handler.send_json(200, result)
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
                elif action == "sync":
                    result = svc.sync_room(actor, game_id, payload)
                elif action == "leave":
                    result = svc.leave_room(actor, game_id, payload)
                elif action == "rollback":
                    result = svc.rollback_module(actor, game_id, payload)
                elif action == "uninstall":
                    result = svc.uninstall_module(actor, game_id, payload)
                elif action == "engine-ticket":
                    result = engine_provider().issue(actor, game_id, payload, handler.cookie_value())
                else:
                    return False
                handler.send_json(200, result)
                return True
            return False
    except Exception as error:
        handler.identity_error(error)
        return True
    return False
