"""Single source of the classroom (essay) start-up script order.

The LAN server (서버/start_server.py, served as /<role folder>/essay-app.js) and
the online Hosting build (scripts/firebase_prepare.py) bundle these files in
this order. Each file still runs as its own classic script, so order matters:
app-dialog.js comes first and essay-offline.js belongs to the student bundle
only. Online-only scripts are appended by firebase_prepare after this list.
essay-dashboard.js (the teacher's first screen) uses essay.js top-level names,
so it comes right after essay.js. The other essay-<screen>.js files moved out of
essay.js (essay-weekly-calendar.js, essay-problem.js, essay-ai-authoring.js,
essay-student-answer.js, essay-student-home.js, essay-student-courses.js) follow
it for the same reason.

inquiry.js (the teacher "together inquiry lab" screen) is a mount()/unmount() module
that uses essay.js globals, so it comes after COMMON and after qrcode.min.js.
"""

STUDENT_DIR = "학생용_프로그램/"
DIALOG = (STUDENT_DIR + "app-dialog.js",)
STUDENT_ONLY = (STUDENT_DIR + "essay-offline.js", STUDENT_DIR + "class-game-signal.js")
COMMON = tuple(STUDENT_DIR + name for name in (
    "essay.js", "essay-dashboard.js", "essay-weekly-calendar.js", "essay-problem.js", "essay-ai-authoring.js",
    "essay-student-answer.js", "essay-student-home.js", "essay-student-courses.js", "essay-extra.js",
    "essay-toolkit.js", "essay-picture-password.js"))
TEACHER_ONLY = (STUDENT_DIR + "essay-setup.js", "교사용_프로그램/qrcode.min.js",
                "교사용_프로그램/inquiry.js")
TAIL = tuple(STUDENT_DIR + name for name in (
    "essay-foundation.js", "essay-curriculum.js", "essay-stage2.js", "essay-stage3.js", "essay-stage4.js"))


def essay_script_paths(teacher):
    """Repository-relative script paths for one role, in execution order."""
    if teacher:
        return DIALOG + COMMON + TEACHER_ONLY + TAIL
    return DIALOG + STUDENT_ONLY + COMMON + TAIL
