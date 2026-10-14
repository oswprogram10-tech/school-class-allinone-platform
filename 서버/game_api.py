"""Unified management API, with old per-game APIs as compatibility wrappers."""
import json
from urllib.parse import urlsplit
from . import game_access
from .game_runtime import GAMES, RuntimeErrorResponse

def dispatch(handler, runtime, append_message, public_host, main_port):
    parts = urlsplit(handler.path).path.strip("/").split("/")
    unified = len(parts) >= 2 and parts[:2] == ["api", "games"]
    legacy = len(parts) == 3 and parts[0] == "api" and parts[1] in GAMES
    if not (unified or legacy):
        return False
    try:
        if not handler.same_origin():
            raise RuntimeErrorResponse("다른 사이트의 요청은 허용하지 않습니다.", 403)
        if unified and parts == ['api','games','participation'] and handler.command == 'GET':
            if not game_access.actor(handler) and not handler.has_session('student'):
                raise RuntimeErrorResponse('먼저 생각쑥쑥 또는 학급 화면에 로그인하세요.', 401)
            entries = []
            for key in GAMES:
                try:
                    game_access.authorize(handler, runtime, key)
                    data = runtime.status(key)
                    if data['running']:
                        entries.append({'id':key,'title':data['title'],'path':data['studentPath'],
                                        'mode':'학급 제한' if data['scope'] else '공유 교실'})
                except RuntimeErrorResponse:
                    pass
            handler.json_response(200, {'games':entries})
            return True
        if unified and not game_access.is_teacher(handler):
            raise RuntimeErrorResponse("교사 로그인이 필요합니다.", 403)
        if unified and parts == ["api", "games", "status"] and handler.command == "GET":
            entries = []
            for key in GAMES:
                try:
                    game_access.authorize(handler, runtime, key, control=True)
                    entries.append(runtime.status(key))
                except RuntimeErrorResponse:
                    entries.append({"id": key, "title": GAMES[key].title, "phase": "reserved",
                                    "running": False, "owned": False, "scope": {"restricted": True}})
            handler.json_response(200, {"games": entries, "gateway": f"{runtime.protocol()}://{public_host}:{main_port}",
                                        "scopeMode": "single-active-class-per-engine"})
            return True
        if unified and len(parts) == 4:
            key, action = parts[2:]
        elif legacy:
            key, action = parts[1:]
        else:
            raise RuntimeErrorResponse("게임 요청을 찾을 수 없습니다.", 404)
        if key not in GAMES or action not in {"status", "start", "stop", "release", "logs"}:
            raise RuntimeErrorResponse("지원하지 않는 게임 명령입니다.", 404)
        with runtime.locks[key]:
            if action == 'release' and runtime.states[key]['scope']:
                user = game_access.actor(handler)
                if not user or user['role'] != 'teacher' or user['id'] != runtime.states[key]['scope']['teacher_id']:
                    raise RuntimeErrorResponse('담당 교사만 학급 연결을 해제할 수 있습니다.', 403)
            else:
                game_access.authorize(handler, runtime, key, control=action != "status" or game_access.is_teacher(handler))
            if handler.command == "GET" and action in {"status", "logs"}:
                data = runtime.status(key)
                if action == "logs":
                    data = {"events": data["events"]}
            elif handler.command == "POST" and action in {"start", "stop", "release"}:
                if handler.headers.get("Transfer-Encoding"):
                    raise RuntimeErrorResponse("요청 형식을 확인해 주세요.", 400)
                length = int(handler.headers.get("Content-Length", "0"))
                if not 0 <= length <= 4096:
                    raise RuntimeErrorResponse("요청 크기가 너무 큽니다.", 413)
                payload = json.loads(handler.rfile.read(length) or "{}")
                if not isinstance(payload, dict):
                    raise ValueError()
                if action == "start":
                    scope = (game_access.class_scope(handler, payload.get("class_id")) if "class_id" in payload
                             else runtime.states[key]["scope"])
                    if scope:
                        scope = game_access.class_scope(handler, scope['class_id'])
                    data = runtime.start(key, scope)
                elif action == "stop":
                    data = runtime.stop(key)
                else:
                    data = runtime.release(key)
                if action != "release":
                    append_message({"type": "CLASSROOM_GAME_UPDATE", "action": key + ("_started" if action == "start" else "_stopped")})
                data["success"] = True
            else:
                raise RuntimeErrorResponse("지원하지 않는 요청 방식입니다.", 405)
        if legacy:
            spec = GAMES[key]
            data.update(ip=public_host,
                teacherUrl=f"{runtime.protocol()}://localhost:{main_port}{data['teacherPath']}",
                studentUrl=f"{runtime.protocol()}://{public_host}:{main_port}{data['studentPath']}",
                legacyStudentUrl=f"{runtime.protocol()}://{public_host}:{spec.port}{spec.student}")
            if key == "pico":
                data["studioUrl"] = f"{runtime.protocol()}://localhost:{main_port}/play/pico/studio"
            # Public compatibility status does not disclose process/log/owner details.
            if not game_access.is_teacher(handler):
                for field in ("pid", "events", "scope", "metrics"):
                    data.pop(field, None)
        handler.json_response(200, data)
    except RuntimeErrorResponse as error:
        handler.json_response(error.status, {"success": False, "error": str(error)})
    except (ValueError, UnicodeError):
        handler.json_response(400, {"success": False, "error": "올바른 JSON 요청이 필요합니다."})
    return True

