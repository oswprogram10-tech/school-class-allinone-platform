import http.server
import socketserver
import webbrowser
import threading
import time
import json
import socket
import os
import sys
import urllib.parse
import urllib.request
import subprocess
import atexit
import secrets
import hmac
import hashlib
import ipaddress
import mimetypes
# launch.py uses runpy; load the adapter as a package in all entry points.
_essay_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _essay_root not in sys.path:
    sys.path.insert(0, _essay_root)
from 서버 import essay_api
from 서버 import inquiry_api
from 서버 import classroom_tls, game_api, game_gateway, game_access
from 서버 import vote_runtime, vote_gateway, vote_ops
from 서버.app_version import RELEASE, VERSION
from 서버.game_runtime import GameRuntime, GameScopeStore, RuntimeErrorResponse
from http.cookies import SimpleCookie, CookieError

try:
    if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

# 1. 서버 파일 위치 및 프로젝트 루트 경로 정의
SERVER_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SERVER_DIR)

# 공개 파일 경로는 PROJECT_ROOT를 기준으로 명시적으로 해석한다.

PORT = 8000
AUTH_SECRET = secrets.token_hex(32)
# 자식 게임 서버와 서명 키를 공유한다. 브라우저에는 키를 보내지 않는다.
os.environ['CLASSROOM_AUTH_SECRET'] = AUTH_SECRET
CLASS_CODE = "591382"  # 6자리 학급 참여 기본 코드

# 3. 로컬 네트워크 IP 감지
def get_local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('8.8.8.8', 80))
        ip = s.getsockname()[0]
    except Exception:
        ip = '127.0.0.1'
    finally:
        s.close()
    return ip

LOCAL_IP = os.environ.get('CLASSROOM_PUBLIC_HOST') or get_local_ip()

# 4. 실시간 학급 메시지 큐 (메모리 버스)
message_history = []
message_lock = threading.RLock()
message_sequence = 0
connected_students = {}  # { student_id: { name: ..., last_seen: ... } }

def append_message(payload):
    global message_sequence
    with message_lock:
        message_sequence += 1
        payload = dict(payload, id=message_sequence, server_ts=time.time())
        message_history.append(payload)
        del message_history[:-300]
        return message_sequence

def child_environment():
    # Game servers need TLS/signing settings, but never the external AI API key.
    return {k:v for k,v in os.environ.items() if k not in {'OPENAI_API_KEY','OPENAI_MODEL','ESSAY_AI_ENABLED'}}

GAME_RUNTIME = GameRuntime(PROJECT_ROOT, AUTH_SECRET, child_environment, classroom_tls.protocol, classroom_tls.client_context,
    scope_store=GameScopeStore(os.environ.get('ESSAY_DB_PATH', os.path.join(SERVER_DIR, 'data', 'essay_assessment.sqlite3'))))
GAME_RUNTIME.public_origin = lambda: f'{classroom_tls.protocol()}://{LOCAL_IP}:{PORT}'

VOTE_PORT = int(os.environ.get('VOTE_PORT', '3100'))
VOTE_RUNTIME = vote_runtime.VoteRuntime(PROJECT_ROOT, AUTH_SECRET, child_environment, classroom_tls.protocol, port=VOTE_PORT)

def session_token(role, expires=None):
    expires = expires or int(time.time()) + 8 * 60 * 60
    value = f'{role}.{expires}'
    signature = hmac.new(AUTH_SECRET.encode(), value.encode(), hashlib.sha256).hexdigest()
    return f'{value}.{signature}'

def safe_file(base, relative):
    # realpath는 .., Windows 경로 구분자 및 심볼릭 링크도 처리한다.
    base = os.path.realpath(base)
    candidate = os.path.realpath(os.path.join(base, relative))
    try:
        if os.path.commonpath([base, candidate]) != base:
            return None
    except ValueError:
        return None
    if any(part.startswith('.') for part in os.path.relpath(candidate, base).replace('\\', '/').split('/')):
        return None
    return candidate

# 5. 학습 게임 허브 상태 관리
game_state = {
    "status": "IDLE",
    "active_game_id": "fraction_blitz",
    "started_at": None,
    "leaderboard": {}
}

def scan_available_games():
    games_dir = os.path.join(PROJECT_ROOT, '게임_서버', 'games')
    games_list = []
    if os.path.exists(games_dir):
        for entry in os.listdir(games_dir):
            full_path = os.path.join(games_dir, entry)
            if os.path.isdir(full_path) and os.path.exists(os.path.join(full_path, 'index.html')):
                title_map = {
                    "fraction_blitz": "⚡ 분수 연산 스피드 챌린지 (수학)",
                    "word_match": "🧩 교과 핵심 어휘 매칭 (다교과)"
                }
                title = title_map.get(entry, f"🎮 {entry} (커스텀 학습 게임)")
                games_list.append({
                    "id": entry,
                    "title": title,
                    "path": f"/games/{entry}/index.html"
                })

    # 8번 골목 (3D 루프 퍼즐) 추가
    alley8_path = os.path.join(PROJECT_ROOT, '학생용_프로그램', 'alley8', 'index.html')
    if os.path.exists(alley8_path):
        games_list.append({
            "id": "alley8",
            "title": "🏮 8번 골목 (우리 동네 안심 귀갓길 3D 루프)",
            "path": f"{classroom_tls.protocol()}://{LOCAL_IP}:{PORT}/play/alley8/student/",
            "is_alley8": True
        })

    # 스마트 도넛 카운티 (2.5D 물리 퀴즈 배틀) 추가
    donut_path = os.path.join(PROJECT_ROOT, '학생용_프로그램', 'donut', 'index.html')
    if os.path.exists(donut_path):
        games_list.append({
            "id": "donut",
            "title": "🍩 스마트 도넛 카운티 (2.5D 물리 흡수 퀴즈 배틀)",
            "path": f"{classroom_tls.protocol()}://{LOCAL_IP}:{PORT}/play/donut/student.html",
            "is_donut": True
        })

    # 피코 파크 (에듀 파크: 2D 교과 연계 협동 퍼즐 액션) 추가
    pico_path = os.path.join(PROJECT_ROOT, '학생용_프로그램', 'pico', 'index.html')
    if os.path.exists(pico_path):
        games_list.append({
            "id": "pico",
            "title": "🐾 에듀 파크 (2D 교과 연계 협동 퍼즐 액션)",
            "path": f"{classroom_tls.protocol()}://{LOCAL_IP}:{PORT}/play/pico/student.html",
            "is_pico": True
        })
    return games_list

class ClassroomHTTPServer(http.server.ThreadingHTTPServer):
    # 35 browsers each open several parallel static/API connections at lesson start.
    # Windows interprets SOMAXCONN as the provider's recommended maximum; a fixed
    # Linux-sized backlog must not replace it during simultaneous asset loading.
    # Configure before server_activate() calls listen(), not after binding.
    request_queue_size = max(512, socket.SOMAXCONN)
    allow_reuse_address = True


class ClassroomHTTPHandler(http.server.SimpleHTTPRequestHandler):
    def same_origin(self):
        origin = self.headers.get('Origin')
        scheme='https' if classroom_tls.secure_request(self) else 'http'
        return not origin or origin == f'{scheme}://{self.headers.get("Host", "")}'

    def local_teacher(self):
        try:
            address = ipaddress.ip_address(self.client_address[0])
            host = urllib.parse.urlsplit('http://' + self.headers.get('Host', '')).hostname
            return address.is_loopback and host in ('localhost', '127.0.0.1', '::1') and self.same_origin()
        except ValueError:
            return False

    def has_session(self, role):
        try:
            cookies = SimpleCookie(self.headers.get('Cookie', ''))
            token = cookies[f'classroom_{role}'].value
            parts = token.split('.')
            return (len(parts) == 3 and parts[0] == role and int(parts[1]) > time.time()
                    and hmac.compare_digest(token, session_token(role, int(parts[1]))))
        except (KeyError, ValueError, TypeError, CookieError):
            return False

    def set_session(self, role):
        secure='; Secure' if classroom_tls.secure_request(self) else ''
        self.send_header('Set-Cookie', f'classroom_{role}={session_token(role)}; Path=/; HttpOnly; SameSite=Strict; Max-Age=28800{secure}')

    def json_response(self, status, data, headers=()):
        encoded = json.dumps(data, ensure_ascii=False).encode('utf-8')
        try:
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            for name, value in headers:
                self.send_header(name, value)
            self.send_header('Content-Length', str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            self.close_connection = True

    def serve_public_file(self, filename, teacher=False):
        if not filename or not os.path.isfile(filename):
            self.send_error(404)
            return
        if os.path.splitext(filename)[1].lower() not in {'.html', '.js', '.mjs', '.css', '.json', '.png', '.jpg', '.jpeg', '.svg', '.ico', '.webp', '.mp3', '.wav', '.ogg', '.woff', '.woff2', '.ttf', '.glb', '.gltf'}:
            self.send_error(403)
            return
        self.send_response(200)
        if teacher and self.local_teacher():
            self.set_session('teacher')
        content_type = mimetypes.guess_type(filename)[0] or 'application/octet-stream'
        if filename.lower().endswith('.mjs'):
            content_type = 'text/javascript; charset=utf-8'
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(os.path.getsize(filename)))
        self.end_headers()
        if self.command != 'HEAD':
            with open(filename, 'rb') as source:
                self.copyfile(source, self.wfile)

    def do_HEAD(self):
        # SimpleHTTPRequestHandler 기본 HEAD가 프로젝트 전체를 노출하지 않게 한다.
        if urllib.parse.urlparse(self.path).path.startswith('/api/'):
            self.send_error(405)
            return
        self.do_GET()

    def serve_essay_bundle(self, teacher=False):
        """Keep script order, but use one connection for classroom startup assets."""
        student_dir = '학생용_프로그램/'
        dialog = (student_dir + 'app-dialog.js',)
        common = tuple(student_dir + name for name in (
            'essay.js', 'essay-extra.js', 'essay-toolkit.js'))
        tail = tuple(student_dir + name for name in (
            'essay-foundation.js', 'essay-curriculum.js', 'essay-stage2.js',
            'essay-stage3.js', 'essay-stage4.js'))
        sources = (dialog + common + (student_dir + 'essay-setup.js', '교사용_프로그램/qrcode.min.js') + tail
                   if teacher else dialog + (student_dir + 'essay-offline.js',) + common + tail)
        try:
            modules = []
            for relative in sources:
                filename = safe_file(PROJECT_ROOT, relative)
                if filename is None:
                    raise OSError('Invalid application asset')
                with open(filename, 'rb') as source:
                    modules.append({'path': '/' + relative, 'source': source.read().decode('utf-8-sig')})
            # Each trusted file still executes as a separate classic script. Raw
            # concatenation changes function hoisting and strict-mode boundaries.
            encoded_modules = json.dumps(modules, ensure_ascii=False)
            content = ("(function(){\n  const modules = " + encoded_modules + ";\n"
                       "  for(const module of modules){\n"
                       "    const script=document.createElement('script');\n"
                       "    script.textContent=module.source+'\\n//# sourceURL='+module.path;\n"
                       "    document.head.appendChild(script);\n"
                       "    script.remove();\n"
                       "  }\n})();\n").encode('utf-8')
        except (OSError, UnicodeError):
            self.send_error(503, 'Application scripts are unavailable. Check the installation.')
            return
        self.send_response(200)
        self.send_header('Content-Type', 'application/javascript; charset=utf-8')
        self.send_header('Content-Length', str(len(content)))
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(content)

    def end_headers(self):
        # 실시간 통신 및 캐시 방지
        self.send_header('Cache-Control', 'no-store, no-cache, must-revalidate')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self.end_headers()

    def do_GET(self):
        if urllib.parse.urlparse(self.path).path == '/api/version':
            self.json_response(200, RELEASE)
            return
        if essay_api.dispatch(self):
            return
        if inquiry_api.dispatch(self):
            return
        if vote_gateway.relay(self, VOTE_RUNTIME):
            return
        if game_api.dispatch(self, GAME_RUNTIME, append_message, LOCAL_IP, PORT):
            return
        if game_gateway.relay(self, GAME_RUNTIME, lambda key: game_access.authorize(self, GAME_RUNTIME, key)):
            return
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == '/api/session':
            self.json_response(200, {'valid': self.has_session('student'), 'teacher': self.has_session('teacher')})
            return

        
        # 0) 루트 URL ('/' 또는 빈 경로) 접속 시 교사용 프로그램으로 자동 이동
        if parsed.path in ('/', ''):
            self.send_response(302)
            self.send_header('Location', urllib.parse.quote('/교사용_프로그램/'))
            self.end_headers()
            return

        # 1) 서버 상태 조회 API
        if parsed.path == '/api/status':
            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.end_headers()
            
            data = {
                "version": VERSION,
                "status": "online",
                "ip": LOCAL_IP,
                "port": PORT,
                "class_code": CLASS_CODE if self.has_session('teacher') else None,
                "teacher_url": f"{classroom_tls.protocol()}://localhost:{PORT}/교사용_프로그램/",
                "student_url": f"{classroom_tls.protocol()}://{LOCAL_IP}:{PORT}/학생용_프로그램/" + (f"?code={CLASS_CODE}" if self.has_session('teacher') else ''),
                "student_direct_url": f"{classroom_tls.protocol()}://{LOCAL_IP}:{PORT}/학생용_프로그램/",
                "connected_count": len(connected_students)
            }
            self.wfile.write(json.dumps(data, ensure_ascii=False).encode('utf-8'))
            return

        # 2) 실시간 메시지 폴링 API (/api/poll?since=0)
        if parsed.path == '/api/poll':
            if not (self.has_session('teacher') or self.has_session('student')):
                self.json_response(401, {'error': '참여 코드 인증이 필요합니다.'})
                return
            query = urllib.parse.parse_qs(parsed.query)
            try:
                since_id = max(0, int(query.get('since', [0])[0]))
            except ValueError:
                self.json_response(400, {'error': '잘못된 메시지 번호입니다.'})
                return
            
            with message_lock:
                if since_id > message_sequence:
                    since_id = 0
                new_msgs = [m for m in message_history if m['id'] > since_id]
                if not self.has_session('teacher'):
                    new_msgs = [m for m in new_msgs if m.get('type') in {'CHANGE_SUBJECT', 'TEACHER_RESOLVED', 'CLASSROOM_GAME_UPDATE'}]
                next_cursor = message_sequence

            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.end_headers()
            self.wfile.write(json.dumps({"messages": new_msgs, "next_cursor": next_cursor}, ensure_ascii=False).encode('utf-8'))
            return

        # 3) 게임 서버 상태 및 순위표 조회 (/api/game/status)
        if parsed.path == '/api/game/status':
            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.end_headers()
            is_teacher = self.has_session('teacher') or game_access.is_teacher(self)
            with message_lock:
                avail_games = scan_available_games()
                board_items = list(game_state["leaderboard"].values())
                board_items.sort(key=lambda x: x.get("score", 0), reverse=True)
                for rank, item in enumerate(board_items, 1):
                    item["rank"] = rank

                total_score = sum(item.get("score", 0) for item in board_items)
                curriculum_guides = {
                    "fraction_blitz": "[수학 5~6학년군] 분수의 덧셈과 뺄셈 원리를 이해하고 빠르고 정확하게 계산하기",
                    "word_match": "[국어/다교과 3~4학년군] 교과 핵심 어휘의 의미를 바르게 파악하고 문맥에 맞게 활용하기",
                    "alley8": "[안전한 생활/실과] 우리 동네 교통안전 수칙과 보행자 안전 약속 지키기",
                    "donut": "[어휘/과학] 다양한 물질의 성질과 교과 개념 낱말 짝 맞추기",
                    "pico": "[협력/공동체] 친구들과 역할을 나누어 물리 퍼즐 문제를 함께 해결하기"
                }
                curriculum_guidance = curriculum_guides.get(game_state["active_game_id"], "교과 연계 기초 기능 협동 학습")

                # W29: If public/student and ranks are not explicitly enabled, hide individual rankings
                show_ranks = game_state.get("show_ranks", False) or is_teacher
                public_board = board_items if show_ranks else []

                res = {
                    "server": "online",
                    "ip": LOCAL_IP,
                    "port": PORT,
                    "status": game_state["status"],
                    "active_game_id": game_state["active_game_id"],
                    "available_games": avail_games,
                    "leaderboard": public_board,
                    "curriculum_guidance": curriculum_guidance,
                    "collaborative_goal": {
                        "total_score": total_score,
                        "submissions_count": len(board_items),
                        "show_ranks": show_ranks
                    }
                }
            self.wfile.write(json.dumps(res, ensure_ascii=False).encode('utf-8'))
            return

        # 4) 공개 폴더만 서빙. 정규화 전 경로를 검사하여 .. 탈출을 차단한다.
        clean_path = urllib.parse.unquote(parsed.path)
        if clean_path in ('/game_sdk.js', '/게임_서버/game_sdk.js', '/서버/game_sdk.js'):
            self.serve_public_file(os.path.join(PROJECT_ROOT, '게임_서버', 'game_sdk.js'))
            return
        if clean_path == '/game-gateway.js':
            self.serve_public_file(os.path.join(PROJECT_ROOT, '게임_서버', 'game_gateway.js'))
            return
        mounts = {'/games/': os.path.join(PROJECT_ROOT, '게임_서버', 'games'),
                  '/게임_서버/games/': os.path.join(PROJECT_ROOT, '게임_서버', 'games'),
                  '/vendor/pdfjs/': os.path.join(PROJECT_ROOT, 'cloud', 'site', 'vendor', 'pdfjs'),
                  '/학생용_프로그램/': os.path.join(PROJECT_ROOT, '학생용_프로그램'),
                  '/교사용_프로그램/': os.path.join(PROJECT_ROOT, '교사용_프로그램')}
        for prefix, base in mounts.items():
            if clean_path.startswith(prefix):
                teacher = prefix == '/교사용_프로그램/'
                if teacher and not (self.local_teacher() or self.has_session('teacher') or
                                    (clean_path.rsplit('/', 1)[-1] in {'game-hub.html', 'game-hub.js', 'game-hub.css', 'inquiry.html', 'inquiry.js', 'inquiry.css'}
                                     and game_access.is_teacher(self))):
                    self.send_error(403, 'Open the teacher dashboard on localhost on the teacher PC.')
                    return
                relative = clean_path[len(prefix):]
                if not relative or relative.endswith('/'):
                    relative += 'index.html'
                if relative == 'essay-app.js' and prefix in {'/학생용_프로그램/', '/교사용_프로그램/'}:
                    self.serve_essay_bundle(teacher)
                    return
                # 교사용 폴더의 서버 소스 및 패키지 파일은 공개하지 않는다.
                if any(part in {'node_modules', 'server.js', 'package.json', 'package-lock.json'} for part in relative.replace('\\', '/').split('/')):
                    self.send_error(403)
                    return
                self.serve_public_file(safe_file(base, relative), teacher)
                return
        self.send_error(404)

    def do_POST(self):
        if essay_api.dispatch(self):
            return
        if inquiry_api.dispatch(self):
            return
        if vote_gateway.relay(self, VOTE_RUNTIME):
            return
        if game_api.dispatch(self, GAME_RUNTIME, append_message, LOCAL_IP, PORT):
            return
        if game_gateway.relay(self, GAME_RUNTIME, lambda key: game_access.authorize(self, GAME_RUNTIME, key)):
            return
        parsed = urllib.parse.urlparse(self.path)
        if not self.same_origin():
            self.json_response(403, {'error': '다른 사이트에서의 요청은 허용하지 않습니다.'})
            return
        try:
            content_length = int(self.headers.get('Content-Length', 0))
            if not 0 <= content_length <= 1024 * 1024:
                self.json_response(413, {'error': '요청 크기가 너무 큽니다.'})
                return
            body = self.rfile.read(content_length).decode('utf-8') if content_length else '{}'
            payload = json.loads(body)
            if not isinstance(payload, dict):
                raise ValueError()
        except (ValueError, UnicodeError):
            self.json_response(400, {'error': '올바른 JSON 객체가 필요합니다.'})
            return

        teacher = self.has_session('teacher') or game_access.is_teacher(self)
        student_user = game_access.actor(self)
        is_essay_student = bool(student_user and student_user.get('role') == 'student')
        if parsed.path != '/api/verify-code':
            student_request = (parsed.path == '/api/game/score' or
                               (parsed.path == '/api/message' and payload.get('type') == 'STUDENT_SUBMIT'))
            if not teacher and not (student_request and (self.has_session('student') or is_essay_student)):
                self.json_response(403, {'error': '이 요청을 실행할 권한이 없습니다.'})
                return

        # 1) 6자리 참여 코드 검증 API
        if parsed.path == '/api/verify-code':
            if 'student_id' in payload and not isinstance(payload['student_id'], str):
                self.json_response(400, {'error': '학생 식별 정보가 잘못되었습니다.'})
                return
            code_input = str(payload.get('code', '')).replace(' ', '').replace('-', '')
            is_valid = (code_input == CLASS_CODE)
            
            if is_valid and 'student_id' in payload:
                connected_students[payload['student_id']] = {
                    "name": payload.get('student_name', '학생'),
                    "time": time.strftime('%H:%M:%S')
                }

            self.send_response(200)
            if is_valid:
                self.set_session('student')
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.end_headers()
            self.wfile.write(json.dumps({
                "valid": is_valid,
                "message": "인증 성공" if is_valid else "코드가 일치하지 않습니다."
            }, ensure_ascii=False).encode('utf-8'))
            return

        # 2) 실시간 메시지 전송 API (학생 제출, 교사 피드백, 교과 변경)
        if parsed.path == '/api/message':
            if payload.get('type') not in {'STUDENT_SUBMIT', 'CHANGE_SUBJECT', 'TEACHER_RESOLVED'}:
                self.json_response(400, {'error': '허용하지 않는 메시지 종류입니다.'})
                return
            if payload.get('type') == 'STUDENT_SUBMIT' and not isinstance(payload.get('report'), dict):
                self.json_response(400, {'error': '학생 제출 내용이 필요합니다.'})
                return
            msg_id = append_message(payload)

            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.end_headers()
            self.wfile.write(json.dumps({"status": "received", "id": msg_id}, ensure_ascii=False).encode('utf-8'))
            return


        # 3) 게임 룸 제어 (/api/game/control)
        if parsed.path == '/api/game/control':
            if not (self.has_session('teacher') or game_access.is_teacher(self)):
                self.json_response(403, {'error': '교사 권한이 필요합니다.'})
                return
            action = payload.get('action')
            if action not in {'start', 'stop', 'reset', 'change_game', 'toggle_ranks'}:
                self.json_response(400, {'error': '잘못된 게임 명령입니다.'})
                return
            if action == 'change_game' and payload.get('game_id') not in {g['id'] for g in scan_available_games()}:
                self.json_response(400, {'error': '존재하지 않는 게임입니다.'})
                return
            with message_lock:
                if action == 'start':
                    game_state["status"] = "RUNNING"
                    game_state["started_at"] = time.time()
                elif action == 'stop':
                    game_state["status"] = "ENDED"
                elif action == 'reset':
                    game_state["status"] = "IDLE"
                    game_state["leaderboard"] = {}
                elif action == 'change_game':
                    game_state["active_game_id"] = payload.get('game_id', 'fraction_blitz')
                    game_state["leaderboard"] = {}
                elif action == 'toggle_ranks':
                    game_state["show_ranks"] = payload.get('show_ranks', not game_state.get('show_ranks', False))

                # 학급 큐로도 게임 룸 상태 전파
                event_payload = {
                    "type": "CLASSROOM_GAME_UPDATE",
                    "action": action,
                    "game_id": game_state["active_game_id"],
                    "status": game_state["status"],
                    "server_ts": time.time()
                }
                append_message(event_payload)

            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.end_headers()
            self.wfile.write(json.dumps({"success": True, "state": game_state["status"]}, ensure_ascii=False).encode('utf-8'))
            return

        # 4) 게임 점수 제출 (/api/game/score)
        if parsed.path == '/api/game/score':
            user = game_access.actor(self)
            has_student_session = self.has_session('student')
            if not user and not has_student_session:
                self.json_response(403, {'error': '학생 로그인이 필요합니다.'})
                return

            try:
                score = int(payload.get('score', 0))
            except (TypeError, ValueError, OverflowError):
                self.json_response(400, {'error': '점수는 정수여야 합니다.'})
                return

            if user:
                if user.get('role') != 'student':
                    self.json_response(403, {'error': '학생만 게임 점수를 제출할 수 있습니다.'})
                    return
                st_id = user['id']
                st_name = user['name']
                # Determine student's active class_id
                target_class_id = None
                with essay_api.store().read_connection() as db:
                    membership = db.execute(
                        "SELECT class_id FROM class_members WHERE student_id=? AND status='active' LIMIT 1",
                        (st_id,)
                    ).fetchone()
                    if membership:
                        target_class_id = membership['class_id']
                if not target_class_id:
                    self.json_response(403, {'error': '참여 중인 학급이 없습니다.'})
                    return
            else:
                candidate_id = payload.get('student_id')
                if not candidate_id or not isinstance(candidate_id, str) or candidate_id not in connected_students:
                    self.json_response(400, {'error': '인증되지 않은 학생 식별 정보입니다.'})
                    return
                st_id = candidate_id
                st_name = connected_students[st_id].get('name', '학생')
                target_class_id = None

            details = payload.get('details', {})

            with message_lock:
                game_state["leaderboard"][st_id] = {
                    "student_id": st_id,
                    "student_name": st_name,
                    "score": score,
                    "details": details,
                    "updated_at": time.strftime('%H:%M:%S')
                }
                event_payload = {
                    "type": "GAME_SCORE_SUBMIT",
                    "student_id": st_id,
                    "student_name": st_name,
                    "score": score,
                    "details": details,
                    "server_ts": time.time()
                }
                append_message(event_payload)

            # Log to verified server game activity logs (W30) for authenticated essay students
            if user and target_class_id:
                essay_api.store().log_game_event(st_id, {
                    'game_id': game_state['active_game_id'],
                    'class_id': target_class_id,
                    'student_id': st_id,
                    'event_type': 'score_submit',
                    'details': {'score': score, 'details': details},
                    'sequence': int(time.time() * 1000) % 2147483647
                })

            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.end_headers()
            self.wfile.write(json.dumps({"status": "recorded", "score": score}, ensure_ascii=False).encode('utf-8'))
            return

        self.send_response(404)
        self.end_headers()

def cleanup_subprocesses():
    GAME_RUNTIME.close()
    try:
        VOTE_RUNTIME.stop()
    except Exception:
        pass

atexit.register(cleanup_subprocesses)

def start_game_background(key):
    try:
        result = GAME_RUNTIME.start(key, GAME_RUNTIME.states[key]['scope'])
        print(f"  [{result['title']}] 준비 확인 완료 (Port {result['port']})")
    except RuntimeErrorResponse as error:
        print(f"  [{key}] 자동 실행 보류: {error}")

def start_alley8_background():
    start_game_background('alley8')

def start_donut_background():
    start_game_background('donut')

def start_pico_background():
    start_game_background('pico')

def open_teacher_tab():
    time.sleep(1.2)
    teacher_url = f"{classroom_tls.protocol()}://localhost:{PORT}/교사용_프로그램/"
    print(f"\n[교사용 대시보드 브라우저 자동 실행]")
    print(f"  접속 주소: {teacher_url}")
    webbrowser.open(teacher_url)

def main():
    tls_context=classroom_tls.server_context()
    if tls_context:os.environ['ESSAY_HTTPS']='1'
    scheme = classroom_tls.protocol()
    print("=" * 72)
    print("  🎓 [Antigravity 통합 시스템] AI 학급 진단 & 멀티 게임 원클릭 서버")
    print("=" * 72)
    print(f"  [1] 학급 교사용 대시보드 : {scheme}://localhost:{PORT}/교사용_프로그램/")
    print(f"  [2] 학생 태블릿 접속 주소: {scheme}://{LOCAL_IP}:{PORT}/학생용_프로그램/?code={CLASS_CODE}")
    print(f"  [3] 6자리 수업 입장 코드 : [ {CLASS_CODE[:3]}-{CLASS_CODE[3:]} ] ({CLASS_CODE})")
    print(f"  [4] 8번 골목 3D 게임 서버: http://{LOCAL_IP}:8080 (자동 연동)")
    print(f"  [5] 도넛 카운티 퀴즈 배틀: http://{LOCAL_IP}:3000 (자동 연동)")
    print(f"  [6] 피코 파크 협동 액션 : http://{LOCAL_IP}:5000 (자동 연동)")
    print(f"  [7] 교과 학습 게임존 허브 : 분수 블리츠, 어휘 매칭, 8번 골목 3D, 도넛 카운티, 피코 파크 통합 탑재")
    print(f"  [8] 익명 투표·확률 룰렛 : {scheme}://localhost:{PORT}/vote/ (학생: {scheme}://{LOCAL_IP}:{PORT}/student)")
    print("=" * 72)
    print("  * 선생님 컴퓨터와 같은 Wi-Fi에 연결된 학생 태블릿에서")
    print("    QR코드를 스캔하거나 위 주소로 접속하면 즉시 실시간 동기화됩니다.")
    print("  * 교사용 화면 브라우저가 잠시 후 자동으로 열립니다...")
    print("  * (종료하려면 이 콘솔 창을 닫거나 Ctrl+C를 누르세요)")
    print("=" * 72)

    try:
        socketserver.TCPServer.allow_reuse_address = True
        with ClassroomHTTPServer(("", PORT), ClassroomHTTPHandler) as httpd:
            start_alley8_background()
            start_donut_background()
            start_pico_background()
            threading.Thread(target=VOTE_RUNTIME.ensure_running, daemon=True).start()
            if os.environ.get('CLASSROOM_NO_BROWSER')!='1':
                threading.Thread(target=open_teacher_tab, daemon=True).start()
            if tls_context:httpd.socket=tls_context.wrap_socket(httpd.socket,server_side=True)
            httpd.serve_forever()
    except (KeyboardInterrupt, SystemExit):
        print("\n[시스템 종료] 모든 통합 서버를 안전하게 종료합니다...")
    except OSError as e:
        if getattr(e, 'winerror', None) == 10048 or getattr(e, 'errno', None) == 10048 or "address already in use" in str(e).lower():
            print(f"\n[안내] 8000번 포트 서버가 이미 작동 중입니다. 교사용 브라우저를 엽니다...")
            open_teacher_tab()
        else:
            raise
    finally:
        cleanup_subprocesses()

if __name__ == '__main__':
    main()
