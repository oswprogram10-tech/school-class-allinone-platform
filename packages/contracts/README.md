# ThinkGrow Game Module Contract

The v2 contract lives in game-module-v2.schema.json. It describes a publisher-scoped game release, compatible host and SDK ranges, verified modes and platforms, immutable artifact references, entry points, capabilities, persistence schemas, and rights metadata.

## Compatibility with v1

The installed application continues to read schema v1 through 서버/game_manifest.py. v1_adapter.py creates a read-only legacy view for audits and migration reports. It never rewrites a package, declares a legacy game publishable, assigns a new publisher identity, or assumes that a static game works offline.

The v2 contract is additive. Runtime installation and marketplace APIs do not accept v2 until a later stage implements and verifies those paths.

## Integrity rules

- identity.content_sha256 is the digest of payload files in the package directory, excluding the root manifest.json and package.sig. Each UTF-8 relative path, byte length, and file SHA-256 is length-prefixed into the digest in bytewise path order.
- The existing Ed25519 package.sig sidecar signs the complete package digest, which includes manifest.json and excludes only the root package.sig. This binds the identity and permissions to the payload hash.
- packages/contracts/release-lock.json records the complete package digest for each already-installed legacy id and version. Reusing an id/version with different bytes fails closed. New releases need a reviewed lock entry; the checker never edits the lock automatically.
- A v2 package is not trusted merely because its schema is valid. The checker also validates file paths, artifact hashes, archive contents, the trusted key id, the package signature, and the immutable release lock.

Only the zero-price game release policy is represented here. Payment policy for non-game products is outside this contract.

## Developer tools

python scripts/check_game_modules.py --all validates the installed module directory against the release lock. A single package can be checked by passing its directory. --contract-only validates a v2 JSON example without claiming artifact integrity or installability.

python scripts/build_game_module.py drawer-sort --prepare uses that game's checked-in recipe, performs offline npm ci, and builds only its source project. It does not synchronize or delete installed packages. Recipes are repository-owned; a module manifest cannot supply shell commands or host paths.

## Design references

TUF separates signed repository metadata from target files and verifies target hashes before clients can use them. G1 borrows the immutable digest and fail-closed verification principles; it does not implement the full TUF repository roles or update protocol. See the TUF specification at https://github.com/theupdateframework/specification/blob/master/tuf-spec.md.

VS Code extension manifests provide a useful precedent for publisher-scoped identity, SemVer, and host-engine compatibility fields. The contract uses those concepts without adopting VS Code extension code or runtime. See the official extension manifest reference at https://github.com/Microsoft/vscode-docs/blob/main/api/references/extension-manifest.md.

The development checker uses the MIT-licensed jsonschema validator as a tooling-only dependency, pinned in requirements-game-tools.txt; it is not added to the online or installed application runtime. See python-jsonschema releases at https://github.com/python-jsonschema/jsonschema/releases and its project license metadata at https://github.com/python-jsonschema/jsonschema/blob/main/pyproject.toml.

## Resource Pack Contract Extension (G4 EduWorld)

Games with heavy 3D or media assets (such as `eduworld-3d`) declare external `resource_packs` in their v2 manifest:
- **Format**: `thinkgrow.resource-pack-manifest/1`.
- **Rights notice**: Explicit attribution and non-exclusive educational distribution rights declaration.
- **Pack identity**: Unique `id`, SemVer `version`, and `content_sha256`.
- **Pack limits**: Maximum 800 files per pack, maximum 32 MiB unpacked size, maximum 50 MiB compressed archive size.
- **Allowed file types**: Strictly data assets (`.glb`, `.png`, `.jpg`, `.jpeg`, `.webp`, `.json`). Executable code (`.js`, `.cjs`, `.mjs`, `.exe`, `.bat`, `.sh`, etc.) is strictly prohibited.
- **Canonical pack digest**: `content_sha256` is computed as SHA-256 over the compact JSON serialization (`separators=(',', ':')`, `sort_keys=True`) of the sorted list of file entries `[{"bytes": f["bytes"], "path": f["path"], "sha256": f["sha256"]}]` ordered bytewise by `path`.
- **Path security**: Safe POSIX relative paths without `..`, leading slashes, drive letters, or symlinks.
- **Storage & deduplication**: Installed packs are unpacked into `data/resource_packs/<pack_id>@<version>_<sha[:12]>` and tracked via reference counts in `data/resource_packs/pack_references.json`. Multiple module releases sharing identical packs reuse installed packs without duplication.
