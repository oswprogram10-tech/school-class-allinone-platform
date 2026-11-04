"""HTTP route dispatcher for class materials API.

Provides authenticated chunked upload/download, search, detail, review and withdrawal.
Never exposes internal storage buckets or paths to clients.
"""
import json
import base64
import logging
from urllib.parse import parse_qs, quote as _header_quote, urlsplit

from .identity import IdentityError

logger = logging.getLogger(__name__)


def dispatch_class_materials_route(handler, path, *, settings, identity_provider, service_provider):
    if not path.startswith("/api/class-materials/"):
        return False

    action = path.removeprefix("/api/class-materials/").strip("/")
    parts = action.split("/") if action else []

    is_get = handler.command in {"GET", "HEAD"}
    is_post = handler.command == "POST"
    is_put = handler.command == "PUT"

    # Route matching
    matched = (
        (is_get and action in {"search", "item", "mine", "download", "converter/job", "converter/mine", "converter/pending"})
        or (is_post and action in {"upload/start", "upload/complete", "upload/abort", "withdraw", "review", "converter/create", "converter/preview", "converter/approve", "converter/retry"})
        or (is_put and action == "upload/chunk")
    )
    if not matched:
        return False

    try:
        # Origin check for mutation requests
        if (is_post or is_put) and handler.headers.get("Origin", ""):
            if handler.headers.get("Origin", "") != settings.public_origin:
                handler.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
                return True

        actor = identity_provider().session(handler.cookie_value())
        service = service_provider()
        query = parse_qs(urlsplit(handler.path).query)

        if action.startswith("converter/"):
            from .app_converter import AppConverter
            converter = AppConverter(service)
            service._teacher(actor)
            if action in {"converter/mine", "converter/pending"}:
                collection = service.db.collection("appConversions")
                if action == "converter/mine":
                    jobs = [s.to_dict() for s in collection.where("owner_id", "==", actor["id"]).stream()]
                else:
                    jobs = [s.to_dict() for s in collection.where("status", "==", "ready").stream()]
                    jobs = [j for j in jobs if j.get("owner_id") != actor["id"]]
                handler.send_json(200, {"jobs": jobs})
            elif action == "converter/job":
                handler.send_json(200, converter.get(actor, query.get("id", [""])[0], review=True))
            else:
                payload = handler.read_json(max_bytes=48*1024*1024 if action.endswith("create") else 16384)
                if payload is None:return True
                if action.endswith("create"):result = converter.create(actor, payload)
                elif action.endswith("preview"):result = converter.preview(actor, payload.get("id", ""))
                elif action.endswith("retry"):result = converter.retry(actor,payload.get("id",""),payload)
                else:result = converter.approve(actor, payload.get("id", ""))
                handler.send_json(200, result)
            return True

        if action == "upload/start" and is_post:
            payload = handler.read_json(max_bytes=64 * 1024)
            if payload is None:
                return True
            result = service.start_upload(actor, payload)
            handler.send_json(200, result)
            return True

        if action == "upload/chunk":
            if is_put:
                session_id = handler.headers.get("X-Session-ID", "").strip()
                chunk_index_header = handler.headers.get("X-Chunk-Index", "").strip()
                chunk_sha256 = handler.headers.get("X-Chunk-SHA256", "").strip()
                try:
                    chunk_index = int(chunk_index_header)
                    content_length = int(handler.headers.get("Content-Length", "0"))
                except (ValueError, TypeError):
                    handler.send_json(400, {"error": "청크 헤더를 확인해 주세요.", "code": "INVALID_CHUNK_HEADERS"})
                    return True

                if content_length <= 0 or content_length > 10 * 1024 * 1024:
                    handler.send_json(413, {"error": "청크 크기가 허용 범위를 벗어났습니다.", "code": "CHUNK_TOO_LARGE"})
                    return True

                chunk_bytes = handler.rfile.read(content_length)
                result = service.upload_chunk(actor, session_id, chunk_index, chunk_bytes, chunk_sha256)
                handler.send_json(200, result)
                return True
            elif is_post:
                payload = handler.read_json(max_bytes=10 * 1024 * 1024)
                if payload is None:
                    return True
                session_id = str(payload.get("session_id") or "").strip()
                chunk_index = int(payload.get("chunk_index", -1))
                chunk_b64 = str(payload.get("chunk_data_b64") or "")
                chunk_sha256 = str(payload.get("chunk_sha256") or "").strip()
                try:
                    chunk_bytes = base64.b64decode(chunk_b64)
                except Exception:
                    handler.send_json(400, {"error": "청크 인코딩을 확인해 주세요.", "code": "INVALID_CHUNK_DATA"})
                    return True
                result = service.upload_chunk(actor, session_id, chunk_index, chunk_bytes, chunk_sha256)
                handler.send_json(200, result)
                return True

        if action == "upload/complete" and is_post:
            payload = handler.read_json(max_bytes=16 * 1024)
            if payload is None:
                return True
            result = service.complete_upload(actor, payload.get("session_id", ""))
            handler.send_json(200, result)
            return True

        if action == "upload/abort" and is_post:
            payload = handler.read_json(max_bytes=16 * 1024)
            if payload is None:
                return True
            result = service.abort_upload(actor, payload.get("session_id", ""))
            handler.send_json(200, result)
            return True

        if action == "withdraw" and is_post:
            payload = handler.read_json(max_bytes=16 * 1024)
            if payload is None:
                return True
            result = service.withdraw(actor, payload.get("id", ""))
            handler.send_json(200, result)
            return True

        if action == "review" and is_post:
            payload = handler.read_json(max_bytes=16 * 1024)
            if payload is None:
                return True
            result = service.review_app(
                actor, payload.get("id", ""), payload.get("approved", False),
                verdict=payload.get("verdict", "clean"), notes=payload.get("notes", "")
            )
            handler.send_json(200, result)
            return True

        if action == "search" and is_get:
            result = service.search(actor, query)
            handler.send_json(200, result)
            return True

        if action == "item" and is_get:
            material_id = query.get("id", [""])[0]
            result = service.item(actor, material_id)
            handler.send_json(200, result)
            return True

        if action == "mine" and is_get:
            result = service.list_mine(actor)
            handler.send_json(200, result)
            return True

        if action == "download" and is_get:
            material_id = query.get("id", [""])[0]
            version = query.get("version", [""])[0]
            range_header = handler.headers.get("Range", "")
            result = service.download(actor, material_id, expected_version=version, range_header=range_header)
            ascii_fallback = result["filename"].encode("ascii", "ignore").decode("ascii") or "material"
            status = 206 if result.get("is_partial") else 200
            headers = [
                ("Content-Disposition", f'attachment; filename="{ascii_fallback}"; filename*=UTF-8\'\'{_header_quote(result["filename"])}'),
                ("X-Content-SHA256", result["sha256"]),
                ("X-Content-Length", str(result["size"])),
                ("Accept-Ranges", "bytes"),
            ]
            if result.get("range"):
                start, end, total = result["range"]
                headers.append(("Content-Range", f"bytes {start}-{end}/{total}"))
            handler.reply(status, result["data"], result["content_type"], headers=headers)
            return True

    except IdentityError as error:
        handler.identity_error(error)
    except Exception as error:
        logger.error("class_materials_request_failed action=%s error_type=%s", action, type(error).__name__)
        handler.send_json(503, {
            "error": "수업 자료 요청을 처리하지 못했습니다. 잠시 후 다시 시도해 주세요.",
            "code": "CLASS_MATERIALS_UNAVAILABLE",
        })
    return True
