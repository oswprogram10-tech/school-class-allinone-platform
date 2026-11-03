# Instructions — Cell A

1. Work only in the repository root. Preserve every existing diff.
2. Use loopback only. Start engines through `createGateway`; use synthetic
   session cookies and a synthetic backend that implements `authorize`,
   `lease`, `checkpoint`, and `exchange` under `/internal/engines/`.
3. Launch one isolated Chrome profile per role (teacher/student) with temporary
   user-data directories. Do not use Playwright or install packages.
4. Pass each role through `/engine-launch` so gateway token exchange and cookie
   issuance run. Then use the real teacher/student entry pages.
5. Perform at least one real UI input per engine and assert a corresponding
   state change in both student and teacher views. Use keyboard/pointer/CDP
   input, not direct engine API state mutation.
6. Verify teacher-UI stop where the engine exposes one. If an engine has no stop
   control, record it as a gap instead of pretending.
7. Verify return links and reconnect/refresh recovery. Verify a student session
   cannot open a teacher page and a different class cannot reuse the cookie.
8. Close only processes and browser profiles started by this cell. Never use
   `-StopAll` or kill existing emulator/service processes.
9. Save logs under `.mece/runs/game-execution-phase2-20261030/` and write
   `REPORT.md` with one row per engine.
