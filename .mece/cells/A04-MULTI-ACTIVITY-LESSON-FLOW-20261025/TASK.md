# A04 — 여러 활동을 묶는 수업 흐름 저장·재실행

Date: 2026-10-25
Cell: `A04-MULTI-ACTIVITY-LESSON-FLOW-20261025`
Status: implementation and synthetic verification complete; not committed or deployed.

## Goal

Let a teacher store an ordered lesson flow ("도입 질문 → 탐구 → 게임 → 마무리 성찰")
on an existing lesson template and re-run the same flow in another class, without
editing or duplicating the original problems, inquiry activities, or games.

## Required behaviour

- Keep the current `lesson_templates` model and add an optional flow; do not create
  a second lesson system or a new top-level menu.
- Flow steps use existing objects only:
  - `assignment`: one teacher-owned, non-archived problem;
  - `inquiry`: one teacher-owned inquiry activity, cloned as a definition into the
    target class at run time;
  - `game`: a game id, optionally with an existing teacher-owned reflection
    problem; otherwise create the existing game reflection assignment.
- Reject duplicate sources within one flow and cap the flow length.
- Builtin templates are read-only: clone first, then save a flow.
- Run in a target class only where the teacher has assign permission.
- Ask for a run key; a repeated key returns the stored result and never re-creates
  steps. Use a ledger on both backends.
- Record each step as `created` or `failed`. Never hide a failure and never retry a
  failed step automatically. Report `completed`, `partial`, or `failed`.
- Default new flow runs to draft in the UI so the existing learning-review gate
  applies to non-draft assignment creation.
- Re-running must not mutate the source problem, source inquiry activity, source
  game, source class, or template sessions.
- Show saved steps, add/remove, save, target class, optional start/due, draft
  choice, run key handling, and per-step results in both local and cloud teacher
  UIs. Prevent running unsaved edits.

## Verification

Local and cloud synthetic tests for save/load/has_flow, cross-class run, draft
status, inquiry-definition-only clone, source isolation, replay idempotency, failed
step reporting, builtin-template rejection, foreign-source rejection, and class
permission denial. Backup coverage tests for the new collection. One Node UI
scenario for load → add → unsaved-run guard → save → run → partial result. Syntax,
compile, whitespace, and listed regressions.

## Out of scope / prohibited

No public sharing, cross-teacher flow library, student messaging, or feed. No
automatic scheduling, timetable, or period model. No per-step retry button or
background job. No production data, real account, package install, commit, push,
merge, or deploy. Preserve A01, A02, A03, A05, A06, A07, A08, A09, A10, A14, A15,
and A16 behaviour.
