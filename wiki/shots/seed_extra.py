"""Extra features: general task, vote, video activity, inquiry, diagnostics, course plan, external links."""
from datetime import datetime, timedelta, timezone
from seed_lib import env_db, teacher_session, Session, student_session, ApiError

NOW = datetime.now(timezone.utc)


def attempt(label, fn):
    try:
        return fn()
    except ApiError as error:
        print("extra", label, "failed:", error)
        return None


def run(fx):
    identity, db = env_db()
    t = teacher_session(fx, "main")
    room = fx["classes"]["main"]["id"]
    students = fx["students"]["main"]
    fx.setdefault("secrets", [])
    extra = fx.setdefault("extra", {})

    attempt("task", lambda: t.call("/api/essay/general-task-save", {
        "class_id": room, "title": "독서 기록장 쓰기", "description": "이번 주에 읽은 책의 제목과 느낀 점을 한 줄로 적어요.",
        "due_at": (NOW + timedelta(days=3)).isoformat(), "target_type": "all", "target_student_ids": [], "status": "published"}))

    poll = attempt("vote", lambda: t.call("/api/vote/create", {
        "class_id": room, "title": "체험학습 간식 정하기", "description": "가장 먹고 싶은 간식에 한 번만 투표해요.",
        "options": ["김밥", "과일", "주먹밥", "샌드위치"], "allow_multiple": False}))
    if poll:
        fx["secrets"].append(poll["join_code"])
        for i, opt in enumerate(poll["options"]):
            attempt("vote-adjust", lambda o=opt, n=(7, 5, 3, 2)[i]: t.call("/api/vote/adjust", {"class_id": room, "poll_id": poll["id"], "option_id": o["id"], "delta": n}))
        attempt("vote-results", lambda: t.call("/api/vote/toggle-results", {"class_id": room, "poll_id": poll["id"]}))

    video = attempt("video", lambda: t.call("/api/essay/video-activity-save", {
        "class_id": room, "title": "물의 순환 영상 보기", "video_url": "https://video.example.com/water-cycle",
        "rights_confirmed": True,
        "prompts": [{"prompt": "물이 수증기가 되는 장면에서 무엇이 보였나요?", "position_seconds": 35},
                    {"prompt": "구름이 만들어지는 까닭을 한 문장으로 써 보세요.", "position_seconds": 80}]}))
    extra["video"] = video

    act = attempt("inquiry", lambda: t.call("/api/inquiry/activity-create", {
        "class_id": room, "title": "우리 동네 물길 탐구", "learning_goal": "동네 하천의 물이 어디서 와서 어디로 가는지 함께 알아봅니다.",
        "stages": ["탐색", "토의", "발표"]}, expected=(200, 201)))
    if act:
        attempt("groups", lambda: t.call("/api/inquiry/groups-auto", {"activity_id": act["id"], "group_size": 4}))
        attempt("status", lambda: t.call("/api/inquiry/activity-status", {"activity_id": act["id"], "status": "in_progress"}))
        extra["inquiry"] = act

    attempt("diagnostic", lambda: t.call("/api/essay/diagnostic-session", {
        "action": "start", "class_id": room, "subject_code": "science", "subject": "과학",
        "prompt": "분수의 곱셈 원리를 그림이나 말로 설명해 보세요."}))
    sess = attempt("diag-state", lambda: t.call(f"/api/essay/diagnostic-sessions?class_id={room}"))
    sid = None
    if sess:
        rows = sess if isinstance(sess, list) else sess.get("sessions", [])
        active = [r for r in rows if r.get("status") in ("active", "open", None)]
        sid = (active or rows or [{}])[0].get("id")
    if sid:
        for i, st in enumerate(students[:8]):
            s = student_session(st)
            attempt("diag-submit", lambda s=s, i=i: s.call("/api/essay/diagnostic-submit", {
                "class_id": room, "session_id": sid, "request_id": f"seed-diag-{i}-{NOW.timestamp()}",
                "answer": ["나눠서 곱하면 돼요.", "그림으로 그리면 반으로 나누고 또 나눠요.", "잘 모르겠어요."][i % 3]}))

    plan = attempt("course", lambda: t.call("/api/essay/course-plan-create", {
        "title": "물의 여행", "subject": "과학", "grade_band": "5-6학년군", "overview": "물의 상태 변화와 순환을 단원과 차시로 나누어 배웁니다."}))
    if plan:
        attempt("course-save", lambda: t.call("/api/essay/lesson-template-save", {
            "id": plan["id"], "expected_revision": 1,
            "units": [{"title": "물의 상태 변화", "sessions": [
                {"title": "증발 관찰하기", "goal": "증발이 일어나는 조건을 말할 수 있다.", "items": []},
                {"title": "응결 관찰하기", "goal": "응결 현상을 예로 들어 설명할 수 있다.", "items": []}]},
                {"title": "물의 순환", "sessions": [{"title": "순환 모형 만들기", "goal": "물의 순환 과정을 모형으로 나타낸다.", "items": []}]}]}))
        attempt("course-publish", lambda: t.call("/api/essay/course-publish", {"id": plan["id"], "class_id": room, "run_key": "seed-course-1"}))

    # external links: one approved host, one pending host, one link
    attempt("host1", lambda: t.call("/api/essay/external-links-host-request", {"class_id": room, "host": "learning.example.com", "purpose": "수업에서 함께 보는 학습 사이트"}))
    attempt("host2", lambda: t.call("/api/essay/external-links-host-request", {"class_id": room, "host": "museum.example.com", "purpose": "체험학습 전에 보는 박물관 안내"}))
    admin = Session("admin")
    admin.call("/api/essay/school-admin/login", {"login": fx["schoolAdmin"]["login"], "password": fx["schoolAdmin"]["password"]})
    hosts = attempt("hosts", lambda: admin.call("/api/essay/school-admin/external-hosts"))
    if hosts:
        rows = hosts if isinstance(hosts, list) else hosts.get("hosts", hosts.get("pending", []))
        fx["extra"]["hosts_probe"] = list(hosts.keys()) if isinstance(hosts, dict) else "list"
        target = [h for h in rows if "learning" in str(h.get("host", ""))]
        if target:
            attempt("host-approve", lambda: admin.call("/api/essay/school-admin/external-hosts/decision", {"host_id": target[0]["id"], "decision": "approve"}))
    attempt("link", lambda: t.call("/api/essay/external-links-create", {
        "class_id": room, "title": "물의 순환 학습 사이트", "url": "https://learning.example.com/water", "notice": "수업 시간에 선생님과 함께 열어요.", "expires_in_days": 30}))
    print("extra seed done")
