# A10 — 익명 답안 비교·수업용 큰 화면

Date: 2026-10-25
Cell: `A10-ANONYMOUS-COMPARISON-20261025`
Status: implementation and synthetic verification complete; not committed or deployed.

## Goal

Let a teacher select submitted answers from the existing assignment report and
project them as anonymous cards on a classroom big screen, while keeping names,
student IDs, scores, levels, private feedback, and internal identifiers out of
the public payload. This is separate from the already completed
`A10-INQUIRY-STUDENT-ACTIVITIES-20261025` cell.

## Required behaviour

- Add a teacher-only candidate listing for one assignment that reuses the
  existing analyze/assignment access checks. Candidate rows may show names to
  the signed-in teacher only.
- Create a presentation session from 1–40 selected submitted/resubmission-complete
  answers. Snapshot the selected current version bodies at creation time.
- Shuffle cards and label them only `답안 1`, `답안 2`, …; the public payload
  contains only title, created/expiry timestamps, card label/body/word count/
  truncation flag, and a fixed notice.
- Generate a high-entropy token, store only its SHA-256 digest, show the token
  once at creation, and never return it from list/detail responses.
- Expire sessions after 5–120 minutes, default 45; allow only the owner teacher
  to revoke; a revoked or expired session returns 404.
- Serve the public view unauthenticated but read-only, with `Cache-Control:
  no-store`, `Referrer-Policy: no-referrer`, and `X-Content-Type-Options:
  nosniff`. Local and cloud behaviour must agree.
- Render the public page with text nodes only; no `innerHTML`, no third-party
  scripts, no analytics, and no indexable/referrer-leaking defaults.
- Add an explicit warning that free-text answers can contain a name and that the
  teacher must review before projecting; do not claim perfect anonymization.
- Keep the existing comparison, grading publication, permissions, privacy, and
  classroom flows unchanged.

## Verification

Local service and public-route tests; cloud service and public-route tests;
one Node UI scenario for candidate selection, create, one-time URL/preview, and
revoke; a static check on the public HTML; listed regressions; syntax,
UTF-8/BOM/replacement-character, and trailing-whitespace checks.

## Out of scope / prohibited

No schema version bump beyond the additive table/collection, no new menu,
package install, production data, real account, commit, push, merge, or deploy.
No claim that names inside answer text are removed. No public feed, chat,
student messaging, score display, ranking, or diagnostic label. Preserve A01,
A02, A03, A04, A05, A06, A07, A08, A09, A10 inquiry, and stage 4 marketplace work.
