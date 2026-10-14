"""Same-port HTTP/SSE/WebSocket relay to a fixed, owned game registry."""
import http.client
import json
import select
import socket
import ssl
import time
import threading
from urllib.parse import urlsplit
from .game_runtime import GAMES, RuntimeErrorResponse

HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
       "te", "trailer", "transfer-encoding", "upgrade"}
RELAY_SLOTS = threading.BoundedSemaphore(128)

def resolve_route(path):
    parsed = urlsplit(path)
    parts = parsed.path.split("/", 3)
    if len(parts) < 4 or parts[1] != "play" or parts[2] not in GAMES:
        return None
    relative = "/" + parts[3]
    # Never allow proxy destinations, encoded traversal, backslashes or CRLF.
    from urllib.parse import unquote
    decoded = unquote(relative)
    if any(p in {".", ".."} for p in decoded.split("/")) or any(c in decoded for c in "\\\r\n"):
        raise RuntimeErrorResponse("잘못된 게임 경로입니다.", 400)
    return parts[2], relative + ("?" + parsed.query if parsed.query else "")

def relay(handler, runtime, authorize):
    try:
        route = resolve_route(handler.path)
    except RuntimeErrorResponse as error:
        handler.json_response(error.status, {'error':str(error)})
        return True
    if route is None:
        return False
    key, path = route
    if not RELAY_SLOTS.acquire(blocking=False):
        handler.json_response(503, {"error": "게임 연결 수가 많습니다. 잠시 후 다시 시도해 주세요."})
        return True
    if not handler.same_origin():
        handler.json_response(403, {"error": "다른 사이트의 게임 요청은 허용하지 않습니다."})
        RELAY_SLOTS.release()
        return True
    # Hold the lifecycle lock through authorization + opening the upstream connection.
    # Do not hold it across a long-lived WS/SSE session.
    try:
        with runtime.locks[key]:
            state = runtime.states[key]
            proc = state["proc"]
            if proc is None or proc.poll() is not None:
                raise RuntimeErrorResponse("게임 서버가 중지되어 있습니다.", 503)
            role = authorize(key)
            headers = {k: v for k, v in handler.headers.items()
                       if k.lower() not in HOP | {"host", "cookie", "origin", "content-length"}
                       and not k.lower().startswith("x-classroom-")}
            headers["Host"] = handler.headers.get("Host", "")
            headers["X-Classroom-Proxy"] = runtime.ticket(key, role, handler.command, path)
            if handler.headers.get("Origin"):
                headers["Origin"] = handler.headers["Origin"]
            is_ws = handler.headers.get("Upgrade", "").lower() == "websocket"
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
            connection_type = http.client.HTTPSConnection if runtime.protocol() == "https" else http.client.HTTPConnection
            kwargs = {"context": runtime.client_context()} if runtime.protocol() == "https" else {}
            conn = connection_type("127.0.0.1", GAMES[key].port, timeout=8, **kwargs)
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
            while runtime.states[key]["proc"] is proc and proc.poll() is None:
                if time.monotonic() - last_check > 2:
                    if authorize(key) != role:
                        raise RuntimeErrorResponse('로그인 권한이 변경되었습니다.',403)
                    last_check = time.monotonic()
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
        html = response.getheader("Content-Type", "").startswith("text/html")
        handler._game_response_started = True
        handler.send_response(response.status)
        if role == 'teacher' and handler.local_teacher() and not runtime.states[key]['scope']:
            handler.set_session('teacher')
        for name, value in response.getheaders():
            if name.lower() not in HOP | {"content-length", "set-cookie", "access-control-allow-origin"}:
                handler.send_header(name, value)
        handler.send_header("Connection", "close")
        handler.close_connection = True
        if html and handler.command != "HEAD":
            data = response.read(2 * 1024 * 1024 + 1)
            if len(data) > 2 * 1024 * 1024:
                raise OSError("HTML too large")
            public_origin = runtime.public_origin() if hasattr(runtime,'public_origin') else None
            config = json.dumps(public_origin).replace('<','\\u003c')
            script = ('<script>window.ClassroomGamePublicOrigin='+config+';</script><script src="/game-gateway.js"></script>').encode()
            data = data.replace(b"<head>", b"<head>" + script, 1)
            handler.send_header("Content-Length", str(len(data)))
            handler.end_headers(); handler.wfile.write(data)
        elif is_sse:
            handler.end_headers(); handler.wfile.flush()
            # read1 forwards available bytes without buffering an entire SSE response.
            while runtime.states[key]["proc"] is proc and proc.poll() is None:
                if authorize(key) != role:
                    raise RuntimeErrorResponse('로그인 권한이 변경되었습니다.',403)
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
        if "conn" in locals():
            conn.close()
    return True

