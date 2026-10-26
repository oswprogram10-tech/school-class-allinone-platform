# Game admission Origin failure — 2026-10-24

## Cause and reproduction

The user's actual engine-launch page returned `허용되지 않은 접속 주소입니다.`. Both configured service origins were correct. The public Hosting document used `Referrer-Policy: no-referrer`, and the game entry uses an HTML POST form to the different Cloud Run origin. The Fetch Standard's [request Origin header algorithm](https://fetch.spec.whatwg.org/#append-a-request-origin-header) makes the serialized Origin null for this policy on this navigation request.

A two-origin, loopback-only real-browser reproduction sent no real user credentials. With the original response policy, the destination received `Origin: null`, no Referer, and rejected the origin. With the same HTTP policy plus a document `strict-origin` meta policy, it received the source origin and an origin-only Referer and accepted the origin. The fixture is `repro_server.py`.

## Correction and verification

Added document `strict-origin` metadata to `cloud/site/cloud-games.html` and `cloud/site/game-entry.html`. The builder also emits the teacher game-hub alias from the former page. Three generated HTML files changed; the other 304 outputs matched the preceding release. No API or origin allowlist was changed.

- Existing Firebase foundation tests: 14 passed.
- Hosting release: `1792819259820000`; changed public file hashes and sizes matched the build.
- Cloud Run active revision remains `think-grow-api-00037-6dp`.
- Actual engine-launch requests still reject null and foreign Origin with 403 and a non-existent synthetic ticket from the allowed Origin with 401.
- The user's existing Alley8 classroom room was already open. After refreshing the document and preserving the selected class, the normal teacher entry opened the actual Alley8 teacher host and visibly displayed `서버 연결됨`.
- No room restart, code rotation, classroom roster change, or student gameplay was performed. The report deliberately omits real room codes and class identifiers.

Machine-readable evidence: `verification.json`. Actual student admission and multiplayer gameplay remain untested by this fix.
