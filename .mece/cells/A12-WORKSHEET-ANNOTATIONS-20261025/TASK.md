# A12 — PDF·활동지 주석

Date: 2026-10-25
Cell: `A12-WORKSHEET-ANNOTATIONS-20261025`
Status: implementation and synthetic verification complete; not committed or deployed.

## Goal

Let teachers and students place notes and region marks on an existing PDF/image
attachment while preserving page, normalized coordinates, source file identity,
author role, and separate student/teacher visibility. The original file is never
modified, and no annotation is uploaded to an external service.

## Required behaviour

- List/save/delete annotations keyed to an authorized attachment and optional
  problem/assignment scope.
- Validate page 1–500, normalized x/y in 0..1, optional width/height in 0..1,
  kind in `text`/`drawing`/`teacher_feedback`, body ≤2000 characters, and
  visibility in `student`/`teacher`.
- Teacher authorization: attachment owner or an attachment present in an
  assignment snapshot the teacher may read. Student authorization: active class
  membership and the attachment present in an assigned assignment snapshot.
- Student read rule: `author_id = me OR (visibility = 'student' AND
  author_role = 'teacher')`. A student's own teacher-only note remains visible to
  that student. Another student's note is never returned.
- Student write rule: create only `text`/`drawing`; cannot create
  `teacher_feedback`; cannot edit/delete another author's annotation.
- Teacher read rule: all annotations on the authorized attachment, regardless of
  visibility or author.
- Create additive local table `essay_worksheet_annotations`; cloud collection
  `worksheetAnnotations`; teacher-scoped backup rule linked through owned
  attachments.
- Standalone teacher/student workspace that renders PDF pages locally with the
  existing PDF.js assets, renders images directly, supports click text notes and
  drag rectangle marks, page navigation, edit/delete, and role-aware read-only
  teacher feedback for students.
- Add an `활동지 주석 열기` link to PDF/image attachments in the existing
  assignment/problem attachment renderer, carrying assignment and problem scope.
- Keep existing attachment download authorization, assignment grading, and
  student answer flows unchanged.

## Verification

Local and cloud service tests for visibility, authorization, validation, and
ownership; backup scope and restore consistency; static UI checks for local
PDF.js/no-CDN/no-`innerHTML`; JavaScript/Python syntax checks; UTF-8 and
whitespace checks. Synthetic attachments only.

## Out of scope / prohibited

No PDF editing/saving, OCR, handwriting recognition, automatic grading, ink
export, external annotation service, cloud file upload, new attachment format,
or student-to-student visibility. No public annotation feed, messaging, score, or
teacher-annotation editing by students. No package install, production data, real
account, commit, push, merge, deploy, or schema version bump.
