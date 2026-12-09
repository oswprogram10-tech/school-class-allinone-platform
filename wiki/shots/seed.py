"""Synthetic data for the wiki photos. Local demo emulator (127.0.0.1) only.

Run after `python -B scripts/firebase_local.py start < /dev/null` is up.
Writes tmp/wiki-shots/fixture.json (git-ignored) with the generated demo logins.
"""
from datetime import datetime, timedelta, timezone
import json
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import seed_lib
from seed_lib import ROOT, Session, ApiError

seed_lib.use_emulator_env()

SCHOOL_ID = "school-demo-1"
SCHOOL_NAME = "가상초등학교"
FIXTURE = ROOT / "tmp/wiki-shots/fixture.json"
NOW = datetime.now(timezone.utc)

SURNAMES = ["김", "이", "박", "최", "정", "강", "조", "윤", "장", "임"]
GIVEN = ["하늘", "나무", "바다", "구름", "여름", "가을", "봄이", "누리", "다솜", "소나기",
         "별이", "새봄", "하루", "보람", "이슬", "나래", "한솔", "다온", "서하", "지온",
         "도담", "아람", "라온", "해든", "초롱", "은샘", "미르", "가온"]


def password():
    return "Synthetic-" + secrets.token_urlsafe(14)


def student_name(index):
    return SURNAMES[index % len(SURNAMES)] + GIVEN[index % len(GIVEN)]


def save(fixture):
    FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE.write_text(json.dumps(fixture, ensure_ascii=False, indent=2), encoding="utf-8")


def load():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def core():
    from cloud.config import Settings
    from cloud.identity import IdentityService
    from cloud.school_admin import SchoolAdminProvisioningService
    settings = Settings.load()
    if settings.mode != "emulator" or settings.project_id != "demo-think-grow":
        raise SystemExit("demo emulator only")
    identity = IdentityService(settings)
    db = identity.db
    fixture = {"school": {"id": SCHOOL_ID, "name": SCHOOL_NAME}, "teachers": {}, "classes": {}, "students": {}}

    # school + school admin ---------------------------------------------------
    db.collection("schools").document(SCHOOL_ID).set({"school_id": SCHOOL_ID, "name": SCHOOL_NAME, "status": "active"})
    admin_email, admin_pw = "admin@example.invalid", password()
    SchoolAdminProvisioningService(identity).provision(
        {"email": admin_email, "name": "한마루", "school_id": SCHOOL_ID, "school_name": SCHOOL_NAME})
    uid = identity.auth.get_user_by_email(admin_email, app=identity.app).uid
    identity.auth.update_user(uid, password=admin_pw, email_verified=True, app=identity.app)
    fixture["schoolAdmin"] = {"login": admin_email, "password": admin_pw}

    # teachers ------------------------------------------------------------------
    def teacher(key, name, email, member=True):
        pw = password()
        s = Session(key)
        created = s.call("/api/essay/register", {"name": name, "login": email, "password": pw})
        tid = created["id"]
        if member:
            db.collection("schoolMemberships").document(tid).set({
                "school_id": SCHOOL_ID, "teacher_id": tid, "state": "active", "joined_at": NOW.isoformat(), "revision": 1})
        s.call("/api/essay/login", {"login": email, "password": pw})
        fixture["teachers"][key] = {"id": tid, "name": name, "login": email, "password": pw, "recovery": created["recovery_code"]}
        return s

    t1 = teacher("main", "류서진", "teacher1@example.invalid")
    t2 = teacher("second", "표나리", "teacher2@example.invalid")
    t3 = teacher("third", "마도윤", "teacher3@example.invalid")
    t4 = teacher("inactive", "곽시우", "teacher4@example.invalid")

    # classes and students ------------------------------------------------------------
    def make_class(session, key, name, grade, section, count, offset):
        room = session.call("/api/essay/class", {"name": name, "grade": grade, "section": section})
        students = []
        for i in range(count):
            nm = student_name(offset + i)
            st = session.call("/api/essay/student", {"class_id": room["id"], "name": nm, "number": str(i + 1)})
            students.append({"id": st["id"], "name": nm, "number": i + 1, "login": st["login"], "code": st["code"]})
        fixture["classes"][key] = {"id": room["id"], "name": name, "grade": grade, "section": section}
        fixture["students"][key] = students

    make_class(t1, "main", "5학년 1반", "5", "1", 22, 0)
    make_class(t1, "small", "3학년 늘봄반", "3", "1", 6, 11)
    make_class(t2, "second", "4학년 2반", "4", "2", 12, 5)
    make_class(t3, "third", "6학년 3반", "6", "3", 10, 17)
    # the second teacher's class has no students-visible quirks; inactive teacher owns none

    # the inactive teacher is suspended by the school admin
    db.collection("schoolMemberships").document(fixture["teachers"]["inactive"]["id"]).update({"state": "suspended"})
    db.collection("teachers").document(fixture["teachers"]["inactive"]["id"]).update(
        {"active": False, "deactivated_by": "school_admin:seed", "deactivated_at": NOW})

    fixture["secrets"] = [st["code"] for rows in fixture["students"].values() for st in rows]
    save(fixture)
    print("seeded core", {k: len(v) for k, v in fixture["students"].items()})
    return fixture


def main(parts):
    import importlib
    if "reset" in parts:
        seed_lib.reset_emulators()
    fixture = core() if "core" in parts else load()
    for name in parts:
        if name in ("core", "reset"):
            continue
        module = importlib.import_module("seed_" + name)
        module.run(fixture)
        save(fixture)
        print("seeded", name)


if __name__ == "__main__":
    ALL = ["reset", "core", "assess", "class", "guardian", "extra"]
    try:
        main(sys.argv[1:] or ALL)
    except ApiError as error:
        print("API error:", error)
        raise SystemExit(1)
