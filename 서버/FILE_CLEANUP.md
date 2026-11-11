# 실행 파일 정리 (2026-10-14)

현재 웹 프로그램의 실행 경로와 서버 라우팅을 확인한 뒤 정리했다. 영구 삭제 없이 프로젝트 밖 `outputs/미사용파일_보관_20261014_01/originals`에 상대 경로 그대로 보관했다. 목록·SHA256은 보관함의 manifest.json 및 supplement.json에 있다.

## 정리 범위

- `8번_골목`, `스마트_도넛_카운티`, `피코_파크`: 통합 실행기에서 사용하지 않는 옛 독립 원본·Godot 소스·의존성. 현재 웹 게임은 교사/학생 폴더에 보존.
- 교사 Java 4개·학생 Java 2개: 현재 브라우저 실행에 없는 Android 확장 코드. 복구 보관.
- 학생 폴더와 학생 donut 폴더의 qrcode.min.js: 해당 화면에서 로드하지 않는 중복 라이브러리. 교사용 QR 라이브러리는 보존.
- 서버/game_sdk.js: URL 세 별칭이 이미 게임_서버/game_sdk.js 하나를 제공하므로 중복 원본만 보관.
- 서버/통합_시뮬레이터.html: 통합 서버에 공개되지 않고 현 폴더 구조에 맞지 않는 옛 시연 도구. 복구 보관.
- 교사/학생 옛 이름 HTML·피코 학생/스튜디오·도넛 학생 복제본: 원본을 보관하고 현재 페이지로 연결하는 작은 별칭으로 대체. 쿼리/해시 유지.
- 도넛 `/student.html` 서버 주소: 현재 학생용_프로그램/donut/index.html을 직접 제공하여 실행 코드 원본을 하나로 통합. 기존 주소 유지.
- 한글 게임 실행 배치: START_GAME_SERVER.bat을 호출하는 작은 별칭으로 통합.

원본 77개 파일의 보관 해시를 확인했다. 이는 제거한 Git 파일 수와 다르며, 옛 피코 의존성과 교체 전 원본을 포함한다.

## 보존

생각쑥쑥, 기존 웹 게임 세 종류·미니게임, 사용 중인 라이브러리/샘플 퀴즈, Code.gs, 실제 SQLite·백업·접속 정보, 실행 중인 합성 시험 서버, tests와 CI·문서는 보존했다. Desktop 원본과 기존 검토 ZIP도 변경하지 않았다. `node_modules`는 실행 의존성이므로 현재 피코 모듈의 것은 유지한다. `tests/tmp`는 실행 중인 시험 DB를 포함하므로 정리 대상에서 제외했다.

검증: launch.py --check, 신규 Python 경로/리소스 검증 4건, Node 도넛 원본 통합/별칭 검증 2건 통과. 실제 PC/학교 네트워크의 전체 게임 플레이 검증은 별도다.

## 복구

시험 서버/사용 중인 프로그램을 정상 종료하고 복구 대상 원본의 해시를 manifest와 대조한다. `originals` 아래 필요한 파일·폴더를 프로젝트의 동일 상대 경로에 복사한다. 이미 존재하는 별칭을 덮어쓸 때는 먼저 현재 파일을 보관한다. 폴더 전체를 강제 덮어쓰거나 실제 DB를 대체하지 않는다. 옛 Android/Godot 기능을 재개할 때 해당 소스 팩과 필요한 의존성을 함께 복구한다.

정리 당시 GitHub 반영·main 병합·배포는 실행하지 않았다. 후속 구현과 함께 검토 브랜치에 반영할 수 있지만 운영 승인과는 구분한다.

# 사용하지 않는 게임 모듈 추상화 제거 (2026-11-11, W4)

`서버/game_module.py`(`BaseGameModule`, `StaticGameModule`, `ProcessGameModule`, `process_metrics`)와 그 단위 시험 `tests/test_game_module_runtime.py`를 제거했다. 게임 실행·상태·health는 2026-10-16 도입 때부터 `서버/game_runtime.py`의 `GameRuntime`이 맡아 왔다.

- 확인한 것: 정적·동적 import(`importlib`, `__import__`), 게임 등록, CLI, CI 워크플로, 로컬 패키지(`scripts/build_release.py`)와 Cloud 이미지 목록 어디에서도 이 모듈을 불러오지 않는다. 설치 모듈은 별도 프로세스로 실행되므로 이 파일을 import하는 경로가 없다. 학교 설치본에 이 파일이 남아 있어도 불러오는 곳이 없다.
- 함께 바꾼 것: EduWorld 통합 준비 도구(`experiments/eduworld-3d-prototype/tools/local_integration_patch.py`)와 그 시험의 컴파일 목록, 적용 기록 패치(`integration/thinkgrow-local-gateway.patch`)에서 이 파일 부분만 뺐다. 이 도구와 기록 패치는 통합이 이미 main에 반영되어 있어 제거 전에도 main에 다시 적용되거나 역적용되지 않았다. `docs/antigravity/feature-upgrade/04b-game-content.md`의 읽을 목록도 고쳤다.
- 남은 관찰: 실행 경로인 `GameRuntime.health`의 static 갈래도 엔트리 파일이 없을 때 healthy를 돌려준다. 이번 제거와 별개로 재현 근거를 갖춰 다룬다.

복구: 제거 직전 main `0368e417`에서 같은 경로로 되돌린다.

```
git checkout 0368e417 -- 서버/game_module.py tests/test_game_module_runtime.py experiments/eduworld-3d-prototype/tools/local_integration_patch.py experiments/eduworld-3d-prototype/tests/local_gateway.test.py experiments/eduworld-3d-prototype/integration/thinkgrow-local-gateway.patch
```

# 옛 EduRunner 원본 사본 제거 (2026-11-11, W4 후속)

`게임_서버/source_games/edu-runner-3d`(추적 파일 26개)를 제거했다. EduRunner의 실행·배포 원본은 `교사용_프로그램/edu-runner-3d`이고, 그 안에서 편집 원본은 `public/`, 브라우저용 사본은 `frontend_build/`다(사본 일치 시험 `tests/test_edu_runner_build_copy.py`).

- 확인한 것: 지운 폴더는 옛 사본이었다. `game-rules.js`와 `package.json`은 원본과 같았지만 `game.js`(12줄 추가·7줄 삭제만큼), `play.html`, `vite.config.ts`는 달랐고, `server.js`에는 데이터 폴더와 `classroom_security` 처리가 없었다. 코드·시험·CI·게임 등록·Cloud Run 목록에서 이 경로를 쓰는 곳이 없다. Hosting 준비(`scripts/firebase_prepare.py` `PRIVATE_PARTS`의 `source_games`)는 원래 제외하고 있었다.
- 영향: 학교 zip은 `게임_서버`를 통째로 싣기 때문에, 이 폴더의 점으로 시작하지 않는 파일 25개가 이번부터 빠진다. 학교 설치본에서는 이 사본을 실행하지 않았다.
- 함께 바꾼 것: `cloud/PHASE6_OPERATIONS.md`의 EduRunner 원본 경로 칸. 날짜가 박힌 조사 기록(`docs/offline-app/game-modularization-github-evidence-2026-11-01.json` 등)은 당시 SHA를 가리키므로 그대로 둔다.
- 남긴 것: 같은 `source_games`의 다른 정적 게임 원본 4종(colorful-lab, drawer-sort, edu-road, shape-clippers)은 설치 모듈을 다시 빌드할 원본이라 유지한다.

복구: 제거 직전 main `68c0cf64`에서 같은 경로로 되돌린다.

```
git checkout 68c0cf64 -- 게임_서버/source_games/edu-runner-3d
```
