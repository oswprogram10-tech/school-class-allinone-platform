# A07 — 문항별 공통 오답·재지도 묶음

Date: 2026-10-25
Cell: `A07-CHOICE-DISTRIBUTIONS-20261025`
Status: implementation and synthetic verification complete; not committed or deployed.

## Goal

Extend the existing teacher class-analysis screen so that, for the same question
version, the teacher can see which stored choices students actually selected,
which students selected each choice, and which stored unit/explanation evidence
should be re-taught. The teacher then explicitly selects students and assigns an
existing remedial problem. Nothing is diagnosed or grouped automatically.

## Required behaviour

- Group responses by the same question version: problem, evaluation mode,
  rubrics, question type, stored question config, response schema version, and
  body. An edited option set must not merge with the previous option set.
- Show distributions only for question types whose stored config defines single
  choices:
  - `multiple_choice`: stored option ID/text and the stored correct option ID;
  - `true_false`: 참/거짓 and the stored correct boolean.
- Do not invent options, option text, or a correct answer. If the stored config
  is missing or malformed, state that no distribution can be built.
- Use the latest submitted answer per active class member, including answers
  that are not graded yet; the existing confirmed-grade records stay unchanged.
- Exclude non-responses from the option shares and report their count.
- Report unrecognized selections separately instead of adding them to any option.
- Exclude submitters who are not current active class members and report the
  count.
- Apply the existing date filter to the submission day.
- Show only stored `unit` and `explanation` as re-teaching evidence. Never create
  a diagnostic label, ability label, or automatic concept name.
- Let the teacher choose one option, then explicitly select the students from
  that option, then assign a remedial problem through the existing
  `remedial-assign` endpoint.
- Hide the distribution while a single-student filter is active and explain how
  to see the class distribution.
- Keep the existing score/level/feedback analysis, standards evidence card,
  authorization, and privacy behaviour intact.

## Verification

Local and cloud synthetic tests for stored option text/correct flags, latest
version wins, non-response/unrecognized/inactive exclusion, ungraded
observations, confirmed-grade records, period filtering, version separation, and
absence of diagnostic fields; one Node UI scenario for distribution rendering
and teacher-selected remediation; all listed regressions; syntax and whitespace
checks.

## Out of scope / prohibited

No schema, endpoint, package install, production data, real account, commit,
push, merge, or deploy. No automatic grouping, automatic assignment, diagnostic
labels, or invented answer keys. Preserve A01, A02, A03, A06, A08, A09, A10, and
the stage 4 marketplace work.
