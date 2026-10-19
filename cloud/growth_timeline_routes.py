"""HTTP route dispatcher for student growth timeline."""
from urllib.parse import parse_qs, urlsplit
from .identity import IdentityError


def dispatch_growth_timeline_route(self, path, *, settings, identity_provider, growth_timeline_provider):
    if path != "/api/essay/growth-timeline":
        return False
    if self.command != "GET":
        self.send_json(405, {"error": "Method not allowed"})
        return True

    try:
        actor = identity_provider().session(self.cookie_value())
        query = parse_qs(urlsplit(self.path).query)

        class_id = query.get("class_id", [""])[0]
        student_id = query.get("student_id", [None])[0]

        filters = {}
        if "subject" in query:
            filters["subject"] = query["subject"][0]
        if "source_type" in query:
            filters["source_type"] = query["source_type"][0]
        if "evidence_type" in query:
            filters["evidence_type"] = query["evidence_type"][0]
        if "date_from" in query:
            filters["date_from"] = query["date_from"][0]
        if "date_to" in query:
            filters["date_to"] = query["date_to"][0]
        if "page" in query:
            try:
                filters["page"] = int(query["page"][0])
            except (ValueError, TypeError):
                filters["page"] = 1
        if "limit" in query:
            try:
                filters["limit"] = int(query["limit"][0])
            except (ValueError, TypeError):
                filters["limit"] = 20

        svc = growth_timeline_provider()
        res = svc.get_growth_timeline(actor, class_id, student_id, filters)
        self.send_json(200, res)
        return True
    except IdentityError as e:
        self.identity_error(e)
        return True
    except Exception as e:
        self.send_json(500, {"error": f"타임라인 조회 중 오류가 발생했습니다: {str(e)}", "code": "SERVER_ERROR"})
        return True
