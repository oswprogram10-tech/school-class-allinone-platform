"""scripts/eduworld_asset_pack.py 시험. 작은 가짜 자료 폴더만 쓴다(127.0.0.1 외 네트워크 없음)."""
import contextlib
import functools
import gzip
import hashlib
import http.server
import io
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import eduworld_asset_pack as pack  # noqa: E402

FIELDS = ["id", "assetId", "name", "libraryGroup", "category", "path"]


def sha(b):
    return hashlib.sha256(b).hexdigest()


def make_assets(root: Path, rows, extra_glbs=None, other_files=None, catalog_extra=None):
    """rows: [(assetId, group, rel, bytes)]. extra_glbs: {rel: bytes}."""
    (root).mkdir(parents=True, exist_ok=True)
    cat_rows = []
    for asset_id, group, rel, data in rows:
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        cat_rows.append(["model:" + asset_id, asset_id, "이름 " + asset_id, group, "prop", "assets/" + rel])
    for rel, data in (extra_glbs or {}).items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    for rel, data in (other_files or {}).items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    cat = {"schemaVersion": 3, "fields": FIELDS, "assetCount": len(cat_rows), "assets": cat_rows}
    cat.update(catalog_extra or {})
    (root / "asset-catalog.json").write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")


def run(*argv):
    """main을 돌리고 (코드, 표준출력, 표준오류)를 돌려준다."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = pack.main(list(argv))
    return code, out.getvalue(), err.getvalue()


def tree(root: Path):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.assets = self.tmp / "assets"
        self.rows = [
            ("a1", "자연물", "library/nature/a1.glb", b"glb-one" * 50),
            ("a2", "자연물", "library/nature/a2.glb", b"glb-two" * 80),
            ("b1", "건물", "buildings/b1.glb", b"glb-building" * 30),
            ("b2", "건물", "buildings/b1-copy.glb", b"glb-building" * 30),  # a b1과 같은 내용
        ]
        make_assets(self.assets, self.rows,
                    extra_glbs={"builtin/tree.glb": b"builtin-tree" * 20},
                    other_files={"library/nature/a1.png": b"\x89PNG-preview", "notes.txt": b"x"})

    def build(self, out=None, version="1", *extra):
        out = out or self.tmp / "out"
        return run("build", "--assets", str(self.assets), "--out", str(out), "--version", version, *extra)


class BuildTests(Base):
    def test_build_twice_is_byte_identical(self):
        code1, _, _ = self.build(self.tmp / "o1", "1", "--game-out", str(self.tmp / "g1"))
        code2, _, _ = self.build(self.tmp / "o2", "1", "--game-out", str(self.tmp / "g2"))
        self.assertEqual((code1, code2), (0, 0))
        self.assertEqual(tree(self.tmp / "o1"), tree(self.tmp / "o2"))
        self.assertEqual(tree(self.tmp / "g1"), tree(self.tmp / "g2"))

    def test_blobs_roundtrip_and_name_is_hash_of_uncompressed(self):
        self.assertEqual(self.build()[0], 0)
        out = self.tmp / "out"
        blobs = sorted((out / "blobs").rglob("*.glb"))
        originals = {sha(d): d for _, _, _, d in self.rows}
        originals[sha(b"builtin-tree" * 20)] = b"builtin-tree" * 20
        self.assertEqual({p.stem for p in blobs}, set(originals))  # 같은 내용은 하나로 합쳐짐: 4+1 -> 4
        for p in blobs:
            self.assertEqual(p.parent.name, p.stem[:2])
            self.assertEqual(gzip.decompress(p.read_bytes()), originals[p.stem])
        pj = json.loads((out / "packs/eduworld-library/1/pack.json").read_text(encoding="utf-8"))
        self.assertEqual(pj["blob_count"], 4)
        self.assertEqual(pj["raw_bytes"], sum(len(d) for d in originals.values()))
        self.assertEqual(pj["stored_bytes"], sum(p.stat().st_size for p in blobs))
        # 목록 조각
        self.assertEqual(pj["catalog"]["fields"], FIELDS + ["hash", "bytes"])
        self.assertEqual([p["key"] for p in pj["catalog"]["parts"]], sorted(["건물", "자연물"]))
        total = 0
        for part in pj["catalog"]["parts"]:
            raw = gzip.decompress((out / "blobs" / part["hash"][:2] / (part["hash"] + ".json")).read_bytes())
            self.assertEqual(sha(raw), part["hash"])
            self.assertEqual(len(raw), part["bytes"])
            data = json.loads(raw)
            self.assertEqual(data["fields"], FIELDS + ["hash", "bytes"])
            self.assertEqual(len(data["assets"]), part["count"])
            total += part["count"]
            for row in data["assets"]:
                self.assertIn(row[-2], originals)
                self.assertEqual(row[-1], len(originals[row[-2]]))
                self.assertTrue(row[5].startswith("assets/"))  # path 열은 그대로
        self.assertEqual(total, 4)

    def test_merged_count_reported(self):
        code, out, _ = self.build()
        self.assertEqual(code, 0)
        self.assertIn("합쳐진 것 1개", out)

    def test_only_glb_and_json_in_output_and_manifest_headers(self):
        self.assertEqual(self.build()[0], 0)
        out = self.tmp / "out"
        exts = {p.suffix for p in out.rglob("*") if p.is_file()}
        self.assertEqual(exts, {".glb", ".json"})
        self.assertFalse(any("png" in p.name or p.name == "notes.txt" for p in out.rglob("*")))
        manifest = json.loads((out / "upload-manifest.json").read_text(encoding="utf-8"))
        paths = [e["path"] for e in manifest["files"]]
        self.assertNotIn("upload-manifest.json", paths)
        for e in manifest["files"]:
            if e["path"].startswith("blobs/"):
                self.assertEqual(e["cache_control"], "public, max-age=31536000, immutable")
                self.assertEqual(e["content_encoding"], "gzip")
                self.assertEqual(e["content_type"],
                                 "model/gltf-binary" if e["path"].endswith(".glb") else "application/json")
            else:
                self.assertEqual(e["path"], "packs/eduworld-library/1/pack.json")
                self.assertEqual(e["cache_control"], "public, max-age=3600")
                self.assertIsNone(e["content_encoding"])
                self.assertEqual(e["content_type"], "application/json")
        # 올릴 파일 = 출력 전체 - upload-manifest.json
        self.assertEqual(set(paths), set(tree(out)) - {"upload-manifest.json"})

    def test_unlisted_glb_in_files_and_missing_file_fails(self):
        self.assertEqual(self.build()[0], 0)
        pj = json.loads((self.tmp / "out/packs/eduworld-library/1/pack.json").read_text(encoding="utf-8"))
        self.assertEqual(list(pj["files"]), ["builtin/tree.glb"])
        self.assertEqual(pj["files"]["builtin/tree.glb"], {"hash": sha(b"builtin-tree" * 20), "bytes": 240})
        (self.assets / "buildings/b1.glb").unlink()
        code, _, err = self.build(self.tmp / "out2")
        self.assertEqual(code, 1)
        self.assertIn("파일이 없는 항목", err)
        self.assertIn("buildings/b1.glb", err)
        self.assertFalse((self.tmp / "out2").exists() and any((self.tmp / "out2").iterdir()))

    def test_game_out_files(self):
        self.assertEqual(self.build(None, "7", "--game-out", str(self.tmp / "game"))[0], 0)
        cat = json.loads((self.tmp / "game/asset-catalog.json").read_text(encoding="utf-8"))
        self.assertEqual(cat["fields"], FIELDS + ["hash", "bytes"])
        self.assertEqual(len(cat["assets"]), 4)
        self.assertEqual(cat["schemaVersion"], 3)
        ap = json.loads((self.tmp / "game/asset-pack.json").read_text(encoding="utf-8"))
        self.assertEqual(ap["id"], "eduworld-library")
        self.assertEqual(ap["version"], "7")
        self.assertIn("builtin/tree.glb", ap["files"])

    def test_size_limits(self):
        old = pack.MAX_FILE_BYTES
        pack.MAX_FILE_BYTES = 500   # glb-two*80 = 560 B 가 넘는다
        self.addCleanup(setattr, pack, "MAX_FILE_BYTES", old)
        code, _, err = self.build(self.tmp / "o1")
        self.assertEqual(code, 1)
        self.assertIn("한도", err)
        self.assertIn("a2.glb", err)
        pack.MAX_FILE_BYTES = old
        oldp = pack.MAX_PACK_BYTES
        pack.MAX_PACK_BYTES = 1000
        self.addCleanup(setattr, pack, "MAX_PACK_BYTES", oldp)
        code, _, err = self.build(self.tmp / "o2")
        self.assertEqual(code, 1)
        self.assertIn("묶음이 한도", err)
        self.assertFalse((self.tmp / "o2").exists())  # 실패하면 부분 출력을 남기지 않는다
        # 한도 안이면 통과
        pack.MAX_PACK_BYTES = oldp
        self.assertEqual(self.build(self.tmp / "o3")[0], 0)

    def test_version_validation(self):
        for bad in ("", "a b", "x" * 33, "v/1", "한글"):
            code, _, err = self.build(self.tmp / "ov", bad)
            self.assertEqual(code, 1, bad)
        self.assertEqual(self.build(self.tmp / "ok", "2026-11.20_a")[0], 0)

    def test_out_must_be_empty_and_outside_assets(self):
        out = self.tmp / "out"
        out.mkdir()
        (out / "keep.txt").write_text("x")
        code, _, err = self.build(out)
        self.assertEqual(code, 1)
        self.assertIn("비어 있지 않다", err)
        code, _, err = self.build(out, "1", "--force")
        self.assertEqual(code, 1)  # upload-manifest.json이 없어서 지우지 않는다
        self.assertTrue((out / "keep.txt").exists())
        code, _, err = self.build(self.assets / "dist")
        self.assertEqual(code, 1)
        self.assertIn("--assets 안", err)
        # build 출력 폴더면 --force로 다시 만든다
        self.assertEqual(self.build(self.tmp / "o")[0], 0)
        self.assertEqual(self.build(self.tmp / "o")[0], 1)
        self.assertEqual(self.build(self.tmp / "o", "1", "--force")[0], 0)
        # 원본 폴더는 건드리지 않았다
        self.assertEqual(sorted(p.name for p in self.assets.iterdir()),
                         sorted(["asset-catalog.json", "library", "buildings", "builtin", "notes.txt"]))


class PreviousTests(Base):
    def test_previous_missing_ids_and_files(self):
        self.assertEqual(self.build(self.tmp / "v1", "1")[0], 0)
        # 같은 자료 + 새 자료 하나: 통과
        make_assets(self.assets, self.rows + [("c1", "자연물", "library/nature/c1.glb", b"new" * 10)],
                    extra_glbs={"builtin/tree.glb": b"builtin-tree" * 20})
        code, out, _ = self.build(self.tmp / "v2", "2", "--previous", str(self.tmp / "v1"))
        self.assertEqual(code, 0)
        self.assertIn("assetId·files가 모두 들어 있다", out)
        # a2를 뺀 목록: 실패하고 빠진 id를 보여 준다
        make_assets(self.assets, [r for r in self.rows if r[0] != "a2"],
                    extra_glbs={"builtin/tree.glb": b"builtin-tree" * 20})
        code, _, err = self.build(self.tmp / "v3", "3", "--previous", str(self.tmp / "v1"))
        self.assertEqual(code, 1)
        self.assertIn("a2", err)
        self.assertFalse((self.tmp / "v3").exists())
        # files 경로가 빠진 경우
        make_assets(self.assets, self.rows)
        (self.assets / "builtin/tree.glb").unlink()
        code, _, err = self.build(self.tmp / "v4", "4", "--previous", str(self.tmp / "v1"))
        self.assertEqual(code, 1)
        self.assertIn("builtin/tree.glb", err)

    def test_same_version_as_previous_fails(self):
        self.assertEqual(self.build(self.tmp / "v1", "1")[0], 0)
        code, _, err = self.build(self.tmp / "v1b", "1", "--previous", str(self.tmp / "v1"))
        self.assertEqual(code, 1)
        self.assertIn("같다", err)


class PlanTests(Base):
    def test_plan_lists_only_missing(self):
        self.assertEqual(self.build()[0], 0)
        out = self.tmp / "out"
        manifest = json.loads((out / "upload-manifest.json").read_text(encoding="utf-8"))
        paths = [e["path"] for e in manifest["files"]]
        have = paths[:2]
        listing = self.tmp / "ls.txt"
        lines = ["gs://bucket/blobs/:", ""] + ["gs://bucket/" + p for p in have] + ["gs://bucket/other/old.glb"]
        listing.write_text("\n".join(lines) + "\n", encoding="utf-8")
        plan_path = self.tmp / "plan.json"
        code, text, _ = run("plan", "--out", str(out), "--bucket-listing", str(listing), "--plan-out", str(plan_path))
        self.assertEqual(code, 0)
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
        self.assertEqual([e["path"] for e in plan["upload"]], paths[2:])
        self.assertEqual(plan["already_in_bucket"], 2)
        self.assertEqual(plan["upload_count"], len(paths) - 2)
        self.assertEqual(plan["upload_bytes"], sum(e["bytes"] for e in manifest["files"][2:]))
        # 빈 목록이면 전부
        listing.write_text("", encoding="utf-8")
        run("plan", "--out", str(out), "--bucket-listing", str(listing), "--plan-out", str(plan_path))
        self.assertEqual(json.loads(plan_path.read_text(encoding="utf-8"))["upload_count"], len(paths))
        # 전부 있으면 0개, 같은 버전 pack.json 경고
        listing.write_text("\n".join("gs://bucket/" + p for p in paths), encoding="utf-8")
        code, text, _ = run("plan", "--out", str(out), "--bucket-listing", str(listing), "--plan-out", str(plan_path))
        self.assertEqual(json.loads(plan_path.read_text(encoding="utf-8"))["upload_count"], 0)
        self.assertIn("주의", text)

    def test_parse_listing_handles_long_format(self):
        got = pack.parse_listing("   1234  2026-11-20T00:00:00Z  gs://b/blobs/ab/x.glb\ngs://b/blobs/ab:\n")
        self.assertEqual(got, {"blobs/ab/x.glb"})


class VerifyTests(Base):
    def serve(self, directory, handler_cls):
        handler = functools.partial(handler_cls, directory=str(directory))
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return f"http://127.0.0.1:{srv.server_address[1]}/"

    @staticmethod
    def handler(drop=None, corrupt=False, cors=True):
        class H(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def end_headers(self):
                pass  # send_head 직후 우리가 직접 쓴다

            def do_GET(self):
                path = Path(self.directory) / self.path.lstrip("/").split("?")[0]
                if not path.is_file():
                    self.send_response(404)
                    self.send_header("Content-Length", "0")
                    http.server.SimpleHTTPRequestHandler.end_headers(self)
                    return
                body = path.read_bytes()
                if corrupt and self.path.endswith(".glb"):
                    body = gzip.compress(b"tampered", mtime=0)
                self.send_response(200)
                if path.name == "pack.json":
                    self.send_header("Cache-Control", "public, max-age=3600")
                else:
                    if drop != "immutable":
                        self.send_header("Cache-Control", "public, max-age=31536000, immutable")
                    if drop != "gzip":
                        self.send_header("Content-Encoding", "gzip")
                if cors:
                    self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Content-Length", str(len(body)))
                http.server.SimpleHTTPRequestHandler.end_headers(self)
                self.wfile.write(body)
        return H

    def test_verify_pass_and_failures(self):
        self.assertEqual(self.build()[0], 0)
        out = self.tmp / "out"
        base = self.serve(out, self.handler())
        code, text, _ = run("verify", "--out", str(out), "--base", base, "--sample", "50", "--origin", "http://app.test")
        self.assertEqual(code, 0, text)
        self.assertIn("실패 0건", text)
        for kwargs, needle in (({"drop": "immutable"}, "immutable"), ({"drop": "gzip"}, "Content-Encoding"),
                               ({"corrupt": True}, "sha256"), ({"cors": False}, "CORS")):
            base = self.serve(out, self.handler(**kwargs))
            code, text, _ = run("verify", "--out", str(out), "--base", base, "--sample", "50", "--origin", "http://app.test")
            self.assertEqual(code, 1, kwargs)
            self.assertIn(needle, text)

    def test_verify_missing_file_and_sampling_is_seeded(self):
        self.assertEqual(self.build()[0], 0)
        out = self.tmp / "out"
        served = self.tmp / "served"
        import shutil
        shutil.copytree(out, served)
        victim = next((served / "blobs").rglob("*.json"))
        victim.unlink()
        base = self.serve(served, self.handler())
        code, text, _ = run("verify", "--out", str(out), "--base", base, "--sample", "50")
        self.assertEqual(code, 1)
        self.assertIn("HTTP 404", text)
        self.assertIn("CORS는 확인하지 않았다", text)

    def test_base_must_be_storage_or_loopback(self):
        self.assertEqual(self.build()[0], 0)
        for bad in ("https://example.com/", "http://localhost:1/", "http://127.0.0.1.evil.com/", "ftp://x/"):
            code, _, err = run("verify", "--out", str(self.tmp / "out"), "--base", bad)
            self.assertEqual(code, 1, bad)
            self.assertIn("--base", err)


if __name__ == "__main__":
    unittest.main()
