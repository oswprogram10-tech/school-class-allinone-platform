"""Narrow device-registration service. Other platform APIs are never exposed here."""
import json
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
from .config import Settings
from .identity import IdentityError
from .offline_device_routes import dispatch_offline_device_route
from .service_container import CloudServices


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result: raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def handler_for_offline(settings, services=None):
    services = services or CloudServices(settings)
    class Handler(BaseHTTPRequestHandler):
        server_version = "ThinkGrowOffline"
        sys_version = ""
        def log_message(self, *args): pass
        def send_json(self, status, value, headers=()):
            body = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            self.send_response(status)
            for name, value in {"Content-Type":"application/json; charset=utf-8", "Content-Length":str(len(body)),
                                "Cache-Control":"no-store", "X-Content-Type-Options":"nosniff", "Referrer-Policy":"no-referrer"}.items():
                self.send_header(name, value)
            for name, value in headers:
                self.send_header(name, value)
            self.send_header("Connection", "close"); self.end_headers(); self.close_connection = True
            if self.command != "HEAD": self.wfile.write(body)
        def identity_error(self, error):
            if isinstance(error, IdentityError): self.send_json(error.status, {"error":str(error), "code":error.code})
            else: self.send_json(503, {"error":"기기 등록을 완료하지 못했습니다.", "code":"OFFLINE_UNAVAILABLE"})
        def cookie_value(self):
            cookie = SimpleCookie()
            try: cookie.load(self.headers.get("Cookie", ""))
            except Exception: return ""
            return cookie["__session"].value if "__session" in cookie else ""
        def read_json(self, max_bytes=16384):
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if self.headers.get("Transfer-Encoding") or not 0 < length <= max_bytes:
                    raise ValueError()
                if self.headers.get("Content-Type", "").split(";",1)[0].strip().lower() != "application/json":
                    raise ValueError()
                def bad_constant(value): raise ValueError("non-finite JSON")
                result = json.loads(self.rfile.read(length), object_pairs_hook=unique_object, parse_constant=bad_constant)
                if not isinstance(result, dict): raise ValueError()
                return result
            except (ValueError, UnicodeDecodeError):
                self.send_json(400, {"error":"요청 형식을 확인해 주세요.", "code":"INVALID_REQUEST"});return None
        def dispatch(self):
            path = urlsplit(self.path).path
            if path in {"/health", "/healthz"} and self.command in {"GET", "HEAD"}:
                self.send_json(200, {"status":"ok", "service":"offline-device-registration"});return
            if settings.service_state != "active" and self.command == "POST":
                self.send_json(503, {"error":"기기 등록을 준비 중입니다.", "code":"MAINTENANCE_READ_ONLY"});return
            if dispatch_offline_device_route(self,path,settings=settings,identity_provider=services.identity,
                    guardian_provider=services.guardian_portal,service_provider=services.offline_devices,role_provider=getattr(services,"offline_roles",None)): return
            self.send_json(404, {"error":"요청한 기능을 찾을 수 없습니다.", "code":"NOT_FOUND"})
        do_GET = dispatch
        do_HEAD = dispatch
        do_POST = dispatch
    return Handler


def main():
    settings = Settings.load()
    ThreadingHTTPServer(("0.0.0.0",settings.port),handler_for_offline(settings)).serve_forever()


if __name__ == "__main__": main()
