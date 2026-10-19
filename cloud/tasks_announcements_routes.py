"""HTTP route dispatch for General Tasks and Announcements APIs."""
from urllib.parse import parse_qs, urlsplit

READ_ACTIONS = frozenset({
    "general-tasks",
    "general-task-records",
    "announcements",
    "announcement-reads",
})

WRITE_ACTIONS = frozenset({
    "general-task-save",
    "general-task-status",
    "general-task-complete",
    "general-task-verify",
    "general-task-revision",
    "general-task-exempt",
    "general-task-reopen",
    "announcement-save",
    "announcement-status",
    "announcement-acknowledge",
})


def dispatch_tasks_announcements_route(handler, path, *, settings, identity_provider, tasks_announcements_provider):
    if not path.startswith("/api/essay/"):
        return False
    action = path.removeprefix("/api/essay/")
    read = handler.command in {"GET", "HEAD"} and action in READ_ACTIONS
    write = handler.command == "POST" and action in WRITE_ACTIONS
    if not (read or write):
        return False

    try:
        actor = identity_provider().session(handler.cookie_value())
        service = tasks_announcements_provider()
        if write:
            if handler.headers.get("Origin", "") and handler.headers.get("Origin", "") != settings.public_origin:
                handler.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
                return True
            payload = handler.read_json(512 * 1024)
            if payload is None:
                return True

            if action == "general-task-save":
                res = service.save_general_task(actor, payload)
            elif action == "general-task-status":
                res = service.set_general_task_status(actor, payload)
            elif action == "general-task-complete":
                res = service.complete_general_task(actor, payload)
            elif action == "general-task-verify":
                res = service.verify_general_task_record(actor, payload)
            elif action == "general-task-revision":
                res = service.request_general_task_revision(actor, payload)
            elif action == "general-task-exempt":
                res = service.exempt_general_task_record(actor, payload)
            elif action == "general-task-reopen":
                res = service.reopen_general_task_record(actor, payload)
            elif action == "announcement-save":
                res = service.save_announcement(actor, payload)
            elif action == "announcement-status":
                res = service.set_announcement_status(actor, payload)
            elif action == "announcement-acknowledge":
                res = service.acknowledge_announcement(actor, payload)
            else:
                return False
            handler.send_json(200, res)
        else:
            query = parse_qs(urlsplit(handler.path).query)
            q = lambda k: query.get(k, [""])[0]
            if action == "general-tasks":
                res = service.get_general_tasks(actor, q("class_id") or None, q("status") or None)
            elif action == "general-task-records":
                res = service.get_general_task_records(actor, q("task_id"))
            elif action == "announcements":
                res = service.get_announcements(actor, q("class_id") or None)
            elif action == "announcement-reads":
                res = service.get_announcement_reads(actor, q("announcement_id"))
            else:
                return False
            handler.send_json(200, res)
    except Exception as error:
        handler.identity_error(error)
    return True
