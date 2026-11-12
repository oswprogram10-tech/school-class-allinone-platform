import http.client
import json
import mimetypes
import re
import secrets
from http.cookies import SimpleCookie
from pathlib import Path
import select
import socket
import ssl
import time
import threading
from urllib.parse import urlsplit
from .game_runtime import GAMES, RuntimeErrorResponse

HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
       "te", "trailer", "transfer-encoding", "upgrade"}
STRIP_HEADERS = HOP | {
    "host", "cookie", "origin", "content-length",
    "x-forwarded-for", "x-forwarded-host", "x-forwarded-proto",
    "x-forwarded-port", "x-real-ip", "forwarded", "destination",
    "x-original-url", "x-rewrite-url",
}
PROHIBITED_STATIC_NAMES = {
    "manifest.json", "package.sig", "package.json",
    "package-lock.json", "server.js", "node_modules",
}
RELAY_SLOTS = threading.BoundedSemaphore(128)


STATIC_CAPABILITIES = {}
STATIC_CAPABILITY_LOCK = threading.Lock()

def static_capability(handler, runtime, key):
    now = time.monotonic()
    token = secrets.token_urlsafe(32)
    with STATIC_CAPABILITY_LOCK:
        for value, row in list(STATIC_CAPABILITIES.items()):
            if row['expires'] <= now: STATIC_CAPABILITIES.pop(value, None)
        if len(STATIC_CAPABILITIES) >= 1024:
            STATIC_CAPABILITIES.pop(next(iter(STATIC_CAPABILITIES)))
        STATIC_CAPABILITIES[token] = {'expires': now + 1800, 'runtime': runtime,
            'key': key, 'scope': dict(runtime.states[key].get('scope') or {}),
            'cookie': handler.headers.get('Cookie', ''), 'local': handler.local_teacher()}
    return token

def static_asset_headers(handler, runtime, key, path):
    if not path.startswith('/__assets/'):
        return None
    parts = path.split('/', 3)
    if len(parts) != 4: raise RuntimeErrorResponse('잘못된 게임 자산 경로입니다.', 403)
    with STATIC_CAPABILITY_LOCK:
        row = STATIC_CAPABILITIES.get(parts[2])
    if (not row or row['expires'] <= time.monotonic() or row['runtime'] is not runtime
            or row['key'] != key or row['scope'] != (runtime.states[key].get('scope') or {})):
        raise RuntimeErrorResponse('게임 입장이 만료되었습니다. 다시 열어 주세요.', 403)
    headers = handler.headers.copy() if hasattr(handler.headers, 'copy') else dict(handler.headers)
    for name in list(headers):
        if name.lower() == 'cookie': del headers[name]
    if row['cookie']: headers['Cookie'] = row['cookie']
    return '/' + parts[3], headers


def resolve_route(path, registry=None):
    if not path or any(c in path for c in "\r\n\x00"):
        raise RuntimeErrorResponse("잘못된 게임 경로입니다.", 400)
    parsed = urlsplit(path)
    if parsed.scheme or parsed.netloc:
        raise RuntimeErrorResponse("잘못된 게임 경로입니다.", 400)
    parts = parsed.path.split("/", 3)
    if len(parts) < 4 or parts[1] != "play":
        return None
    key = parts[2]
    if not key or any(c in key for c in ":@.\\"):
        raise RuntimeErrorResponse("임의 호스트 또는 포트 지정은 허용하지 않습니다.", 400)
    relative = "/" + parts[3]
    # Never allow proxy destinations, single/double encoded traversal, backslashes, null bytes or CRLF.
    from urllib.parse import unquote
    decoded1 = unquote(relative)
    decoded2 = unquote(decoded1)
    query_decoded = unquote(parsed.query)
    if (
        relative.startswith("//")
        or relative.startswith("/@")
        or "://" in decoded1
        or "://" in decoded2
        or any(p in {".", ".."} for p in decoded1.split("/"))
        or any(p in {".", ".."} for p in decoded2.split("/"))
        or any(c in decoded2 for c in "\\\r\n\x00")
        or any(c in query_decoded for c in "\r\n\x00")
    ):
        raise RuntimeErrorResponse("잘못된 게임 경로입니다.", 400)
    is_known = (key in GAMES) or (registry is not None and key in registry)
    if not is_known:
        return None
    return key, relative + ("?" + parsed.query if parsed.query else "")


def is_teacher_only_path(key, req_path, desc=None):
    clean = req_path.split("?", 1)[0]
    teacher_prefixes = ["/teacher/", "/dashboard/", "/studio/", "/ws/teacher/"]
    teacher_exact = {
        "/teacher", "/teacher.html",
        "/dashboard", "/dashboard.html",
        "/studio", "/studio.html",
        "/ws/teacher",
    }
    if desc is not None:
        for ep in (desc.teacher, desc.studio):
            if ep:
                prefix = f"/play/{key}"
                norm = ep[len(prefix):] if ep.startswith(prefix) else ep
                if norm:
                    teacher_exact.add(norm.rstrip("/") or norm)
                    teacher_exact.add(norm)
                    teacher_prefixes.append(norm if norm.endswith("/") else norm + "/")
    elif key in GAMES:
        ep = GAMES[key].teacher
        if ep:
            teacher_exact.add(ep.rstrip("/") or ep)
            teacher_exact.add(ep)
            teacher_prefixes.append(ep if ep.endswith("/") else ep + "/")
    if clean in teacher_exact:
        return True
    return any(clean.startswith(p) for p in teacher_prefixes)


def validate_upstream_port(key, port, registry=None):
    if not isinstance(port, int) or isinstance(port, bool):
        raise RuntimeErrorResponse("게임 포트를 확인할 수 없습니다.", 503)
    if key in GAMES:
        if port != GAMES[key].port:
            raise RuntimeErrorResponse("허용되지 않은 게임 포트 접근입니다.", 403)
        return port
    if not (8100 <= port <= 8900):
        raise RuntimeErrorResponse("허용되지 않은 게임 포트 접근입니다.", 403)
    if registry is not None and hasattr(registry, "port_pool"):
        leased = registry.port_pool.leases.get(key)
        if leased is not None and port != leased:
            raise RuntimeErrorResponse("할당된 레지스트리 포트와 일치하지 않습니다.", 403)
    return port


def check_transport_allowed(desc, key, is_ws=False, is_sse=False):
    if desc is not None and desc.transports:
        allowed = set(desc.transports)
    elif key in GAMES:
        allowed = {"http", GAMES[key].transport}
    else:
        allowed = {"http"}
    if is_ws and "websocket" not in allowed:
        raise RuntimeErrorResponse("이 게임 모듈은 WebSocket 전송을 허용하지 않습니다.", 403)
    if is_sse and "sse" not in allowed:
        raise RuntimeErrorResponse("이 게임 모듈은 SSE 스트리밍 전송을 허용하지 않습니다.", 403)
    if not is_ws and not is_sse and "http" not in allowed:
        raise RuntimeErrorResponse("이 게임 모듈은 HTTP 전송을 허용하지 않습니다.", 403)


def relay(handler, runtime, authorize):
    registry = getattr(runtime, "registry", None)
    try:
        route = resolve_route(handler.path, registry)
    except RuntimeErrorResponse as error:
        handler.json_response(error.status, {'error':str(error)})
        return True
    if route is None:
        parsed_req = urlsplit(handler.path)
        if parsed_req.path == "/play" or parsed_req.path.startswith("/play/"):
            handler.json_response(404, {"error": "등록되지 않은 게임 모듈입니다."})
            return True
        return False
    key, path = route
    note = getattr(runtime, "note_student", None) or (lambda *_args: None)
    live_student = False
    if not RELAY_SLOTS.acquire(blocking=False):
        handler.json_response(503, {"error": "게임 연결 수가 많습니다. 잠시 후 다시 시도해 주세요."})
        return True
    desc = registry.get(key) if registry else None
    asset = None
    try:
        if desc is not None and desc.runtime_type == 'static':
            asset = static_asset_headers(handler, runtime, key, path)
        if not handler.same_origin() and not (asset and handler.headers.get('Origin') == 'null' and handler.command in {'GET', 'HEAD'}):
            raise RuntimeErrorResponse('다른 사이트의 게임 요청은 허용하지 않습니다.', 403)
        if asset: path = asset[0]
    except RuntimeErrorResponse as error:
        handler.json_response(error.status, {'error': str(error)})
        RELAY_SLOTS.release()
        return True

    is_ws_req = handler.headers.get("Upgrade", "").lower() == "websocket"
    is_sse_req = "text/event-stream" in handler.headers.get("Accept", "").lower()

    if desc is not None and desc.runtime_type == "static":
        try:
            check_transport_allowed(desc, key, is_ws=is_ws_req, is_sse=is_sse_req)
            if handler.command not in {"GET", "HEAD"}:
                raise RuntimeErrorResponse("지원하지 않는 요청입니다.", 405)
            original_headers = handler.headers
            try:
                if asset: handler.headers = asset[1]
                role = authorize(key)
            finally:
                handler.headers = original_headers
            if is_teacher_only_path(key, path, desc) and role != "teacher":
                raise RuntimeErrorResponse("교사 전용 경로에는 학생이 접근할 수 없습니다.", 403)
            if role != "teacher":
                allowed_roles = desc.permissions.get("allowed_roles", ["teacher", "student"])
                if role not in allowed_roles:
                    raise RuntimeErrorResponse("이 게임 모듈에 접근할 권한이 없습니다.", 403)
            establish_teacher_session = role == 'teacher' and handler.local_teacher() and not runtime.states[key]['scope']
            rel = path.split("?", 1)[0].lstrip("/")
            if not rel or rel.endswith("/"):
                rel = (rel + (desc.entry_file or "index.html")).lstrip("/")
            rel_parts = [p for p in rel.replace("\\", "/").split("/") if p]
            if any(p.startswith(".") or p in PROHIBITED_STATIC_NAMES for p in rel_parts):
                raise RuntimeErrorResponse("접근이 금지된 모듈 파일입니다.", 403)
            module_dir = desc.module_dir
            if not module_dir or not Path(module_dir).is_dir():
                raise RuntimeErrorResponse("모듈 디렉터리를 찾을 수 없습니다.", 404)
            module_dir_path = Path(module_dir)
            if module_dir_path.is_symlink():
                raise RuntimeErrorResponse("심볼릭 링크 경로는 허용하지 않습니다.", 403)
            raw_target = module_dir_path / rel
            cur = raw_target
            while cur != module_dir_path and cur != cur.parent:
                if cur.is_symlink():
                    raise RuntimeErrorResponse("심볼릭 링크 파일 접근은 허용하지 않습니다.", 403)
                cur = cur.parent
            resolved_root = module_dir_path.resolve()
            target_file = raw_target.resolve()
            try:
                target_file.relative_to(resolved_root)
            except ValueError:
                raise RuntimeErrorResponse("잘못된 파일 경로입니다.", 403)
            if not target_file.is_file():
                raise RuntimeErrorResponse("에셋을 찾을 수 없습니다.", 404)
            ext = target_file.suffix.lower()
            allowed_exts = {
                '.html', '.js', '.css', '.json', '.png', '.jpg', '.jpeg',
                '.svg', '.ico', '.webp', '.mp3', '.wav', '.ogg',
                '.woff', '.woff2', '.ttf', '.glb', '.gltf', '.map'
            }
            if ext not in allowed_exts:
                raise RuntimeErrorResponse("허용되지 않은 파일 형식입니다.", 403)
            content_type = mimetypes.guess_type(str(target_file))[0] or 'application/octet-stream'
            if ext in {'.html', '.js', '.css', '.json'}:
                content_type += '; charset=utf-8'

            handler._game_response_started = True
            handler.send_response(200)
            if establish_teacher_session:
                handler.set_session('teacher')
            handler.send_header("Content-Type", content_type)
            handler.send_header("Content-Security-Policy", "sandbox allow-scripts allow-forms; default-src 'self' 'unsafe-inline' data: blob:; connect-src 'self'; frame-ancestors 'self'")
            handler.send_header("X-Content-Type-Options", "nosniff")
            handler.send_header("Cross-Origin-Resource-Policy", "cross-origin")
            handler.send_header("Access-Control-Allow-Origin", "null")
            handler.send_header("Cache-Control", "private, no-store")
            handler.send_header("Vary", "Origin")
            handler.send_header("Referrer-Policy", "no-referrer")
            handler.send_header("Connection", "close")
            handler.close_connection = True

            data = target_file.read_bytes()
            if ext == '.html' and handler.command != "HEAD":
                public_origin = runtime.public_origin() if hasattr(runtime, 'public_origin') else None
                config = json.dumps(public_origin).replace('<', '\\u003c')
                script = '<script>window.ClassroomGamePublicOrigin=' + config + '; </script>'
                if not desc.storage.get("persists_data", False):
                    # Static modules run in an opaque-origin sandbox. Supply a frame-local,
                    # non-persistent Storage-compatible shim so games using localStorage
                    # continue to work without granting same-origin access or retaining data.
                    script += ('<script>(function(){const values=new Map();const storage={'
                               'getItem:k=>values.has(String(k))?values.get(String(k)):null,'
                               'setItem:(k,v)=>values.set(String(k),String(v)),'
                               'removeItem:k=>values.delete(String(k)),clear:()=>values.clear(),'
                               'key:i=>Array.from(values.keys())[i]??null};'
                               'Object.defineProperty(storage,"length",{get:()=>values.size});'
                               'Object.defineProperty(window,"localStorage",{configurable:true,value:storage});'
                               '})();</script>')

                script = script.encode('utf-8')
                data = data.replace(b"<head>", b"<head>" + script, 1)

            if ext == '.html' and handler.command != 'HEAD':
                token = static_capability(handler, runtime, key)
                prefix = '/play/' + key + '/__assets/' + token + '/'
                # Relative assets/imports keep this capability prefix as their base.
                data = re.sub(rb'((?:src|href)=["\'])(?!https?:|data:|blob:|//|#)([^"\']+)',
                    lambda m: m[1] + (prefix + m[2].decode('utf-8').removeprefix('./').lstrip('/')).encode('utf-8'), data)
            handler.send_header("Content-Length", str(len(data)))
            handler.end_headers()
            if handler.command != "HEAD":
                handler.wfile.write(data)
            return True
        except RuntimeErrorResponse as error:
            if not getattr(handler, "_game_response_started", False):
                handler.json_response(error.status, {"error": str(error)})
            return True
        finally:
            RELAY_SLOTS.release()

    # Hold the lifecycle lock through authorization + opening the upstream connection.
    # Do not hold it across a long-lived WS/SSE session.
    try:
        with runtime.locks[key]:
            state = runtime.states[key]
            role = authorize(key)
            if is_teacher_only_path(key, path, desc) and role != "teacher":
                raise RuntimeErrorResponse("교사 전용 경로에는 학생이 접근할 수 없습니다.", 403)
            if role == "student":
                note(key)
            if desc is not None and role != "teacher":
                allowed_roles = desc.permissions.get("allowed_roles", ["teacher", "student"])
                if role not in allowed_roles:
                    raise RuntimeErrorResponse("이 게임 모듈에 접근할 권한이 없습니다.", 403)
            check_transport_allowed(desc, key, is_ws=is_ws_req, is_sse=is_sse_req)
            proc = state["proc"]
            if proc is None or proc.poll() is not None:
                raise RuntimeErrorResponse("게임 서버가 중지되어 있습니다.", 503)
            raw_port = GAMES[key].port if key in GAMES else (desc.port if desc else None)
            port = validate_upstream_port(key, raw_port, registry)
            headers = {k: v for k, v in handler.headers.items()
                       if k.lower() not in STRIP_HEADERS
                       and not k.lower().startswith("x-classroom-")}
            if key == 'edu-runner-3d':
                from http.cookies import SimpleCookie, CookieError
                try:
                    incoming = SimpleCookie(handler.headers.get('Cookie', ''))
                    if 'tg_edu_session' in incoming:
                        headers['Cookie'] = 'er_session=' + incoming['tg_edu_session'].coded_value
                except CookieError:
                    pass
            headers["Host"] = handler.headers.get("Host", "")
            headers["X-Classroom-Proxy"] = runtime.ticket(key, role, handler.command, path)
            if key == "eduworld-3d":
                # The existing authorization above has checked current class membership.
                # Bind the individual actor into a short-lived, instance-specific claim.
                from .game_access import actor
                import base64, hashlib, hmac
                user = actor(handler)
                token = state.get("instance_token")
                if not user or user.get("role") != role or not token or not state.get("scope"):
                    raise RuntimeErrorResponse("EduWorld는 담당 학급 계정 입장이 필요합니다.", 403)
                claim = {"game": key, "instance": state["instance"], "scope": state["scope"],
                         "role": role, "actor_id": str(user["id"]),
                         "display_name": str(user.get("display_name") or user.get("name") or role),
                         "method": handler.command, "path": path, "expires": int(time.time()) + 30}
                encoded = base64.urlsafe_b64encode(json.dumps(claim, separators=(",", ":")).encode()).decode().rstrip("=")
                headers["X-Classroom-Proxy"] = encoded + "." + hmac.new(token.encode(), encoded.encode(), hashlib.sha256).hexdigest()
            headers["X-Classroom-Role"] = role
            if state.get("scope") and isinstance(state["scope"], dict) and state["scope"].get("class_id"):
                headers["X-Classroom-Scope-Class"] = state["scope"]["class_id"]
            if state.get("instance_token"):
                headers["X-Classroom-Internal-Token"] = state["instance_token"]
            if handler.headers.get("Origin"):
                headers["Origin"] = handler.headers["Origin"]
            is_ws = is_ws_req
            if is_ws:
                if handler.command != "GET":
                    raise RuntimeErrorResponse("지원하지 않는 연결입니다.", 405)
                headers.update(Connection="Upgrade", Upgrade="websocket")
            length = int(handler.headers.get("Content-Length", "0"))
            if handler.headers.get("Transfer-Encoding") or not 0 <= length <= 1024 * 1024:
                raise RuntimeErrorResponse("지원하지 않는 요청 크기입니다.", 413)
            if handler.command not in {"GET", "HEAD", "POST"}:
                raise RuntimeErrorResponse("지원하지 않는 요청입니다.", 405)
            body = handler.rfile.read(length) if length else None
            if length:
                headers["Content-Length"] = str(length)
            protocol = runtime.upstream_protocol(key) if hasattr(runtime, "upstream_protocol") else runtime.protocol()
            connection_type = http.client.HTTPSConnection if protocol == "https" else http.client.HTTPConnection
            kwargs = {"context": runtime.client_context()} if protocol == "https" else {}
            conn = connection_type("127.0.0.1", port, timeout=8, **kwargs)
            conn.request(handler.command, path, body=body, headers=headers)
            response = conn.getresponse()
        if is_ws and response.status == 101:
            handler._game_response_started = True
            handler.send_response(101)
            for name, value in response.getheaders():
                if name.lower() in {"upgrade", "connection", "sec-websocket-accept", "sec-websocket-protocol"}:
                    handler.send_header(name, value)
            handler.end_headers(); handler.wfile.flush()
            handler.close_connection = True
            # getresponse uses a buffered socket file; keep that file alive during relay.
            upstream = conn.sock or getattr(response.fp, "raw", None)._sock
            handler.connection.settimeout(10); upstream.settimeout(10)
            last_check = time.monotonic()
            if role == "student":
                note(key, 1); live_student = True
            while runtime.states[key]["proc"] is proc and proc.poll() is None:
                if time.monotonic() - last_check > 2:
                    if authorize(key) != role:
                        raise RuntimeErrorResponse('로그인 권한이 변경되었습니다.',403)
                    last_check = time.monotonic()
                    if live_student:
                        note(key)
                readable, _, _ = select.select([handler.connection, upstream], [], [], .5)
                if isinstance(upstream, ssl.SSLSocket) and upstream.pending():
                    readable = list(set(readable + [upstream]))
                if handler.connection in readable:
                    chunk = handler.connection.recv(65536)
                    if not chunk: break
                    upstream.sendall(chunk)
                if upstream in readable:
                    chunk = upstream.recv(65536)
                    if not chunk: break
                    handler.connection.sendall(chunk)
            conn.close()
            return True
        is_sse = response.getheader("Content-Type", "").startswith("text/event-stream")
        if is_sse:
            check_transport_allowed(desc, key, is_sse=True)
        html = response.getheader("Content-Type", "").startswith("text/html")
        handler._game_response_started = True
        handler.send_response(response.status)
        if role == 'teacher' and handler.local_teacher() and not runtime.states[key]['scope']:
            handler.set_session('teacher')
        for name, value in response.getheaders():
            if name.lower() not in HOP | {"content-length", "set-cookie", "access-control-allow-origin"}:
                handler.send_header(name, value)
        if key == 'edu-runner-3d':
            from http.cookies import SimpleCookie, CookieError
            for name, value in response.getheaders():
                if name.lower() != 'set-cookie':
                    continue
                try:
                    native = SimpleCookie(value)
                    if 'er_session' not in native:
                        continue
                    item = native['er_session']
                    scoped = SimpleCookie()
                    scoped['tg_edu_session'] = item.value
                    scoped['tg_edu_session']['path'] = '/play/edu-runner-3d/'
                    scoped['tg_edu_session']['httponly'] = True
                    scoped['tg_edu_session']['samesite'] = 'Lax'
                    if runtime.protocol() == 'https': scoped['tg_edu_session']['secure'] = True
                    if item['max-age']: scoped['tg_edu_session']['max-age'] = item['max-age']
                    handler.send_header('Set-Cookie', scoped['tg_edu_session'].OutputString())
                except CookieError:
                    pass
        handler.send_header("Connection", "close")
        handler.close_connection = True
        if html and handler.command != "HEAD":
            data = response.read(2 * 1024 * 1024 + 1)
            if len(data) > 2 * 1024 * 1024:
                raise OSError("HTML too large")
            public_origin = runtime.public_origin() if hasattr(runtime,'public_origin') else None
            config = json.dumps(public_origin).replace('<','\\u003c')
            script = (f'<script>window.ClassroomGamePublicOrigin={config};window.ClassroomGameModulePort={port};</script><script src="/game-gateway.js"></script>').encode()
            if key != "eduworld-3d":
                data = data.replace(b"<head>", b"<head>" + script, 1)
            handler.send_header("Content-Length", str(len(data)))
            handler.end_headers(); handler.wfile.write(data)
        elif is_sse:
            handler.end_headers(); handler.wfile.flush()
            # read1 forwards available bytes without buffering an entire SSE response.
            if role == "student":
                note(key, 1); live_student = True
            while runtime.states[key]["proc"] is proc and proc.poll() is None:
                if authorize(key) != role:
                    raise RuntimeErrorResponse('로그인 권한이 변경되었습니다.',403)
                if live_student:
                    note(key)
                chunk = response.read1(65536)
                if not chunk: break
                handler.wfile.write(chunk); handler.wfile.flush()
        else:
            size = response.getheader("Content-Length")
            if size:
                handler.send_header("Content-Length", size)
            handler.end_headers()
            if handler.command != "HEAD":
                while True:
                    chunk = response.read(65536)
                    if not chunk: break
                    handler.wfile.write(chunk)
        conn.close()
    except RuntimeErrorResponse as error:
        if not getattr(handler, "_game_response_started", False):
            handler.json_response(error.status, {"error": str(error)})
    except (OSError, ValueError, http.client.HTTPException):
        if not getattr(handler, "_game_response_started", False):
            handler.json_response(502, {"error": "게임 연결을 확인하지 못했습니다. 서버 상태를 확인해 주세요."})
    finally:
        RELAY_SLOTS.release()
        if live_student:
            note(key, -1)
        if "conn" in locals():
            conn.close()
    return True

