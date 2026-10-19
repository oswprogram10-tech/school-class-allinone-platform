"""HTTP route dispatch for problem, assignment, submission, and grading APIs."""
from urllib.parse import parse_qs, urlsplit


def dispatch_assessment_route(handler, path, *, settings, identity_provider, assessment_data_provider):
    reads = {
        "/api/essay/problems",
        "/api/essay/assignments",
        "/api/essay/detail",
        "/api/essay/submissions",
        "/api/essay/history",
        "/api/essay/revision-history",
    }
    writes = {
        "/api/essay/problem",
        "/api/essay/assignment",
        "/api/essay/bundle",
        "/api/essay/answer",
        "/api/essay/proxy-answer",
        "/api/essay/grade",
        "/api/essay/publish",
        "/api/essay/assignment-state",
        "/api/essay/exception",
        "/api/essay/retake",
        "/api/essay/revision-guidance",
        "/api/essay/revision-submit",
        "/api/essay/self-reflection",
    }
    if (handler.command == "GET" and path not in reads) or (handler.command == "POST" and path not in writes):
        return False
    if handler.command not in {"GET", "POST"}:
        return False
    try:
        payload = {}
        if handler.command == "POST":
            if handler.headers.get("Origin", "") != settings.public_origin:
                handler.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
                return True
            payload = handler.read_json(max_bytes=256 * 1024)
            if payload is None:
                return True
        actor = identity_provider().session(handler.cookie_value())
        data = assessment_data_provider()
        if handler.command == "GET":
            query = parse_qs(urlsplit(handler.path).query)
            if path == "/api/essay/problems":
                result = data.list_problems(actor)
            elif path == "/api/essay/assignments":
                result = data.list_assignments(actor)
            elif path == "/api/essay/detail":
                result = data.get_assignment_detail(actor, query.get("assignment_id", [""])[0])
            elif path == "/api/essay/submissions":
                result = data.submissions(actor, query.get("assignment_id", [""])[0])
            elif path == "/api/essay/history":
                result = data.history(actor, query.get("assignment_id", [""])[0], query.get("student_id", [""])[0])
            elif path == "/api/essay/revision-history":
                result = data.revision_history(actor, query.get("assignment_id", [""])[0], query.get("student_id", [""])[0])
            else:
                return False
        elif path == "/api/essay/problem":
            result = data.save_problem(actor, payload)
        elif path == "/api/essay/assignment":
            result = data.create_assignment(actor, payload)
        elif path == "/api/essay/bundle":
            result = data.create_bundle(actor, payload)
        elif path == "/api/essay/answer":
            result = data.save_answer(actor, payload)
        elif path == "/api/essay/proxy-answer":
            result = data.submit_proxy_answer(actor, payload)
        elif path == "/api/essay/grade":
            result = data.grade(actor, payload)
        elif path == "/api/essay/publish":
            result = data.publish(actor, payload)
        elif path == "/api/essay/assignment-state":
            result = data.assignment_state(actor, payload)
        elif path == "/api/essay/exception":
            result = data.exception(actor, payload)
        elif path == "/api/essay/retake":
            result = data.retake(actor, payload)
        elif path == "/api/essay/revision-guidance":
            result = data.save_revision_guidance(actor, payload)
        elif path == "/api/essay/revision-submit":
            result = data.submit_revision(actor, payload)
        elif path == "/api/essay/self-reflection":
            result = data.submit_self_reflection(actor, payload)
        else:
            return False
        handler.send_json(200, result)
    except Exception as error:
        handler.identity_error(error)
    return True
