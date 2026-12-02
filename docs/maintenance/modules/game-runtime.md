---
feature_id: game-runtime
reviewed_commit: 177c82a99e95bf41a1396ef5c2501c2d6796aeb4
environments: [local, cloud]
entrypoints: [서버/game_runtime.py, 서버/game_api.py, 서버/game_supervisor.py, 교사용_프로그램/game-hub.html]
public_contracts: [GameRuntime.start, GameRuntime.stop, GameRuntime.release, GameRuntime.status, GameRuntime.health, GameRuntime.collect_results, proxy_ticket, verify_proxy_ticket, /api/games/status, /api/games/participation, /api/games/signal, /api/games/results, /api/games/<id>/close, /api/games/overview, /api/games/close-all, GameSupervisor]
read_first:
  - 서버/game_runtime.py
  - 서버/game_registry.py
  - tests/test_game_runtime.py
allowed_edits:
  - 서버/game_runtime.py
  - 서버/game_registry.py
  - 서버/game_api.py
  - 서버/game_supervisor.py
  - 교사용_프로그램/game-hub.js
  - 교사용_프로그램/game-hub.html
  - tests/test_game_*.py
  - tests/test_game_*.js
invariants:
  - 학생은 8000 인증 gateway를 거쳐서만 게임에 들어간다
  - 학급 연결(scope)과 프로세스 소유권 검사를 완화하지 않는다
  - 정적 게임은 엔트리 파일이 있을 때만 실행 중으로 보고한다
  - 게임 통합 검사는 격리된 자료 경로에서만 실행한다(기본 자료 경로면 거부)
deploy_paths:
  - "학교 zip: ROOT_DIRS의 게임_서버, 교사용_프로그램, 서버"
  - "Cloud Run: cloud/Dockerfile COPY(cloud/, version.json). GAME-V15(2026-12-02)부터 게임 폴더·EduWorld 자료는 들어가지 않는다"
quick_checks:
  - python -B -m unittest discover -s tests -p test_game_runtime.py
  - node --test tests/test_game_hub.js tests/test_game_gateway.js tests/test_game_security.js
related_checks: [tests/test_game_security.js, tests/test_game_hub.js, tests/test_game_gateway.js, tests/test_game_runtime.py, tests/test_game_registry.py, tests/test_edu_runner_build_copy.py]
---

# 게임 실행·소유권

로컬 교사 관제와 학생 인증 gateway, 온라인의 별도 게임 서비스 경계를 유지한다. 게임별 설치·서명/해시·격리·시작/종료/복구 및 권한을 변경 대상의 registry·installer·runtime·gateway와 함께 확인한다. README는 학생이 8000 인증 gateway를 사용하고 EduRunner가 별도 저장소를 가진다고 설명한다. [README](../../../README.md), [감사 §3, §6](../../architecture-stabilization-plan-2026-11-09.md).

**온라인과 설치판.** 온라인에서는 엔진을 띄우지 않는다. 다섯 게임은 마켓의 서버형 제품으로만 돌고, 온라인 관문은 `cloud/games_runtime.js`와 `cloud/server_game_gateway.js`다. 이 문서의 표는 설치판(`서버/`) 기준이다.

`source_games`, `installed_modules`, Hosting 파일과 `frontend_build`는 생명주기가 다르다. EduRunner는 `vite.config.ts`의 `publicDir`가 `public/`을 `frontend_build/`로 복사하므로 편집 원본은 `public/`이다. 브라우저는 `frontend_build` 사본을, 서버 규칙(`server.js:14`)은 `public` 사본을 쓰고 배포는 두 경로를 모두 싣는다. 따라서 둘 다 유지하며, 고친 뒤에는 `npm run build`로 다시 맞춘다. [사본 일치 시험](../../../tests/test_edu_runner_build_copy.py)이 두 사본이 같은지 확인한다(W4, PR #22). 실행 경로가 없던 `서버/game_module.py`와 그 시험은 W4(PR #21)에서, 옛 사본 `게임_서버/source_games/edu-runner-3d`는 PR #24에서 제거했다. 근거와 복구 명령은 [FILE_CLEANUP](../../../서버/FILE_CLEANUP.md)에 있다. `experiments/eduworld-3d-prototype`는 온라인 빌드에는 더 들어가지 않지만 LAN 사본이고 자료 묶음 도구(`scripts/eduworld_asset_pack.py`)가 읽는 원본 자료 폴더라 지우지 않는다. 검사 조건은 [검증 안내](../validation.md).

| 작업 유형 | 편집 원본·심볼 | 함께 확인할 경계 / 검사 |
|---|---|---|
| 실행·종료 | [game_runtime.py](../../../서버/game_runtime.py) `GameRuntime.start`, `stop`, `release` | scope·프로세스 소유권, [game hub 시험](../../../tests/test_game_hub.js) |
| 인증 gateway | 같은 파일 `proxy_ticket`, `verify_proxy_ticket` | 역할·메서드·경로 범위, [gateway 시험](../../../tests/test_game_gateway.js) |
| 게임 등록 | [game_registry.py](../../../서버/game_registry.py) `GameRegistry`, `GameModuleDescriptor` | `GameRuntime`의 descriptor와 패키징 목록 |
| 상태·health | [game_runtime.py](../../../서버/game_runtime.py) `health`, `status` | static 갈래는 엔트리 파일(`module_dir/entry_file`)이 있을 때만 healthy. 없으면 `status`가 `running: False`, `phase: "missing_entry"`이고 `start`는 학급 연결 저장 전에 503으로 거부한다(PR #23). 근거는 [STAB-HEALTH-STATIC](../../../.mece/cells/STAB-HEALTH-STATIC-20261111/REPORT.md). [runtime 시험](../../../tests/test_game_runtime.py) |
| 프로세스 계측 | 같은 파일 `process_metrics` | 유일한 원본. 시험은 `서버.game_runtime.process_metrics` 경로로 패치한다 |
| 학급 신호 | [class_signals.py](../../../서버/class_signals.py) `ClassSignalBoard`, `GET /api/games/signal`, [class-game-signal.js](../../../학생용_프로그램/class-game-signal.js) | 학생의 활성 학급 신호만 준다(P2). [신호 시험](../../../tests/test_class_signals.py) |
| 결과 내보내기·저장 | 엔진 `GET /api/results`([classroom_security.js](../../../서버/classroom_security.js) `sendResults`), `GameRuntime.collect_results`, [game_results.py](../../../서버/game_results.py) `GameResultStore`, `POST /api/games/<id>/results`, `GET /api/games/results` | 결과 경로는 런타임이 서명한 `results` 티켓으로만 열린다(교사 쿠키·학생·health 티켓은 거부). 저장은 추가 표 `game_results`만 쓰고 평가 표는 바꾸지 않는다. 학급 연결된 서버형 게임만 저장하고 정적 게임은 409(P3). [결과 시험](../../../tests/test_game_results.py) |
| 수업 게임 종료 | [game_api.py](../../../서버/game_api.py) `_close_lesson_game`, `POST /api/games/<id>/close`, 관제실 `stopLessonGame`·`forceStopLessonGame`, 학생 틀 `showClosing` | 순서는 `game_closing` 신호 → 결과 저장 → `stop`·`release` → `game_closed`(P4). 저장이 실패하면(정적 게임·이미 꺼진 서버의 409 제외) 서버를 끄지 않고 학생은 "곧 끝나요"에 머문다. `force: true`만 저장 없이 끄며, 관제실은 두 번 눌러야 보낸다. 학급 연결 해제는 담당 교사일 때만. [결과 시험](../../../tests/test_game_results.py), [game hub 시험](../../../tests/test_game_hub.js) |
| 서버 총괄 관리 | [game_supervisor.py](../../../서버/game_supervisor.py) `GameSupervisor.tick`, `overview`, `GET /api/games/overview`, `POST /api/games/close-all`, 관제실 `loadServerOverview`·`closeAllGames`, gateway `GameRuntime.note_student` | 1분마다 비정상 종료(우리가 끄지 않았는데 꺼진 엔진)를 한 번 기록하고 학생 틀을 닫는다. 학급에 연결된 서버형 게임은 학생 요청·실시간 연결이 30분 없으면 `close_game`으로 저장 후 끄고, 저장이 실패하면 켜 둔 채 10분 뒤 다시 시도한다. 공유 모드·정적 게임은 자동으로 끄지 않는다. 자원 경고(게임 메모리 1.5GB, 게임 CPU 80%, PC 남은 메모리 10%)는 알림만 한다. 현황·모두 끄기는 그 교사가 제어할 수 있는 게임만. [총괄 관리 시험](../../../tests/test_game_supervisor.py) |
| 설치판 호환 판정 | [local_compat.py](../../../cloud/local_compat.py) `check`, 온라인 제출 `_inspect_submission_bytes`·공유 스냅샷의 `local_compat` 필드, 마켓플레이스 `_game_row` | 클라우드 이미지는 `서버/`를 가져올 수 없어 설치판 규칙([game_installer.py](../../../서버/game_installer.py) `inspect_package`, [game_manifest.py](../../../서버/game_manifest.py) `validate_manifest_dict`)을 옮겨 둔 사본이다. 판정은 안내용이며 온라인 검토 규칙은 그대로다. 설치판 규칙을 바꾸면 이 파일도 같이 바꾼다. 규칙 표와 판정이 어긋나면 [호환 시험](../../../tests/test_local_compat_parity.py)이 실패한다(P5). P5 이전에 게시된 공유는 값이 없어 "설치판 호환 확인 전"으로 보인다 |
| 승인 증명서 | [market_certificate.py](../../../cloud/market_certificate.py) `issue`, `_publish_approved_game_share`의 `approval_certificate` 필드, 설치판 [game_crypto.py](../../../서버/game_crypto.py) `verify_market_certificate` | 승인된 정적 게임을 마켓에 게시할 때 게임 ID·버전·패키지 SHA-256·유형·승인 시각에 마켓 전용 Ed25519 키로 서명한다(P6). 비밀 키는 저장소에 두지 않고 운영자가 `THINKGROW_MARKET_CERT_KEY_ID`·`THINKGROW_MARKET_CERT_SEED`(32바이트 hex)로 넣는다. 둘 다 없으면 증명서 없이 게시되고, 한쪽만 있거나 형식이 틀리면 승인 전에 503 `MARKET_CERT_KEY_MISCONFIGURED`로 멈춘다. 설치판은 `TRUSTED_MARKET_CERT_KEYS`에 공개키를 넣기 전까지 모든 증명서를 거부한다. 서명 바이트 규칙이 양쪽에서 같아야 하며 [증명서 시험](../../../tests/test_market_certificate.py)이 한쪽에서 서명해 다른 쪽에서 검증한다 |

로컬 게임 통합 검사 전에는 essay DB만으로 전체 자료가 격리된다고 가정하지 않는다. `VoteRuntime.start`는 `VOTE_DB_PATH`가 없으면 저장소의 `서버/data/vote.sqlite3`을 사용하며, 기존 게임 시작 경로는 `CLASSROOM_GAME_DATA_DIR`를 저장소 하위로 지정한다. 현재 hub/stack 러너의 상속 환경·자동 설치·고정 포트·종료 요청까지 격리된 복사본에서 확인한 뒤 실행한다. 기존 작업 폴더에서 이 검사를 바로 실행하지 않은 근거와 필요한 경계는 [W0B 게임 검사 조사](../../../.mece/cells/STAB-W0B-GAME-20261109/REPORT.md)에 기록했다. 실제 자료를 읽어 검증하지 않았다.
