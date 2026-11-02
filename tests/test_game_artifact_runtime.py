from __future__ import annotations
import hashlib
import io
import json
from pathlib import Path
import struct
import tempfile
import unittest
import zipfile

from 서버.game_artifact_runtime import ServerArtifactError, inspect_windows_server_artifact


def fake_pe(machine: int) -> bytes:
    data = bytearray(256)
    data[:2] = b"MZ"
    struct.pack_into("<I", data, 0x3C, 128)
    data[128:132] = b"PE\0\0"
    struct.pack_into("<H", data, 132, machine)
    return bytes(data)


class WindowsNativeModuleArtifactTests(unittest.TestCase):
    def inspect(self, native_data: bytes, declaration: list[dict], *, embedded=None):
        native_path = "node_modules/.prisma/client/query_engine-windows.dll.node"
        server_manifest = embedded or {"runtime": {"entry_file": "server-entry.js"}, "native_modules": declaration}
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("server-entry.js", "process.exit(0)")
            archive.writestr("manifest.json", json.dumps(server_manifest))
            archive.writestr(native_path, native_data)
        raw = buffer.getvalue()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "artifacts").mkdir()
            artifact_path = root / "artifacts/windows-server.zip"
            artifact_path.write_bytes(raw)
            manifest = {
                "runtime": {"entry_file": "server-entry.js"},
                "artifacts": {"windows_local_server": {
                    "kind": "signed_windows_bundle", "path": "artifacts/windows-server.zip",
                    "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw),
                    "native_modules": declaration,
                }},
            }
            return inspect_windows_server_artifact(root, manifest)

    def declaration(self, data: bytes, architecture="win-x64"):
        return [{"path": "node_modules/.prisma/client/query_engine-windows.dll.node",
                 "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data),
                 "architecture": architecture, "purpose": "Prisma query engine test fixture"}]

    def test_declared_pe_x64_native_module_is_accepted(self):
        data = fake_pe(0x8664)
        result = self.inspect(data, self.declaration(data))
        self.assertEqual(len(result["native_modules"]), 1)

    def test_undeclared_native_module_is_rejected(self):
        with self.assertRaisesRegex(ServerArtifactError, "명시적으로 승인되지 않은"):
            self.inspect(fake_pe(0x8664), [])

    def test_native_hash_mismatch_is_rejected(self):
        data = fake_pe(0x8664)
        declaration = self.declaration(data)
        declaration[0]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ServerArtifactError, "SHA-256"):
            self.inspect(data, declaration)

    def test_native_architecture_mismatch_is_rejected(self):
        data = fake_pe(0xAA64)
        with self.assertRaisesRegex(ServerArtifactError, "architecture"):
            self.inspect(data, self.declaration(data, "win-x64"))

    def test_inner_and_outer_native_declarations_must_match(self):
        data = fake_pe(0x8664)
        declaration = self.declaration(data)
        with self.assertRaisesRegex(ServerArtifactError, "manifest와 G1 native_modules"):
            self.inspect(data, declaration, embedded={"runtime": {"entry_file": "server-entry.js"}})


if __name__ == "__main__":
    unittest.main()
