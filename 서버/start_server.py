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

try:
    if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

# 1. 서버 파일 위치 및 프로젝트 루트 경로 정의
SERVER_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SERVER_DIR)

# 2. HTTP 서버의 작업 디렉터리를 프로젝트 루트로 설정하여 정적 파일(교사용, 학생용, 게임 등)을 원활히 서빙
os.chdir(PROJECT_ROOT)

PORT = 8000
CLASS_CODE = "591382"  # 6자리 학급 참여 기본 코드
alley8_proc = None     # 8번 골목 백그라운드 프로세스 (Node.js Port 8080)
donut_proc = None      # 스마트 도넛 카운티 백그라운드 프로세스 (Node.js Port 3000)
pico_proc = None       # 피코 파크 (에듀 파크) 백그라운드 프로세스 (Node.js Port 5000)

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

LOCAL_IP = get_local_ip()

# 4. 실시간 학급 메시지 큐 (메모리 버스)
message_history = []
message_lock = threading.Lock()
connected_students = {}  # { student_id: { name: ..., last_seen: ... } }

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
            "path": "/학생용_프로그램/alley8/index.html",
            "is_alley8": True
        })

    # 스마트 도넛 카운티 (2.5D 물리 퀴즈 배틀) 추가
    donut_path = os.path.join(PROJECT_ROOT, '학생용_프로그램', 'donut', 'index.html')
    if os.path.exists(donut_path):
        games_list.append({
            "id": "donut",
            "title": "🍩 스마트 도넛 카운티 (2.5D 물리 흡수 퀴즈 배틀)",
            "path": f"http://{LOCAL_IP}:3000/student.html",
            "is_donut": True
        })

    # 피코 파크 (에듀 파크: 2D 교과 연계 협동 퍼즐 액션) 추가
    pico_path = os.path.join(PROJECT_ROOT, '학생용_프로그램', 'pico', 'index.html')
    if os.path.exists(pico_path):
        games_list.append({
            "id": "pico",
            "title": "🐾 에듀 파크 (2D 교과 연계 협동 퍼즐 액션)",
            "path": f"http://{LOCAL_IP}:5000/student.html",
            "is_pico": True
        })
    return games_list

class ClassroomHTTPHandler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        # 실시간 통신 및 캐시 방지
        self.send_header('Cache-Control', 'no-store, no-cache, must-revalidate')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        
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
                "status": "online",
                "ip": LOCAL_IP,
                "port": PORT,
                "class_code": CLASS_CODE,
                "teacher_url": f"http://localhost:{PORT}/교사용_프로그램/",
                "student_url": f"http://{LOCAL_IP}:{PORT}/학생용_프로그램/?code={CLASS_CODE}",
                "student_direct_url": f"http://{LOCAL_IP}:{PORT}/학생용_프로그램/",
                "connected_count": len(connected_students)
            }
            self.wfile.write(json.dumps(data, ensure_ascii=False).encode('utf-8'))
            return

        # 2) 실시간 메시지 폴링 API (/api/poll?since=0)
        if parsed.path == '/api/poll':
            query = urllib.parse.parse_qs(parsed.query)
            since_id = int(query.get('since', [0])[0])
            
            with message_lock:
                new_msgs = [m for m in message_history if m['id'] > since_id]

            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.end_headers()
            self.wfile.write(json.dumps({"messages": new_msgs}, ensure_ascii=False).encode('utf-8'))
            return

        # 3) 게임 서버 상태 및 순위표 조회 (/api/game/status)
        if parsed.path == '/api/game/status':
            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.end_headers()
            with message_lock:
                avail_games = scan_available_games()
                board_items = list(game_state["leaderboard"].values())
                board_items.sort(key=lambda x: x.get("score", 0), reverse=True)
                for rank, item in enumerate(board_items, 1):
                    item["rank"] = rank
                res = {
                    "server": "online",
                    "ip": LOCAL_IP,
                    "port": PORT,
                    "status": game_state["status"],
                    "active_game_id": game_state["active_game_id"],
                    "available_games": avail_games,
                    "leaderboard": board_items
                }
            self.wfile.write(json.dumps(res, ensure_ascii=False).encode('utf-8'))
            return

        # 3-1) 8번 골목 서버 상태 조회 API (/api/alley8/status)
        if parsed.path == '/api/alley8/status':
            is_running = False
            room_code = None
            try:
                s = socket.socket()
                s.settimeout(0.4)
                s.connect(('127.0.0.1', 8080))
                s.close()
                is_running = True
                try:
                    req = urllib.request.urlopen('http://127.0.0.1:8080/api/status', timeout=0.6)
                    st = json.loads(req.read().decode('utf-8'))
                    room_code = st.get('roomCode')
                except Exception:
                    pass
            except Exception:
                is_running = False

            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.end_headers()
            self.wfile.write(json.dumps({
                "running": is_running,
                "port": 8080,
                "ip": LOCAL_IP,
                "roomCode": room_code,
                "teacherUrl": f"http://{LOCAL_IP}:8080/teacher/",
                "studentUrl": f"http://{LOCAL_IP}:8080/student/"
            }, ensure_ascii=False).encode('utf-8'))
            return

        # 3-2) 스마트 도넛 카운티 서버 상태 조회 API (/api/donut/status)
        if parsed.path == '/api/donut/status':
            is_running = False
            try:
                s = socket.socket()
                s.settimeout(0.4)
                s.connect(('127.0.0.1', 3000))
                s.close()
                is_running = True
            except Exception:
                is_running = False

            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.end_headers()
            self.wfile.write(json.dumps({
                "running": is_running,
                "port": 3000,
                "ip": LOCAL_IP,
                "teacherUrl": f"http://{LOCAL_IP}:3000/teacher.html",
                "studentUrl": f"http://{LOCAL_IP}:3000/student.html"
            }, ensure_ascii=False).encode('utf-8'))
            return

        # 3-3) 피코 파크 (에듀 파크) 서버 상태 조회 API (/api/pico/status)
        if parsed.path == '/api/pico/status':
            is_running = False
            try:
                s = socket.socket()
                s.settimeout(0.4)
                s.connect(('127.0.0.1', 5000))
                s.close()
                is_running = True
            except Exception:
                is_running = False

            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.end_headers()
            self.wfile.write(json.dumps({
                "running": is_running,
                "port": 5000,
                "ip": LOCAL_IP,
                "teacherUrl": f"http://{LOCAL_IP}:5000/dashboard",
                "studioUrl": f"http://{LOCAL_IP}:5000/studio",
                "studentUrl": f"http://{LOCAL_IP}:5000/student.html"
            }, ensure_ascii=False).encode('utf-8'))
            return

        # 4) 게임 정적 파일 및 SDK 라우팅 지원 (/games/..., /game_sdk.js)
        clean_path = urllib.parse.unquote(parsed.path)
        if clean_path.startswith('/games/') or clean_path.startswith('/게임_서버/games/') or clean_path.endswith('game_sdk.js'):
            if clean_path.startswith('/games/'):
                rel = clean_path.lstrip('/')
                game_file = os.path.join(PROJECT_ROOT, '게임_서버', rel)
            elif clean_path.endswith('game_sdk.js'):
                game_file = os.path.join(PROJECT_ROOT, '게임_서버', 'game_sdk.js')
            else:
                rel = clean_path.lstrip('/')
                game_file = os.path.join(PROJECT_ROOT, rel)

            if os.path.isfile(game_file):
                self.send_response(200)
                if game_file.endswith('.html'):
                    self.send_header('Content-Type', 'text/html; charset=utf-8')
                elif game_file.endswith('.js'):
                    self.send_header('Content-Type', 'application/javascript; charset=utf-8')
                elif game_file.endswith('.css'):
                    self.send_header('Content-Type', 'text/css; charset=utf-8')
                self.end_headers()
                with open(game_file, 'rb') as f:
                    self.wfile.write(f.read())
                return

        # 5) 일반 정적 파일 서빙 (프로젝트 루트 기준)
        super().do_GET()

    def do_POST(self):
        global alley8_proc
        parsed = urllib.parse.urlparse(self.path)
        content_length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_length).decode('utf-8') if content_length > 0 else '{}'

        try:
            payload = json.loads(body)
        except Exception:
            payload = {}

        # 1) 6자리 참여 코드 검증 API
        if parsed.path == '/api/verify-code':
            code_input = str(payload.get('code', '')).replace(' ', '').replace('-', '')
            is_valid = (code_input == CLASS_CODE)
            
            if is_valid and 'student_id' in payload:
                connected_students[payload['student_id']] = {
                    "name": payload.get('student_name', '학생'),
                    "time": time.strftime('%H:%M:%S')
                }

            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.end_headers()
            self.wfile.write(json.dumps({
                "valid": is_valid,
                "class_code": CLASS_CODE,
                "message": "인증 성공" if is_valid else "코드가 일치하지 않습니다."
            }, ensure_ascii=False).encode('utf-8'))
            return

        # 2) 실시간 메시지 전송 API (학생 제출, 교사 피드백, 교과 변경)
        if parsed.path == '/api/message':
            with message_lock:
                msg_id = len(message_history) + 1
                payload['id'] = msg_id
                payload['server_ts'] = time.time()
                message_history.append(payload)
                # 최대 300개 기록 유지
                if len(message_history) > 300:
                    message_history.pop(0)

            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.end_headers()
            self.wfile.write(json.dumps({"status": "received", "id": msg_id}, ensure_ascii=False).encode('utf-8'))
            return

        # 3) 게임 룸 제어 (/api/game/control)
        if parsed.path == '/api/game/control':
            action = payload.get('action')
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

                # 학급 큐로도 게임 룸 상태 전파
                event_payload = {
                    "id": len(message_history) + 1,
                    "type": "CLASSROOM_GAME_UPDATE",
                    "action": action,
                    "game_id": game_state["active_game_id"],
                    "status": game_state["status"],
                    "server_ts": time.time()
                }
                message_history.append(event_payload)

            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.end_headers()
            self.wfile.write(json.dumps({"success": True, "state": game_state["status"]}, ensure_ascii=False).encode('utf-8'))
            return

        # 4) 게임 점수 제출 (/api/game/score)
        if parsed.path == '/api/game/score':
            st_id = payload.get('student_id', 'STD-UNKNOWN')
            st_name = payload.get('student_name', '학생')
            score = int(payload.get('score', 0))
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
                    "id": len(message_history) + 1,
                    "type": "GAME_SCORE_SUBMIT",
                    "student_id": st_id,
                    "student_name": st_name,
                    "score": score,
                    "details": details,
                    "server_ts": time.time()
                }
                message_history.append(event_payload)

            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.end_headers()
            self.wfile.write(json.dumps({"status": "recorded", "score": score}, ensure_ascii=False).encode('utf-8'))
            return

        # 5) 8번 골목 서버 시작 API (/api/alley8/start)
        if parsed.path == '/api/alley8/start':
            already_running = False
            try:
                s = socket.socket()
                s.settimeout(0.4)
                s.connect(('127.0.0.1', 8080))
                s.close()
                already_running = True
            except Exception:
                already_running = False

            if not already_running:
                server_js = os.path.join(PROJECT_ROOT, '교사용_프로그램', 'alley8', 'server.js')
                cwd = os.path.join(PROJECT_ROOT, '교사용_프로그램', 'alley8')
                try:
                    alley8_proc = subprocess.Popen(['node', server_js], cwd=cwd)
                    time.sleep(0.8)
                except Exception as e:
                    self.send_response(500)
                    self.send_header('Content-Type', 'application/json; charset=utf-8')
                    self.end_headers()
                    self.wfile.write(json.dumps({"success": False, "error": str(e)}, ensure_ascii=False).encode('utf-8'))
                    return

            # 학생들에게 8번 골목 시작 알림 브로드캐스트
            with message_lock:
                event_payload = {
                    "id": len(message_history) + 1,
                    "type": "CLASSROOM_GAME_UPDATE",
                    "action": "alley8_started",
                    "server_ts": time.time()
                }
                message_history.append(event_payload)

            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.end_headers()
            self.wfile.write(json.dumps({"success": True, "running": True, "port": 8080}, ensure_ascii=False).encode('utf-8'))
            return

        # 6) 8번 골목 서버 종료 API (/api/alley8/stop)
        if parsed.path == '/api/alley8/stop':
            if alley8_proc:
                try:
                    alley8_proc.terminate()
                except Exception:
                    pass
                alley8_proc = None

            with message_lock:
                event_payload = {
                    "id": len(message_history) + 1,
                    "type": "CLASSROOM_GAME_UPDATE",
                    "action": "alley8_stopped",
                    "server_ts": time.time()
                }
                message_history.append(event_payload)

            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.end_headers()
            self.wfile.write(json.dumps({"success": True, "running": False}, ensure_ascii=False).encode('utf-8'))
            return

        # 7) 스마트 도넛 카운티 서버 시작 API (/api/donut/start)
        if parsed.path == '/api/donut/start':
            already_running = False
            try:
                s = socket.socket()
                s.settimeout(0.4)
                s.connect(('127.0.0.1', 3000))
                s.close()
                already_running = True
            except Exception:
                already_running = False

            if not already_running:
                server_js = os.path.join(PROJECT_ROOT, '교사용_프로그램', 'donut', 'server.js')
                cwd = os.path.join(PROJECT_ROOT, '교사용_프로그램', 'donut')
                try:
                    donut_proc = subprocess.Popen(['node', server_js], cwd=cwd)
                    time.sleep(0.8)
                except Exception as e:
                    self.send_response(500)
                    self.send_header('Content-Type', 'application/json; charset=utf-8')
                    self.end_headers()
                    self.wfile.write(json.dumps({"success": False, "error": str(e)}, ensure_ascii=False).encode('utf-8'))
                    return

            with message_lock:
                event_payload = {
                    "id": len(message_history) + 1,
                    "type": "CLASSROOM_GAME_UPDATE",
                    "action": "donut_started",
                    "server_ts": time.time()
                }
                message_history.append(event_payload)

            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.end_headers()
            self.wfile.write(json.dumps({"success": True, "running": True, "port": 3000}, ensure_ascii=False).encode('utf-8'))
            return

        # 8) 스마트 도넛 카운티 서버 종료 API (/api/donut/stop)
        if parsed.path == '/api/donut/stop':
            if donut_proc:
                try:
                    donut_proc.terminate()
                except Exception:
                    pass
                donut_proc = None

            with message_lock:
                event_payload = {
                    "id": len(message_history) + 1,
                    "type": "CLASSROOM_GAME_UPDATE",
                    "action": "donut_stopped",
                    "server_ts": time.time()
                }
                message_history.append(event_payload)

            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.end_headers()
            self.wfile.write(json.dumps({"success": True, "running": False}, ensure_ascii=False).encode('utf-8'))
            return

        # 9) 피코 파크 (에듀 파크) 서버 시작 API (/api/pico/start)
        if parsed.path == '/api/pico/start':
            already_running = False
            try:
                s = socket.socket()
                s.settimeout(0.4)
                s.connect(('127.0.0.1', 5000))
                s.close()
                already_running = True
            except Exception:
                already_running = False

            if not already_running:
                server_js = os.path.join(PROJECT_ROOT, '교사용_프로그램', 'pico', 'server.js')
                cwd = os.path.join(PROJECT_ROOT, '교사용_프로그램', 'pico')
                try:
                    pico_proc = subprocess.Popen(['node', server_js], cwd=cwd)
                    time.sleep(0.8)
                except Exception as e:
                    self.send_response(500)
                    self.send_header('Content-Type', 'application/json; charset=utf-8')
                    self.end_headers()
                    self.wfile.write(json.dumps({"success": False, "error": str(e)}).encode('utf-8'))
                    return

            with message_lock:
                event_payload = {
                    "id": len(message_history) + 1,
                    "type": "CLASSROOM_GAME_UPDATE",
                    "action": "pico_started",
                    "server_ts": time.time()
                }
                message_history.append(event_payload)

            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.end_headers()
            self.wfile.write(json.dumps({"success": True, "port": 5000}).encode('utf-8'))
            return

        # 10) 피코 파크 (에듀 파크) 서버 종료 API (/api/pico/stop)
        if parsed.path == '/api/pico/stop':
            if pico_proc:
                try:
                    pico_proc.terminate()
                except Exception:
                    pass
                pico_proc = None

            with message_lock:
                event_payload = {
                    "id": len(message_history) + 1,
                    "type": "CLASSROOM_GAME_UPDATE",
                    "action": "pico_stopped",
                    "server_ts": time.time()
                }
                message_history.append(event_payload)

            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.end_headers()
            self.wfile.write(json.dumps({"success": True, "running": False}, ensure_ascii=False).encode('utf-8'))
            return

        self.send_response(404)
        self.end_headers()

def cleanup_subprocesses():
    global alley8_proc, donut_proc, pico_proc
    if alley8_proc:
        try:
            alley8_proc.terminate()
            alley8_proc.wait(timeout=1.0)
        except Exception:
            pass
        alley8_proc = None

    if donut_proc:
        try:
            donut_proc.terminate()
            donut_proc.wait(timeout=1.0)
        except Exception:
            pass
        donut_proc = None

    if pico_proc:
        try:
            pico_proc.terminate()
            pico_proc.wait(timeout=1.0)
        except Exception:
            pass
        pico_proc = None

atexit.register(cleanup_subprocesses)

def start_alley8_background():
    global alley8_proc
    # 포트 8080이 이미 활성화되어 있는지 확인
    try:
        s = socket.socket()
        s.settimeout(0.3)
        s.connect(('127.0.0.1', 8080))
        s.close()
        print("  [8번 골목 3D 서버] 포트 8080 이미 실행 중 (연결됨)")
        return
    except Exception:
        pass

    server_js = os.path.join(PROJECT_ROOT, '교사용_프로그램', 'alley8', 'server.js')
    cwd = os.path.join(PROJECT_ROOT, '교사용_프로그램', 'alley8')
    if os.path.exists(server_js):
        try:
            alley8_proc = subprocess.Popen(['node', server_js], cwd=cwd)
            print("  [8번 골목 3D 서버] 백그라운드 가동 완료 (Port 8080)")
        except Exception as e:
            print(f"  [8번 골목 3D 서버] Node.js 실행 확인 필요: {e}")

def start_donut_background():
    global donut_proc
    # 포트 3000이 이미 활성화되어 있는지 확인
    try:
        s = socket.socket()
        s.settimeout(0.3)
        s.connect(('127.0.0.1', 3000))
        s.close()
        print("  [도넛 카운티 서버] 포트 3000 이미 실행 중 (연결됨)")
        return
    except Exception:
        pass

    server_js = os.path.join(PROJECT_ROOT, '교사용_프로그램', 'donut', 'server.js')
    cwd = os.path.join(PROJECT_ROOT, '교사용_프로그램', 'donut')
    if os.path.exists(server_js):
        try:
            donut_proc = subprocess.Popen(['node', server_js], cwd=cwd)
            print("  [도넛 카운티 서버] 백그라운드 가동 완료 (Port 3000)")
        except Exception as e:
            print(f"  [도넛 카운티 서버] Node.js 실행 확인 필요: {e}")

def start_pico_background():
    global pico_proc
    # 포트 5000이 이미 활성화되어 있는지 확인
    try:
        s = socket.socket()
        s.settimeout(0.3)
        s.connect(('127.0.0.1', 5000))
        s.close()
        print("  [피코 파크 협동 서버] 포트 5000 이미 실행 중 (연결됨)")
        return
    except Exception:
        pass

    server_js = os.path.join(PROJECT_ROOT, '교사용_프로그램', 'pico', 'server.js')
    cwd = os.path.join(PROJECT_ROOT, '교사용_프로그램', 'pico')
    if os.path.exists(server_js):
        try:
            pico_proc = subprocess.Popen(['node', server_js], cwd=cwd)
            print("  [피코 파크 협동 서버] 백그라운드 가동 완료 (Port 5000)")
        except Exception as e:
            print(f"  [피코 파크 협동 서버] Node.js 실행 확인 필요: {e}")

def open_teacher_tab():
    time.sleep(1.2)
    teacher_url = f"http://localhost:{PORT}/교사용_프로그램/"
    print(f"\n[교사용 대시보드 브라우저 자동 실행]")
    print(f"  접속 주소: {teacher_url}")
    webbrowser.open(teacher_url)

def main():
    print("=" * 72)
    print("  🎓 [Antigravity 통합 시스템] AI 학급 진단 & 멀티 게임 원클릭 서버")
    print("=" * 72)
    print(f"  [1] 학급 교사용 대시보드 : http://localhost:{PORT}/교사용_프로그램/")
    print(f"  [2] 학생 태블릿 접속 주소: http://{LOCAL_IP}:{PORT}/학생용_프로그램/?code={CLASS_CODE}")
    print(f"  [3] 6자리 수업 입장 코드 : [ {CLASS_CODE[:3]}-{CLASS_CODE[3:]} ] ({CLASS_CODE})")
    print(f"  [4] 8번 골목 3D 게임 서버: http://{LOCAL_IP}:8080 (자동 연동)")
    print(f"  [5] 도넛 카운티 퀴즈 배틀: http://{LOCAL_IP}:3000 (자동 연동)")
    print(f"  [6] 피코 파크 협동 액션 : http://{LOCAL_IP}:5000 (자동 연동)")
    print(f"  [7] 교과 학습 게임존 허브 : 분수 블리츠, 어휘 매칭, 8번 골목 3D, 도넛 카운티, 피코 파크 통합 탑재")
    print("=" * 72)
    print("  * 선생님 컴퓨터와 같은 Wi-Fi에 연결된 학생 태블릿에서")
    print("    QR코드를 스캔하거나 위 주소로 접속하면 즉시 실시간 동기화됩니다.")
    print("  * 교사용 화면 브라우저가 잠시 후 자동으로 열립니다...")
    print("  * (종료하려면 이 콘솔 창을 닫거나 Ctrl+C를 누르세요)")
    print("=" * 72)

    # 8번 골목 3D WebSocket 서버 자동 동시 구동
    start_alley8_background()

    # 스마트 도넛 카운티 멀티플레이어 서버 자동 동시 구동
    start_donut_background()

    # 피코 파크 (에듀 파크) 멀티플레이어 서버 자동 동시 구동
    start_pico_background()

    # 교사용 대시보드 브라우저 자동 실행
    threading.Thread(target=open_teacher_tab, daemon=True).start()

    try:
        socketserver.TCPServer.allow_reuse_address = True
        with socketserver.TCPServer(("", PORT), ClassroomHTTPHandler) as httpd:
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
