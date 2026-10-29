# Server-game browser lifecycle (synthetic gateway)

Started: 2026-10-29T22:33:23.052Z
Finished: 2026-10-29T22:33:48.750Z
Scope: local synthetic HTTP/WS upstream + isolated Chrome/CDP; mock ticket exchange; no Cloud Build/Run, Docker, Firebase or uploaded code.

| Check | Result | Detail |
| --- | --- | --- |
| teacher parent page has synthetic auth cookie | PASS |  |
| teacher exchange presents the correct role and sandboxed iframe | PASS | role=teacher, parent=blocked, sandbox=allow-scripts allow-forms |
| teacher iframe cannot read the parent auth cookie | PASS | cookie=blocked |
| teacher game iframe source does not contain the one-time ticket | PASS |  |
| student parent page has synthetic auth cookie | PASS |  |
| student exchange presents the correct role and sandboxed iframe | PASS | role=student, parent=blocked, sandbox=allow-scripts allow-forms |
| student iframe cannot read the parent auth cookie | PASS | cookie=blocked |
| student game iframe source does not contain the one-time ticket | PASS |  |
| teacher and student use distinct one-time gateway sessions | PASS |  |
| student UI move updates HTTP state and teacher WebSocket view | PASS | moves=1, http=true, ws=2 |
| gateway strips browser cookie and Authorization before upstream HTTP | PASS | status=200, isolated=true |
| upstream HTTP/WS receives only scoped synthetic gateway context | PASS |  |
| launch screen exposes role-specific return destinations | PASS |  |
| teacher UI stop is reflected to student through WebSocket | PASS |  |
| revoked student HTTP request is denied before reaching the upstream | PASS | status=403, upstream_moves=1 |
| revoked student WebSocket is closed by gateway reauthorization | PASS |  |
| teacher and student UI return links reach role-specific destinations | PASS |  |

Status: **passed**
Real isolated package execution remains BLOCKED/unverified; this browser exercise validates only the synthetic gateway contract.
