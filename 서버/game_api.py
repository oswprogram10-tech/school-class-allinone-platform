"""Unified management API, with old per-game APIs as compatibility wrappers."""
import io
from pathlib import Path
import json
from urllib.parse import urlsplit
from . import game_access
from .game_runtime import GAMES, RuntimeErrorResponse

def _available_game_keys(runtime):
    if hasattr(runtime, "all_keys"):
        return runtime.all_keys()
    keys = list(GAMES.keys())
    if hasattr(runtime, "registry") and runtime.registry:
        seen = set(keys)
        for k in sorted(runtime.registry.keys()):
            if k not in seen:
                keys.append(k)
                seen.add(k)
    return keys

def _listed_game_keys(runtime):
    """Returns built-in server engines plus any externally installed modules."""
    keys = list(GAMES.keys())
    seen = set(keys)
    if hasattr(runtime, "registry") and runtime.registry:
        for k in sorted(runtime.registry.keys()):
            desc = runtime.registry.get(k)
            if k not in seen and (desc is None or not desc.is_builtin):
                keys.append(k)
                seen.add(k)
    return keys

def dispatch(handler, runtime, append_message, public_host, main_port):
    parts = urlsplit(handler.path).path.strip("/").split("/")
    unified = len(parts) >= 2 and parts[:2] == ["api", "games"]
    avail_keys = _available_game_keys(runtime)
    avail_keys_set = set(avail_keys)
    listed_keys = _listed_game_keys(runtime)
    legacy = len(parts) == 3 and parts[0] == "api" and parts[1] in avail_keys_set
    if not (unified or legacy):
        return False
    try:
        if not handler.same_origin():
            raise RuntimeErrorResponse("다른 사이트의 요청은 허용하지 않습니다.", 403)
        if unified and parts == ['api','games','participation'] and handler.command == 'GET':
            if not game_access.actor(handler) and not handler.has_session('student'):
                raise RuntimeErrorResponse('먼저 생각쑥쑥 또는 학급 화면에 로그인하세요.', 401)
            entries = []
            for key in listed_keys:
                try:
                    game_access.authorize(handler, runtime, key)
                    data = runtime.status(key)
                    if data['running']:
                        entries.append({'id':key,'title':data['title'],'path':data['studentPath'],
                                        'mode':'학급 제한' if data['scope'] else '공유 교실'})
                except RuntimeErrorResponse:
                    pass
            handler.json_response(200, {'games':entries})
            return True
        if unified and not game_access.is_teacher(handler):
            raise RuntimeErrorResponse("교사 로그인이 필요합니다.", 403)
        if unified and parts == ["api", "games", "status"] and handler.command == "GET":
            entries = []
            for key in listed_keys:
                try:
                    game_access.authorize(handler, runtime, key, control=True)
                    entries.append(runtime.status(key))
                except RuntimeErrorResponse:
                    spec = GAMES.get(key)
                    desc = runtime.registry.get(key) if hasattr(runtime, 'registry') else None
                    title = spec.title if spec else (desc.name if desc else key)
                    entries.append({"id": key, "title": title, "phase": "reserved",
                                    "running": False, "owned": False, "scope": {"restricted": True}})
            handler.json_response(200, {"games": entries, "gateway": f"{runtime.protocol()}://{public_host}:{main_port}",
                                        "scopeMode": "single-active-class-per-engine"})
            return True

        from . import game_installer
        trusted_keys = runtime.registry.trusted_keys if hasattr(runtime, "registry") and runtime.registry else None

        if unified and parts == ["api", "games", "catalog"] and handler.command == "GET":
            catalog = game_installer.get_catalog(runtime.registry if hasattr(runtime, "registry") else None)
            handler.json_response(200, {"catalog": catalog})
            return True

        if unified and len(parts) == 4 and parts[:3] == ["api", "games", "resource-packs"] and handler.command == "PUT":
            from .game_resource_packs import MAX_PACK_ARCHIVE_BYTES, ResourcePackError, ResourcePackManager
            length = int(handler.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_PACK_ARCHIVE_BYTES:
                raise RuntimeErrorResponse("자원팩 ZIP 크기가 허용 한도를 초과했습니다.", 413)
            content_type = handler.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
            if content_type != "application/zip":
                raise RuntimeErrorResponse("자원팩은 application/zip 형식으로 보내야 합니다.", 415)
            archive_bytes = handler.rfile.read(length)
            if len(archive_bytes) != length:
                raise RuntimeErrorResponse("자원팩 업로드가 끝까지 전달되지 않았습니다.", 400)
            manager = ResourcePackManager(Path(runtime.root) / "서버" / "data")
            try:
                cached = manager.cache_resource_pack_archive(parts[3], archive_bytes)
            except ResourcePackError as error:
                raise RuntimeErrorResponse(str(error), 400)
            handler.json_response(200, {
                "success": True,
                "sha256": parts[3].lower(),
                "bytes": length,
                "cached": cached.name,
            })
            return True

        if unified and parts == ["api", "games", "inspect"] and handler.command == "POST":
            length = int(handler.headers.get("Content-Length", "0"))
            if not 0 < length <= 72 * 1024 * 1024:
                raise RuntimeErrorResponse("요청 크기가 올바르지 않습니다.", 413)
            raw = handler.rfile.read(length)
            content_type = handler.headers.get("Content-Type", "")
            if "application/json" in content_type:
                import base64
                body = json.loads(raw.decode("utf-8"))
                if "catalog_id" in body:
                    item = next((c for c in game_installer.APPROVED_CATALOG if c["id"] == body["catalog_id"]), None)
                    if not item:
                        raise RuntimeErrorResponse("카탈로그 항목을 찾을 수 없습니다.", 404)
                    buf = io.BytesIO()
                    import zipfile
                    with zipfile.ZipFile(buf, "w") as zf:
                        for fn, fc in item["package_files"].items():
                            zf.writestr(fn, fc)
                    source_bytes = buf.getvalue()
                elif "package_base64" in body:
                    source_bytes = base64.b64decode(body["package_base64"])
                else:
                    raise RuntimeErrorResponse("올바른 패키지 데이터 또는 catalog_id가 필요합니다.", 400)
            else:
                source_bytes = raw
            report = game_installer.inspect_package(source_bytes, trusted_keys=trusted_keys)
            resource_pack_decl = report.get("resource_packs") if report.get("valid") else None
            if isinstance(resource_pack_decl, dict) and isinstance(resource_pack_decl.get("packs"), list):
                from .game_resource_packs import ResourcePackManager
                manager = ResourcePackManager(Path(runtime.root) / "서버" / "data")
                installed_shas = []
                for pack in resource_pack_decl["packs"]:
                    try:
                        pack_key = manager.pack_key(pack["id"], pack["version"], pack["content_sha256"])
                        artifact_sha = pack["artifact"]["sha256"].lower()
                        if manager.verify_installed_pack_integrity(pack_key, pack):
                            installed_shas.append(artifact_sha)
                    except (KeyError, TypeError, ValueError, AttributeError):
                        continue
                report["installed_resource_pack_shas"] = installed_shas
            handler.json_response(200, report)
            return True

        if unified and parts == ["api", "games", "install"] and handler.command == "POST":
            length = int(handler.headers.get("Content-Length", "0"))
            if not 0 < length <= 72 * 1024 * 1024:
                raise RuntimeErrorResponse("요청 크기가 올바르지 않습니다.", 413)
            raw = handler.rfile.read(length)
            import base64
            body = json.loads(raw.decode("utf-8"))
            user = game_access.actor(handler)
            is_operator = bool(handler.local_teacher() or (user and user.get("role") == "admin"))
            # Resource pack bytes may be supplied by the local API, but never accept
            # caller-controlled filesystem paths from JSON.
            resource_pack_archives = None
            archive_payload = body.get("resource_packs_base64", body.get("resource_pack_archives"))
            if archive_payload is not None:
                if not isinstance(archive_payload, dict):
                    raise RuntimeErrorResponse("자원팩은 키별 base64 사전으로 전달해야 합니다.", 400)
                import binascii
                resource_pack_archives = {}
                total_archive_bytes = 0
                for archive_key, encoded in archive_payload.items():
                    if not isinstance(archive_key, str) or not archive_key or len(archive_key) > 256:
                        raise RuntimeErrorResponse("자원팩 식별자가 올바르지 않습니다.", 400)
                    if not isinstance(encoded, str):
                        raise RuntimeErrorResponse("자원팩 데이터는 base64 문자열이어야 합니다.", 400)
                    try:
                        archive_bytes = base64.b64decode(encoded, validate=True)
                    except (binascii.Error, ValueError):
                        raise RuntimeErrorResponse("자원팩 base64 데이터가 올바르지 않습니다.", 400)
                    total_archive_bytes += len(archive_bytes)
                    if total_archive_bytes > game_installer.MAX_ZIP_BYTES:
                        raise RuntimeErrorResponse("자원팩 전체 크기가 허용 한도를 초과했습니다.", 413)
                    resource_pack_archives[archive_key] = archive_bytes

            if "catalog_id" in body:
                result = game_installer.install_from_catalog(
                    body["catalog_id"],
                    project_root=runtime.root,
                    installed_dir=runtime.registry.installed_dir if hasattr(runtime, "registry") and runtime.registry else None,
                    runtime=runtime,
                    resource_pack_archives=resource_pack_archives,
                )
            elif "package_base64" in body:
                import binascii
                try:
                    source_bytes = base64.b64decode(body["package_base64"], validate=True)
                except (binascii.Error, ValueError):
                    raise RuntimeErrorResponse("게임 패키지 base64 데이터가 올바르지 않습니다.", 400)
                if len(source_bytes) > game_installer.MAX_ZIP_BYTES:
                    raise RuntimeErrorResponse("게임 패키지 크기가 허용 한도를 초과했습니다.", 413)
                inspection = game_installer.inspect_package(source_bytes, trusted_keys=trusted_keys)
                if inspection.get("requires_operator_approval") and not is_operator:
                    raise RuntimeErrorResponse("미서명 또는 비인가 서버형 모듈은 일반 교사가 설치할 수 없습니다. 시스템 운영자 승인이 필요합니다.", 403)
                if not inspection["valid"]:
                    raise RuntimeErrorResponse(inspection["reasons"][0] if inspection["reasons"] else "패키지 검사 실패", 400)
                result = game_installer.install_module(
                    source_bytes,
                    project_root=runtime.root,
                    installed_dir=runtime.registry.installed_dir if hasattr(runtime, "registry") and runtime.registry else None,
                    trusted_keys=trusted_keys,
                    is_operator=is_operator,
                    runtime=runtime,
                    resource_pack_archives=resource_pack_archives,
                )
            else:
                raise RuntimeErrorResponse("catalog_id 또는 package_base64 데이터가 필요합니다.", 400)
            append_message({"type": "CLASSROOM_GAME_UPDATE", "action": result["module_id"] + "_installed"})
            handler.json_response(200, result)
            return True

        if unified and len(parts) == 4:
            key, action = parts[2:]
            allowed_actions = {"status", "start", "stop", "release", "logs", "uninstall", "data"}
        elif legacy:
            key, action = parts[1:]
            allowed_actions = {"status", "start", "stop", "release", "logs"}
        else:
            raise RuntimeErrorResponse("게임 요청을 찾을 수 없습니다.", 404)
        if key not in avail_keys_set or action not in allowed_actions:
            raise RuntimeErrorResponse("지원하지 않는 게임 명령입니다.", 404)

        if action in {"uninstall", "data"}:
            if not game_access.is_teacher(handler):
                raise RuntimeErrorResponse("교사 로그인이 필요합니다.", 403)

        if action == "data" and handler.command == "GET":
            data_dir = runtime.root / "서버" / "data" / "modules" / key
            has_data = data_dir.is_dir()
            file_count = sum(1 for _ in data_dir.rglob("*") if _.is_file()) if has_data else 0
            total_size = sum(_.stat().st_size for _ in data_dir.rglob("*") if _.is_file()) if has_data else 0
            desc = runtime.registry.get(key) if hasattr(runtime, "registry") and runtime.registry else None
            handler.json_response(200, {
                "id": key,
                "has_data": has_data,
                "file_count": file_count,
                "total_size": total_size,
                "backup_supported": desc.storage.get("backup_supported", False) if desc else False,
            })
            return True

        if action == "uninstall" and handler.command == "POST":
            length = int(handler.headers.get("Content-Length", "0"))
            payload = json.loads(handler.rfile.read(length).decode("utf-8") or "{}") if length else {}
            keep_data = payload.get("keep_data", True)
            installed_dir = runtime.registry.installed_dir if hasattr(runtime, "registry") and runtime.registry else None
            with runtime.locks[key]:
                scope = runtime.states[key].get('scope')
                owner = game_access.actor(handler)
                if scope and (not owner or owner.get('role') != 'teacher' or owner.get('id') != scope['teacher_id']):
                    raise RuntimeErrorResponse('담당 교사만 연결된 모듈을 제거할 수 있습니다.', 403)
                try:
                    res = game_installer.uninstall_module(
                        key, project_root=runtime.root, installed_dir=installed_dir,
                        runtime=runtime, keep_data=keep_data,
                    )
                    append_message({"type": "CLASSROOM_GAME_UPDATE", "action": key + "_uninstalled"})
                    handler.json_response(200, res)
                except ValueError as val_err:
                    raise RuntimeErrorResponse(str(val_err), 400)
            return True
        with runtime.locks[key]:
            if action == 'release' and runtime.states[key]['scope']:
                user = game_access.actor(handler)
                if not user or user['role'] != 'teacher' or user['id'] != runtime.states[key]['scope']['teacher_id']:
                    raise RuntimeErrorResponse('담당 교사만 학급 연결을 해제할 수 있습니다.', 403)
            else:
                game_access.authorize(handler, runtime, key, control=action != "status" or game_access.is_teacher(handler))
            if handler.command == "GET" and action in {"status", "logs"}:
                data = runtime.status(key)
                if action == "logs":
                    data = {"events": data["events"]}
            elif handler.command == "POST" and action in {"start", "stop", "release"}:
                if handler.headers.get("Transfer-Encoding"):
                    raise RuntimeErrorResponse("요청 형식을 확인해 주세요.", 400)
                length = int(handler.headers.get("Content-Length", "0"))
                if not 0 <= length <= 4096:
                    raise RuntimeErrorResponse("요청 크기가 너무 큽니다.", 413)
                payload = json.loads(handler.rfile.read(length) or "{}")
                if not isinstance(payload, dict):
                    raise ValueError()
                if action == "start":
                    scope = (game_access.class_scope(handler, payload.get("class_id")) if "class_id" in payload
                             else runtime.states[key]["scope"])
                    if scope:
                        scope = game_access.class_scope(handler, scope['class_id'])
                    data = runtime.start(key, scope)
                elif action == "stop":
                    data = runtime.stop(key)
                else:
                    data = runtime.release(key)
                if action != "release":
                    append_message({"type": "CLASSROOM_GAME_UPDATE", "action": key + ("_started" if action == "start" else "_stopped")})
                data["success"] = True
            else:
                raise RuntimeErrorResponse("지원하지 않는 요청 방식입니다.", 405)
        if legacy:
            spec = GAMES.get(key)
            if spec:
                data.update(ip=public_host,
                    teacherUrl=f"{runtime.protocol()}://localhost:{main_port}{data['teacherPath']}",
                    studentUrl=f"{runtime.protocol()}://{public_host}:{main_port}{data['studentPath']}",
                    legacyStudentUrl=f"{runtime.protocol()}://{public_host}:{spec.port}{spec.student}")
                if key == "pico":
                    data["studioUrl"] = f"{runtime.protocol()}://localhost:{main_port}/play/pico/studio"
            else:
                desc = runtime.registry.get(key) if hasattr(runtime, 'registry') else None
                teacher_url = f"{runtime.protocol()}://localhost:{main_port}{data['teacherPath']}" if data.get('teacherPath') else None
                student_url = f"{runtime.protocol()}://{public_host}:{main_port}{data['studentPath']}" if data.get('studentPath') else None
                legacy_url = f"{runtime.protocol()}://{public_host}:{desc.port}{desc.student}" if (desc and desc.port) else None
                data.update(ip=public_host,
                    teacherUrl=teacher_url,
                    studentUrl=student_url,
                    legacyStudentUrl=legacy_url)
                if desc and desc.studio:
                    data["studioUrl"] = f"{runtime.protocol()}://localhost:{main_port}{data['studioPath']}"
            # Public compatibility status does not disclose process/log/owner details.
            if not game_access.is_teacher(handler):
                for field in ("pid", "events", "scope", "metrics"):
                    data.pop(field, None)
        handler.json_response(200, data)
    except RuntimeErrorResponse as error:
        handler.json_response(error.status, {"success": False, "error": str(error)})
    except (ValueError, UnicodeError):
        handler.json_response(400, {"success": False, "error": "올바른 JSON 요청이 필요합니다."})
    return True

