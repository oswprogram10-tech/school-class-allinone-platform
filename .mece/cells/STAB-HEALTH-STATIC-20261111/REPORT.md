# STAB-HEALTH-STATIC-20261111 · 정적 게임 health가 엔트리 파일 없이도 정상으로 나옴

- 작업자: Claude Code (Opus 5.5), 2026-11-11 KST
- 기준 SHA: main `68c0cf64d600c85a4636b5ddbdbb4e46166d2ffe` (W4 정리 PR #22 병합 후)
- 상태: **병합 완료**. PR #23(CI: Classroom run `42957652084`, Firebase run `42957652086` 통과), 옛 EduRunner 사본 제거 PR #24(Classroom run `42968536948`, Firebase run `42968536687` 통과)와 함께 main `586cdb4b`. 두 병합 뒤 그래프는 PR #25(main `4d57419b`, Classroom run `42976029286`, Firebase run `42976029379` 통과)로 다시 맞춤. 사용자 승인 "수정안대로 진행". 브랜치 `claude/static-health-20261111`(작업 폴더 `D:/ThinkGrow-Work/thinkgrow-static-health`, main `68c0cf64`에서 시작)
- 자료: 임시 폴더의 합성 모듈만 사용. 실제 설치 모듈·DB·학생 자료를 읽지 않음
- 재현 스크립트: `C:\Users\oswtv\AppData\Local\Temp\claude\5fd93f09b944aa25\3f11b654-4195-47dc-a110-189ef89507d9\scratchpad\health\repro_static_health.py` (작업 폴더 경로를 인자로 받음, `python -B`로 실행해 `__pycache__`를 남기지 않음)

## 1. 원인

`서버/game_runtime.py` `GameRuntime.health`의 static 갈래(267–275행):

```python
if desc and desc.runtime_type == "static":
    if desc.module_dir:
        entry = desc.module_dir / desc.entry_file
        if entry.is_file():
            return {"gameId": key, "status": "healthy"}
    return {"gameId": key, "status": "healthy"}   # 파일이 없어도 같은 값
```

엔트리 파일을 확인하지만 결과와 상관없이 healthy를 돌려준다. `status`의 static 갈래는 이 값으로 `running`과 `phase`를 정한다(`"running": bool(h)`, `"phase": "healthy" if h else "stopped"`).

## 2. 재현 결과 (합성, 로컬 Windows, Python 3.12)

| 경우 | `health` | `status` running / phase | 게이트웨이 `/play/<key>/index.html` |
|---|---|---|---|
| A. 설치형 정적 모듈, 엔트리 있음 (대조) | healthy | True / healthy | 200 |
| B. 레지스트리를 읽은 뒤 `index.html` 삭제 (다시 읽지 않음) | **healthy** | **True / healthy** | **404** "에셋을 찾을 수 없습니다." |
| C. B 다음 `registry.reload()` | — | 목록에서 빠짐 (설치 검증 `validate_module_files`가 엔트리 파일 없음을 거부) | — |
| D. 기본 정적 게임 `fraction_blitz`, `word_match`. `게임_서버/games/<key>` 폴더가 없음 (`module_dir=None`) | **healthy** | **True / healthy** | **404** "모듈 디렉터리를 찾을 수 없습니다." |

상태 응답과 실제 파일 제공이 어긋난다. 설치형은 다시 읽으면 목록에서 빠지지만, 서버가 떠 있는 동안 파일이 지워지거나 옮겨지면 다시 읽을 때까지 정상으로 보인다. 기본 게임은 정의가 코드 안에 있어서 폴더가 없어도 목록에 남으므로, 계속 정상으로 보인다.

현재 저장소에는 두 기본 게임 폴더와 엔트리가 모두 있다. 학교 패키지는 `게임_서버`를 통째로 싣는다(`build_release.py` `ROOT_DIRS`). 현재 패키지에서 바로 생기는 문제는 아니다.

## 3. 영향 (코드 읽기)

| 사용처 | 영향 |
|---|---|
| `서버/game_api.py` `/api/games/participation` (학생) | `running`이 참인 게임을 학생 참여 목록에 넣는다 → 학생이 누르면 404. 이 목록에는 서버 엔진과 설치형 모듈만 들어가고 기본 정적 게임(`fraction_blitz`, `word_match`)은 처음부터 빠진다 |
| `서버/game_api.py` `/api/games/status` (교사) → `교사용_프로그램/game-hub.js` 설치 모듈 카드 | "🟢 실행 중"으로 표시되고 학생 주소를 안내한다 |
| `서버/inquiry_service.py` 탐구 미션 확인 | `is_running`이 참으로 나온다 |
| `GameRuntime.start` static 갈래 | 파일 확인 없이 학급 연결을 저장하고 `start → healthy`를 기록한다 |

## 4. 수정 (승인됨, 커밋 `fc22e811`)

1. `health` static 갈래: `module_dir`가 있고 엔트리 파일이 있을 때만 healthy, 그 밖에는 `None`
2. `status` static 갈래: 엔트리가 없으면 `running: False`, `phase: "missing_entry"` (기존 `stopped`과 구분해 원인을 보이게 함)
3. `start` static 갈래: 엔트리가 없으면 학급 연결을 저장하기 전에 `RuntimeErrorResponse("게임 파일을 찾을 수 없습니다. 모듈을 다시 설치해 주세요.", 503)`를 내고 `start → missing_entry` 이벤트를 남김. 기존 연결은 바꾸지 않음
4. `game-hub.js`: `phases`에 `missing_entry:'게임 파일 없음'`을 넣고, 설치 모듈 카드는 `phase==='missing_entry'`일 때 "⚠ 게임 파일 없음"으로 표시
5. 시험 (`tests/test_game_runtime.py`, 합성 임시 폴더): 위 A·B·D 경우와 참여 목록 제외, `start` 거부 시 연결 미저장

권한·경로 검사는 바꾸지 않는다. 엔트리가 있는 정적 게임의 응답은 지금과 같다.

## 5. 커밋

| 커밋 | 내용 |
|---|---|
| `fc22e811` | 위 수정 1~5. `서버/game_runtime.py`(정적 엔트리 확인 함수 `_static_entry_present` 추가, health·status·start), `교사용_프로그램/game-hub.js`(표시 2곳), `tests/test_game_runtime.py`(`StaticEntryHealthTests` 4건) |
| `a71f9a4e` | `graphify update .`: 노드 42,447개, 연결 91,340개, 묶음 1,843개 |

## 6. 검사 (로컬, Windows, Python 3.12)

| 검사 | 결과 |
|---|---|
| 새 시험을 수정 전 코드에서 먼저 실행 | 4건 모두 실패(health가 healthy, 참여 목록에 누락 게임 포함, start가 거부하지 않음). 실패 이유가 문제와 같음을 확인 |
| `test_game_runtime` 전체 | 19건 OK |
| `test_game_*.py` 전체 | 132건 중 오류 1건: `test_game_execution_status` setUpClass가 새 작업 폴더에 없는 `dist/`에 임시 폴더를 만들려다 실패. `dist/`(git 무시 폴더)를 만든 뒤 8건 OK |
| `test_review_game_regressions` 5, `test_classroom_server` 13 | OK |
| `test_firebase_inquiry` | 21건 중 `test_13_inquiry_engine_game_entry_join_and_ticket_flow`가 HTTP 응답 시간 초과(5초)로 오류. 단독으로 실행하면 통과. 수정 전 코드(W4 정리 브랜치 `bd325b34`, main과 같은 내용)에서도 똑같이 실패. 이 시험은 `cloud/inquiry_service.py` 경로만 거치고 로컬 게임 runtime을 쓰지 않으므로 이번 수정과 관계없음. W4 전체 회귀(같은 날 오전)에서는 통과했으므로 순서·부하에 따른 로컬 문제로 봄. PR #23 Classroom CI는 통과 |
| JS `test_game_hub.js` 11, `test_game_gateway.js` 10 | OK |
| 학급 연결 해제(`release`) | 엔트리가 없어도 해제됨(코드 확인: 정적 갈래에 엔트리 검사 없음) |
