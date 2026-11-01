"""Loopback-only browser reproduction; no real users, tokens or production writes."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit


class Launch(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        self.rfile.read(int(self.headers.get('Content-Length', '0')))
        data = json.dumps({'origin': self.headers.get('Origin'),
                           'referer': self.headers.get('Referer'),
                           'allowed': self.headers.get('Origin') == source_origin}).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class Source(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        case = urlsplit(self.path).path
        policy = 'strict-origin' if case == '/header-fixed' else 'no-referrer'
        meta = '<meta name="referrer" content="strict-origin">' if case == '/meta-fixed' else ''
        data = (f'<!doctype html><html lang="ko"><head><meta charset="utf-8">{meta}'
                '<title>합성 게임 입장 출처 검사</title></head><body>'
                f'<h1>{case}</h1><form method="POST" action="http://127.0.0.1:{destination.server_port}/launch">'
                '<input type="hidden" name="synthetic" value="no-real-token">'
                '<button type="submit">합성 게임 입장</button></form></body></html>').encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Referrer-Policy', policy)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)


destination = ThreadingHTTPServer(('127.0.0.1', 0), Launch)
source = ThreadingHTTPServer(('127.0.0.1', 0), Source)
source_origin = f'http://127.0.0.1:{source.server_port}'
threading.Thread(target=destination.serve_forever, daemon=True).start()
print(json.dumps({'source': source_origin, 'destination_port': destination.server_port}), flush=True)
try:
    source.serve_forever()
except KeyboardInterrupt:
    pass
finally:
    source.server_close()
    destination.shutdown()
    destination.server_close()
