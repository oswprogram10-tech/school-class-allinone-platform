# A12 — PDF·활동지 주석: implementation report

Date: 2026-10-25
Cell: `A12-WORKSHEET-ANNOTATIONS-20261025`
Result: **implemented on local and cloud backends with a standalone workspace;
synthetic tests pass; not committed or deployed.**

## Implemented behaviour

### Local backend (`서버/essay_features.py`, `서버/essay_api.py`)

- Additive table `essay_worksheet_annotations` (`attachment_id`, optional
  `problem_id`/`assignment_id`, `page`, `x`, `y`, `width`, `height`, `kind`,
  `body`, `visibility`, `author_id`, timestamps) with a lookup index on
  `(attachment_id, problem_id, page)`; no schema version bump.
- `worksheet_annotations`:
  - resolves the attachment through the existing assignment snapshot/access
    helpers; rejects an unrelated attachment;
  - students get their own annotations plus teacher annotations with
    `visibility='student'`; the SQL now keeps their own `visibility='teacher'`
    note as well;
  - teachers get every annotation on the authorized attachment with author role.
- `worksheet_annotation_save`:
  - kind whitelist and body/page/coordinate bounds;
  - students cannot use `teacher_feedback`;
  - editing is author-only; a student cannot modify a teacher annotation;
  - audit `worksheet_annotation_save`.
- `worksheet_annotation_delete`: author-only, audit, and no deletion of another
  author's mark.
- API actions: `worksheet-annotations` (GET), `worksheet-annotation-save` (POST),
  `worksheet-annotation-delete` (POST).
- `서버/start_server.py` now mounts `/vendor/pdfjs/` from
  `cloud/site/vendor/pdfjs` and serves `.mjs` as JavaScript. No new dependency.

### Cloud backend (`cloud/learning_extensions.py`)

- Collection `worksheetAnnotations` with ids `wa_` (or preserved supplied id when
  editing); equivalent bounds and kind/visibility checks.
- Attachment authorization reuses `_read_problem_attachment` / assignment
  snapshot access, so a foreign teacher cannot read or annotate another owner's
  attachment.
- Student list applies the same rule: own annotations (any visibility) plus
  teacher `student`-visible annotations. This was corrected during verification
  after an initial version hid a student's own private note from that student.
- Teacher list returns all annotations; delete is author-only; students cannot
  create `teacher_feedback`.
- Actions registered in `READ_ACTIONS` / `WRITE_ACTIONS`:
  `worksheet-annotations`, `worksheet-annotation-save`,
  `worksheet-annotation-delete`.
- Backup: `worksheetAnnotations` is linked through owned attachment ids and
  marked `student_work`. Restore validation requires the attachment to belong to
  the owner scope; no PDF/image bytes are duplicated by this rule (attachment
  bytes already have their own storage rule).

### Workspace UI (`학생용_프로그램/worksheet.html`, `worksheet.js`)

- Reads `attachment_id`, optional `assignment_id`, and `problem_id` from the URL.
- Loads the existing authorized attachment bytes from `/api/essay/attachment` and
  renders:
  - PDF with the local `/vendor/pdfjs/pdf.mjs` module and local worker;
  - PNG/JPEG directly via an object URL.
- Click in text mode places a normalized point; drag in region mode creates a
  normalized rectangle. Page navigation re-renders the same normalized marks.
- Form supports kind (teacher additionally gets `teacher_feedback`), visibility,
  body, save, edit, and delete. Students see teacher annotations read-only and
  are told they cannot edit them. All values use `textContent`; there is no
  `innerHTML`, CDN, external viewer, or upload.
- Role note and marker colors distinguish teacher, student, teacher-only, and
  feedback marks.
- Attachment links: `renderAttachments(parent, attachments, assignmentId,
  problemId)` now adds `활동지 주석 열기` for PDF/PNG/JPEG and is called with both
  scope ids from the assignment report, student answer view, and problem editor.
  The href is absolute (`/학생용_프로그램/worksheet.html?...`) so the same helper
  also works from teacher pages; a relative href resolved under
  `/교사용_프로그램/` and returned 404. This was corrected during the
  post-implementation audit.

## Changed files

- `서버/essay_features.py`
- `서버/essay_api.py`
- `서버/start_server.py`
- `cloud/learning_extensions.py`
- `cloud/backup_scope.py`
- `cloud/backup_service.py`
- `학생용_프로그램/essay-extra.js`
- `학생용_프로그램/essay.js`
- `학생용_프로그램/worksheet.html` (new)
- `학생용_프로그램/worksheet.js` (new)
- `tests/test_essay_extensions.py`
- `tests/test_firebase_learning_extensions.py`
- `tests/test_stage6_ui_assets.js` (new)

## Verification

- `python -B -m py_compile` on touched Python files: passed.
- `python -B -m unittest discover -s tests -p test_essay_extensions.py`: **21 OK**.
  Covers teacher/student annotation creation, teacher visibility, student
  visibility of teacher-public annotations, own teacher-only note visibility,
  other-student exclusion, non-member/foreign attachment denial, and
  `teacher_feedback` restriction.
- `python -B -m unittest discover -s tests -p test_firebase_learning_extensions.py`:
  **50 OK**. Covers the same cloud rules, another teacher's denial, foreign
  student denial, own-private visibility, teacher full view, and delete.
- `python -B -m unittest discover -s tests -p test_firebase_backup.py`: **43 OK**;
  `test_firebase_backup_consistency.py`: **24 OK**.
- `node --test tests/test_stage6_ui_assets.js`: **6 pass**, including the
  worksheet action names, PDF.js local import, teacher-read-only rule, no
  CDN/`innerHTML`, and the absolute `/학생용_프로그램/worksheet.html?...` href
  (re-run after the audit fix).
- `node --test tests/test_essay_browser.js`: **28 pass**; `test_essay_assets.py`:
  **5 OK**; `test_firebase_cloud_ui.js`: **1 suite pass / 17 checks**.
- `node --check` on `worksheet.js`, `essay.js`, `essay-extra.js`: passed.

## Known limits and operational checks

- The PDF.js import and canvas rendering were **not exercised in a real browser**
  in this cell. The local mount/MIME and the cloud vendor assets were checked
  statically; a browser smoke test on Chrome/Edge and one tablet is still needed.
- Large PDFs are rendered one page at a time at a bounded scale; there is no
  continuous scroll, zoom control, text selection, search, print, or annotation
  list across pages.
- Normalized coordinates preserve relative position, not print registration. A
  different PDF renderer or a cropped scan can shift marks; there is no
  calibration step.
- No image rotation/EXIF handling, no OCR/handwriting interpretation, no
  annotation export, and no conflict detection between simultaneous editors.
  Last write wins per annotation; deletion is permanent (audited).
- Students can see teacher annotations only while they still have access to the
  attachment/assignment. Removing class access ends new reads, but stored
  annotations remain for the teacher and backup.
- No retention purge, accessibility review with a screen reader, or
  high-contrast/large-text verification was performed.
- Backup restore is synthetically verified; a production restore must confirm
  attachment ownership and annotation ordering.

## External licensing / operational conditions

PDF.js is already vendored in the repository with its license files; this cell
did not install or upgrade it. Teachers must only annotate files they are
authorized to use. No third-party annotation service, CDN, or upload is used.

## Deferred items and decisions needed

- Product decision: whether students should be able to submit an annotated copy
  or export marks; currently annotations are view-only metadata.
- Operational decision: browser/tablet support baseline and whether a
  calibration/rotation control is required for scanned worksheets.
- Privacy decision: retention period for student private notes and teacher
  feedback on attachments.

No commit, push, merge, deploy, package install, production-data access, or real
account test was performed.
