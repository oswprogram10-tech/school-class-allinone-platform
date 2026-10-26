# A17 — 공동 교사 수업자료 작업공간

Date: 2026-10-25
Cell: `A17-CO-TEACHER-LESSON-WORKSPACE-20261025`
Status: implementation and synthetic verification complete; not committed or deployed.

## Goal

Turn teacher-owned lesson templates into a small co-teacher workspace with
explicit owner/editor permissions, optimistic conflict detection, immutable
change history, and restore — without creating a public feed, student messaging,
or a second lesson-material store.

## Required behaviour

- Reuse `lesson_templates` (local SQLite) / `lessonTemplates` (Firestore).
  Add `revision`, `updated_at`, `updated_by`.
- Owner-only editor sharing for up to 20 active teachers. Sharing replaces the
  current editor list; the owner is always excluded from the grant list but keeps
  full access. Accept either explicit teacher ids (existing API) or teacher login
  ids resolved server-side to active teacher accounts.
- Owner and editor can list/detail/edit a shared template. Built-in templates
  remain read-only and must be cloned first.
- Save requires `expected_revision`; mismatch returns 409. A successful save
  increments the revision, records editor/time, writes an immutable snapshot, and
  audits the change.
- Revision history returns at most 50 snapshots, newest first, with editor name
  and a `current` marker. Restore requires the current revision and a snapshot id
  belonging to that template; it writes a new revision whose content equals the
  chosen snapshot and audits the restore.
- A co-editor's flow save may reference the owner's problems/activities, but not
  a third teacher's private material.
- UI: list role/owner labels; edit title/overview with `expected_revision`; owner
  sharing by login list; editor list; revision table; restore; explicit 409
  reload guidance. No student-facing surface.
- Preserve the existing lesson-flow save/re-run behavior, built-in template
  content, class permissions, grading, and privacy flows.

## Verification

Local and cloud service tests for sharing, editor access, owner-only sharing,
stale-revision conflict, history ordering, restore, audit, and flow reference
authorization; backup scope/consistency; static UI checks for the edit/share/
history/restore wiring and 409 handling; JavaScript/Python syntax checks; UTF-8
and whitespace checks. Synthetic data only.

## Out of scope / prohibited

No student access, public/class feed, comments, chat, notifications, co-editor
messaging, real-time collaborative cursors, field-level merge, ownership
transfer, template deletion, per-editor granular permissions, revision diff view,
binary material upload, or cross-school sharing. No schema version bump, package
install, production data, real account, external upload, commit, push, merge, or
deploy.
