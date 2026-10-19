# Antigravity 작업 결과 보고서 — 1B단계 — 공통 수업 도구 (교실 도구)

- **작업 일시**: 2026-10-19
- **대상 제품**: 생각쑥쑥 3.1 · Stable 1.0 (버전명 유지)
- **저장소 절대 경로**: `C:/Users/oswtv/Documents/Codex/2026-10-14/referenced-chatgpt-conversation-this-is-an-2/work/졸업 작품 임시.01`
- **GitHub / Firebase 배포 및 커밋 여부**: **미반영 (No Commit, No Branch, No Push, No PR, No Release, No Live Deploy)**
- **빌드 매니페스트**: `dist/firebase/build-manifest.json` 내 `production_ready: false` 유지
- **에뮬레이터 실행**: `python -B scripts/firebase_local.py test` 격리 demo-think-grow 에뮬레이터 시험을 실제 구동(22 passed, 1 unverified)했고, 그와 별도로 클라우드는 `MockFirestore`+`MockTransaction`+`MockIdentityService._transactional` 대역으로 단위·통합 시험을 수행함.

---

## 1. 필수 구현 요구사항 대응표

| 번호 | 요구사항 | 완료 여부 | 조치 내용 및 검증 |
| :--- | :--- | :---: | :--- |
| **1** | 로그인 교사 전용 재사용 도구 패널, 현재 선택 학급 명시, 현재 작업·답안 보존한 채 열고 닫기 | **완료** | `학생용_프로그램/essay-toolkit.js`는 `data-role`이 `teacher`인 교사 페이지에서도 **먼저 서버에 `GET /api/essay/session`으로 세션을 조회해 `role=teacher`가 확인된 뒤에만** 런처 버튼(🧰 수업 도구)과 패널을 마운트한다. `data-role`이 `student`면 수신기만, 그 외(역할 미표기 포함)는 교사로 간주하지 않고 인증이 확인될 때까지 아무 교사 컨트롤도 노출하지 않는다. 패널 상단 `toolkit-class-line`에 `현재 학급: {name}` 표시. 학급 식별은 기존 전역 `classId` 및 `#classSelect`·`#gameHubClass`·`#formClassId` 재사용(신규 상태 없음). 패널 열기/닫기는 오버레이 표시만 바꾸므로 호스트 페이지의 입력 DOM·답안을 건드리지 않음. |
| **2** | 서버 기준 종료 시각 + revision 타이머(시작/일시정지/재개/종료/초기화), 늦은 입장·새로고침 복원, 매초 DB 쓰기 금지(클라이언트 표시 계산) | **완료** | 로컬 `class_tool_timers`, 클라우드 `classTimers`에 `state/duration_seconds/ends_at/remaining_seconds/revision` 저장. `start`는 `ends_at=now+duration`, `pause`는 `remaining` 산출·`ends_at=NULL`, `resume`는 `ends_at=now+remaining`. 읽기 경로는 순수 조회이며 종료 시각 경과 시 `active=false`만 보고(쓰기 없음). 클라이언트는 `liveSecondsLeft()`로 표시만 계산하고 `open()`에서 1초 DOM 전용 틱을 시작(서버 요청 0건). `test_02`, `test_05`, `test_07`(로컬), `test_12`, `test_16`(클라우드), 브라우저 틱 시험으로 검증. |
| **3** | 학생 뽑기: 현재 활성 명단, 중복 제외/다시 포함/다시 뽑기, 결과 기본 교사용·반영 시점 교사 결정, 기존 익명 투표·룰렛 재사용(별도 중복 엔진 금지) | **완료** | `_toolkit_roster`가 `class_members`/`classMemberships`(status/active)에서 활성 명단을 읽음. `class_pickers`/`classPickers`에 `excluded_ids`·`last_picked_id`만 저장. `exclude`/`include`/`reset`/`record` 지원, 결과(`pickResult`)는 패널(교사 전용)에만 표시되고 학생 뷰에는 노출되지 않음(`get_toolkit_state` 학생 경로에 picker 없음). 별도 투표 엔진을 만들지 않았고 기존 익명 투표는 변경하지 않음. `test_06`(로컬)/`test_15`(클라우드) 및 브라우저 뽑기 시험. |
| **4** | 집중 안내: 선택 학급 지원 페이지에 일시적 시각 안내, 수동 종료·만료 복귀, 오디오 정책 존중(소리 없이 동작), 답안·파일·판서 삭제/입력 손실 금지 | **완료** | `focusGuides`에 `message/page_scope/ends_at/revision` 저장. 수신기는 현재 페이지 범위(`body[data-toolkit-scope]`, 없으면 경로 추정)를 판정해 `page_scope`가 일치(`all`은 전체)하는 안내만 표시하므로, 교사가 평가실용으로 게시한 안내가 탐구실에 뜨지 않는다. 수신기는 `focusVisible()`로 만료 시 오버레이 자동 해제, 서버는 만료를 `active=false`로만 보고(쓰기 없음). 알림음은 사용자가 버튼을 눌러 `AudioContext`를 활성화한 경우에만 재생되는 **선택** 기능으로, 미허용/미지원이어도 안내는 정상 표시. 수신기는 DOM 오버레이/배지 표시만 하며 답안·파일·판서 데이터를 삭제하거나 입력을 잃게 하지 않음. `test_04`, `test_09`, 브라우저 수신기 시험(범위 필터 포함)으로 검증. |
| **5** | 평가·탐구실 1차 서비스 페이지에 공통 안내 수신기 연결, 게임 iframe은 기존 어댑터/인증 경계 통과 지원 게임만 + 지원 범위 표시, sandbox/Origin/게이트웨이 완화 금지 | **부분 완료 (게임 경계 보존·명시적 표기, 미연동 항목 비활성화)** | 평가실(교사용/학생용 `essay.html`, 번들 `essay-app.js` 경유)과 함께 탐구실(`교사용_프로그램/inquiry.html`, `학생용_프로그램/inquiry.html`)에 `essay-toolkit.js`를 연결함. 게임은 **관제실(교사용 `game-hub.html`, 온라인 `cloud/site/cloud-games.html`)에만** 연결해 패널을 제공하고, 학생이 플레이하는 sandbox iframe 내부에는 수신기를 주입하지 않았음. sandbox·Origin 검사·게이트웨이 권한을 완화하지 않기 위한 의도적 경계이며, 패널 `지원 범위` 섹션에 이 사실을 표기함. 또한 혼동을 막기 위해 집중 안내 범위 선택 메뉴의 `지원 게임` 항목은 **`(아직 미연동)` 라벨로 비활성(disabled)** 처리해 실제 연동 전에는 선택할 수 없게 함. 게임 iframe 내부 안내는 어댑터 경계를 통과하는 후속 작업 대상으로 남김(아래 6장). |
| **6** | 교사용 간단 판서: 펜/지우개/되돌리기/명시적 비우기, 재열기 상태 보존, 학생 카메라·마이크 신규 요구 금지 | **완료** | `class_boards`/`classBoards`에 정규화된 stroke 배열을 영속 저장. 캔버스 `pointer` 이벤트로 펜/지우개, `되돌리기`(pop+저장), `비우기`(명시적 clear) 제공. 재열기 시 `mountBoard()`가 저장된 stroke를 복원. 카메라/마이크/`getUserMedia` 호출 일절 없음. 좌표는 0~1로 정규화·반올림, 색/폭 화이트리스트·클램프, stroke/point 상한 검증. `test_05`(로컬)/`test_15`(클라우드), 브라우저 판서 시험. |
| **7** | 권한·상태 학급 단위, 학생은 조회 가능 상태만·제어 불가, 철회·학급 전환·세션 만료 시 타 학급 상태 제어/읽기 차단 | **완료** | 상태 키는 학급 1건(로컬은 `class_id` PK, 클라우드는 문서 ID=학급 ID). 교사 쓰기는 `class_access`/`authorize_teacher_class`(owner 또는 교과·행위별 grant)로 검증. 학생은 활성 소속 학급의 `timer`+`focus`만 수신하고 `board`/`picker`는 미포함. 학생 쓰기 호출은 403. 타 학급 조회/제어는 403. `test_01`, `test_03`(로컬), `test_10`, `test_11`(클라우드)로 검증. |
| **8** | 새 상태 수명·저장 필요성 문서화, 일시적 안내 vs 보존 판서 구분, 백업·보존 범위 명시 | **완료** | 아래 5장에 수명/저장/백업/보존 범위를 명시. `cloud/backup_scope.py`에 `classTimers`·`focusGuides`·`classPickers`(runtime=True), `classBoards`(영속, 일반 백업) 규칙과 `KNOWN_COLLECTIONS` 등록을 추가함. |

---

## 2. 완료 조건과 시험 대응표

| 완료 조건 | 시험 위치 | 결과 |
| :--- | :--- | :---: |
| 교사 두 명·학급 두 개 상태 격리 | `test_01_local_two_teacher_two_class_isolation`, `test_10_cloud_two_teacher_two_class_isolation` | 통과 |
| 학생 제어 거부 | `test_03_…control_denied`, `test_11_cloud_student_subset_and_control_denied` (+라우트 403) | 통과 |
| 타이머 갱신 경합 | `test_02_…revision_conflict`(409), `test_12_…conflict`, `test_13_cloud_timer_revision_race_is_atomic`(원자 재시도→409) | 통과 |
| 새로고침·늦은 입장·네트워크 단절 후 복구 | 서버 상태를 읽기만 하므로 재조회로 동일 상태 복원(`test_02` pause→resume 재현, `test_16`/`test_07` 읽기 무쓰기), 수신기 `refreshReceiver()` 재폴링(브라우저 수신기 시험) | 통과 |
| 만료된 집중 안내 자동 해제 | `test_04_local_focus_expiry_reported_inactive_without_write`(revision 불변), `test_14_cloud_focus_expiry_and_clear`, 브라우저 수신기 자동 해제 | 통과 |
| 집중 안내 페이지 범위(`page_scope`) 적용 | 브라우저 수신기 시험: 평가실용 안내는 탐구실에서 미표시, `all`은 표시, `scopeMatches` 순수 헬퍼 경계값 | 통과 |
| 미인증 페이지에서 교사 도구 미노출 | 브라우저 시험 2종: 교사 페이지라도 세션 미인증(401)이면 런처·패널 미마운트(`state.role=unknown`), 역할 미표기 페이지도 교사로 간주하지 않음 | 통과 |
| 타이머 작동 중 답안 자동 저장·탐구실 편집 충돌 유지 | `test_09_local_timer_does_not_disturb_essay_autosave`(자동 저장 유지 + 409 편집 충돌 보존) | 통과 |
| 초 단위 화면 갱신으로 Firestore 쓰기 미발생 | `test_07`/`test_16_cloud_reads_never_write`(revision·auditLogs 불변), 브라우저 `display tick performs no fetch or write` | 통과 |
| 지원 페이지·게임 어댑터별 성공/미지원 구분 | 6장 표 | 완료 |

---

## 3. 변경·신규 소스 파일 목록

### 1) 로컬(SQLite) 계층
- **신규 `서버/essay_toolkit.py`** — `EssayToolkitMixin`. 4개 신규 테이블(`class_tool_timers`, `class_focus_guides`, `class_boards`, `class_pickers`) 생성. 읽기 `get_toolkit_state`(순수 조회), 쓰기 `toolkit_timer`/`toolkit_focus`/`toolkit_board`/`toolkit_picker`. 권한은 `role`+`class_access` 재사용, 감사는 `_audit` 기록.
- **`서버/essay_service.py`** — import 2분기 + `EssayService` 기반 목록 맨 앞에 `EssayToolkitMixin` 추가(조합만).
- **`서버/essay_api.py`** — 읽기 `toolkit-state`, 쓰기 `toolkit-timer`/`toolkit-focus`/`toolkit-board`/`toolkit-picker` 라우트 배선.

### 2) 클라우드(Firestore) 계층
- **신규 `cloud/classroom_toolkit.py`** — `ClassroomToolkitService`. `classTimers`/`focusGuides`/`classBoards`/`classPickers`(문서 ID=학급 ID). 쓰기는 `@self.identity._transactional` 원자 트랜잭션 + `revision` 낙관적 동시성(불일치 시 409 `CONCURRENCY_CONFLICT`). 감사는 커밋 성공 후 `auditLogs` 기록.
- **신규 `cloud/classroom_toolkit_routes.py`** — `dispatch_classroom_toolkit_route`, READ(`toolkit-state`)/WRITE 집합 및 Origin 검사.
- **`cloud/service_container.py`** — `classroom_toolkit()` 제공자 추가.
- **`cloud/api_server.py`** — import, 제공자 바인딩, 라우트 함수, GET/POST 디스패치 훅 배선.
- **`cloud/backup_scope.py`** — 신규 4개 컬렉션 규칙 및 `KNOWN_COLLECTIONS` 등록.

### 3) 웹 UI 계층
- **신규 `학생용_프로그램/essay-toolkit.js`** — 교사 패널(타이머/집중 안내/학생 뽑기/판서/지원 범위) + 학생 수신기(오버레이·배지·선택적 알림음) + 순수 헬퍼(`liveSecondsLeft`/`focusVisible`/`formatClock`), `window.EssayToolkit` 노출. 외부 의존성 없는 자체 마운트 스크립트.
- **`학생용_프로그램/essay.css`** — `.toolkit-*` 스타일 추가.
- **`scripts/firebase_prepare.py`** — 공통 번들 목록에 `essay-toolkit.js` 추가.
- **`서버/start_server.py`** — LAN 번들 공통 튜플에 `essay-toolkit.js` 추가.
- **`교사용_프로그램/inquiry.html`, `학생용_프로그램/inquiry.html`, `교사용_프로그램/game-hub.html`, `cloud/site/cloud-games.html`** — `essay-toolkit.js`(및 필요한 `essay.css`) 스크립트/스타일 태그 배치. `game-hub.html`·`cloud-games.html`에 `data-role="teacher"`, 학생용 `essay.html`·`inquiry.html`에 `data-toolkit-scope="assessment"`/`"inquiry"` 부여(역할 미표기 페이지는 교사로 간주하지 않음).

### 4) 배포 허용 목록·시험 계층
- **`scripts/firebase_deploy.py`** — `SOURCE_FILES`에 `cloud/classroom_toolkit.py`, `cloud/classroom_toolkit_routes.py` 등록.
- **`tests/test_firebase_build_source.py`** — 배포 소스 검증 목록에 동일 2개 모듈 추가.
- **신규 `tests/test_classroom_toolkit.py`** — 로컬 9종 + 클라우드 8종(총 17종).
- **`tests/test_essay_browser.js`** — `toolkitHarness` 추가 + 브라우저 시험 4종(총 20종).
- **`tests/test_essay_assets.py`** — 번들 모듈 기대 목록에 `essay-toolkit.js` 반영.

---

## 4. 데이터·API·권한 계약

### API 액션 (로컬 `/api/essay/*`, 클라우드 `/api/essay/*` 동일 계약)
| 액션 | 방식 | 권한 | 설명 |
| :--- | :--- | :--- | :--- |
| `toolkit-state` | GET | teacher=read / student=소속 학급 조회 | 교사: `{class_id,class_name,server_now,timer,focus,board,picker}`. 학생: 소속 학급별 `{class_id,class_name,server_now,timer,focus}` 배열(쓰기 불가). |
| `toolkit-timer` | POST | teacher `assign` | `{class_id,action∈start/pause/resume/stop/reset,duration_seconds?,expected_revision?}` → timer 뷰 |
| `toolkit-focus` | POST | teacher `publish` | `{class_id,action∈publish/clear,message?,page_scope?,duration_seconds?,expected_revision?}` → focus 뷰 |
| `toolkit-board` | POST | teacher `assign` | `{class_id,action∈save/clear,strokes?,expected_revision?}` → board 뷰 |
| `toolkit-picker` | POST | teacher `read` | `{class_id,action∈exclude/include/reset/record,student_id?,expected_revision?}` → picker 뷰 |

- **동시성**: `expected_revision`이 현재 `revision`과 다르면 409. 클라우드는 Firestore 트랜잭션 내 재시도로 원자성 보장, 실패 시 감사 로그 미기록.
- **검증**: 타이머 `1..86400`초, 집중 안내 `5..3600`초·문구 필수·`page_scope∈{all,assessment,inquiry,game}`, 판서 stroke ≤4000·point ≤60000·좌표 0~1 정규화·색/폭 화이트리스트.
- **권한 매핑**: 표의 역할/행위는 기존 `class_access`/`authorize_teacher_class`(owner 또는 교과·행위별 grant)를 그대로 사용하며 신규 권한 체계·우회 경로를 만들지 않음.

### 구버전 호환 (SQLite 추가형 마이그레이션)
- 신규 테이블은 `CREATE TABLE IF NOT EXISTS`로만 추가되어 기존 데이터·행을 대체하지 않음. `SCHEMA_VERSION`(9)은 변경하지 않았고, 스키마 버전 `<9` DB는 기존 `upgrade_backup()` 스냅샷 후 부족한 테이블만 생성됨.
- **합성 구버전 DB 시험** `test_08_local_synthetic_old_version_migration`: 4개 테이블을 drop하고 `schema_version=8`로 되돌린 뒤 `EssayService` 재개방 → 4개 테이블 재생성, `users`(5)·`class_members`(3) 보존, `schema_version=9`, `backups/*before-schema*.sqlite3` 스냅샷 생성, 툴킷 기능 정상 동작 확인. **실제 운영 DB에는 마이그레이션을 실행하지 않음.**

---

## 5. 상태 수명·저장·백업·보존 범위

| 리소스 | 성격 | 저장 위치 | 수명 | 백업/보존 |
| :--- | :--- | :--- | :--- | :--- |
| 타이머 | **일시적** | 로컬 `class_tool_timers` / 클라우드 `classTimers` | 교사가 종료/초기화할 때까지, 종료 시각 경과 시 표시상 비활성 | runtime 취급(`runtime=True`). 별도 장기 보존 대상 아님 |
| 집중 안내 | **일시적** | 로컬 `class_focus_guides` / 클라우드 `focusGuides` | 수동 종료 또는 `ends_at` 만료(만료 시 읽기에서 비활성 보고, 쓰기 없음) | runtime 취급(`runtime=True`) |
| 학생 뽑기 상태 | **일시적 편의** | 로컬 `class_pickers` / 클라우드 `classPickers` | 제외 목록·최근 뽑기 결과. 초기화 가능 | runtime 취급(`runtime=True`) |
| 교사 판서 | **영속(교사 명시적 비우기까지)** | 로컬 `class_boards` / 클라우드 `classBoards` | 교사가 명시적으로 비울 때까지 학급 단위 보존 | 일반 백업 대상(`cloud/backup_scope.py`에 persist 규칙 등록). 로컬은 기존 일일/업그레이드 SQLite 백업에 포함 |
| 데이터베이스 | — | 로컬 SQLite / 클라우드 Firestore | — | 기존 daily/upgrade 백업·보존 파이프라인 재사용, 신규 별도 보존 파이프라인 없음 |

- 클라우드 `backup_scope.py` `CollectionRule`에 `classTimers`·`focusGuides`·`classPickers`(runtime), `classBoards`(영속)를 등록하고 `KNOWN_COLLECTIONS`에 포함시켜 백업 범위·복원 검증에서 누락되지 않게 함.
- 소유권: 상태는 학급(교사) 소유. 감사 기록(`auditLogs`/`audit_logs`)에 `toolkit_*` 액션·`revision`을 남김.

---

## 6. 지원 페이지·게임 어댑터별 성공/미지원 범위

| 페이지 | 역할 | 도구 패널(교사) | 집중 안내 수신기 | 비고 |
| :--- | :--- | :---: | :---: | :--- |
| 교사용 평가실(`교사용_프로그램/essay.html`) | teacher | **지원** | 해당 없음 | 번들 `essay-app.js`에 포함 |
| 학생용 평가실(`학생용_프로그램/essay.html`) | student | 해당 없음 | **지원** | 수신기 폴링 + DOM 전용 카운트다운 |
| 교사용 탐구실(`교사용_프로그램/inquiry.html`) | teacher | **지원** | 해당 없음 | `#classSelect` 학급 연동 |
| 학생용 탐구실(`학생용_프로그램/inquiry.html`) | student | 해당 없음 | **지원** | |
| 교사용 게임 관제실(`교사용_프로그램/game-hub.html`) | teacher | **지원** | 해당 없음 | `#gameHubClass` 학급 연동 |
| 온라인 게임 관제실(`cloud/site/cloud-games.html`) | teacher | **지원** | 해당 없음 | |
| 학생 게임 iframe(샌드박스) | student | 미지원 | **미지원(경계 보존)** | sandbox·Origin·게이트웨이 권한 완화 금지. 어댑터 경계를 통과하는 후속 작업 대상. 패널 범위 선택 메뉴의 `지원 게임` 항목은 `(아직 미연동)` 라벨로 **비활성화**해 선택 불가 |
| 익명 투표·룰렛(`vote.html` → `/vote/` 별도 앱) | 관리/참여 | **미지원(문서화)** | 미지원 | 별도 앱으로 리다이렉트되며 이번 단계에서 변경하지 않음 |

- **게임 어댑터 판단**: 지원 게임 목록은 기존 게이트웨이(`서버/game_gateway.py`·`game_access.py`)·어댑터 경계가 결정한다. 본 단계에서는 그 경계를 **완화하지 않고**, iframe 내부 주입 없이 관제실 패널과 지원 범위 표기만 제공한다.

---

## 7. 실행 명령 및 결과

### [1] 신규 시험: `tests/test_classroom_toolkit.py`
```text
> python -B -m unittest discover -s tests -p "test_classroom_toolkit.py"
.................
----------------------------------------------------------------------
Ran 17 tests in 10.422s

OK
```
- 통과 **17**, 실패 **0**, 오류 **0**, 건너뜀 **0**.

### [2] 가상 브라우저 시험: `tests/test_essay_browser.js`
```text
> node --test tests/test_essay_browser.js
... (기존 16종 + 신규 4종)
ℹ tests 20
ℹ pass 20
ℹ fail 0
ℹ skipped 0
```
- 신규 4종: ① 교사 패널(인증 확인 후 현재 학급 명시, 타이머 DOM 전용 틱·무쓰기, 집중 안내, 학생 뽑기, 판서 되돌리기/비우기, 미연동 `지원 게임` 범위 옵션 비활성), ② 학생 수신기(안내 표시·페이지 범위 필터·만료 자동 해제·타이머 배지·순수 헬퍼·교사 컨트롤 미마운트), ③ 세션 미인증 시 교사 컨트롤 미노출, ④ 역할 미표기 페이지를 교사로 간주하지 않음.

### [3] 게임/권한 회귀: `node --test tests/test_game_security.js tests/test_essay_browser.js tests/test_game_hub.js tests/test_game_gateway.js`
```text
ℹ tests 54
ℹ pass 54
ℹ fail 0
ℹ skipped 0
```

### [4] 전체 Python 회귀: `python -B -m unittest discover -s tests -p "test_*.py"`
```text
Ran 667 tests in 336.023s

OK (skipped=66)
```
- 통과 **667(유효)**, 실패 **0**, 오류 **0**, 건너뜀 **66**(환경/선택적 의존 시험).

### [5] 격리 에뮬레이터: `python -B scripts/firebase_local.py test`
```text
{"project": "demo-think-grow", "passed": 22, "unverified": 1,
 "curriculum_tests": {"run": 12, "failures": 0, "errors": 0},
 "assessment_tests": {"run": 14, "failures": 0, "errors": 0},
 "stage4_tests": {"run": 13, "failures": 0, "errors": 0},
 "stage5_tests": {"run": 10, "failures": 0, "errors": 0},
 "account_setup_tests": {"run": 9, "failures": 0, "errors": 0},
 "production_ready": false}
```
- Firestore/Auth/Storage/Hosting 에뮬레이터 실구동. `unverified: 1`은 Auth 에뮬레이터가 `revoke_refresh_tokens` 후 세션 쿠키를 수락하는 로컬 한계(기존 알려진 제한)이며 본 단계 변경과 무관.

### [6] 배포 소스 검증 및 회귀
- `python -B -m unittest discover -s tests -p "test_firebase_build_source.py"`: **2/2 통과 (OK)**
- `python -B -m unittest discover -s tests -p "test_firebase_backup.py"`: **33/33 통과 (OK)**
- `python -B -m unittest discover -s tests -p "test_essay_assets.py"`: **5/5 통과 (OK)**
- `python -B scripts/firebase_prepare.py`: **정상 실행** (`files: 93`, `production_ready: false`). 생성 번들에 `essay-toolkit.js` 포함 및 `essay-toolkit.js` 정적 복사 확인.

### 환경 차단
- 본 단계 대상 시험 중 assertion 실패로 인한 환경 차단은 없음. 전체 discover의 66건 건너뜀은 기존 선택적 의존(에뮬레이터/네트워크 소켓 등) 시험으로, 본 변경과 무관하며 우회/skip 변환 없음.

---

## 8. 화면 진입·합성 재현 절차

1. **교사 패널**: 교사로 로그인해 평가실/탐구실/게임 관제실을 열면 우하단 `🧰 수업 도구` 런처가 나타난다. 학급을 선택하면 패널 상단에 `현재 학급: …`이 표시된다. 타이머 `시작/일시정지/재개/종료/초기화`, 집중 안내 `안내 시작/안내 종료`, 뽑기 `다시 뽑기/제외 초기화/개별 제외·다시 포함`, 판서 `펜/지우개/되돌리기/비우기/저장`을 사용한다.
2. **학생 수신기**: 학생 세션으로 평가실/탐구실을 열면 선택한 페이지 범위에 맞는 집중 안내 오버레이와 타이머 배지가 나타난다(예: `평가실` 범위 안내는 평가실에만, `전체 지원 페이지`는 양쪽 표시). 안내 만료 시 별도 조작 없이 사라진다. 알림음은 `🔔` 버튼을 눌러야 활성화되며(브라우저 정책 존중), 소리 없이도 안내는 동작한다.
3. **합성 재현(코드)**: 로컬은 `EssayService(temp_path)` 후 `create_user`/`new_class`/`student` → `toolkit_*` 호출. 클라우드는 `ClassroomToolkitService(MockIdentityService(MockFirestore()))` 후 문서 시드 → 동일 호출. 실행: `python -B -m unittest discover -s tests -p "test_classroom_toolkit.py"`.

---

## 9. 안전 준수 및 미확인 사항 / Codex 재검증 대상

### 검토 지적 반영 (2차)
1. **집중 안내 페이지 범위 미적용 → 수정**: 학생 수신기가 `pageScope()`(=`body[data-toolkit-scope]`, 없으면 `inquiry`/`essay` 경로 추정)와 `scopeMatches()`로 현재 페이지 범위를 판정해 `page_scope`가 일치하는 안내만 표시하도록 고쳤다. 학생용 `essay.html`(`assessment`)·`inquiry.html`(`inquiry`)에 범위 마커를 부여했다.
2. **비로그인 상태에서 교사 도구 노출 가능 → 수정**: 역할 미표기 시 교사로 간주하던 로직을 제거하고, `data-role=student`면 수신기만, 그 외에는 `GET /api/essay/session`으로 `role=teacher`가 확인된 뒤에만 패널을 마운트하도록 바꿨다. `game-hub.html`·`cloud-games.html`에 `data-role="teacher"`를 명시했다. API 차단과 별개로 **화면 노출 자체를 인증 확인 후로 지연**한다.
3. **게임 iframe 미지원인데 범위 선택지가 활성 → 수정**: 범위 선택 메뉴의 `지원 게임` 항목을 `(아직 미연동)` 라벨의 비활성 옵션으로 바꾸고, 패널 `지원 범위` 설명과 6장 표기를 실제 연동 상태에 맞게 갱신했다.

### 안전 준수
1. 커밋·푸시·브랜치·PR·Release·Firebase 배포 **없음**. 라이브 프로젝트 `schoolclassscorecheck` 및 실 운영 DB 접근 **없음**.
2. 실제 학생·교사 기록, 키·인증서·`.env`·운영 백업 열람/변경 **없음**. 모든 시험은 합성 자료/대역/격리 에뮬레이터.
3. `dist/` 생성물만 수정하는 방식이 아니며, 생성은 `scripts/firebase_prepare.py`(managed, `production_ready:false`)로만 수행. 소스 원본을 수정함.
4. `SCHEMA_VERSION`·버전명 유지, 실 DB 마이그레이션 미실행.
5. 1A 등 선행 단계의 기존 변경(git status의 modified/untracked)을 보존함.

### 미확인 사항 / Codex 재검증 대상
- **게임 iframe 내부 집중 안내**: 어댑터 경계를 통과하는 후속 연결은 미구현(의도적). 지원 게임 목록과 주입 방식은 Codex 판단 필요.
- **투표 관리 패널**: `vote.html`이 별도 `/vote/` 앱으로 리다이렉트되어 미지원으로 문서화함. 통합 여부는 Codex 판단.
- **실제 태블릿 시각 검증**: 캔버스 판서 렌더링·오버레이 스타일은 VM 대역으로 로직만 검증했으며 실기기 시각 확인은 미수행.
- **클라우드 실 Firestore 트랜잭션**: `MockFirestore` 대역으로 원자성/재시도를 검증했고, 에뮬레이터 통합 시험은 통과했으나 실제 라이브 Firestore 동시성은 미검증.

---

## 10. GitHub / Firebase 반영 여부

- **GitHub: 미반영** (커밋·푸시·브랜치·PR·Release 없음).
- **Firebase: 미반영** (Hosting/Firestore Rules 배포 없음, `production_ready: false` 유지).
- 소스 변경과 본 결과 보고서를 남긴 뒤 **본 단계에서 정지**한다. 최종 코드 검토·배포 판단은 Codex가 수행한다.
