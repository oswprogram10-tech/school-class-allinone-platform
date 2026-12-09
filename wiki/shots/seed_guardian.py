"""Guardians: invite codes, accounts, approved links, weekly summary, messages, letters, absence notice."""
from datetime import datetime, timedelta, timezone
import secrets
from seed_lib import env_db, teacher_session, Session, ApiError

KST = timezone(timedelta(hours=9))


def password():
    return "Synthetic-" + secrets.token_urlsafe(14)


def run(fx):
    identity, db = env_db()
    t = teacher_session(fx, "main")
    main, small = fx["classes"]["main"]["id"], fx["classes"]["small"]["id"]
    sm, ss = fx["students"]["main"], fx["students"]["small"]
    fx["guardians"] = {}
    fx["invites"] = {}

    def invite(cls, student, email):
        return t.call("/api/essay/guardian/invite", {"class_id": cls, "student_id": student["id"], "email": email})["invite_code"]

    def register(key, name, email, children):
        pw = password()
        codes = [invite(cls, st, email) for cls, st in children]
        s = Session(key)
        s.call("/api/essay/guardian/register", {"name": name, "email": email, "password": pw, "invite_code": codes[0]})
        uid = identity.auth.get_user_by_email(email, app=identity.app).uid
        identity.auth.update_user(uid, email_verified=True, app=identity.app)
        s.call("/api/essay/guardian/login", {"email": email, "password": pw})
        for code in codes[1:]:
            s.call("/api/essay/guardian/accept-invite", {"invite_code": code})
        fx["guardians"][key] = {"name": name, "login": email, "password": pw, "children": [st["name"] for _, st in children]}
        fx["secrets"] = fx.get("secrets", []) + codes
        return s

    g1 = register("two", "강보람", "guardian1@example.invalid", [(main, sm[0]), (small, ss[0])])
    g2 = register("one", "윤다솜", "guardian2@example.invalid", [(main, sm[1])])
    # an unused invite for the "sign up with an invite code" photos
    fx["invites"]["spare"] = invite(main, sm[2], "guardian3@example.invalid")
    fx["secrets"] = fx.get("secrets", []) + [fx["invites"]["spare"]]
    fx["guardians"]["spare_email"] = "guardian3@example.invalid"

    # approve links, leave one pending for the teacher screen
    links = t.call(f"/api/essay/guardian/links?class_id={main}")
    links_small = t.call(f"/api/essay/guardian/links?class_id={small}")
    fx["links_probe"] = [x["status"] for x in (links if isinstance(links, list) else links.get("links", []))]
    rows = (links if isinstance(links, list) else links.get("links", [])) + (links_small if isinstance(links_small, list) else links_small.get("links", []))
    by_email_student = {(r["guardian_email"], r["student_name"]): r for r in rows}
    # third guardian pending: register another account whose link stays pending
    g3 = register("pending", "임이슬", "guardian4@example.invalid", [(main, sm[3])])
    rows = (t.call(f"/api/essay/guardian/links?class_id={main}") or [])
    rows = rows if isinstance(rows, list) else rows.get("links", [])
    rows += (lambda r: r if isinstance(r, list) else r.get("links", []))(t.call(f"/api/essay/guardian/links?class_id={small}"))
    for row in rows:
        if row["guardian_email"] != "guardian4@example.invalid" and row["status"] == "pending":
            t.call("/api/essay/guardian/link-decision", {"link_id": row["id"], "action": "approve", "relationship_verified": True})
    final = {}
    for r in rows:
        final[(r["guardian_email"], r["student_name"])] = r
    fx["link_ids"] = {f"{k[0]}|{k[1]}": v["id"] for k, v in final.items()}

    # weekly summary (shared record) ------------------------------------------------------
    monday = (datetime.now(KST).date())
    while monday.weekday() > 0:
        monday -= timedelta(days=1)
    link_main = final[("guardian1@example.invalid", sm[0]["name"])]
    portfolio = t.call("/api/essay/guardian/portfolio", {"class_id": main, "student_id": sm[0]["id"]})
    record_ids = ["work:" + str(x.get("item_id")) for x in portfolio.get("version_trajectories", [])][:3]
    try:
        t.call("/api/essay/guardian/report", {"class_id": main, "student_id": sm[0]["id"], "guardian_link_id": link_main["id"],
                                              "summary": "이번 주에는 물의 상태 변화를 관찰하고 설명하는 활동을 열심히 했어요. 발표도 또렷하게 했어요.",
                                              "week_start": monday.isoformat(), "week_end": (monday + timedelta(days=4)).isoformat(),
                                              "record_ids": record_ids, "confirmed": True})
    except ApiError as error:
        print("report:", error)
    try:
        t.call("/api/essay/guardian/wellbeing-summary", {"class_id": main, "student_id": sm[0]["id"], "guardian_link_id": link_main["id"],
                                                         "summary": "최근 수업 활동에 즐겁게 참여하고 있어요. 친구들과 협력하는 모습이 늘었어요.",
                                                         "period_start": monday.isoformat(), "period_end": (monday + timedelta(days=4)).isoformat(),
                                                         "confirmed": True})
    except ApiError as error:
        print("wellbeing-summary:", error)

    # messages ----------------------------------------------------------------------------------
    t.call("/api/essay/guardian/message-send", {"link_id": link_main["id"], "body": "안녕하세요. 이번 주 과학 관찰 활동에서 큰 성장이 있어 알려 드려요."})
    g1.call("/api/essay/guardian/message-reply", {"link_id": link_main["id"], "body": "감사합니다. 집에서도 관찰한 내용을 이야기해 보겠습니다."})
    t.call("/api/essay/guardian/message-send", {"link_id": link_main["id"], "body": "금요일 체험학습 준비물은 알림장에서 확인해 주세요."})

    # letters (notice + consent) -----------------------------------------------------------------
    n1 = t.call("/api/essay/guardian/notice-publish", {"class_id": main, "title": "겨울방학 생활 안내", "kind": "notice",
                "content": "방학 중 건강한 생활 습관을 안내드립니다. 내용을 확인하셨다면 확인 회신을 눌러 주세요.", "target_type": "all"})
    n2 = t.call("/api/essay/guardian/notice-publish", {"class_id": main, "title": "현장 체험학습 참가 동의", "kind": "consent",
                "content": "12월 19일 현장 체험학습에 참가하는 데 동의하시는지 알려 주세요.", "target_type": "all"})
    n3 = t.call("/api/essay/guardian/notice-publish", {"class_id": main, "title": "방과후 돌봄 신청 안내", "kind": "consent",
                "content": "방과후 돌봄 교실 이용에 대한 동의 여부를 알려 주세요.", "target_type": "all"})
    g1.call("/api/essay/guardian/notice-reply", {"link_id": link_main["id"], "notice_id": n3["notice_id"], "version": n3["version"],
                                                "choice": "agree", "message": "참여하겠습니다."})
    fx["notices"] = [n1["notice_id"], n2["notice_id"], n3["notice_id"]]

    # absence notice ---------------------------------------------------------------------------------
    d = datetime.now(KST).date() + timedelta(days=1)
    while d.weekday() > 4:
        d += timedelta(days=1)
    try:
        g1.call("/api/essay/guardian/absence-notice", {"link_id": link_main["id"], "kind": "late", "date": d.isoformat(),
                                                      "time": "09:30", "note": "병원 진료가 있어 조금 늦을 수 있어요."})
    except ApiError as error:
        print("absence notice:", error)
    print("guardian seed done")
