# Instructions — Cell C

1. Inspect the existing server-game service and infrastructure document before
   changing code. Record existing diffs and blocking conditions.
2. Build exactly one synthetic package in the test itself. Summarize its files
   and behaviour in the report; do not use a real user upload.
3. Use an in-memory store and mock Cloud Build/Run. Every mock-derived digest or
   state must be labelled `mock` in output and report.
4. Exercise submitter/reviewer separation, file/path/symlink/zip checks,
   approved-digest mismatch, disabled flag, expired/reused/wrong-scope tickets,
   and stop/revocation on HTTP and WebSocket paths.
5. Browser test: real Chrome/CDP, synthetic HTTP/WS upstream, iframe sandbox,
   parent cookie/Authorization non-leakage, and UI interaction that changes
   synthetic game state.
6. Real isolated execution is only a pass if non-root, read-only rootfs, no
   host mount, private network namespace, CPU/memory/PID limits, and automatic
   teardown are all proven locally. Otherwise report blocked/unverified.
7. Never set production flags, call Cloud Build/Run/Firebase, or start Docker
   pulls/builds. Write `REPORT.md` with mock and real scopes separated.
