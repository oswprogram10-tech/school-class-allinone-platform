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

try:
    if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

# 작업 디렉터리를 스크립트 위치로 설정
os.chdir(os.path.dirname(os.path.abspath(__file__)))

GAME_PORT = 8001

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

# 게임 상태 저장소
game_lock = threading.Lock()
game_state = {
    "status": "IDLE",          # IDLE, RUNNING, PAUSED, ENDED
    "active_game_id": "fraction_blitz",
    "started_at": None,
    "leaderboard": {}          # { student_id: { student_name, score, details, updated_at } }
}

def scan_available_games():
    games_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'games')
    games_list = []
    if os.path.exists(games_dir):
        for entry in os.listdir(games_dir):
            full_path = os.path.join(games_dir, entry)
            if os.path.isdir(full_path):
                index_path = os.path.join(full_path, 'index.html')
                if os.path.exists(index_path):
                    # 기본 타이틀 매핑 또는 폴더명 활용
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
    return games_list

class GameHTTPHandler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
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

        # 1) 게임 서버 상태 및 순위표 조회
        if parsed.path == '/api/game/status':
            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.end_headers()

            with game_lock:
                avail_games = scan_available_games()
                # 순위 정렬
                board_items = list(game_state["leaderboard"].values())
                board_items.sort(key=lambda x: x.get("score", 0), reverse=True)
                for rank, item in enumerate(board_items, 1):
                    item["rank"] = rank

                res = {
                    "server": "online",
                    "ip": LOCAL_IP,
                    "port": GAME_PORT,
                    "status": game_state["status"],
                    "active_game_id": game_state["active_game_id"],
                    "available_games": avail_games,
                    "leaderboard": board_items
                }
            self.wfile.write(json.dumps(res, ensure_ascii=False).encode('utf-8'))
            return

        # 2) 정적 파일 서빙 (games/, game_sdk.js 등)
        super().do_GET()

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        content_length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_length).decode('utf-8') if content_length > 0 else '{}'

        try:
            payload = json.loads(body)
        except Exception:
            payload = {}

        # 1) 교사 게임 룸 제어 (/api/game/control)
        if parsed.path == '/api/game/control':
            origin = urllib.parse.urlsplit(self.headers.get('Origin', ''))
            local = self.client_address[0] in {'127.0.0.1', '::1'}
            allowed_origin = not self.headers.get('Origin') or (
                origin.scheme == 'http' and origin.hostname in {'localhost', '127.0.0.1', '::1'}
                and origin.port == GAME_PORT)
            if not local or not allowed_origin:
                self.send_error(403, 'Teacher control is available on the server PC only')
                return
            action = payload.get('action') # 'start', 'stop', 'reset', 'change_game'
            with game_lock:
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

            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.end_headers()
            self.wfile.write(json.dumps({"success": True, "state": game_state["status"]}, ensure_ascii=False).encode('utf-8'))
            return

        # 2) 학생 점수 제출 (/api/game/score)
        if parsed.path == '/api/game/score':
            st_id = payload.get('student_id', 'STD-UNKNOWN')
            st_name = payload.get('student_name', '학생')
            score = int(payload.get('score', 0))
            details = payload.get('details', {})

            with game_lock:
                game_state["leaderboard"][st_id] = {
                    "student_id": st_id,
                    "student_name": st_name,
                    "score": score,
                    "details": details,
                    "updated_at": time.strftime('%H:%M:%S')
                }

            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.end_headers()
            self.wfile.write(json.dumps({"status": "recorded", "score": score}, ensure_ascii=False).encode('utf-8'))
            return

        self.send_response(404)
        self.end_headers()

def main():
    print("=" * 68)
    print("  [Antigravity] 초등 다교과 학습 게임 전용 서버 (Classroom Game Hub)")
    print("=" * 68)
    print(f"  * 게임 서버 IP   : {LOCAL_IP} (포트: {GAME_PORT})")
    print(f"  * 탐색된 게임 목록: {len(scan_available_games())}개")
    for g in scan_available_games():
        print(f"    - {g['title']} ({g['id']})")
    print("=" * 68)
    print("  교사용 프로그램에서 [학습 게임 관제실]을 열면")
    print("  학생들에게 실시간 게임을 전파하고 순위표를 확인할 수 있습니다.")
    print("  (서버를 종료하려면 이 창을 닫으세요)")
    print("=" * 68)

    try:
        socketserver.TCPServer.allow_reuse_address = True
        with socketserver.TCPServer(("", GAME_PORT), GameHTTPHandler) as httpd:
            httpd.serve_forever()
    except OSError as e:
        if getattr(e, 'winerror', None) == 10048 or getattr(e, 'errno', None) == 10048 or "address already in use" in str(e).lower():
            print(f"\n[안내] {GAME_PORT}번 포트 게임 서버가 이미 작동 중입니다.")
        else:
            raise

if __name__ == '__main__':
    main()
