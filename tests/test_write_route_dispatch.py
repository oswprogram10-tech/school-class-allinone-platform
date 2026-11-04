import json
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from unittest import mock

from cloud import api_server
from cloud.api_server import handler_for
from cloud.config import Settings


class WriteRouteDispatchTests(unittest.TestCase):
    def setUp(self):
        self.calls = {"class_materials": [], "marketplace": []}
        self.patches = [
            mock.patch.object(api_server, "dispatch_class_materials_route",
                              self.fake("class_materials", "/api/class-materials/")),
            mock.patch.object(api_server, "dispatch_marketplace_route",
                              self.fake("marketplace", "/api/marketplace/")),
        ]
        for patch in self.patches:
            patch.start()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(Settings.load({})))
        self.worker = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.worker.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.worker.join(timeout=5)
        for patch in self.patches:
            patch.stop()

    def fake(self, name, prefix):
        def route(handler, path, **kwargs):
            if not path.startswith(prefix):
                return False
            self.calls[name].append((handler.command, path))
            handler.send_json(200, {"routed": name})
            return True
        return route

    def request(self, method, path):
        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            body = b"{}" if method != "GET" else None
            connection.request(method, path, body, {"Content-Type": "application/json"})
            response = connection.getresponse()
            return response.status, json.loads(response.read().decode("utf-8") or "{}")
        finally:
            connection.close()

    def test_class_materials_writes_are_routed(self):
        for method, path in [("POST", "/api/class-materials/converter/create"),
                             ("POST", "/api/class-materials/review"),
                             ("PUT", "/api/class-materials/upload/chunk")]:
            with self.subTest(path=path):
                status, body = self.request(method, path)
                self.assertEqual(status, 200)
                self.assertEqual(body["routed"], "class_materials")
        self.assertEqual(len(self.calls["class_materials"]), 3)
        self.assertEqual(self.calls["marketplace"], [])

    def test_marketplace_writes_are_routed(self):
        for path in ["/api/marketplace/payments/orders", "/api/marketplace/collections",
                     "/api/marketplace/webhooks/portone"]:
            with self.subTest(path=path):
                status, body = self.request("POST", path)
                self.assertEqual(status, 200)
                self.assertEqual(body["routed"], "marketplace")
        self.assertEqual(len(self.calls["marketplace"]), 3)
        self.assertEqual(self.calls["class_materials"], [])

    def test_get_routes_still_work(self):
        status, body = self.request("GET", "/api/class-materials/search")
        self.assertEqual((status, body["routed"]), (200, "class_materials"))
        status, body = self.request("GET", "/api/marketplace/search")
        self.assertEqual((status, body["routed"]), (200, "marketplace"))

    def test_unhandled_write_still_503(self):
        status, body = self.request("POST", "/api/nonexistent-write")
        self.assertEqual(status, 503)
        self.assertEqual(body["code"], "CLOUD_MIGRATION_PENDING")


if __name__ == "__main__":
    unittest.main()
