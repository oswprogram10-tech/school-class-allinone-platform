"""HTTP route dispatch for teacher backup policy and restore workflows."""


def dispatch_backup_route(handler, path, *, settings, identity_provider, backups_provider):
    reads = {"/api/essay/backup-policy": "get_policy", "/api/essay/backup-runs": "list_backups",
             "/api/essay/backup-expiry-review": "retention_review"}
    writes = {"/api/essay/backup-policy-save": "save_policy", "/api/essay/backup-create": "create_backup",
              "/api/essay/backup-preview": "restore_preview", "/api/essay/backup-rehearse": "rehearse_restore",
              "/api/essay/backup-restore": "restore_missing",
              "/api/essay/backup-expiry-delete": "delete_expired_backup"}
    if not ((handler.command in {"GET", "HEAD"} and path in reads) or (handler.command == "POST" and path in writes)):
        return False
    try:
        if path == "/api/essay/backup-restore" and settings.service_state != "maintenance":
            handler.send_json(409, {"error": "실제 자료 복구는 서비스 유지보수 모드에서만 가능합니다.",
                                    "code": "RESTORE_REQUIRES_MAINTENANCE"})
            return True
        actor = identity_provider().session(handler.cookie_value())
        if handler.command == "POST":
            if handler.headers.get("Origin", "") != settings.public_origin:
                handler.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
                return True
            payload = handler.read_json(64 * 1024)
            if payload is None:
                return True
            result = getattr(backups_provider(), writes[path])(actor, payload)
        else:
            result = getattr(backups_provider(), reads[path])(actor)
        handler.send_json(202 if isinstance(result, dict) and result.get("status") == "running" else 200, result)
    except Exception as error:
        handler.identity_error(error)
    return True
