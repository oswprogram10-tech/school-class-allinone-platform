# Server-game lifecycle phase-2 run

Package: phase2-synthetic-srv 0.1.0 (synthetic, never executed)
Scope: in-memory service + mock Cloud Build/Run. Real isolated runtime is BLOCKED/unverified.

| Stage | Result | Scope | Evidence |
| --- | --- | --- | --- |
| real isolated runtime | BLOCKED | real | No local container runtime is configured or proven; Docker pulls/builds are forbidden in this phase. \| Cloud Build/Run is forbidden and no real execution was attempted. \| Non-root user, read-only rootfs, no host mount, private network namespace, CPU/memory/PID limits, and automatic teardown were not proven together. |
| submit -> quarantine | PASS | instance | submission=sub-srv-cff98cb410cf4bdaacaec1da9f9ac832, bytes=1246, storage=server-game-quarantine/sub-srv-cff98cb410cf4bdaacaec1da9f9ac832/52153f53e1e9517cc78f873fc876e4165cc2d566a60e06e508cd505dcfdd7e45/package.zip |
| reviewer separation | PASS | instance | author self-review denied; non-reviewer denied |
| independent review | PASS | instance | decision=approved_for_build |
| mock build | MOCK_PASS | instance | digest=us-central1-docker.pkg.dev/thinkgrow-phase2-synthetic/untrusted-games/g-52153f53e1e9517cc78f873f@sha256:0061caeeacf958524f13d7462f9573acea8af55d0be9c4edf40a30cb0c578370, requests=1 (in-memory mock only) |
| approval / digest binding | PASS | instance | approval digest == mock build digest (f40a30cb0c578370) |
| mock deploy | MOCK_PASS | instance | service=tg-game-phase2-synthetic-49233a65c220f41f678d1ada, no real Cloud Run call |
| approved-digest mismatch | PASS | instance | ticket issuance rejected with RUNTIME_IMAGE_MISMATCH |
| ticket issuance | PASS | instance | teacher and student tickets issued with class/game/version scope |
| ticket exchange | PASS | instance | teacher session=2ba4d149…, student session=30dc97a2… |
| gateway authorize | PASS | instance | teacher/student origin=https://phase2-synthetic-srv-abc123.us-central1.run.app (mock id token) |
| ticket negative boundaries | PASS | instance | reuse, expiry, cross-class, cross-game, tamper, wrong session all denied |
| stop | PASS | instance | GAME_ROOM_CLOSED on HTTP ticket issue and gateway authorize |
| revocation | PASS | instance | GAME_REVOKED on ticket issue and gateway authorize after reviewer revoke |
| disabled flag | PASS | instance | SERVER_GAMES_DISABLED on issue and authorize |
| audit trail | PASS | instance | 7 audit records in memory |
| static validation / valid synthetic package | PASS | instance | files=4, hash=52153f53e1e9517c… |
| manifest validation | PASS | instance | allowed engine node:20, port 3000 |
| path traversal / zip slip | PASS | instance | ZIP_SLIP_DETECTED |
| symlink entry | PASS | instance | SYMLINK_REJECTED |
| prohibited binary extension | PASS | instance | 금지된 바이너리/실행 파일 확장자입니다: helper.exe |
| secret scan | PASS | instance | 잠재적 비밀키/자격증명이 감지되었습니다 (OPENAI_API_KEY): config.js |
| zip bomb / expansion cap | PASS | instance | ZIP_BOMB_DETECTED |

## Real-scope statement

- Cloud Build/Run: not called.
- Docker: not started.
- Uploaded teacher code: never executed.
- `THINKGROW_SERVER_GAMES_ENABLED` remained `0` throughout. The lifecycle test uses an instance-local synthetic gate stub; no production runtime was enabled.
- Real isolated execution remains BLOCKED until non-root, read-only rootfs, no host mount, private network namespace, CPU/memory/PID limits, and automatic teardown are proven together.