"""Synthetic cases for the reflection-summary and support-profile golden (W3 step 5).

The cases replay through the same harness as the help-request golden
(tests/golden_help_requests.py): a seeded synthetic class world, the in-memory
Firestore fake used by the service tests, a fixed clock, and per-step results
or errors, ordered storage writes and audit calls. They were recorded into
tests/fixtures/student_support_golden_w3.json from LearningExtensionsService
before the pure rules moved. Synthetic data only.
"""
try:
    from tests.golden_help_requests import ACTORS, R, W, reflection, run_case
except ImportError:
    from golden_help_requests import ACTORS, R, W, reflection, run_case

ACTORS.setdefault("admin", {"id": "u_admin", "role": "admin"})

__all__ = ["CASES", "run_case"]


def summary(actor="alice", assignment_id="assign_1"):
    return R(actor, "reflections-summary", {"assignment_id": assignment_id})


def save(actor="alice", **payload):
    body = {"class_id": "class_1", "student_id": "s_charlie"}
    body.update(payload)
    return W(actor, "support-profile-save", body)


def profile(actor, **query):
    return R(actor, "support-profile", query)


def stored_profile(key_class, key_student, **fields):
    """A stored profile under document id key_class__key_student; fields may disagree with the id."""
    class_id, student_id = key_class, key_student
    doc = {"id": f"{class_id}__{student_id}", "class_id": class_id, "student_id": student_id,
           "preferred_response_mode": "drawing", "extended_due_at": None, "approved_hint_id": "",
           "tts_enabled": True, "dictionary_enabled": False, "configured_by": "t_alice",
           "updated_at": {"$ago": 60}}
    doc.update(fields)
    return ["supportProfiles", f"{class_id}__{student_id}", doc]


def CASES():
    cases = []

    def add(name, steps, setup=()):
        cases.append({"name": name, "kind": "flow", "args": {"setup": list(setup), "steps": steps}})

    # ---- reflections summary
    add("summary with latest choice per student and names", [summary(), summary("alice", "assign_3")], setup=[
        reflection("r1", "assign_1", "s_charlie", "need_help", "2026-11-11T00:10:00+00:00"),
        reflection("r2", "assign_1", "s_charlie", "confident", "2026-11-11T00:20:00+00:00"),
        reflection("r3", "assign_1", "s_david", "confused", "2026-11-11T00:05:00+00:00"),
        reflection("r4", "assign_1", "s_david", "need_help", "2026-11-11T00:01:00+00:00"),
        reflection("r5", "assign_1", "", "need_help", "2026-11-11T00:30:00+00:00"),
        reflection("r6", "assign_1", "s_unknown", "need_help", "2026-11-11T00:30:00+00:00"),
        reflection("r7", "assign_1", "s_gina", "maybe", "2026-11-11T00:30:00+00:00"),
        reflection("r8", "assign_3", "s_charlie", "need_help", {"$ago": 5}),
    ])
    add("summary ties keep the first reflection read", [summary()], setup=[
        reflection("r_b", "assign_1", "s_charlie", "need_help", "2026-11-11T00:10:00+00:00"),
        reflection("r_a", "assign_1", "s_charlie", "confident", "2026-11-11T00:10:00+00:00"),
        reflection("r_c", "assign_1", "s_david", "confident", None),
        reflection("r_d", "assign_1", "s_david", "need_help", ""),
    ])
    add("summary with more answers than active students", [summary()], setup=[
        reflection(f"r{i}", "assign_1", f"s_x{i}", "confident", "2026-11-11T00:10:00+00:00") for i in range(5)
    ])
    add("summary with no reflections and other classes", [summary(), summary("bob", "assign_2"),
                                                         summary("alice", "assign_draft")])
    add("summary access checks", [
        summary("bob"), summary("co_read"), summary("co_assign"), summary("charlie"), summary("nobody"),
        summary("alice", "bad id"), summary("alice", "missing"), summary("alice", ""),
        R("alice", "reflections-summary", {}), summary("no_uid"),
    ])

    # ---- support profile save
    add("save profile and overwrite", [
        save(preferred_response_mode="drawing", tts_enabled=True, dictionary_enabled="yes",
             approved_hint_id=" hint_1 ", extended_due_at="2026-11-20T00:00:00+00:00", note="그림으로 답하기"),
        profile("alice", class_id="class_1", student_id="s_charlie"),
        profile("charlie", class_id="class_1"),
        save(), profile("charlie", class_id="class_1"),
        save(preferred_response_mode="voice_alternative", extended_due_at={"days": 2}, tts_enabled=0),
        save("co_assign", student_id="s_david", preferred_response_mode="mixed"),
    ])
    add("save validation order", [
        save("charlie"), save("nobody"), save(class_id="bad id"), save(student_id=""),
        save(class_id="class 1", preferred_response_mode="nope"),
        save("bob", note="ADHD 지원"), save("bob", note="Deficit"), save("bob", extra=["자폐"]),
        save("bob", preferred_response_mode="nope"), save("bob", preferred_response_mode=None),
        save("bob"), save("co_read"), save("co_revoked"), save("alice", student_id="s_eve"),
        save("alice", student_id="s_frank"), save("alice", student_id="s_ghost"),
        save("alice", class_id="class_arch", student_id="s_gina"),
        save(approved_hint_id="h" * 65), save(approved_hint_id="h" * 64), save(approved_hint_id=123),
        save(approved_hint_id=None), save(preferred_response_mode="TEXT"),
        save(note="진단 없음"), save(student_id="s_david", flag=True, count=0),
    ])

    # ---- support profile read
    add("student reads own profile", [
        profile("charlie", class_id="class_1"), profile("charlie", class_id="class_1", student_id="s_charlie"),
        profile("charlie", class_id="class_1", student_id="s_david"), profile("charlie"),
        profile("charlie", class_id="class_2"), profile("charlie", class_id="bad id"),
        profile("frank", class_id="class_1"), profile("david", class_id="class_1"),
        profile("gina", class_id="class_1"), profile("gina", class_id="class_2"),
        profile("eve", class_id="class_2"),
    ], setup=[stored_profile("class_1", "s_charlie", extended_due_at="2026-11-20"),
              stored_profile("class_1", "s_gina", class_id="class_2"),
              stored_profile("class_2", "s_gina", student_id="s_charlie"),
              stored_profile("class_2", "s_eve", updated_at="2026-11-10T00:00:00+00:00")])
    add("teacher reads class profiles", [
        profile("alice", class_id="class_1", student_id="s_charlie"),
        profile("alice", class_id="class_1", student_id="s_david"),
        profile("alice", class_id="class_1"), profile("alice", student_id="s_charlie"), profile("alice"),
        profile("bob", class_id="class_1", student_id="s_charlie"),
        profile("alice", class_id="class_1", student_id="s_eve"),
        profile("alice", class_id="class_1", student_id="s_frank"),
        profile("co_read", class_id="class_1", student_id="s_charlie"),
        profile("co_assign", class_id="class_1", student_id="s_charlie"),
        profile("alice", class_id="class_1", student_id="s_gina"),
        profile("bob", class_id="class_2", student_id="s_eve"),
        profile("no_uid", class_id="class_1", student_id="s_charlie"),
    ], setup=[stored_profile("class_1", "s_charlie"),
              stored_profile("class_1", "s_gina", student_id="s_other"),
              stored_profile("class_2", "s_eve", updated_at=None)])
    add("other roles", [
        profile("admin", class_id="class_1", student_id="s_charlie"), profile("nobody", class_id="class_1"),
        profile("bare", class_id="class_1"), save("admin"),
    ])
    return cases
