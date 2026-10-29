"""Serve the real cloud API against local demo emulators for browser E2E checks.

Uses only the demo-think-grow emulators, loopback networking, and synthetic
accounts created by the calling test. No production project or credential is
read. The port is chosen by the OS and announced on stdout.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cloud.api_server import ThreadingHTTPServer, handler_for  # noqa: E402
from cloud.config import Settings  # noqa: E402


def main():
    if sys.stdout and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    settings = Settings.load()
    if settings.mode != "emulator" or not settings.project_id.startswith("demo-"):
        raise SystemExit("refusing a non-demo project")
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(settings))
    print("READY %d" % server.server_port, flush=True)
    try:
        server.serve_forever()
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
