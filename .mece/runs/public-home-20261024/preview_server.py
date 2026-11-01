"""Local static preview of dist/firebase/hosting for the public home page.

Synthetic-only verification server; no real data, no network exposure.
"""
import http.server
import socketserver
import sys

DIRECTORY = r"C:\Users\oswtv\Documents\Codex\thinkgrow-platform-integration\dist\firebase\hosting"
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8797


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=DIRECTORY, **kwargs)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, fmt, *args):
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True


if __name__ == "__main__":
    with Server(("127.0.0.1", PORT), Handler) as httpd:
        print("serving on http://127.0.0.1:%d" % PORT, flush=True)
        httpd.serve_forever()
