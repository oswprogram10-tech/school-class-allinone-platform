"""One-off synthetic local server: built Hosting files + real MarketplaceService over
the mock Firestore fixture. Serves 127.0.0.1 only; no production data or network."""
import io
import json
import sys
import zipfile
import hashlib
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from cloud.game_service import GameService, GAME_USAGE_DAILY
from cloud.learning_extensions import LearningExtensionsService
from cloud.marketplace import MarketplaceService, shared_game_storage_prefix
from test_firebase_learning_extensions import (
    MockFirestore, MockIdentityService, MockAssessmentService, MockMaterialsService,
)

TEACHER_A = {"id": "t_cloud_1", "role": "teacher", "name": "합성 교사 A"}
TEACHER_B = {"id": "t_cloud_2", "role": "teacher", "name": "합성 교사 B"}
NOW = datetime.now(timezone.utc)
HOSTING = ROOT / "dist" / "firebase" / "hosting"
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css",
         ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon"}


def package_json(title, index):
    problem = {"title": title, "subject": "과학", "unit": "물질의 상태 변화", "grade_band": "5학년",
               "grade": "5학년", "char_limit": None, "model_answer": "증발 때문입니다.",
               "body": f"{title} — 관찰 사실을 근거로 설명하세요.", "hint": "", "show_hint": False,
               "evaluation_mode": "score", "question_type": "essay", "question_config": {}}
    package = {"format": "think-grow-package/v1", "exported_at": "2026-10-24T00:00:00+00:00",
               "problem": problem, "rubrics": [], "learning_spec": None}
    package["manifest"] = {"sha256": hashlib.sha256(json.dumps(package, sort_keys=True,
        ensure_ascii=False, separators=(',', ':')).encode()).hexdigest(), "schema_version": 7}
    return package


def build_fixture():
    db = MockFirestore()
    identity = MockIdentityService(db)
    assessment = MockAssessmentService(identity)
    materials = MockMaterialsService(db)
    learning = LearningExtensionsService(identity, assessment, materials, None, None)
    games = GameService(identity)
    games.blobs = {}
    for doc_id, uid in (("t_cloud_1", "uid_t_1"), ("t_cloud_2", "uid_t_2")):
        db.collection("teachers").document(doc_id).set(
            {"id": doc_id, "uid": uid, "email": doc_id + "@school.example", "active": True})
    for index in range(1, 121):
        share_id = f"prob{index:04d}{'0' * 22}"
        package = package_json(f"상태 변화 관찰 {index}", index)
        published_at = NOW - timedelta(minutes=index)
        record = {"id": share_id, "owner_id": TEACHER_A["id"], "source_problem_id": None,
                  "problem_count": 1 if index % 3 else 4,
                  "version": "v" + package["manifest"]["sha256"][:12], "status": "published",
                  "title": f"상태 변화 관찰 {index}",
                  "description": f"상태 변화 단원 관찰 문항 {index}번입니다.",
                  "subject": "과학", "unit": "물질의 상태 변화", "grade_band": "5학년",
                  "package": package, "content_sha256": package["manifest"]["sha256"],
                  "published_at": published_at, "updated_at": published_at}
        db.collection("problemShares").document(share_id).set(record)
    for index in range(1, 6):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("index.html", f"<html>게임 {index}</html>")
            archive.writestr("main.js", "console.log(1);")
        package_bytes = buffer.getvalue()
        package_hash = hashlib.sha256(package_bytes).hexdigest()
        share_id = hashlib.sha256(f"game{index}".encode()).hexdigest()[:32]
        submission_id = "sub" + share_id[:29]
        published_at = NOW - timedelta(minutes=200 + index)
        record = {"id": share_id, "owner_id": TEACHER_A["id"], "source_module_id": f"mod-{index}",
                  "status": "published", "title": f"자작 게임 {index}",
                  "description": f"곱셈 연습 게임 {index}번입니다.", "category": "수학 게임",
                  "subject": "수학", "grade_band": "4학년", "tags": ["곱셈"],
                  "version": f"1.0.{index}", "package_hash": package_hash,
                  "package_bytes": len(package_bytes), "unpacked_bytes": 0, "file_count": 2,
                  "content_hash": package_hash, "submission_package_hash": package_hash,
                  "submission_content_hash": package_hash,
                  "entry_file": "index.html", "signature_status": "not_present",
                  "source_type": "approved_submission", "source_submission_id": submission_id,
                  "manifest": {"name": f"자작 게임 {index}", "runtime": {"type": "static"}},
                  "files": [{"path": "index.html", "size": 12}, {"path": "main.js", "size": 8}],
                  "published_at": published_at, "updated_at": published_at, "withdrawn_at": None}
        db.collection("gameShares").document(share_id).set(record)
        db.collection("gameSubmissions").document(submission_id).set({
            "id": submission_id, "status": "approved", "package_hash": package_hash,
            "content_hash": package_hash, "source_module_id": record["source_module_id"],
            "version": record["version"], "entry_file": "index.html", "archive_generation": 1,
            "reviewer_uid": "uid_t_2", "reviewed_at": NOW.isoformat(), "approved_at": NOW.isoformat(),
            "approval": {"submission_id": submission_id, "package_hash": package_hash,
                         "content_hash": package_hash, "source_module_id": record["source_module_id"],
                         "version": record["version"], "entry_file": "index.html",
                         "archive_generation": 1, "reviewer_uid": "uid_t_2",
                         "approved_at": NOW.isoformat()}})
        games.blobs[shared_game_storage_prefix(share_id, package_hash) + "__package.zip"] = package_bytes
    # A withdrawn share owned by teacher B exercises the "내 자료" history view.
    withdrawn_package = package_json("철회된 관찰 문항", 999)
    db.collection("problemShares").document("prob withdrawn 0000000000000000").set({
        "id": "prob withdrawn 0000000000000000", "owner_id": TEACHER_B["id"],
        "problem_count": 1, "version": "v-withdrawn", "status": "withdrawn",
        "title": "철회된 관찰 문항", "subject": "과학",
        "package": withdrawn_package, "content_sha256": withdrawn_package["manifest"]["sha256"],
        "published_at": NOW - timedelta(minutes=500), "updated_at": NOW - timedelta(minutes=10)})
    # The mock Firestore has no google transaction driver; mirror the real reserve
    # logic (read-modify-write with the same daily limit semantics) for the preview.
    import hashlib as _hashlib
    from datetime import datetime as _dt, timezone as _tz
    def _record_download(owner_id, byte_count):
        today = _dt.now(_tz.utc).date().isoformat()
        usage_id = _hashlib.sha256(f"{owner_id}:{today}".encode()).hexdigest()
        ref = db.collection(GAME_USAGE_DAILY).document(usage_id)
        snap = ref.get()
        used = (snap.to_dict() or {}).get("bytes_downloaded", 0) if snap.exists else 0
        merged = (snap.to_dict() or {}) if snap.exists else {}
        merged.update({"owner_id": owner_id, "date": today,
                       "bytes_downloaded": used + byte_count,
                       "request_count": int((snap.to_dict() or {}).get("request_count", 0)) + 1})
        ref.set(merged)
    games._record_game_download = _record_download
    return learning, games, db


class Handler(BaseHTTPRequestHandler):
    learning, games, db = build_fixture()
    market = MarketplaceService(learning, games)

    def log_message(self, *args):
        pass

    def _actor(self):
        # Synthetic fixed teacher session; no real credentials involved.
        return TEACHER_B

    def _static(self, path):
        if path == "/":
            path = "/index.html"
        file = (HOSTING / path.lstrip("/")).resolve()
        if not str(file).startswith(str(HOSTING.resolve())) or not file.is_file():
            self.send_json(404, {"error": "Not found"})
            return
        data = file.read_bytes()
        kind = TYPES.get(file.suffix, "application/octet-stream")
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def send_json(self, status, value):
        data = json.dumps(value, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = unquote(urlsplit(self.path).path)
        if path == "/api/essay/session":
            self.send_json(200, TEACHER_B)
            return
        if path == "/api/essay/my-problem-shares":
            rows = []
            for snap in self.learning.db.collection("problemShares").stream():
                share = snap.to_dict() or {}
                if share.get("owner_id") != self._actor()["id"]:
                    continue
                rows.append({"id": snap.id, "title": share.get("title", ""),
                             "problem_count": share.get("problem_count", 1),
                             "version": share.get("version", "1"),
                             "status": share.get("status", "published"),
                             "published_at": share.get("published_at"),
                             "updated_at": share.get("updated_at")})
            self.send_json(200, rows)
            return
        if path == "/api/marketplace/search":
            result = self.market.search(self._actor(), parse_qs(urlsplit(self.path).query))
            self.send_json(200, result)
            return
        if path == "/api/marketplace/item":
            query = parse_qs(urlsplit(self.path).query)
            try:
                self.send_json(200, self.market.item(self._actor(), query.get("type", [""])[0],
                                                     query.get("id", [""])[0]))
            except Exception as error:
                self.send_json(getattr(error, "status", 500), {"error": str(error)})
            return
        if path == "/api/marketplace/download":
            query = parse_qs(urlsplit(self.path).query)
            try:
                result = self.market.download(self._actor(), query.get("type", [""])[0],
                                              query.get("id", [""])[0], query.get("version", [""])[0])
            except Exception as error:
                self.send_json(getattr(error, "status", 500), {"error": str(error)})
                return
            self.send_response(200)
            self.send_header("Content-Type", result["content_type"])
            self.send_header("Content-Length", str(len(result["data"])))
            from urllib.parse import quote as _hq
            ascii_fallback = result["filename"].encode("ascii", "ignore").decode("ascii") or "download"
            self.send_header("Content-Disposition",
                             f'attachment; filename="{ascii_fallback}"; '
                             f"filename*=UTF-8''{_hq(result['filename'])}")
            self.send_header("X-Content-SHA256", result["sha256"])
            self.end_headers()
            self.wfile.write(result["data"])
            return
        self._static(path)


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", 8902), Handler)
    print("synthetic marketplace server on 8902", flush=True)
    server.serve_forever()
