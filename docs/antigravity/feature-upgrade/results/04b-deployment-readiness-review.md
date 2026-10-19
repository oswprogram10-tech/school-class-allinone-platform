# 4B 후속 검증 및 GitHub·Firebase 반영 가능 여부

작성일: 2026-10-19 (한국 시간)
제품: 생각쑥쑥 3.1 · Stable 1.0
판정: 학급 전환 결함을 로컬에서 수정하고 집중 시험 통과. GitHub 반영은 원격 main과 로컬 main이 분기되고, Firebase 배포는 인증 갱신 실패 및 재실행 에뮬레이터의 loopback 오류로 보류.

## 검증 결과

- 전체 Python: **727개 실행, 661개 통과, 66개 건너뜀, 실패·오류 0**, 438.978초. 기본 임시 경로 문제를 피하도록 테스트 프로세스의 tempfile 경로만 저장소 내부 `.test-temp`로 지정했다.
- Node 게임·브라우저 회귀: **56/56 통과**, 건너뜀 없음. 이전에 소켓 제한으로 생략했던 실제 Pico HTTP/WebSocket 인증도 실행됐다.
- `python -B scripts/firebase_local.py test`: **종료 코드 0**. `demo-think-grow`의 기본 점검 22개 및 회귀 시험 213개 통과. Auth·Firestore·Storage·Hosting 에뮬레이터는 시험 뒤 정상 종료됐다.
- 에뮬레이터의 세션 철회 동작 한계 1건은 남아 있다. 실제 운영 환경에서의 토큰 철회를 이번 실행으로 검증한 것은 아니다.
- 에뮬레이터 실행 목록에는 신규 `test_game_content.py`의 실제 SDK 통합 경로가 포함되어 있지 않다. 전체 Python에 포함된 해당 시험은 모의 DB를 사용하므로 신규 4B 종단간 검증을 대신하지 않는다.
- 기존 전체 워킹 트리 공백 검사에는 `학생용_프로그램/essay-extra.js:417`의 파일 끝 빈 줄 1건이 남아 있다. 제품 동작 결함과는 별개다.

### 학급 전환 결함 수정 후 재검증

- 교사용 온라인 게임 관제실의 문항 게임 카드에 `학급 연결 해제` 동작을 추가했다. 기존 서버의 소유 교사 권한 검사와 `release_game` API를 이용하므로 방/세션을 닫고 모드 범위를 해제한다.
- `tests/test_game_content.py`에 실제 `GameService.release_game`을 호출하는 회귀를 추가했다. 비소유 교사의 거부, 학급 범위 해제, 기존 세션 종료, 두 번째 학급에서 시작 성공을 확인했다.
- 수정 후 집중 결과: `test_game_content.py` **7/7 통과**; Node 게임·브라우저 **55 통과, 1 건너뜀**(OS loopback 소켓 제한); 관련 JavaScript 구문 검사 및 Cloud 빌드 소스 검사 통과.
- 전체 Python 727개(661 통과, 66 건너뜀)와 Firebase 에뮬레이터 22개 기반 확인/213개 회귀 성공은 수정 전에 수행한 결과다. 수정 후 전체 Python은 다시 돌리지 않았다.
- 수정 후 Firebase 에뮬레이터 재시험은 같은 `python -B scripts/firebase_local.py test`에서 `WinError 10013` loopback 연결 거부로 시작 전에 중단됐다. 에뮬레이터를 시작하지 못했다.

## 배포 전 수정 사항 — 온라인 문항 게임 학급 전환 불가

우선순위: P1.

같은 교사가 첫 학급에서 `question-quiz` 방을 시작하고 닫은 뒤 두 번째 학급에서 같은 모드를 시작하면 409 `SCOPE_CONFLICT`가 발생한다.

- `cloud/game_content.py:200`: 게임 모드 ID 하나를 키로 `gameScopes`를 사용한다.
- `cloud/game_content.py:216`: 다른 학급의 연결이 남아 있으면 새 시작을 거부한다.
- `cloud/game_service.py:525`: `stop_game`은 방과 콘텐츠 세션을 종료하지만 연결을 해제하지 않는다. 기존 게임의 명시적 연결 해제 정책 자체는 유지된 상태다.
- `cloud/site/cloud-games.js:38`: 콘텐츠 게임 분기가 연결 해제 버튼이 만들어지는 지점 전에 `continue`한다.
- `cloud/site/cloud-game-content-teacher.js`: 종료 기능만 있으며 연결 해제 동작은 없다.

합성 메모리 DB와 실제 `GameService.stop_game` 구현을 연결해 재현한 결과:

```text
stopped_room: stopped
scope_remains: True
second_class_start: 409 SCOPE_CONFLICT
```

기존 단위 시험의 `Games.stop_game` 대역은 성공 응답만 반환하므로 이 조합 결함을 잡지 못했다. 교사 관제실에 기존 서버 연결 해제 API를 부르는 UI를 추가했고, 실제 `GameService.release_game`와 모의 Firestore를 결합한 서비스 회귀로 첫 학급 해제 후 두 번째 학급 시작 및 다른 교사의 해제 거부를 확인했다. 수정은 로컬 워킹 트리에만 있다. emulator의 신규 4B 직접 통합 경로와 실제 공개 UI는 아직 재검증 전이다.

## GitHub 및 Firebase 접근

| 항목 | 확인 결과 |
|---|---|
| 로컬 Git | `main`, HEAD `5882220`; 커밋 작성자 이름·이메일 설정 존재 |
| GitHub 연결 도구 | 대상 비공개 저장소에서 `push=true`, `admin=true`; `main` 존재 확인 |
| 로컬/원격 기준점 | 로컬 `main` HEAD `58822208541bcaf561b004ccf9d5caabbb55c76b`는 원격에 존재하지 않는다. 로컬 추적 `origin/main`은 `2358d6301f633783eff26cc28a8eea3c49015702`; 현재 GitHub `main`은 `00f34f7eb7c227c2290c6b27daf8e6ef0f7ffd9a`로 기준점 이후 11개 원격 커밋이 확인됐다. 로컬 `HEAD` 또한 추적 `origin/main` 이후 4개 커밋을 포함한다. 따라서 양쪽 브랜치가 분기되어 단순 push는 불가능하며, 원격 변경을 통합한 뒤 반영해야 한다. |
| 터미널 Git 원격 조회 | MSYS 자격 증명 도우미 실행이 `0xC0000022`로 실패. GitHub 연결 도구의 쓰기 권한과 별개 문제 |
| Firebase 배포 도구 | 읽기 전용 `inspect`가 `Firebase login refresh failed`로 종료. 현재 운영 IAM 및 배포 권한을 확인하지 못함 |
| 기존 온라인 서버 | `/health`, `/ready` HTTP 200 |
| 새 4B 교사 화면 | `/game-content-teacher.html` HTTP 404; 아직 공개 배포되지 않은 상태와 일치 |

Firebase 재인증에는 이 PC에서 확인된 `firebase.cmd login --reauth`를 사용할 수 있다. 인증 완료 후 운영 프로젝트 `schoolclassscorecheck`의 배포 권한과 런타임 권한을 다시 조회해야 한다. 토큰·키를 채팅에 전달할 필요는 없다.

## 실제 데이터 변경의 범위

4B Cloud 기능을 추가하는 데 기존 학생·답안·평가 자료를 일괄 변환하는 마이그레이션은 필요하지 않다. 문항 세트와 진행 기록은 기능 사용 시 새 컬렉션에 기록되고, 방 운영 시 관련 `gameRooms`·`gameScopes` 상태가 변경된다. 로컬 SQLite 테이블 추가는 별도 PC판 초기화 경로다.

운영 DB 쓰기 권한은 인증 실패로 미확인이다. 운영 DB에 쓰기 요청을 보내 가능 여부를 시험하지 않았다. 기존 데이터의 일괄 수정·삭제·보존 삭제는 배포에 필요한 단계가 아니며 이번 확인 범위에 포함하지 않았다.

## 이번에 수행한 변경과 후속 순서

합성 테스트 데이터, 로컬 Hosting 빌드 산출물, 검증 보고서만 생성·갱신했다. 커밋·푸시·Firebase 배포·운영 데이터 쓰기는 수행하지 않았다.

후속 순서: localhost 접근 가능한 환경에서 에뮬레이터와 전체 Python 회귀 재실행 → GitHub 원격 11개 커밋과 로컬 4개 커밋/dirty 변경을 충돌 없이 통합하고 단순 push 대신 통합 결과 검증 → Firebase CLI 재인증 및 운영 IAM 확인 → Hosting·Cloud Run을 각각 점검 모드에서 검증해 배포 → 실제 운영 자료가 추가되는 경로를 합성 계정으로 확인. 학생·평가 자료의 일괄 변경은 필요하지 않다.
