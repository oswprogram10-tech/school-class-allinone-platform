"""Class life: attendance, seating, class shop, wellbeing, notices, schedule."""
from datetime import datetime, timedelta, timezone
import secrets
from seed_lib import env_db, teacher_session, student_session, ApiError

NOW = datetime.now(timezone.utc)
KST = timezone(timedelta(hours=9))


def today_kst():
    d = datetime.now(KST).date()
    while d.weekday() > 4:
        d -= timedelta(days=1)
    return d


def run(fx):
    identity, db = env_db()
    t = teacher_session(fx, "main")
    room = fx["classes"]["main"]["id"]
    students = fx["students"]["main"]
    sess = [student_session(s) for s in students]
    day = today_kst()

    # attendance (reference record) -----------------------------------------------
    statuses = ["present"] * 18 + ["late", "absent", "early_leave", "present"]
    view = t.call(f"/api/essay/attendance?class_id={room}&date={day.isoformat()}")
    items = [{"student_id": st["student_id"], "status": statuses[i % len(statuses)], "revision": 0}
             for i, st in enumerate(view["students"])]
    t.call("/api/essay/attendance-save", {"class_id": room, "date": day.isoformat(), "items": items})

    # seating ----------------------------------------------------------------------
    assignments = []
    seat = 0
    blocked = ["5-1", "5-6"]
    for row in range(1, 6):
        for col in range(1, 7):
            if f"{row}-{col}" in blocked or seat >= len(students):
                continue
            assignments.append({"student_id": students[seat]["id"], "row": row, "col": col})
            seat += 1
    groups = [{"name": "해님 모둠", "student_ids": [s["id"] for s in students[0:4]]},
              {"name": "달님 모둠", "student_ids": [s["id"] for s in students[4:8]]}]
    t.call("/api/essay/seating-save", {"class_id": room, "layout": {"rows": 5, "cols": 6, "blocked": blocked},
                                      "assignments": assignments, "groups": groups, "expected_revision": 0})
    t2 = teacher_session(fx, "second")  # a seating chart for the 4th grade class (school-admin photo)

    # class shop --------------------------------------------------------------------
    t.call("/api/essay/class-points-settings", {"class_id": room, "enabled": True,
                                                "notice": "친구를 도운 일, 발표, 정리정돈 등 긍정 행동을 포인트로 모아요."})
    behaviors = {}
    for label, points in (("친구 도와주기", 2), ("바른 발표", 1), ("교실 정리", 1), ("끝까지 해내기", 3)):
        r = t.call("/api/essay/class-points-behavior-save", {"class_id": room, "label": label, "points": points, "active": True})
        behaviors[label] = r.get("behavior", r).get("id") or r.get("id")
    rewards = []
    for title, desc, cost, limit, stock in (("자리 고르기 쿠폰", "하루 동안 앉고 싶은 자리를 골라요.", 5, 2, 10),
                                            ("칭찬 도장 2배", "다음 도장을 2개 받아요.", 3, None, None),
                                            ("학급 음악 신청", "쉬는 시간에 음악을 한 곡 틀어요.", 4, 1, 5)):
        r = t.call("/api/essay/class-points-reward-save", {"class_id": room, "title": title, "description": desc,
                                                          "cost": cost, "per_student_limit": limit, "stock": stock, "active": True})
        rewards.append(r.get("reward", r).get("id") or r.get("id"))
    fx["shop"] = {"behaviors": behaviors, "rewards": rewards}
    ids = [s["id"] for s in students]
    for i, (label, targets) in enumerate((("친구 도와주기", ids[:9]), ("바른 발표", ids[3:15]), ("교실 정리", ids[:6]),
                                          ("끝까지 해내기", ids[:4]), ("바른 발표", ids[:3]))):
        t.call("/api/essay/class-points-award", {"class_id": room, "behavior_id": behaviors[label], "student_ids": targets,
                                                 "note": "", "request_id": "seed-award-" + secrets.token_hex(6)})
    try:
        sess[0].call("/api/essay/class-points-redeem", {"class_id": room, "reward_id": rewards[0], "request_id": "seed-redeem-" + secrets.token_hex(6)})
        sess[1].call("/api/essay/class-points-redeem", {"class_id": room, "reward_id": rewards[1], "request_id": "seed-redeem-" + secrets.token_hex(6)})
    except ApiError as error:
        print("redeem:", error)

    # wellbeing -------------------------------------------------------------------------
    emotions = ["good", "okay", "good", "tired", "hard", "good", "okay", "good", "okay", "tired"]
    for i, s in enumerate(sess[:10]):
        try:
            s.call("/api/essay/wellbeing-checkin-save", {"class_id": room, "emotion": emotions[i],
                                                         "memo": "" if i % 2 else "오늘 수업이 재미있었어요."})
        except ApiError as error:
            print("checkin:", error)
            break
    try:
        state = t.call(f"/api/essay/wellbeing-state?class_id={room}")
        rows = state.get("rows") or state.get("checkins") or state.get("students") or []
        fx["wellbeing_probe"] = list(state.keys())
        hard = [r for r in rows if (r.get("emotion") == "hard" or (r.get("today") or {}).get("emotion") == "hard")]
        target = hard[0] if hard else None
        if target:
            cid = target.get("id") or (target.get("today") or {}).get("id")
            if cid:
                t.call("/api/essay/wellbeing-flag", {"class_id": room, "checkin_id": cid, "needs_attention": True,
                                                     "note": "내일 쉬는 시간에 이야기 나누기"})
        t.call("/api/essay/wellbeing-case-save", {"class_id": room, "student_id": students[4]["id"], "status": "open",
                                                  "support_type": "class_adjustment",
                                                  "summary": "발표 활동 때 긴장해서 짝 활동부터 시작하기로 했어요.",
                                                  "next_step": "다음 주 모둠 활동에서 역할을 나누어 맡는다.",
                                                  "follow_up_date": (day + timedelta(days=7)).isoformat(), "expected_revision": 0})
    except ApiError as error:
        print("wellbeing teacher:", error)

    # notices ------------------------------------------------------------------------------
    for title, content, status, recheck in (
            ("12월 둘째 주 알림", "금요일에는 체육복을 입고 와요. 도서관 책은 목요일까지 반납해요.", "published", False),
            ("현장 체험학습 준비물", "도시락, 물, 편한 운동화를 준비해요. 우산은 학교에 두고 가요.", "published", True),
            ("방학 전 정리 안내", "사물함에 둔 물건을 이번 주까지 정리해요.", "draft", False)):
        t.call("/api/essay/announcement-save", {"class_id": room, "title": title, "content": content, "status": status,
                                                "require_recheck": recheck})

    # schedule ------------------------------------------------------------------------------
    monday = day - timedelta(days=day.weekday())
    subjects = [(1, "국어"), (2, "수학"), (3, "과학"), (4, "사회"), (5, "체육")]
    for weekday in range(1, 6):
        for period, name in subjects:
            if (weekday + period) % 2 and period > 3:
                continue
            try:
                t.call("/api/essay/schedule-save", {"class_id": room, "kind": "timetable", "title": name,
                                                    "weekday": weekday, "period": period,
                                                    "start_time": f"{8 + period}:00".rjust(5, "0"),
                                                    "end_time": f"{8 + period}:40".rjust(5, "0")})
            except ApiError as error:
                print("timetable:", error); break
    t.call("/api/essay/schedule-save", {"class_id": room, "kind": "academic", "title": "겨울방학식", "academic_type": "vacation",
                                        "starts_on": (monday + timedelta(days=11)).isoformat(),
                                        "ends_on": (monday + timedelta(days=12)).isoformat()})
    t.call("/api/essay/schedule-save", {"class_id": room, "kind": "activity", "title": "과학 탐구 발표",
                                        "starts_at": (datetime.combine(monday + timedelta(days=3), datetime.min.time(), KST).replace(hour=10)).isoformat(),
                                        "ends_at": (datetime.combine(monday + timedelta(days=3), datetime.min.time(), KST).replace(hour=11)).isoformat()})
    print("class seed done")
