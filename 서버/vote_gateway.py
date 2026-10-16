"""Reverse proxy and WebSocket relay for the standalone Anonymous Vote & Roulette server.
Handles /vote/*, /student, /student.html, /vote.html, and /교사용_프로그램/vote.html.
Injects HMAC-signed teacher authorization headers to protect admin operations.
"""
import http.client
import json
import os
import select
import socket
import ssl
import sys
import threading
import time
from urllib.parse import urlsplit, quote

from . import classroom_tls, game_access

HOP = {
    "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
    "te", "trailer", "transfer-encoding", "upgrade"
}
RELAY_SEMAPHORE = threading.BoundedSemaphore(128)

def is_teacher_request(handler):
    try:
        if handler.has_session('teacher'):
            return True
        if handler.local_teacher():
            return True
        if game_access.is_teacher(handler):
            return True
    except Exception:
        pass
    return False

def relay(handler, runtime):
    parsed = urlsplit(handler.path)
    path = parsed.path

    # 1. Alias & Redirect handling
    if path == '/vote':
        target = '/vote/' + ('?' + parsed.query if parsed.query else '')
        handler.send_response(302)
        handler.send_header('Location', target)
        handler.end_headers()
        return True

    if path in ('/student', '/student.html'):
        target = '/vote/student.html' + ('?' + parsed.query if parsed.query else '')
        handler.send_response(302)
        handler.send_header('Location', target)
        handler.end_headers()
        return True

    if path == '/vote.html':
        target = '/vote/student.html' + ('?' + parsed.query if parsed.query else '')
        handler.send_response(302)
        handler.send_header('Location', target)
        handler.end_headers()
        return True

    if path == '/교사용_프로그램/vote.html':
        if not is_teacher_request(handler):
            handler.send_error(403, '교사 권한이 필요합니다. 교사 대시보드에서 로그인 후 접속해주세요.')
            return True
        target = '/vote/' + ('?' + parsed.query if parsed.query else '')
        handler.send_response(302)
        handler.send_header('Location', target)
        handler.end_headers()
        return True

    # Check if request targets /vote/
    if not path.startswith('/vote/') and not path.startswith('/vote'):
        return False

    # 2. Access control on teacher-only views and sensitive APIs
    teacher_views = {
        '/vote/', '/vote/index.html', '/vote/teacher',
        '/vote/api/server-info', '/vote/api/clear-voter-hashes',
        '/vote/api/backup', '/vote/api/backup-status'
    }
    if path in teacher_views and not is_teacher_request(handler):
        handler.send_error(403, '교사 권한이 필요합니다. 교사 대시보드에서 로그인 후 접속해주세요.')
        return True

    if path == '/vote/api/retention-policy' and handler.command == 'POST' and not is_teacher_request(handler):
        handler.send_error(403, '교사 권한이 필요합니다. 교사 대시보드에서 로그인 후 설정해주세요.')
        return True

    # 3. Acquire slot
    if not RELAY_SEMAPHORE.acquire(blocking=False):
        handler.json_response(503, {'error': '투표 서버 연결이 많습니다. 잠시 후 다시 시도해주세요.'})
        return True

    try:
        # Ensure runtime process is active
        try:
            runtime.ensure_running()
        except Exception as err:
            handler.json_response(503, {'error': f'투표 서버 구동 실패: {err}'})
            return True

        is_teacher = is_teacher_request(handler)
        role = 'teacher' if is_teacher else 'student'

        # Build upstream headers (strip forged headers and inject actual client IP)
        headers = {
            k: v for k, v in handler.headers.items()
            if k.lower() not in HOP | {'host', 'cookie', 'origin', 'content-length', 'x-forwarded-for'}
            and not k.lower().startswith('x-classroom-')
        }

        # Origin header preservation
        if handler.headers.get('Origin'):
            headers['Origin'] = handler.headers['Origin']

        headers['Host'] = f'127.0.0.1:{runtime.port}'
        headers['X-Classroom-Vote-Role'] = role
        headers['X-Forwarded-For'] = handler.client_address[0]

        # Auth HMAC signature
        from .start_server import session_token, LOCAL_IP, PORT
        if is_teacher:
            headers['X-Classroom-Vote-Auth'] = session_token('teacher')

        # Public HTTPS origin for QR & URL generation
        protocol = classroom_tls.protocol()
        headers['X-Classroom-Public-Origin'] = f'{protocol}://{LOCAL_IP}:{PORT}'

        # WebSocket check
        is_ws = handler.headers.get('Upgrade', '').lower() == 'websocket'
        if is_ws:
            if handler.command != 'GET':
                handler.json_response(405, {'error': '지원하지 않는 WebSocket 메서드입니다.'})
                return True
            headers.update({'Connection': 'Upgrade', 'Upgrade': 'websocket'})

        # Request body
        length = int(handler.headers.get('Content-Length', '0'))
        if handler.headers.get('Transfer-Encoding') or not 0 <= length <= 1024 * 1024:
            handler.json_response(413, {'error': '지원하지 않는 요청 크기입니다.'})
            return True

        if handler.command not in {'GET', 'HEAD', 'POST'}:
            handler.json_response(405, {'error': '지원하지 않는 요청 메서드입니다.'})
            return True

        body = handler.rfile.read(length) if length > 0 else None
        if length > 0:
            headers['Content-Length'] = str(length)

        # Path to request upstream
        upstream_path = handler.path

        # Connect to upstream
        conn = http.client.HTTPConnection('127.0.0.1', runtime.port, timeout=10)
        conn.request(handler.command, upstream_path, body=body, headers=headers)
        response = conn.getresponse()

        # Handle WebSocket 101 Switching Protocols
        if is_ws and response.status == 101:
            handler.send_response(101)
            for name, val in response.getheaders():
                if name.lower() in {'upgrade', 'connection', 'sec-websocket-accept', 'sec-websocket-protocol'}:
                    handler.send_header(name, val)
            handler.end_headers()
            handler.wfile.flush()
            handler.close_connection = True

            upstream_sock = conn.sock or getattr(response.fp, 'raw', None)._sock
            handler.connection.settimeout(10)
            upstream_sock.settimeout(10)

            while runtime.is_running():
                readable, _, _ = select.select([handler.connection, upstream_sock], [], [], 0.5)
                if handler.connection in readable:
                    chunk = handler.connection.recv(65536)
                    if not chunk:
                        break
                    upstream_sock.sendall(chunk)
                if upstream_sock in readable:
                    chunk = upstream_sock.recv(65536)
                    if not chunk:
                        break
                    handler.connection.sendall(chunk)

            conn.close()
            return True

        # Standard HTTP response
        handler.send_response(response.status)
        if is_teacher and handler.local_teacher():
            handler.set_session('teacher')

        resp_body = response.read() if handler.command != 'HEAD' else b''
        for name, val in response.getheaders():
            if name.lower() not in HOP | {'content-length', 'set-cookie', 'access-control-allow-origin'}:
                handler.send_header(name, val)

        handler.send_header('Content-Length', str(len(resp_body)))
        handler.send_header('Connection', 'close')
        handler.end_headers()

        if handler.command != 'HEAD' and resp_body:
            handler.wfile.write(resp_body)
        conn.close()
        return True

    finally:
        RELAY_SEMAPHORE.release()
