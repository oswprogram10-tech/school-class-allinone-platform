"""Shared helpers for the wiki photo seed: local demo emulator only."""
from http.client import HTTPConnection
from http.cookies import SimpleCookie
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

API_HOST, API_PORT = "127.0.0.1", 5200
ORIGIN = f"http://{API_HOST}:{API_PORT}"
EMULATOR_ENV = {
    "THINKGROW_ENV": "emulator", "GCLOUD_PROJECT": "demo-think-grow", "GOOGLE_CLOUD_PROJECT": "demo-think-grow",
    "FIREBASE_AUTH_EMULATOR_HOST": "127.0.0.1:9099", "FIRESTORE_EMULATOR_HOST": "127.0.0.1:8085",
    "FIREBASE_STORAGE_EMULATOR_HOST": "127.0.0.1:9199",
}


def use_emulator_env():
    for key in ("GOOGLE_APPLICATION_CREDENTIALS", "FIREBASE_TOKEN", "FIREBASE_CONFIG"):
        os.environ.pop(key, None)
    os.environ.update(EMULATOR_ENV)


class ApiError(RuntimeError):
    def __init__(self, path, status, body):
        super().__init__(f"{path}: {status} {str(body)[:300]}")
        self.status, self.body = status, body


class Session:
    """A cookie-carrying JSON client for the local API only."""

    def __init__(self, label=""):
        self.cookie = ""
        self.label = label

    def call(self, path, payload=None, expected=(200, 201)):
        conn = HTTPConnection(API_HOST, API_PORT, timeout=60)
        try:
            headers = {"Origin": ORIGIN, "Content-Type": "application/json"}
            if self.cookie:
                headers["Cookie"] = "__session=" + self.cookie
            conn.request("GET" if payload is None else "POST", path,
                         None if payload is None else json.dumps(payload), headers)
            response = conn.getresponse()
            raw = response.read()
            try:
                data = json.loads(raw) if raw else {}
            except ValueError:
                data = {"raw": raw[:200].decode("utf-8", "replace")}
            if response.status not in expected:
                raise ApiError(path, response.status, data)
            jar = SimpleCookie()
            jar.load(response.getheader("Set-Cookie", "") or "")
            if "__session" in jar and jar["__session"].value:
                self.cookie = jar["__session"].value
            return data
        finally:
            conn.close()

    get = call


def env_db():
    use_emulator_env()
    from cloud.config import Settings
    from cloud.identity import IdentityService
    identity = IdentityService(Settings.load())
    return identity, identity.db


def teacher_session(fixture, key="main"):
    s = Session(key)
    t = fixture["teachers"][key]
    s.call("/api/essay/login", {"login": t["login"], "password": t["password"]})
    return s


def student_session(student):
    s = Session("student")
    s.call("/api/essay/login", {"login": student["login"], "password": student["code"]})
    return s


def reset_emulators():
    """Wipe the demo Firestore and Auth emulators (local ports only)."""
    import urllib.request
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for url in ("http://127.0.0.1:8085/emulator/v1/projects/demo-think-grow/databases/(default)/documents",
                "http://127.0.0.1:9099/emulator/v1/projects/demo-think-grow/accounts"):
        opener.open(urllib.request.Request(url, method="DELETE"), timeout=30).read()
