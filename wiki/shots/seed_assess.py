"""Assessment data: teacher setup, curriculum, questions, assignments, answers, grading."""
import copy
from datetime import datetime, timedelta, timezone
import sys
from seed_lib import ROOT, env_db, teacher_session, student_session, ApiError
sys.path.insert(0, str(ROOT / "tests"))
from test_firebase_assessment_data import reviewed_problem, synthetic_package  # noqa: E402
from cloud.account_setup import defaults  # noqa: E402

NOW = datetime.now(timezone.utc)

CONFIGS = {
    "essay": ({}, "서술형", "증발과 끓음"),
    "multiple_choice": ({"options": [{"id": "choice-a", "text": "증발"}, {"id": "choice-b", "text": "응결"}, {"id": "choice-c", "text": "동결"}],
                         "correct_option_id": "choice-a", "max_score": 10}, "객관식", "물의 상태 변화"),
    "true_false": ({"correct_answer": True, "max_score": 10}, "참·거짓", "물의 순환"),
    "short_answer": ({"canonical_answer": "증발", "max_score": 10}, "단답형", "물의 상태 변화"),
    "fill_in_blank": ({"blanks": [{"id": "gap-a", "canonical_answer": "증발", "max_score": 10}]}, "빈칸 채우기", "물의 순환"),
    "matching": ({"left_items": [{"id": "animal-camel", "text": "낙타"}, {"id": "animal-bear", "text": "북극곰"}],
                  "right_items": [{"id": "home-desert", "text": "사막"}, {"id": "home-ice", "text": "빙하"}],
                  "pairs": [{"left_id": "animal-camel", "right_id": "home-desert"}, {"left_id": "animal-bear", "right_id": "home-ice"}],
                  "points_per_pair": 5}, "짝짓기", "동물과 서식지"),
    "ordering": ({"items": [{"id": "egg-stage", "text": "알"}, {"id": "frog-stage", "text": "올챙이"}, {"id": "adult-stage", "text": "개구리"}],
                  "max_score": 10}, "순서 잇기", "생물의 한살이"),
}


def setup_teacher(session, school_label):
    document = defaults()
    document.update(school=school_label, acknowledged=True)
    session.call("/api/essay/teacher-setup-save", {"revision": 0, "complete": True, "document": document,
        "policy": {**{k: "로컬 합성 시험 정책" for k in ("purpose", "items", "retention", "contact", "deletion_procedure",
                                                       "backup_retention", "consent_procedure", "confirmation_note")}, "approved": True},
        "cloud_approvals": {"school_processing": "approved", "overseas_storage": "approved", "public_endpoint": "approved",
                            "approver": "합성 담당자", "reference": "로컬 합성 시험"}})


def run(fx):
    identity, db = env_db()
    t = teacher_session(fx, "main")
    setup_teacher(t, "가상초등학교")
    t2 = teacher_session(fx, "second"); setup_teacher(t2, "가상초등학교")
    t3 = teacher_session(fx, "third"); setup_teacher(t3, "가상초등학교")

    package = synthetic_package(count=4)
    package["release"]["title"] = "합성 교육과정 자료(예시)"
    preview = t.call("/api/essay/curriculum-preview", {"package": package})
    t.call("/api/essay/curriculum-import", {"package": preview["package"], "preview_hash": preview["preview_hash"], "reviewed": True})
    standards = t.call("/api/essay/curriculum?query=SYN-ASSESS")["standards"]
    fx["standards"] = [s["id"] for s in standards]

    main_class = fx["classes"]["main"]["id"]
    kinds = list(CONFIGS)
    assignments = []
    # (kind, days ago published, due in days)
    plan = [("essay", 24, -17), ("multiple_choice", 19, -12), ("true_false", 13, -6), ("short_answer", 12, -5),
            ("fill_in_blank", 6, 3), ("matching", 4, 5), ("ordering", 2, 6), ("essay", 1, 7)]
    for index, (kind, ago, due) in enumerate(plan):
        cfg, label, unit = CONFIGS[kind]
        payload = copy.deepcopy(reviewed_problem(fx["standards"][index % len(fx["standards"])]))
        title = f"{label} · {unit}" if index != 7 else "관찰한 내용 서술하기"
        payload["problem"].update(title=title, question_type=kind, question_config=cfg, unit=unit,
                                  grade="5", model_answer="증발", subject="과학")
        if kind == "fill_in_blank":
            payload["problem"]["body"] = "물이 기체가 되는 현상을 [[blank:gap-a]]이라고 합니다."
        elif kind != "essay":
            payload["problem"]["body"] = "물이 눈에 보이지 않게 공기 중으로 날아가는 현상에 대한 문제예요."
        problem = t.call("/api/essay/problem", payload)
        starts = NOW - timedelta(days=ago)
        assignment = t.call("/api/essay/assignment", {"problem_id": problem["id"], "class_id": main_class,
                            "starts_at": starts.isoformat(), "due_at": (NOW + timedelta(days=30)).isoformat()})
        db.collection("assignments").document(assignment["id"]).update({"created_at": starts})
        assignments.append({"id": assignment["id"], "problem_id": problem["id"], "kind": kind, "title": title, "ago": ago, "due": due})
    fx["assignments"] = assignments

    # answers: older assignments mostly submitted and graded, newer partly
    students = fx["students"]["main"]
    sessions = [student_session(s) for s in students]
    texts = ["햇볕을 받으면 물이 증발하여 수증기로 공기 중에 날아가므로 물이 줄어듭니다.",
             "물이 줄어든 까닭은 햇볕 때문에 물이 따뜻해져서 증발했기 때문이에요.",
             "컵 속 물의 높이가 낮아졌고, 물이 수증기가 되어 날아간 것 같아요.",
             "물이 사라졌어요. 증발이라고 배웠어요."]
    answers_for = {"multiple_choice": {"selected_option_id": "choice-a"}, "true_false": {"selected": True},
                   "short_answer": {"answer": "증발"}, "fill_in_blank": {"blanks": {"gap-a": "증발"}},
                   "matching": {"pairs": [{"left_id": "animal-camel", "right_id": "home-desert"}, {"left_id": "animal-bear", "right_id": "home-ice"}]},
                   "ordering": {"ordered_ids": ["egg-stage", "frog-stage", "adult-stage"]}}
    submitted_counts = {0: 20, 1: 19, 2: 18, 3: 17, 4: 12, 5: 8, 6: 3, 7: 1}
    detail_cache = {}
    for index, assignment in enumerate(assignments):
        count = submitted_counts[index]
        for sidx in range(count):
            session = sessions[sidx]
            body = texts[sidx % len(texts)]
            payload = {"assignment_id": assignment["id"], "body": body, "submit": True, "expected_version": 0}
            if assignment["kind"] != "essay":
                payload["structured_answer"] = answers_for[assignment["kind"]]
                payload["body"] = ""
            try:
                session.call("/api/essay/answer", payload)
            except ApiError as error:
                if sidx == 0:
                    print("answer failed:", assignment["kind"], error)
                break
    # grade and publish the first two assignments for everyone who submitted
    for assignment in assignments[:2] + assignments[2:3]:
        subs = t.call(f"/api/essay/submissions?assignment_id={assignment['id']}")
        rubric_ids = [r["id"] for r in subs["problem"].get("rubrics", [])]
        graded = 0
        for row in subs["students"]:
            version = (row.get("version") or {}).get("id")
            if not version or row.get("submission_status") != "submitted":
                continue
            graded += 1
            scores = {rid: (5 if (graded + i) % 3 else 4) for i, rid in enumerate(rubric_ids)}
            res = t.call("/api/essay/grade", {"answer_version_id": version, "scores": scores,
                         "feedback": "관찰한 내용을 구체적으로 써서 좋아요. 다음에는 낱말을 더 정확히 써 보아요.", "confirm": True})
            if graded <= 14 and assignment is not assignments[2]:
                t.call("/api/essay/publish", {"grading_id": res["grading_id"]})
        print("graded", assignment["title"], graded)
    for assignment in assignments:  # real due dates after the answers are in
        db.collection("assignments").document(assignment["id"]).update(
            {"due_at": (NOW + timedelta(days=assignment["due"])).isoformat()})
