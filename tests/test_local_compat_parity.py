"""설치판 호환 (plan P5): the cloud copy of the installed version's package rules must not drift.

``cloud/local_compat.py`` repeats ``서버/game_installer.py`` and ``서버/game_manifest.py``
because the cloud image cannot import ``서버/``. This test compares the rule tables
and runs both checkers on the same synthetic packages. Synthetic data only.
"""
import io
import json
import stat
import unittest
import zipfile

from cloud import local_compat
from 서버 import game_installer, game_manifest


def manifest(**changes):
    data = {
        "schema_version": "1.0", "id": "synthetic-game", "name": "합성 게임", "version": "1.0.0",
        "author": "합성 교사", "category": "합성", "description": "호환 판정 시험용",
        "runtime": {"type": "static", "entry_file": "index.html"},
        "endpoints": {"student": "/index.html"},
        "transports": ["http"],
        "permissions": {"scope_required": True, "allowed_roles": ["teacher", "student"]},
        "storage": {"persists_data": False},
    }
    for key, value in changes.items():
        if value is DROP:
            data.pop(key, None)
        else:
            data[key] = value
    return data


DROP = object()


def package(files=None, man=None, raw_manifest=None, symlink=None):
    files = {"index.html": "<!doctype html><h1>합성</h1>", "game.js": "1;"} if files is None else files
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        if raw_manifest is not None:
            archive.writestr("manifest.json", raw_manifest)
        elif man is not False:
            archive.writestr("manifest.json", json.dumps(man or manifest(), ensure_ascii=False))
        for name, content in files.items():
            archive.writestr(name, content)
        if symlink:
            info = zipfile.ZipInfo(symlink)
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            archive.writestr(info, "../outside")
    return buffer.getvalue()


def runtime(**changes):
    value = {"type": "static", "entry_file": "index.html"}
    value.update(changes)
    return value


CASES = {
    "plain static game": package(),
    "nested assets and fonts": package({"index.html": "x", "assets/a.png": b"\x89PNG", "fonts/f.woff2": b"w",
                                        "models/m.glb": b"g", "README.md": "r", "LICENSE": "no suffix"}),
    "entry in a folder": package({"web/start.html": "x"}, manifest(runtime=runtime(entry_file="web/start.html"))),
    "missing manifest": package(man=False),
    "empty manifest object": package(raw_manifest="{}"),
    "broken manifest json": package(raw_manifest="{not json"),
    "manifest not utf-8": package(raw_manifest=b"\xff\xfe{"),
    "manifest is a list": package(raw_manifest="[]"),
    "wrong schema": package(man=manifest(schema_version="2.0")),
    "id uppercase": package(man=manifest(id="Synthetic")),
    "id too short": package(man=manifest(id="a")),
    "reserved id": package(man=manifest(id="admin")),
    "no name": package(man=manifest(name="")),
    "long name": package(man=manifest(name="가" * 101)),
    "version not semver": package(man=manifest(version="1.0")),
    "version prerelease": package(man=manifest(version="1.2.3-beta.1")),
    "no author": package(man=manifest(author=DROP)),
    "long description": package(man=manifest(description="가" * 1001)),
    "runtime not object": package(man=manifest(runtime="static")),
    "unknown runtime": package(man=manifest(runtime=runtime(type="python"))),
    "entry escapes": package(man=manifest(runtime=runtime(entry_file="../index.html"))),
    "entry with drive": package(man=manifest(runtime=runtime(entry_file="C:index.html"))),
    "entry missing": package({"main.html": "x"}),
    "entry backslash": package({"web/start.html": "x"}, manifest(runtime=runtime(entry_file="web\\start.html"))),
    "no endpoints": package(man=manifest(endpoints=DROP)),
    "student endpoint escapes": package(man=manifest(endpoints={"student": "/../x"})),
    "student endpoint external": package(man=manifest(endpoints={"student": "https://example.invalid/"})),
    "teacher endpoint bad": package(man=manifest(endpoints={"student": "/", "teacher": "//x"})),
    "no transports": package(man=manifest(transports=[])),
    "unknown transport": package(man=manifest(transports=["http", "udp"])),
    "no permissions": package(man=manifest(permissions=DROP)),
    "no roles": package(man=manifest(permissions={"allowed_roles": []})),
    "unknown role": package(man=manifest(permissions={"allowed_roles": ["admin"]})),
    "no storage": package(man=manifest(storage=DROP)),
    "storage escapes": package(man=manifest(storage={"data_dir": "../data"})),
    "storage data_dir null": package(man=manifest(storage={"data_dir": None})),
    "prohibited exe": package({"index.html": "x", "tool.exe": b"MZ"}),
    "prohibited shell": package({"index.html": "x", "run.sh": "echo"}),
    "not allowed python": package({"index.html": "x", "server.py": "print(1)"}),
    "not allowed mp4": package({"index.html": "x", "intro.mp4": b"v"}),
    "uppercase allowed suffix": package({"index.html": "x", "IMG.PNG": b"p"}),
    "dotfile without suffix": package({"index.html": "x", ".gitkeep": ""}),
    "zip slip": package({"index.html": "x", "../evil.js": "1"}),
    "absolute path": package({"index.html": "x", "/etc/x.js": "1"}),
    "colon in name": package({"index.html": "x", "a:b.js": "1"}),
    "windows device": package({"index.html": "x", "con.txt": "1"}),
    "windows device in folder": package({"index.html": "x", "aux/a.js": "1"}),
    "symlink": package(symlink="link.js"),
    "too many files": package({**{f"f{i}.txt": "" for i in range(1000)}, "index.html": "x"}),
    "not a zip": b"this is not a zip archive",
    "unsigned server module": package(man=manifest(runtime=runtime(type="node_builtin", entry_file="index.html",
                                                                   bundled_dependencies=True))),
    "server module without bundled deps": package(man=manifest(runtime=runtime(type="node_packaged"))),
}


class RuleTableParityTests(unittest.TestCase):
    def test_package_rule_tables_match_the_installer(self):
        self.assertEqual(set(local_compat.ALLOWED_EXTENSIONS), game_installer.ALLOWED_EXTENSIONS)
        self.assertEqual(set(local_compat.PROHIBITED_EXTENSIONS), game_installer.PROHIBITED_EXTENSIONS)
        self.assertEqual(set(local_compat.WINDOWS_DEVICE_NAMES), game_installer.WINDOWS_DEVICE_NAMES)
        self.assertEqual((local_compat.MAX_ZIP_BYTES, local_compat.MAX_UNPACKED_BYTES, local_compat.MAX_FILE_COUNT),
                         (game_installer.MAX_ZIP_BYTES, game_installer.MAX_UNPACKED_BYTES, game_installer.MAX_FILE_COUNT))

    def test_manifest_rule_tables_match_the_validator(self):
        self.assertEqual(set(local_compat.SUPPORTED_SCHEMA_VERSIONS), game_manifest.SUPPORTED_SCHEMA_VERSIONS)
        self.assertEqual(set(local_compat.SUPPORTED_RUNTIME_TYPES), game_manifest.SUPPORTED_RUNTIME_TYPES)
        self.assertEqual(set(local_compat.SUPPORTED_TRANSPORTS), game_manifest.SUPPORTED_TRANSPORTS)
        self.assertEqual(set(local_compat.SUPPORTED_ROLES), game_manifest.SUPPORTED_ROLES)
        self.assertEqual(set(local_compat.RESERVED_IDS), game_manifest.RESERVED_IDS)
        self.assertEqual(local_compat.ID_REGEX.pattern, game_manifest.ID_REGEX.pattern)
        self.assertEqual(local_compat.VERSION_REGEX.pattern, game_manifest.VERSION_REGEX.pattern)


class VerdictParityTests(unittest.TestCase):
    def test_same_verdict_as_the_installer_on_every_case(self):
        compatible = 0
        for name, raw in CASES.items():
            with self.subTest(name):
                local = game_installer.inspect_package(raw, trusted_keys={})
                local_ok = bool(local["valid"] and local["can_install"])
                cloud = local_compat.check(raw)
                self.assertEqual(cloud["compatible"], local_ok, (cloud["reasons"], local["reasons"]))
                if not local_ok:
                    self.assertEqual(len(cloud["reasons"]), 1)
                compatible += local_ok
        self.assertGreaterEqual(compatible, 6, "the corpus must also hold packages the 설치판 accepts")

    def test_verdict_shape(self):
        ok = local_compat.check(CASES["plain static game"])
        self.assertEqual(ok, {"compatible": True, "reasons": [], "rules": local_compat.RULES_VERSION})
        bad = local_compat.check(CASES["not allowed python"])
        self.assertFalse(bad["compatible"])
        self.assertIn(".py", bad["reasons"][0])
        self.assertFalse(local_compat.check(None)["compatible"])

    def test_cloud_online_rules_accept_what_the_installer_rejects(self):
        """The point of the badge: an online-valid package can still be 설치판-incompatible."""
        from cloud.game_package import inspect_package
        raw = CASES["not allowed mp4"]
        online = inspect_package(raw, approved_catalog={}, prohibited_extensions=set(),
                                 windows_device_names=local_compat.WINDOWS_DEVICE_NAMES)
        self.assertTrue(online["valid"], online.get("reasons"))
        self.assertFalse(local_compat.check(raw)["compatible"])


if __name__ == "__main__":
    unittest.main()
