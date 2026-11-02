"""Common Resource Pack Management, Validation, Storage, and Resolution.

Enforces bounds (<=800 files, <=32MiB unpacked, <=50MiB compressed),
safe POSIX paths, data-only whitelist (.glb, .png, .jpg, .jpeg, .webp, .json),
pre-read zip bomb defense, inter-process locking, strict content hash verification on reuse,
host-managed asset manifest mappings, and atomic reference counting.
"""
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import stat
import tempfile
import time
from typing import Any, Callable, Dict, List, Optional, Set, Tuple, Union
import unicodedata
import zipfile

MAX_PACK_FILES = 800
MAX_PACK_UNPACKED_BYTES = 32 * 1024 * 1024      # 32 MiB
MAX_PACK_ARCHIVE_BYTES = 50 * 1024 * 1024       # 50 MiB
MAX_CACHED_PACK_ARCHIVE_BYTES = 512 * 1024 * 1024  # 512 MiB local cache budget

ALLOWED_RESOURCE_PACK_EXTENSIONS: Set[str] = {
    ".glb", ".png", ".jpg", ".jpeg", ".webp", ".json",
}

WINDOWS_DEVICE_NAMES: Set[str] = {
    "con", "prn", "aux", "nul",
    "com1", "com2", "com3", "com4", "com5", "com6", "com7", "com8", "com9",
    "lpt1", "lpt2", "lpt3", "lpt4", "lpt5", "lpt6", "lpt7", "lpt8", "lpt9",
}


class ResourcePackError(ValueError):
    """Raised when a resource pack violates schema, bounds, or integrity rules."""
    pass


class ResourcePackSecurityError(ResourcePackError):
    """Raised on path traversal, symlink, zip bomb, or prohibited file contents."""
    pass


class InterProcessLock:
    """Cross-platform advisory file lock for atomic multi-process coordination."""

    def __init__(self, lock_file: Union[str, Path], timeout: float = 15.0):
        self.lock_file = Path(lock_file)
        self.timeout = timeout
        self.fd = None

    def __enter__(self):
        self.lock_file.parent.mkdir(parents=True, exist_ok=True)
        start = time.monotonic()
        while True:
            try:
                self.fd = open(self.lock_file, "a+b")
                self.fd.seek(0)
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(self.fd.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(self.fd.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                return self
            except (OSError, IOError):
                if self.fd:
                    try:
                        self.fd.close()
                    except Exception:
                        pass
                    self.fd = None
                if time.monotonic() - start > self.timeout:
                    raise TimeoutError(f"Could not acquire lock on {self.lock_file} within {self.timeout}s")
                time.sleep(0.02)

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.fd:
            try:
                self.fd.seek(0)
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(self.fd.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(self.fd.fileno(), fcntl.LOCK_UN)
            except Exception:
                pass
            try:
                self.fd.close()
            except Exception:
                pass
            self.fd = None


def check_safe_posix_resource_path(rel_path: str, context: str = "resource path") -> str:
    """Verifies that a resource path is relative, normalized POSIX, NFC, and safe."""
    if not isinstance(rel_path, str) or not rel_path.strip():
        raise ResourcePackSecurityError(f"{context}: Path cannot be empty")
    cleaned = rel_path.strip()

    # Unicode NFC normalization check
    if unicodedata.normalize("NFC", cleaned) != cleaned:
        raise ResourcePackSecurityError(f"{context}: Path is not in canonical Unicode NFC form: {rel_path}")

    if "\\" in cleaned:
        raise ResourcePackSecurityError(f"{context}: Backslashes are not permitted in POSIX path: {rel_path}")
    if cleaned.startswith("/"):
        raise ResourcePackSecurityError(f"{context}: Leading slash is not permitted: {rel_path}")
    if ":" in cleaned:
        raise ResourcePackSecurityError(f"{context}: Colons or drive letters are not permitted: {rel_path}")

    parts = cleaned.split("/")
    for part in parts:
        if not part or part == "." or part == "..":
            raise ResourcePackSecurityError(f"{context}: Path traversal or empty segments are not permitted: {rel_path}")
        # Windows trailing dot/space check
        if part.endswith(".") or part.endswith(" "):
            raise ResourcePackSecurityError(f"{context}: Trailing dot or space not permitted in segment: {part}")
        base = part.split(".")[0].lower()
        if base in WINDOWS_DEVICE_NAMES:
            raise ResourcePackSecurityError(f"{context}: Windows reserved device name is not permitted: {part}")

    suffix = Path(cleaned).suffix.lower()
    if suffix not in ALLOWED_RESOURCE_PACK_EXTENSIONS:
        raise ResourcePackSecurityError(
            f"{context}: Prohibited extension '{suffix}' in {rel_path}. Allowed: {sorted(ALLOWED_RESOURCE_PACK_EXTENSIONS)}"
        )
    return cleaned


def compute_resource_pack_content_sha256(files: List[Dict[str, Any]]) -> str:
    """Computes deterministic canonical content_sha256 across all files in a pack.

    Files are sorted bytewise by UTF-8 encoded relative path.
    Each entry: {"bytes": int, "path": str, "sha256": hex}.
    """
    canonical = sorted(
        [
            {
                "bytes": int(f["bytes"]),
                "path": str(f["path"]),
                "sha256": str(f["sha256"]),
            }
            for f in files
        ],
        key=lambda x: x["path"].encode("utf-8"),
    )
    serialized = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(serialized).hexdigest()


def inspect_resource_pack_archive(
    archive_path_or_bytes: Union[str, Path, bytes],
    max_files: int = MAX_PACK_FILES,
    max_unpacked_bytes: int = MAX_PACK_UNPACKED_BYTES,
    max_archive_bytes: int = MAX_PACK_ARCHIVE_BYTES,
) -> Dict[str, Any]:
    """Inspects a zip archive with pre-read validation (R6 zip-bomb defense) and streaming decompression."""
    if isinstance(archive_path_or_bytes, (str, Path)):
        path_obj = Path(archive_path_or_bytes)
        if not path_obj.is_file():
            raise ResourcePackError(f"Resource pack archive not found: {path_obj}")
        archive_bytes_len = path_obj.stat().st_size
        if archive_bytes_len > max_archive_bytes:
            raise ResourcePackError(
                f"Resource pack archive size ({archive_bytes_len}) exceeds maximum ({max_archive_bytes})"
            )
        try:
            zf = zipfile.ZipFile(path_obj)
        except zipfile.BadZipFile as e:
            raise ResourcePackError(f"Corrupt or invalid zip archive: {e}") from e
    else:
        archive_bytes_len = len(archive_path_or_bytes)
        if archive_bytes_len > max_archive_bytes:
            raise ResourcePackError(
                f"Resource pack archive size ({archive_bytes_len}) exceeds maximum ({max_archive_bytes})"
            )
        import io
        try:
            zf = zipfile.ZipFile(io.BytesIO(archive_path_or_bytes))
        except zipfile.BadZipFile as e:
            raise ResourcePackError(f"Corrupt or invalid zip archive: {e}") from e

    files_list = []
    seen_paths: Set[str] = set()
    seen_casefold: Set[str] = set()

    with zf:
        infolist = zf.infolist()
        if len(infolist) > max_files:
            raise ResourcePackError(
                f"Resource pack file count ({len(infolist)}) exceeds maximum ({max_files})"
            )

        # PASS 1: Strict metadata inspection BEFORE ANY DATA READ (R6 zip-bomb protection)
        total_declared_unpacked = 0
        target_infos = []

        for info in infolist:
            if info.is_dir():
                continue

            norm_path = info.filename.replace("\\", "/").rstrip("/")
            check_safe_posix_resource_path(norm_path, context="Zip member")

            if norm_path in seen_paths:
                raise ResourcePackSecurityError(f"Duplicate path in archive: {norm_path}")
            if norm_path.casefold() in seen_casefold:
                raise ResourcePackSecurityError(f"Case-insensitive collision in archive: {norm_path}")
            seen_paths.add(norm_path)
            seen_casefold.add(norm_path.casefold())

            # Symlink check
            mode = info.external_attr >> 16
            if mode and ((mode & 0o170000) == 0o120000 or stat.S_ISLNK(mode)):
                raise ResourcePackSecurityError(f"Symlinks not permitted in resource pack: {norm_path}")

            # Encryption check
            if info.flag_bits & 0x1:
                raise ResourcePackSecurityError(f"Encrypted entries not permitted in resource pack: {norm_path}")

            # Individual file size bound check
            if info.file_size < 0 or info.file_size > max_unpacked_bytes:
                raise ResourcePackError(
                    f"File {norm_path} declared size ({info.file_size}) exceeds maximum ({max_unpacked_bytes})"
                )

            total_declared_unpacked += info.file_size
            if total_declared_unpacked > max_unpacked_bytes:
                raise ResourcePackError(
                    f"Total declared unpacked size ({total_declared_unpacked}) exceeds maximum ({max_unpacked_bytes})"
                )

            target_infos.append((info, norm_path))

        # PASS 2: Streaming decompression with byte budget enforcement
        total_actual_decompressed = 0

        for info, norm_path in target_infos:
            file_hasher = hashlib.sha256()
            file_bytes_read = 0

            with zf.open(info) as stream:
                while True:
                    chunk = stream.read(65536)
                    if not chunk:
                        break
                    file_bytes_read += len(chunk)
                    total_actual_decompressed += len(chunk)

                    if file_bytes_read > info.file_size:
                        raise ResourcePackSecurityError(
                            f"Decompressed stream for {norm_path} exceeded declared file size (zip bomb detected)"
                        )
                    if total_actual_decompressed > max_unpacked_bytes:
                        raise ResourcePackError(
                            f"Total unpacked size ({total_actual_decompressed}) exceeds maximum ({max_unpacked_bytes})"
                        )
                    file_hasher.update(chunk)

            if file_bytes_read != info.file_size:
                raise ResourcePackError(
                    f"File size mismatch for {norm_path}: declared {info.file_size}, actual {file_bytes_read}"
                )

            files_list.append({
                "path": norm_path,
                "bytes": file_bytes_read,
                "sha256": file_hasher.hexdigest(),
            })

    content_sha256 = compute_resource_pack_content_sha256(files_list)
    return {
        "files": files_list,
        "content_sha256": content_sha256,
        "unpacked_bytes": total_actual_decompressed,
        "archive_bytes": archive_bytes_len,
        "file_count": len(files_list),
    }


def validate_resource_pack_decl(pack_decl: Dict[str, Any]) -> None:
    """Validates an individual pack declaration against v2 contract schema rules."""
    if not isinstance(pack_decl, dict):
        raise ResourcePackError("Pack declaration must be an object")

    for req in ("id", "version", "content_sha256", "signing_key_id", "artifact", "unpacked_bytes", "required", "files"):
        if req not in pack_decl:
            raise ResourcePackError(f"Pack missing required property: '{req}'")

    pack_id = pack_decl["id"]
    if not isinstance(pack_id, str) or not pack_id.strip():
        raise ResourcePackError("Pack 'id' must be a non-empty string")

    # Validate artifact structure (R2: kind, path, sha256, bytes)
    art = pack_decl["artifact"]
    if not isinstance(art, dict):
        raise ResourcePackError("Pack 'artifact' must be an object")
    if art.get("kind") != "resource_pack_zip":
        raise ResourcePackError(f"Pack artifact kind must be 'resource_pack_zip', got: {art.get('kind')}")
    for k in ("path", "sha256", "bytes"):
        if k not in art:
            raise ResourcePackError(f"Pack artifact missing '{k}'")
    artifact_path = art["path"]
    if (
        not isinstance(artifact_path, str)
        or not artifact_path
        or "\\" in artifact_path
        or ":" in artifact_path
        or artifact_path.startswith("/")
        or any(part in ("", ".", "..") for part in artifact_path.split("/"))
        or not artifact_path.lower().endswith(".zip")
    ):
        raise ResourcePackSecurityError("Pack artifact path must be a safe relative .zip path")
    artifact_sha = art["sha256"]
    if not isinstance(artifact_sha, str) or len(artifact_sha) != 64 or any(c not in "0123456789abcdefABCDEF" for c in artifact_sha):
        raise ResourcePackError("Pack artifact sha256 must be a 64-character hexadecimal digest")
    if type(art["bytes"]) is not int or art["bytes"] < 1 or art["bytes"] > MAX_PACK_ARCHIVE_BYTES:
        raise ResourcePackError(f"Pack artifact bytes ({art.get('bytes')}) must be between 1 and {MAX_PACK_ARCHIVE_BYTES}")

    unpacked_bytes = pack_decl["unpacked_bytes"]
    if not isinstance(unpacked_bytes, int) or unpacked_bytes < 0 or unpacked_bytes > MAX_PACK_UNPACKED_BYTES:
        raise ResourcePackError(f"Pack 'unpacked_bytes' ({unpacked_bytes}) must be between 0 and {MAX_PACK_UNPACKED_BYTES}")

    files = pack_decl["files"]
    if not isinstance(files, list):
        raise ResourcePackError("Pack 'files' must be a list")
    if len(files) > MAX_PACK_FILES:
        raise ResourcePackError(f"Pack files count ({len(files)}) exceeds maximum {MAX_PACK_FILES}")

    seen_paths = set()
    for f in files:
        if not isinstance(f, dict):
            raise ResourcePackError("Each file entry must be an object")
        for k in ("path", "bytes", "sha256"):
            if k not in f:
                raise ResourcePackError(f"File entry missing '{k}'")
        check_safe_posix_resource_path(f["path"])
        if f["path"] in seen_paths:
            raise ResourcePackSecurityError(f"Duplicate path in pack files: {f['path']}")
        seen_paths.add(f["path"])

    expected_sha = compute_resource_pack_content_sha256(files)
    if expected_sha.lower() != pack_decl["content_sha256"].lower():
        raise ResourcePackError(
            f"Declared content_sha256 '{pack_decl['content_sha256']}' does not match computed '{expected_sha}'"
        )


class ResourcePackManager:
    """Manages shared installed resource packs with inter-process locking, content verification on reuse,

    host-managed asset manifest mappings (R1), and fail-closed reference counting (R3).
    """

    def __init__(self, data_root: Union[str, Path]):
        self.data_root = Path(data_root).resolve()
        self.base_dir = self.data_root / "resource_packs"
        self.packs_dir = self.base_dir / "packs"
        self.archives_dir = self.base_dir / "archives"
        self.mappings_dir = self.base_dir / "mappings"
        self.refs_file = self.base_dir / "pack_references.json"
        self.lock_file = self.base_dir / "pack_references.lock"
        self._ensure_dirs()

    def _ensure_dirs(self) -> None:
        self.packs_dir.mkdir(parents=True, exist_ok=True)
        self.archives_dir.mkdir(parents=True, exist_ok=True)
        self.mappings_dir.mkdir(parents=True, exist_ok=True)
        if not self.refs_file.exists():
            with self.lock():
                if not self.refs_file.exists():
                    self._write_refs({"schema": "thinkgrow.resource-pack-refs/1", "packs": {}})

    def lock(self, timeout: float = 15.0) -> InterProcessLock:
        return InterProcessLock(self.lock_file, timeout=timeout)

    def _read_refs(self) -> Dict[str, Any]:
        """Reads pack_references.json. Fails closed if the file is corrupted (R3)."""
        if not self.refs_file.exists():
            return {"schema": "thinkgrow.resource-pack-refs/1", "packs": {}}
        try:
            content = self.refs_file.read_text(encoding="utf-8")
            data = json.loads(content)
            if not isinstance(data, dict) or data.get("schema") != "thinkgrow.resource-pack-refs/1":
                raise ResourcePackError(f"Corrupt or invalid schema in references file: {self.refs_file}")
            packs = data.get("packs")
            if not isinstance(packs, dict):
                raise ResourcePackError(f"Corrupt 'packs' table in references file: {self.refs_file}")

            # F4: Semantic validation of references entries and invariant check
            for pkey, entry in packs.items():
                if not isinstance(pkey, str) or not pkey or "@" not in pkey or "_" not in pkey:
                    raise ResourcePackError(f"Malformed pack key in references: {pkey}")
                if not isinstance(entry, dict):
                    raise ResourcePackError(f"Malformed entry for pack: {pkey}")
                ref_count = entry.get("ref_count")
                releases = entry.get("releases")
                if not isinstance(ref_count, int) or ref_count < 0:
                    raise ResourcePackError(f"Invalid ref_count in pack {pkey}: {ref_count}")
                if not isinstance(releases, list) or not all(isinstance(r, str) and r for r in releases):
                    raise ResourcePackError(f"Invalid releases list in pack {pkey}: {releases}")
                if len(releases) != len(set(releases)):
                    raise ResourcePackError(f"Duplicate releases in pack {pkey}: {releases}")
                if ref_count != len(releases):
                    raise ResourcePackError(
                        f"Semantic corruption in pack {pkey}: ref_count ({ref_count}) != releases length ({len(releases)})"
                    )

            return data
        except (json.JSONDecodeError, OSError) as exc:
            # R3: Never treat corrupted references as empty! Fail closed.
            raise ResourcePackError(f"Corrupt pack references file cannot be safely read: {self.refs_file}: {exc}") from exc

    def _write_refs(self, refs_data: Dict[str, Any]) -> None:
        tmp_file = self.refs_file.with_suffix(f".tmp_{os.getpid()}_{int(time.time()*1000)}")
        tmp_file.write_text(json.dumps(refs_data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        try:
            tmp_file.replace(self.refs_file)
        except OSError:
            if self.refs_file.exists():
                self.refs_file.unlink(missing_ok=True)
            tmp_file.rename(self.refs_file)

    @staticmethod
    def pack_key(pack_id: str, version: str, content_sha256: str) -> str:
        safe_id = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in pack_id)
        safe_ver = "".join(c if c.isalnum() or c in (".", "-", "_") else "_" for c in version)
        return f"{safe_id}@{safe_ver}_{content_sha256[:12]}"

    def is_pack_installed(self, pack_key: str) -> bool:
        try:
            checked = self._checked_pack_dir(pack_key)
            return bool(checked and checked[0].is_dir())
        except (OSError, ValueError):
            return False

    def get_pack_dir(self, pack_key: str) -> Optional[Path]:
        try:
            checked = self._checked_pack_dir(pack_key)
            return checked[0] if checked else None
        except (OSError, ValueError):
            return None

    @staticmethod
    def _is_reparse_point(path: Path) -> bool:
        try:
            info = path.lstat()
        except FileNotFoundError:
            return False
        attributes = getattr(info, "st_file_attributes", 0)
        return stat.S_ISLNK(info.st_mode) or bool(attributes & 0x400)

    @staticmethod
    def _remove_path(path: Path) -> None:
        if not path.exists() and not ResourcePackManager._is_reparse_point(path):
            return
        if ResourcePackManager._is_reparse_point(path):
            if path.is_dir():
                path.rmdir()
            else:
                path.unlink(missing_ok=True)
        elif path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink(missing_ok=True)

    def _checked_pack_dir(self, pack_key: str) -> Optional[Tuple[Path, Path]]:
        if not isinstance(pack_key, str) or not pack_key or pack_key in (".", "..") or "/" in pack_key or "\\" in pack_key or ":" in pack_key:
            raise ResourcePackSecurityError(f"Invalid resource pack key: {pack_key!r}")
        if self._is_reparse_point(self.base_dir) or self._is_reparse_point(self.packs_dir):
            raise ResourcePackSecurityError("Resource pack storage roots cannot be symlinks or reparse points")
        base_real = self.base_dir.resolve(strict=True)
        packs_real = self.packs_dir.resolve(strict=True)
        if packs_real.parent != base_real:
            raise ResourcePackSecurityError("Resource pack directory escaped its storage root")
        target = self.packs_dir / pack_key
        if not target.exists() and not self._is_reparse_point(target):
            return None
        if self._is_reparse_point(target):
            raise ResourcePackSecurityError(f"Resource pack root cannot be a symlink or reparse point: {target}")
        target_real = target.resolve(strict=True)
        if target_real.parent != packs_real or not target_real.is_dir():
            raise ResourcePackSecurityError(f"Resource pack root escaped its storage directory: {target}")
        return target, target_real

    def _checked_pack_file(self, pack_root: Path, resolved_root: Path, rel_path: str) -> Optional[Path]:
        check_safe_posix_resource_path(rel_path)
        candidate = pack_root
        for part in rel_path.split("/"):
            candidate = candidate / part
            if self._is_reparse_point(candidate):
                return None
        try:
            resolved = candidate.resolve(strict=True)
            resolved.relative_to(resolved_root)
        except (OSError, ValueError):
            return None
        return resolved

    def cache_resource_pack_archive(self, artifact_sha256: str, archive_bytes: bytes) -> Path:
        """Stores one verified-size archive under its immutable artifact digest for later install."""
        if not isinstance(artifact_sha256, str) or len(artifact_sha256) != 64 or any(
            char not in "0123456789abcdefABCDEF" for char in artifact_sha256
        ):
            raise ResourcePackError("Resource pack archive key must be a 64-character SHA-256 digest")
        if not isinstance(archive_bytes, (bytes, bytearray)):
            raise ResourcePackError("Resource pack archive content must be bytes")
        payload = bytes(archive_bytes)
        if not payload or len(payload) > MAX_PACK_ARCHIVE_BYTES:
            raise ResourcePackError(f"Resource pack archive size must be between 1 and {MAX_PACK_ARCHIVE_BYTES} bytes")
        actual_sha = hashlib.sha256(payload).hexdigest()
        if actual_sha.lower() != artifact_sha256.lower():
            raise ResourcePackError("Resource pack archive SHA-256 does not match its cache key")
        inspect_resource_pack_archive(payload)

        with self.lock():
            if self._is_reparse_point(self.base_dir) or self._is_reparse_point(self.archives_dir):
                raise ResourcePackSecurityError("Resource pack archive storage cannot be a symlink or reparse point")
            base_real = self.base_dir.resolve(strict=True)
            archives_real = self.archives_dir.resolve(strict=True)
            if archives_real.parent != base_real:
                raise ResourcePackSecurityError("Resource pack archive directory escaped its storage root")

            target = self.archives_dir / f"{actual_sha}.zip"
            if self._is_reparse_point(target):
                raise ResourcePackSecurityError("Resource pack archive cache target cannot be a symlink or reparse point")
            if target.is_file():
                existing_size = target.stat().st_size
                hasher = hashlib.sha256()
                with target.open("rb") as stream:
                    for chunk in iter(lambda: stream.read(65536), b""):
                        hasher.update(chunk)
                if existing_size == len(payload) and hasher.hexdigest().lower() == actual_sha.lower():
                    return target

            cached_total = 0
            for item in self.archives_dir.iterdir():
                if self._is_reparse_point(item):
                    raise ResourcePackSecurityError(f"Unexpected link in resource pack archive cache: {item.name}")
                if item.is_file():
                    cached_total += item.stat().st_size
            replaced_size = target.stat().st_size if target.is_file() else 0
            if cached_total - replaced_size + len(payload) > MAX_CACHED_PACK_ARCHIVE_BYTES:
                raise ResourcePackError(
                    f"Cached resource pack archives would exceed the {MAX_CACHED_PACK_ARCHIVE_BYTES}-byte storage budget"
                )

            temporary = self.archives_dir / f".{actual_sha}.{os.getpid()}.{time.time_ns()}.tmp"
            try:
                temporary.write_bytes(payload)
                temporary.replace(target)
            finally:
                temporary.unlink(missing_ok=True)
            return target

    # R4: Strict content SHA-256 verification on reuse
    def verify_installed_pack_integrity(self, pack_key: str, pack_decl: Dict[str, Any]) -> bool:
        """Verifies that an already installed pack has all declared files with exact bytes and SHA-256."""
        try:
            checked = self._checked_pack_dir(pack_key)
        except (OSError, ValueError):
            return False
        if not checked:
            return False
        pack_dir, resolved_pack_dir = checked

        for f in pack_decl["files"]:
            target_file = self._checked_pack_file(pack_dir, resolved_pack_dir, f["path"])
            if not target_file or not target_file.is_file():
                return False
            if target_file.stat().st_size != f["bytes"]:
                return False

            hasher = hashlib.sha256()
            with target_file.open("rb") as s:
                for chunk in iter(lambda: s.read(65536), b""):
                    hasher.update(chunk)
            if hasher.hexdigest().lower() != f["sha256"].lower():
                return False

        return True

    def stage_and_verify_pack(
        self,
        staging_dir: Path,
        pack_decl: Dict[str, Any],
        archive_source: Union[str, Path, bytes],
    ) -> Tuple[str, Path]:
        """Verifies archive bytes/file against pack declaration and unpacks into staging."""
        validate_resource_pack_decl(pack_decl)
        key = self.pack_key(pack_decl["id"], pack_decl["version"], pack_decl["content_sha256"])
        dest = staging_dir / key
        if dest.exists():
            shutil.rmtree(dest)
        dest.mkdir(parents=True, exist_ok=True)

        if isinstance(archive_source, (str, Path)):
            archive_path = Path(archive_source)
            if not archive_path.is_file():
                raise ResourcePackError(f"Resource pack archive not found: {archive_path}")
            if archive_path.stat().st_size > MAX_PACK_ARCHIVE_BYTES:
                raise ResourcePackError(f"Resource pack archive exceeds maximum size ({MAX_PACK_ARCHIVE_BYTES})")
            with archive_path.open("rb") as archive_stream:
                archive_bytes = archive_stream.read(MAX_PACK_ARCHIVE_BYTES + 1)
            if len(archive_bytes) > MAX_PACK_ARCHIVE_BYTES:
                raise ResourcePackError(f"Resource pack archive exceeds maximum size ({MAX_PACK_ARCHIVE_BYTES})")
        elif isinstance(archive_source, (bytes, bytearray)):
            archive_bytes = bytes(archive_source)
        else:
            raise ResourcePackError("Resource pack archive must be bytes or a file path")

        artifact = pack_decl["artifact"]
        if len(archive_bytes) != artifact["bytes"]:
            raise ResourcePackError(
                f"Resource pack archive byte length ({len(archive_bytes)}) does not match declared artifact bytes ({artifact['bytes']})"
            )
        archive_sha = hashlib.sha256(archive_bytes).hexdigest()
        if archive_sha.lower() != artifact["sha256"].lower():
            raise ResourcePackError("Resource pack archive SHA-256 does not match declared artifact sha256")

        inspection = inspect_resource_pack_archive(archive_bytes)

        if inspection["content_sha256"].lower() != pack_decl["content_sha256"].lower():
            raise ResourcePackError(
                f"Archive content digest ({inspection['content_sha256']}) does not match declaration ({pack_decl['content_sha256']})"
            )

        if inspection["unpacked_bytes"] != pack_decl["unpacked_bytes"]:
            raise ResourcePackError(
                f"Archive unpacked bytes ({inspection['unpacked_bytes']}) does not match declaration ({pack_decl['unpacked_bytes']})"
            )

        # Unpack verified files
        import io
        zf = zipfile.ZipFile(io.BytesIO(archive_bytes))

        with zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                norm = info.filename.replace("\\", "/").rstrip("/")
                out_path = dest / norm
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_bytes(zf.read(info))

        return key, dest

    def commit_packs(
        self,
        staged_dir: Path,
        release_id: str,
        pack_keys: List[str],
    ) -> List[str]:
        """Atomically installs staged packs into packs_dir and increments ref counts under inter-process lock."""
        with self.lock():
            refs = self._read_refs()
            packs_table = refs.setdefault("packs", {})
            added_refs: List[str] = []

            for key in pack_keys:
                target = self.packs_dir / key
                staged_pack = staged_dir / key

                # F2: If staged_pack exists, it has been freshly verified from archive (either new or repair)
                if staged_pack.exists():
                    if target.exists() or self._is_reparse_point(target):
                        # Atomically replace corrupted or existing target
                        trash = target.with_name(f".{key}.replace_{os.getpid()}_{int(time.time()*1000)}")
                        target.rename(trash)
                        incoming = self.packs_dir / f".{key}.incoming_{os.getpid()}_{int(time.time()*1000)}"
                        try:
                            shutil.copytree(staged_pack, incoming)
                            self._promote_pack_dir(incoming, target)
                            self._remove_path(trash)
                            shutil.rmtree(staged_pack, ignore_errors=True)
                        except Exception:
                            if target.exists() or self._is_reparse_point(target):
                                self._remove_path(target)
                            if incoming.exists() or self._is_reparse_point(incoming):
                                self._remove_path(incoming)
                            if trash.exists() or self._is_reparse_point(trash):
                                trash.rename(target)
                            raise
                    else:
                        incoming = self.packs_dir / f".{key}.incoming_{os.getpid()}_{int(time.time()*1000)}"
                        try:
                            shutil.copytree(staged_pack, incoming)
                            self._promote_pack_dir(incoming, target)
                            shutil.rmtree(staged_pack, ignore_errors=True)
                        except Exception:
                            if target.exists() or self._is_reparse_point(target):
                                self._remove_path(target)
                            if incoming.exists() or self._is_reparse_point(incoming):
                                self._remove_path(incoming)
                            raise
                else:
                    if not target.exists():
                        raise ResourcePackError(f"Pack missing both in staging and installed destination: {key}")

                entry = packs_table.setdefault(key, {
                    "ref_count": 0,
                    "releases": [],
                    "installed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                })
                if release_id not in entry["releases"]:
                    entry["releases"].append(release_id)
                    added_refs.append(key)
                entry["ref_count"] = len(entry["releases"])

            self._write_refs(refs)
            return added_refs

    @staticmethod
    def _promote_pack_dir(incoming: Path, target: Path) -> None:
        incoming.rename(target)

    def release_packs(
        self,
        release_id: str,
        active_releases: Optional[Set[str]] = None,
        only_pack_keys: Optional[Set[str]] = None,
    ) -> List[str]:
        """Decrements ref counts for packs used by release_id, purging unreferenced packs under lock (R3)."""
        with self.lock():
            refs = self._read_refs()
            packs_table = refs.get("packs", {})
            purged = []

            for key, entry in list(packs_table.items()):
                if only_pack_keys is not None and key not in only_pack_keys:
                    continue
                if release_id in entry.get("releases", []):
                    entry["releases"].remove(release_id)
                    entry["ref_count"] = len(entry["releases"])

                if entry["ref_count"] <= 0:
                    # Check if an active release still needs it
                    if active_releases and any(r in active_releases for r in entry.get("releases", [])):
                        continue
                    target = self.packs_dir / key
                    if target.exists():
                        shutil.rmtree(target, ignore_errors=True)
                    packs_table.pop(key, None)
                    purged.append(key)

            self._write_refs(refs)
            return purged

    # R1: Host-managed asset manifest mappings outside module package directory
    def save_asset_manifest(self, module_id: str, version: str, mapping: Dict[str, Any]) -> Path:
        """Saves verified asset mapping to host data directory outside the signed module package."""
        target_file = self.mappings_dir / f"{module_id}.asset_manifest.json"
        version_file = self.mappings_dir / f"{module_id}@{version}.asset_manifest.json"
        content = json.dumps(mapping, indent=2, sort_keys=True) + "\n"
        target_file.write_text(content, encoding="utf-8")
        version_file.write_text(content, encoding="utf-8")
        return target_file

    def get_asset_manifest_path(self, module_id: str) -> Optional[Path]:
        target = self.mappings_dir / f"{module_id}.asset_manifest.json"
        return target if target.is_file() else None

    def get_asset_manifest(self, module_id: str) -> Optional[Dict[str, Any]]:
        target = self.get_asset_manifest_path(module_id)
        if not target:
            return None
        try:
            return json.loads(target.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

    def remove_asset_manifest(self, module_id: str, version: Optional[str] = None) -> None:
        """Removes current and/or versioned asset manifest mapping files (F1)."""
        if version is not None:
            vf = self.mappings_dir / f"{module_id}@{version}.asset_manifest.json"
            vf.unlink(missing_ok=True)
        else:
            target = self.mappings_dir / f"{module_id}.asset_manifest.json"
            if target.exists():
                target.unlink(missing_ok=True)
            for vf in self.mappings_dir.glob(f"{module_id}@*.asset_manifest.json"):
                vf.unlink(missing_ok=True)

    def build_asset_manifest(
        self,
        resource_packs_decl: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Constructs an asset mapping with enriched metadata for host runtime verification (F3).

        Fails closed if any required pack or file is missing or has been tampered with.
        """
        packs = resource_packs_decl.get("packs", [])
        mapping: Dict[str, Any] = {}
        meta_map: Dict[str, Any] = {}

        for pack in packs:
            key = self.pack_key(pack["id"], pack["version"], pack["content_sha256"])
            checked = self._checked_pack_dir(key)
            if not checked:
                raise ResourcePackError(f"Required resource pack not installed: {key}")
            pack_dir, resolved_pack_dir = checked
            if not self.verify_installed_pack_integrity(key, pack):
                raise ResourcePackError(f"Required resource pack failed integrity verification: {key}")

            pack_root_str = str(resolved_pack_dir).replace("\\", "/")
            for f in pack["files"]:
                rel_path = f["path"]
                full_path = self._checked_pack_file(pack_dir, resolved_pack_dir, rel_path)
                if not full_path or not full_path.is_file():
                    raise ResourcePackError(f"Asset file missing on disk: {full_path}")
                path_str = str(full_path).replace("\\", "/")
                mapping[rel_path] = path_str
                meta_map[rel_path] = {
                    "path": path_str,
                    "sha256": f["sha256"],
                    "bytes": f["bytes"],
                    "pack_key": key,
                    "pack_root": pack_root_str,
                }

        mapping["__meta__"] = meta_map
        return mapping
