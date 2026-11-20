"""HTTP route dispatch for lessons, scaffolds, and collaborative learning APIs."""
from urllib.parse import parse_qs, quote, urlsplit


def dispatch_learning_route(handler, path, *, settings, identity_provider, learning_provider):
    if not path.startswith("/api/essay/"):
        return False
    from .learning_extensions import READ_ACTIONS, WRITE_ACTIONS
    action = path.removeprefix("/api/essay/")
    if action == "qti-export":
        if handler.command not in {"GET", "HEAD"}:
            return False
        problem_id = parse_qs(urlsplit(handler.path).query).get("problem_id", [""])[0]
        try:
            actor = identity_provider().session(handler.cookie_value())
            result = learning_provider().export_qti3_package(actor, problem_id)
            headers = (
                ("Content-Disposition", f"attachment; filename*=UTF-8''{quote(result['filename'], safe='')}"),
                ("Cache-Control", "private, no-store"),
                ("X-ThinkGrow-LMS-Import-Verified", "false"),
            )
            handler.reply(200, result["data"], "application/zip", headers=headers)
        except Exception as error:
            handler.identity_error(error)
        return True
    if action == "showcase-media":
        if handler.command not in {"GET", "HEAD"}:
            return False
        query = parse_qs(urlsplit(handler.path).query)
        try:
            actor = identity_provider().session(handler.cookie_value())
            result = learning_provider().showcase.read_showcase_media(
                actor, query.get("class_id", [""])[0], query.get("showcase_id", [""])[0],
                query.get("media_id", [""])[0], handler.headers.get("Range", ""))
            ascii_name = result["filename"].encode("ascii", "ignore").decode("ascii").replace('"', "") or "file"
            disposition = "attachment" if result["kind"] == "document" else "inline"
            headers = [
                ("Content-Disposition",
                 f"{disposition}; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(result['filename'], safe='')}"),
                ("Content-Security-Policy", "default-src 'none'; sandbox"),
                ("Cache-Control", "private, no-store"),
                ("Accept-Ranges", "bytes"),
                ("X-Content-Type-Options", "nosniff"),
            ]
            if result.get("range"):
                start, end, total = result["range"]
                headers.append(("Content-Range", f"bytes {start}-{end}/{total}"))
            handler.reply(206 if result.get("is_partial") else 200, result["data"], result["content_type"],
                          headers=tuple(headers))
        except Exception as error:
            handler.identity_error(error)
        return True
    if action == "showcase-exhibition-cover" and handler.command in {"GET", "HEAD"}:
        query = parse_qs(urlsplit(handler.path).query)
        try:
            actor = identity_provider().session(handler.cookie_value())
            result = learning_provider().showcase.exhibitions.read_cover(
                actor, query.get("class_id", [""])[0], query.get("exhibition_id", [""])[0])
            handler.reply(200, result["data"], result["content_type"], headers=(
                ("Content-Disposition", "inline; filename=\"cover.webp\""),
                ("Content-Security-Policy", "default-src 'none'; sandbox"),
                ("Cache-Control", "private, max-age=300"),
                ("X-Content-Type-Options", "nosniff")))
        except Exception as error:
            handler.identity_error(error)
        return True
    if action == "public-anonymous-compare":
        if handler.command not in {"GET", "HEAD"}:
            return False
        token = parse_qs(urlsplit(handler.path).query).get("token", [""])[0]
        client_address = getattr(handler, "client_address", None)
        client_ip = (client_address[0] if isinstance(client_address, (tuple, list))
                     and client_address else "")
        try:
            result = learning_provider().public_anonymous_compare(token, client_ip)
            handler.send_json(200, result, headers=(("Cache-Control", "no-store"),))
        except Exception as error:
            handler.identity_error(error)
        return True
    read = handler.command in {"GET", "HEAD"} and action in READ_ACTIONS
    write = handler.command == "POST" and action in WRITE_ACTIONS
    if not (read or write):
        return False
    try:
        actor = identity_provider().session(handler.cookie_value())
        if write:
            if handler.headers.get("Origin", "") != settings.public_origin:
                handler.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
                return True
            # A near-cap 8 MiB recording expands to roughly 10.7 MiB as base64, so the
            # JSON envelope must allow the encoded payload plus bounded metadata/text
            # overhead. The decoded media is still capped at 8 MiB during validation.
            payload = handler.read_json(12 * 1024 * 1024 if action == "voice-feedback-save" else
                                        3 * 1024 * 1024 if action == "showcase-media-upload-chunk" else
                                        9 * 1024 * 1024 if action in {"migration-preview", "migration-import"} else
                                        512 * 1024)
            if payload is None:
                return True
            result = learning_provider().write(actor, action, payload)
        else:
            result = learning_provider().read(actor, action, parse_qs(urlsplit(handler.path).query))
        handler.send_json(200, result)
    except Exception as error:
        handler.identity_error(error)
    return True
