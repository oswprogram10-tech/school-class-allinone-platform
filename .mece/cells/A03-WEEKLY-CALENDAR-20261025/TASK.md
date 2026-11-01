# A03 — 교사·학생 주간 달력 (저장된 일정만)

Date: 2026-10-25
Cell: `A03-WEEKLY-CALENDAR-20261025`
Status: implementation and synthetic verification complete; not committed or deployed.

## Goal

Attach a weekly calendar to the existing `수업하기` area for teachers and to the
existing `내 수업` area for students, built only from schedule data the product
already stores. The calendar must never present an invented timetable, invented
class meeting times, or fabricated due dates.

## Required sources

- Evaluation assignments: `starts_at` (start) and `due_at` (deadline), with the
  existing computed `state`.
- General tasks: `due_at` only.
- Announcements: `published_at` only, and only published announcements.

Explicitly excluded because no schedule time is stored: inquiry activities, game
placement, class timetable/periods, and any subject-slot model.

## Required behaviour

- Teacher: aggregate the accessible classes the existing session already exposes;
  fetch class-scoped general tasks and announcements per class; tolerate one class
  or one source failing without hiding successful rows.
- Student: use the existing unscoped general-task and announcement endpoints and
  the student assignment list; never call teacher class-scoped endpoints.
- Week navigation (previous / this week / next) without shifting real events.
- Show local times, source labels, class name where available, and the real
  assignment/task/announcement status.
- Report items whose schedule field is missing instead of dropping them silently.
- Report partial source failure as a warning, never as an empty week or zero
  activities.
- State that inquiry, games, and timetable slots are not placed.
- Open existing screens: assignment list/answer view, general tasks, announcements.
- Responsive and high-contrast CSS consistent with the existing shell.

## Verification

Synthetic Node harness covering teacher stored sources, student sources,
week navigation, partial failure, and complete failure; regressions for the A10
student home, inquiry entry, and the existing essay browser suite; syntax and
whitespace checks.

## Out of scope / prohibited

No timetable schema, no fabricated periods, no package installs, no production
data or real accounts, no commits, pushes, merges, or deploys. Preserve A01, A02,
A06, A08, A09, A10, and the stage 4 marketplace work.
