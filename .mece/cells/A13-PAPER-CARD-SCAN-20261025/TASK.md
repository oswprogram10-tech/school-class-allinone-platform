# A13 — 종이 카드 스캔 시험용 프로토타입

Date: 2026-10-25
Cell: `A13-PAPER-CARD-SCAN-20261025`
Status: revised to a server-backed class/activity session, implemented and
synthetically tested on both backends; not committed or deployed. Hardware
(camera/printer/QR) validation remains unverified.

## Goal

Provide an independent teacher-device prototype that prints synthetic student and
answer QR cards, reads them with a local camera or manual fallback, requires
teacher confirmation, and tallies only confirmed scans — without uploading data,
touching student records, or claiming reliable accuracy.

## Required behaviour

- A standalone page under `교사용_프로그램/` reachable from the teacher
  `자료 준비` navigation.
- Generate 1–60 synthetic student cards (prefix + zero-padded number) and up to
  12 answer cards from comma-separated values; encode only `{v:1, kind, ...}`.
- Render QR locally with the existing `qrcode.min.js`; offer browser print with
  controls hidden.
- Parse/validate card payloads strictly; reject wrong version, unknown kind,
  empty/overlong fields, malformed JSON, arrays, and non-objects.
- Read cards by:
  - camera via `getUserMedia` + `BarcodeDetector` when available;
  - a selected image file when `BarcodeDetector` is available;
  - manual paste of QR content as the universal fallback.
- Show camera/manual status, release camera tracks on stop, and never request a
  camera when the browser cannot detect codes.
- Treat a student card as the current student; an answer card applies to that
  student. Refuse an answer before a student card.
- Put every scan in a teacher-confirmation queue. Only `확인` moves it to the
  result; `취소` discards it. Mark repeated student/answer pairs as duplicates.
- Show per-student answers, answer counts, duplicate count, and a local CSV
  download. Reset is explicit and confirmed.
- State prominently that accuracy is not guaranteed, that a teacher must confirm,
  and that the result is not an official grade/record.
- No network request, upload, storage API, account integration, analytics, or
  external script/font.

## Verification

Node unit tests for payload round-trip/rejection, bounded card generation,
duplicate-aware tally, camera-track release, confirmation gating, and static
offline/no-upload guarantees; JavaScript syntax checks; navigation/asset checks;
UTF-8 and whitespace checks. No real camera, printer, or QR scan was performed.

## Out of scope / prohibited

No real student data, official scoring, grade export, attendance, OMR/bubble
sheet processing, handwriting recognition, answer-key validation, cloud sync,
multi-device session, account login, analytics, external card service, or
accuracy claim. No backend/schema change, package install, production data, real
account, external upload, commit, push, merge, or deploy.

## Follow-up scope (2026-10-25, revision 2)

The first scope above produced a fully offline prototype whose cards contained a
synthetic label such as `S01` and never touched a class roster. That prototype is
superseded by a server-backed flow that is still teacher-confirmed and still
refuses to claim accuracy:

- The teacher must select one of their own authorized classes and may link an
  activity from that same class; a browser cannot invent a class or activity.
- The server mints one opaque, single-use token per active student. The QR
  payload is only `{"v":2,"kind":"student","t":"<token>"}`; it contains no name,
  student number, class, score, or answer, and the token is not recyclable.
- The server stores only a SHA-256 digest of each token. The printable token is
  returned once in the creation response.
- Scanning resolves the token against the selected session and class. A scan is
  held only in `sessionStorage` for the current tab until the teacher presses
  `확인`; confirmation is transactional and consumes the token. Unknown,
  other-class, already-used, duplicate, and misread cards are surfaced as
  explicit warnings rather than silently accepted.
- Answer cards remain the class-wide v1 payload (`{"v":1,"kind":"answer",...}`)
  and are never consumed.
- `BarcodeDetector`, camera, image-file, and manual paste remain supported with
  the same no-OCR/no-upload rule. Missing `BarcodeDetector` falls back to manual
  input.
- Local SQLite stores sessions/cards/responses in additive tables;
  `paperCardSessions` and `paperCardTokens` are added to the cloud backup scope.
  Confirmed results are server-side; unconfirmed scans are lost when the tab
  closes.

The original prototype's offline-only guarantee is intentionally replaced: this
revision sends same-origin relative `/api/essay/paper-card-*` requests, but never
uses an external URL, OCR, handwriting recognition, or file upload.
