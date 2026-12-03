import io
"""Unified management API, with old per-game APIs as compatibility wrappers."""
import json
from urllib.parse import parse_qs, urlsplit
from . import game_access
from .game_runtime import GAMES, RuntimeErrorResponse
from .class_signals import BOARD as CLASS_SIGNALS
from .game_results import GameResultsError, GameResultStore
from . import game_supervisor


def _results_store(runtime):
    """Results live in the same teacher-PC DB as the class links (additive table)."""
    scope_store = getattr(runtime, "scope_store", None)
    path = getattr(scope_store, "path", None)
    return GameResultStore(path) if path else None

def _small_json(handler):
    """Reads a small JSON object body (game commands only carry a few fields)."""
    if handler.headers.get("Transfer-Encoding"):
        raise RuntimeErrorResponse("요청 형식을 확인해 주세요.", 400)
    length = int(handler.headers.get("Content-Length", "0"))
    if not 0 <= length <= 4096:
        raise RuntimeErrorResponse("요청 크기가 너무 큽니다.", 413)
    payload = json.loads(handler.rfile.read(length) or "{}")
    if not isinstance(payload, dict):
        raise ValueError()
    return payload


def close_game(runtime, key, force=False, release=True):
    """Lesson end (plan 3.2, P4): game_closing -> save results -> stop -> game_closed.

    If saving fails the server keeps running and students stay on game_closing,
    so no record is lost. ``force`` stops without saving, after the teacher confirmed.
    Callers hold ``runtime.locks[key]`` and have checked who may close the game."""
    scope = runtime.states[key]["scope"]
    saved = skipped = None
    if scope:
        class_id = scope["class_id"]
        CLASS_SIGNALS.publish(class_id, "game_closing", key)
        if force:
            skipped = "forced"
        else:
            store = _results_store(runtime)
            if not store:
                raise RuntimeErrorResponse("결과 저장소를 찾을 수 없어 게임을 끄지 않았습니다.", 503)
            try:
                export = runtime.collect_results(key)
            except RuntimeErrorResponse as error:
                if error.status != 409:
                    raise RuntimeErrorResponse(f"결과를 저장하지 못해 게임을 끄지 않았습니다. {error}", 502)
                # Static game or a server that is already gone: there is nothing to save.
                export, skipped = None, "no_results"
            if export is not None:
                current = CLASS_SIGNALS.current(class_id)
                try:
                    saved = store.save(scope, key, export, run=current["run"] if current else None)
                except GameResultsError as error:
                    raise RuntimeErrorResponse(f"결과를 저장하지 못해 게임을 끄지 않았습니다. {error}", 502)
    data = runtime.stop(key)
    if scope:
        if release:
            data = runtime.release(key)
        CLASS_SIGNALS.publish(scope["class_id"], "game_closed", key)
    data.update(saved=saved, skipped=skipped, forced=force and bool(scope))
    return data


def _close_lesson_game(handler, runtime, key):
    payload = _small_json(handler)
    scope = runtime.states[key]["scope"]
    if scope:
        game_access.class_scope(handler, scope["class_id"])  # the teacher must reach that class
    user = game_access.actor(handler)
    # Only the owner frees the class link (same rule as "release").
    owner = bool(scope and user and user.get("role") == "teacher" and user.get("id") == scope["teacher_id"])
    return close_game(runtime, key, force=payload.get("force") is True, release=owner)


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
        if unified and parts == ['api','games','signal'] and handler.command == 'GET':
            # Class signal for the student's own active classes only (plan 3.3).
            user = game_access.actor(handler)
            if not user:
                raise RuntimeErrorResponse('먼저 생각쑥쑥에 로그인하세요.', 401)
            handler.json_response(200, CLASS_SIGNALS.latest(game_access.student_class_ids(user)))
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

        if unified and parts in (["api", "games", "overview"], ["api", "games", "close-all"]):
            return _games_overview(handler, runtime, append_message, parts, listed_keys)

        if unified and parts[2:3] == ["results"] and handler.command == "GET" and len(parts) in (3, 4):
            return _games_saved_results(handler, runtime, parts)

        from . import game_installer
        trusted_keys =runtime.registry.trusted_keys if hasattr(runtime, "registry") and runtime.registry else None

        if unified and parts == ["api", "games", "catalog"] and handler.command == "GET":
            catalog = game_installer.get_catalog(runtime.registry if hasattr(runtime, "registry") else None)
            handler.json_response(200, {"catalog": catalog})
            return True

        if unified and parts == ["api", "games", "inspect"] and handler.command == "POST":
            return _games_inspect(handler, game_installer, trusted_keys)

        if unified and parts == ["api", "games", "install"] and handler.command == "POST":
            return _games_install(handler, runtime, append_message, game_installer, trusted_keys)

        if unified and len(parts) == 4:
            key, action = parts[2:]
            allowed_actions = {"status", "start", "stop", "release", "logs", "uninstall", "data", "results", "close"}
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
            return _game_uninstall(handler, runtime, append_message, key, game_installer)
        with runtime.locks[key]:
            if action == 'release' and runtime.states[key]['scope']:
                user = game_access.actor(handler)
                if not user or user['role'] != 'teacher' or user['id'] != runtime.states[key]['scope']['teacher_id']:
                    raise RuntimeErrorResponse('담당 교사만 학급 연결을 해제할 수 있습니다.', 403)
            else:
                game_access.authorize(handler, runtime, key, control=action != "status" or game_access.is_teacher(handler))
            if action == "results" and handler.command == "POST":
                # Ask the running engine for its results and keep them for the linked class.
                scope = runtime.states[key]["scope"]
                if not scope:
                    raise RuntimeErrorResponse("학급에 연결해 시작한 게임만 결과를 저장할 수 있습니다.", 409)
                scope = game_access.class_scope(handler, scope["class_id"])
                store = _results_store(runtime)
                if not store:
                    raise RuntimeErrorResponse("결과 저장소를 찾을 수 없습니다.", 503)
                export = runtime.collect_results(key)
                current = CLASS_SIGNALS.current(scope["class_id"])
                run = current["run"] if current and current.get("game_id") == key else None
                try:
                    data = store.save(scope, key, export, run=run)
                except GameResultsError as error:
                    raise RuntimeErrorResponse(str(error), 502)
                data["success"] = True
            elif action == "close" and handler.command == "POST":
                data = _close_lesson_game(handler, runtime, key)
                append_message({"type": "CLASSROOM_GAME_UPDATE", "action": key + "_stopped"})
                data["success"] = True
            elif action in {"results", "close"}:
                raise RuntimeErrorResponse("지원하지 않는 요청 방식입니다.", 405)
            elif handler.command == "GET" and action in {"status", "logs"}:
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
                    # Only a ready, class-linked game opens on student devices.
                    if scope and data.get("running"):
                        CLASS_SIGNALS.publish(scope["class_id"], "game_open", key,
                                              title=data.get("title"), path=data.get("studentPath"))
                elif action == "stop":
                    scope = runtime.states[key]["scope"]
                    data = runtime.stop(key)
                    if scope:
                        CLASS_SIGNALS.publish(scope["class_id"], "game_closed", key)
                else:
                    scope = runtime.states[key]["scope"]
                    data = runtime.release(key)
                    if scope:
                        CLASS_SIGNALS.publish(scope["class_id"], "game_closed", key)
                if action != "release":
                    append_message({"type": "CLASSROOM_GAME_UPDATE", "action": key + ("_started" if action == "start" else "_stopped")})
                data["success"] = True
            else:
                raise RuntimeErrorResponse("지원하지 않는 요청 방식입니다.", 405)
        _legacy_status_urls(handler, runtime, public_host, main_port, legacy, key, data)
        handler.json_response(200, data)
    except RuntimeErrorResponse as error:
        handler.json_response(error.status, {"success": False, "error": str(error)})
    except (ValueError, UnicodeError):
        handler.json_response(400, {"success": False, "error": "올바른 JSON 요청이 필요합니다."})
    return True


def _games_overview(handler, runtime, append_message, parts, listed_keys):
    """Answers the server overview and close-all addresses."""
    # Server overview (plan section 4, P4): only games this teacher may control.
    visible = []
    for key in listed_keys:
        try:
            game_access.authorize(handler, runtime, key, control=True)
            visible.append(key)
        except RuntimeErrorResponse:
            pass
    supervisor = game_supervisor.SUPERVISOR or game_supervisor.GameSupervisor(runtime, close_game)
    if parts[2] == "overview" and handler.command == "GET":
        store = _results_store(runtime)
        latest = (lambda key, class_id: store.latest(key, class_id)) if store else (lambda *_: None)
        handler.json_response(200, supervisor.overview([runtime.status(key) for key in visible], latest))
        return True
    if parts[2] == "close-all" and handler.command == "POST":
        _small_json(handler)
        user = game_access.actor(handler)
        closed = []
        for key in visible:
            with runtime.locks[key]:
                data = runtime.status(key)
                scope = runtime.states[key]["scope"]
                # Static games are always "open" files: only a class-linked one has a lesson to end.
                active = bool(scope and data["running"]) if supervisor._static(key) else data["owned"]
                if not active:
                    continue
                entry = {"id": key, "title": data["title"]}
                try:
                    owner = bool(scope and user and user.get("id") == scope["teacher_id"])
                    result = close_game(runtime, key, release=owner) if scope else runtime.stop(key)
                    entry.update(ok=True, saved=(result.get("saved") or {}).get("rowCount") if scope else None)
                except RuntimeErrorResponse as error:
                    entry.update(ok=False, error=str(error))
            closed.append(entry)
        if any(entry["ok"] for entry in closed):
            append_message({"type": "CLASSROOM_GAME_UPDATE", "action": "all_stopped"})
        handler.json_response(200, {"games": closed, "success": all(entry["ok"] for entry in closed)})
        return True
    raise RuntimeErrorResponse("지원하지 않는 요청 방식입니다.", 405)


def _games_saved_results(handler, runtime, parts):
    """Answers the saved-results list and single-result addresses."""
    # Saved results (plan 3.2): view-only, for teachers with access to that class.
    store = _results_store(runtime)
    if len(parts) == 3:
        class_id = (parse_qs(urlsplit(handler.path).query).get("class_id") or [""])[0]
        if not class_id:
            raise RuntimeErrorResponse("학급을 골라 주세요.", 400)
        game_access.class_scope(handler, class_id)
        handler.json_response(200, {"results": store.list(class_id) if store else []})
        return True
    record = store.get(parts[3]) if store else None
    if not record:
        raise RuntimeErrorResponse("저장된 결과를 찾을 수 없습니다.", 404)
    game_access.class_scope(handler, record["classId"])
    handler.json_response(200, record)
    return True


def _games_inspect(handler, game_installer, trusted_keys):
    """Answers the package inspection address."""
    length = int(handler.headers.get("Content-Length", "0"))
    if not 0 < length <= game_installer.MAX_ZIP_BYTES:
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
    handler.json_response(200, report)
    return True


def _games_install(handler, runtime, append_message, game_installer, trusted_keys):
    """Answers the module install address."""
    length = int(handler.headers.get("Content-Length", "0"))
    if not 0 < length <= game_installer.MAX_ZIP_BYTES:
        raise RuntimeErrorResponse("요청 크기가 올바르지 않습니다.", 413)
    raw = handler.rfile.read(length)
    import base64
    body = json.loads(raw.decode("utf-8"))
    user = game_access.actor(handler)
    is_operator = bool(handler.local_teacher() or (user and user.get("role") == "admin"))
    if "catalog_id" in body:
        result = game_installer.install_from_catalog(
            body["catalog_id"],
            project_root=runtime.root,
            installed_dir=runtime.registry.installed_dir if hasattr(runtime, "registry") and runtime.registry else None,
            runtime=runtime,
        )
    elif "package_base64" in body:
        source_bytes = base64.b64decode(body["package_base64"])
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
        )
    else:
        raise RuntimeErrorResponse("catalog_id 또는 package_base64 데이터가 필요합니다.", 400)
    append_message({"type": "CLASSROOM_GAME_UPDATE", "action": result["module_id"] + "_installed"})
    handler.json_response(200, result)
    return True


def _game_uninstall(handler, runtime, append_message, key, game_installer):
    """Answers the uninstall action of one game."""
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


def _legacy_status_urls(handler, runtime, public_host, main_port, legacy, key, data):
    """Adds the legacy address values to a reply."""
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

