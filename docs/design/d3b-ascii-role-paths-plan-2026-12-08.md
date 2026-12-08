# D-3b 역할 화면을 영문 경로로 옮기기 — 계획과 작업 카드 (2026-12-08)

- 원래 계획: `D:\ThinkGrow-Work\domain-plan-2026-12-08.md`의 "D-3 짧은 역할 경로"와 "D-7 나중에".
- 기준: 브랜치 `task/D3b-plan`(main `12d961d6`에서 갈라짐). 이 문서는 계획뿐이고 코드·배포는 바꾸지 않았다.
- 목표: 교사·학생 화면 주소를 `https://thinkgrow.kr/%EA%B5%90…/essay.html` 대신 `https://thinkgrow.kr/teacher/essay.html`·`/student/essay.html`로 보이게 한다. 옛 주소(북마크·저장된 링크·인쇄한 QR·이미 받은 알림)는 계속 열려야 한다.
- 지키는 것: 화면 디자인은 바꾸지 않는다(교사·학생·보호자·학교 관리자 각자 디자인 그대로). 초등 전용.

## 1. 지금 상태 (D-3a까지)

- 역할 화면 원본: 한글 폴더 `교사용_프로그램/`(파일 90개), `학생용_프로그램/`(193개), 그리고 `cloud/site/guardian.html`·`school-admin.html`·`school-apply.html`.
- `scripts/firebase_prepare.py`가 두 한글 폴더를 **같은 이름 그대로** Hosting에 복사한다(307~347줄, 385~386줄의 `essay-app.js`). `cloud/site`는 Hosting 맨 위로 간다(`/guardian.html` 등).
- 짧은 입구 5개는 `firebase.production.json`·`cloud/firebase.json`의 정규식 넘기기(302)로 긴 한글 주소에 보낸다. 미리보기 서버 `cloud/api_server.py`의 `preview_redirects()`가 같은 규칙을 읽어 흉내 낸다(정규식만, 캡처 치환 없음).
- `학생용_프로그램/`은 이름과 달리 **교사 화면도 쓰는 공용 자산 폴더**다. 교사 `essay.html`이 `/학생용_프로그램/` 아래 css·js 21개를 불러오고, `cloud/site`의 파일 25개도 `/학생용_프로그램/theme.js`·`essay.css` 등을 불러온다.
- 같은 두 폴더를 **교실 PC판(LAN, 이 저장소의 `서버/start_server.py`·`launch.py`·`START.bat`·`scripts/build_release.py`)** 이 그대로 서비스한다(`/교사용_프로그램/`·`/학생용_프로그램/` 경로로 마운트, 419~432줄).

## 2. 바꿔야 할 곳 다시 세기

센 범위: 추적 파일 중 `experiments/`·`graphify-out*`·`docs/`·`.mece/`·`*.md`·`cloud/deployment-state.json` 제외. "곳"은 나온 횟수.

### 2-1. 전체 크기

| 무엇 | 곳 | 파일 |
|---|---:|---:|
| 한글 폴더 이름 전체(디스크 경로 포함) — 폴더 이름을 바꾸면 고칠 곳 | 971 | 235 |
| 위 + 문서(`*.md`) | +568 | +160 |
| 그중 **주소 형태**(`"/교사용_프로그램/…"`, `(/…`, `=/…`, 주소 뒤 `/…`) | 338 | 129 |
| `../교사용_프로그램/` 상대 경로(모두 시험·LAN 소스의 **디스크** 읽기) | 53 | 20 |
| 퍼센트 인코딩 주소(`%EA%B5%90…`, `%ED%95%99…`) | 5 | 3 |
| `guardian.html` / `school-admin.html` / `school-apply.html` | 23 / 19 / 9 | 19 / 15 / 7 |

예전 추정(75개 파일·217곳)은 시험을 뺀 주소 형태 수와 비슷하다(시험 빼면 175곳·63파일, 보호자·학교 관리자 주소 포함 시 약 220곳).

### 2-2. 주소 형태 338곳의 묶음

| 묶음 | 곳 | 파일 | 내용 |
|---|---:|---:|---|
| 앱 안 링크·자산(클라우드 전용 `cloud/site`) | 73 | 29 | 교사 화면으로 돌아가기 링크, `/학생용_프로그램/theme.js`·`essay.css`·`app-dialog.*`, `/교사용_프로그램/qrcode.min.js`, three.js 주소, 로그인 링크(`offline-register.*`, `migration-connect.html`, `student-entry.*`) |
| 앱 안 링크·자산(공용 폴더 `교사용_프로그램`) | 37 | 10 | `essay.html`이 학생 폴더 자산 21개 + 자기 `essay-app.js` 1개, `inquiry.js` 학생 입장 링크·QR 2, `game-content.js` 1. 나머지(`index.html`·`vote/public`·`pico`·`alley8`·`donut`·`local-marketplace`·`game-hub`)는 LAN 전용 |
| 앱 안 링크·자산(공용 폴더 `학생용_프로그램`) | 35 | 11 | `essay.html`·`inquiry.html`·`worksheet.html` 자산, `student-page.js`(시작 주소·화면 판별 정규식 `\/학생용_프로그램\/…`), `essay-extra.js`(활동지·익명 표시 링크), `teacher-meadow.js`·`teacher-calendar.js` 자산 주소, `essay.js` 지연 로드 1. `index.html`은 LAN 전용 |
| 서버가 만드는 링크·푸시 알림 | 7 | 5 | `cloud/notifications.py` 561~563(푸시 알림 `url`), `cloud/oidc_provider.py` 122~123(연동 앱 오류 화면의 로그인 링크), `cloud/api_server.py` 572(`student_direct_url`), `cloud/inquiry_service.py` 1866(`launch_url`), `cloud/server_game_gateway.js` 252(학생 돌아가기) |
| 옛 핫픽스 도구 | 9 | 5 | `scripts/publish_branch_web_ui.py`·`publish_teacher_offline_marker.py`·`publish_teacher_signup_fix.py`·`firebase_email_verification_release.py`(지난 배포본을 고치던 일회용 도구) |
| 교실 PC판(LAN) | 14 | 3 | `서버/start_server.py` 11, `서버/essay_bundle_manifest.py` 3(디스크 경로), `서버/vote_gateway.py` 1, `서버/inquiry_service.py` 1 |
| 시험 | 163 | 66 | 아래 2-3 |

### 2-3. 묶음별 세부

- **Hosting 설정**: `firebase.production.json`·`cloud/firebase.json` 짧은 입구 도착 주소 2곳씩(퍼센트 인코딩). 옛 주소 넘기기 규칙은 새로 넣어야 한다.
- **`scripts/firebase_prepare.py` 내보내기**: 한글 폴더 이름 10곳. 원본을 고를 때 쓰는 이름(조건문, `essay_bundle`의 `/교사용_프로그램/inquiry.js`)은 그대로 두고, Hosting에 쓰는 이름(`add(folder + "/" …)` 347줄, `add(folder + "/essay-app.js"…)` 386줄)만 바꾸면 된다. 주의: `essay-app.js`는 `essay_bundle()`이 원본 js를 이어 붙여 **따로** 만든다. 안에 든 주소(`essay-extra.js`의 `/학생용_프로그램/worksheet.html` 등)도 바꿔야 한다.
- **학생 QR**: `cloud/site/cloud-learning-ui.js`의 학생 로그인 QR·반 로그인 링크는 D-3a에서 이미 `/student`(짧은 입구)다. `student_direct_url`에서는 출처(origin)만 쓴다. **고칠 것 없음.** 다만 `학생용_프로그램/essay-foundation.js` 32줄이 `student_direct_url` + `lesson-entry.html`로 **수업 입장 카드 QR**을 만든다(토큰은 `#token=`). 그래서 `api_server.py`의 `student_direct_url`을 바꾸면 새로 인쇄하는 카드가 새 주소가 된다. 이미 인쇄한 카드는 옛 주소 넘기기로 연다(해시는 넘기기에서 브라우저가 그대로 붙인다).
- **푸시 알림**: 알림 주소는 보낼 때만 만들고 DB에 남기지 않는다(`notifications.py` 561~564). `cloud/site/push-sw.js`(범위 `/`)는 같은 출처의 경로면 그대로 연다. 이미 받은 알림의 옛 주소는 넘기기로 연다.
- **서비스 워커**: 학생 `essay.html`이 `./sw.js`를 등록한다 → 범위가 폴더 경로다(`/학생용_프로그램/`). 옮기면 새 범위 `/student/`에 새로 등록된다. 옛 워커는 남는다: 옛 주소로 들어오면 온라인에서는 넘기기가 동작하지만, 오프라인에서는 **예전 화면 사본**이 뜨고, 옛 `sw.js` 업데이트 확인은 넘기기 때문에 실패해 영영 안 바뀐다. 그래서 옛 등록과 옛 캐시를 지우는 코드가 필요하다(카드 D3B-4). 교사 화면에는 서비스 워커가 없다.
- **저장된 로그인**: 세션 쿠키는 `Path=/`(`cloud/identity.py` 1075줄), 기억한 학생 ID·임시 저장은 `localStorage`, 오프라인 자료는 IndexedDB — 모두 출처 단위라 경로를 옮겨도 그대로다. 브라우저 비밀번호 저장도 출처 단위.
- **위키(`wiki/`)**: 공개 글에서 역할 화면으로 가는 링크는 `/guardian.html` 3곳뿐(`guardian/index.mdx`, `guardian/signup.mdx`, `start/invite-guardians.mdx`). 교사·학생 한글 경로는 0곳. `wiki/notes/W2·W3·W5`의 16곳은 원본 **파일 위치** 설명이라 주소가 아니다. 위키 주소 `/wiki/teacher/…`·`/wiki/student/…`는 새 `/teacher/`·`/student/`와 겹치지 않는다.
- **미리보기 서버 `cloud/api_server.py`**: `preview_redirects()`(78~84줄)가 `regex` 규칙만 읽고 도착 주소를 그대로 쓴다(629~634줄). 옛 주소 넘기기에 쓸 이름 붙은 캡처(`:rest`) 치환을 넣어야 한다. 경로는 `unquote` 뒤에 맞춰 보므로 한글 그대로 맞는다.
- **시험**:
  - 이번에 고칠 것(빌드 결과·Hosting·배포 후를 보는 것): `tests/test_domain_switch.py`(짧은 입구 표·규칙 모양 검사), `tests/test_firebase_foundation.py`(빌드 결과 경로 약 25곳), `tests/test_build_patch_anchors.py` 37~38줄, `tests/test_prepare_online_release.py` 135줄, `tests/test_oidc_flow.py` 150줄, `tests/run_firebase_preview.js`(12곳), `tests/run_edge_offline_service_worker.js` 190줄, `tests/run_post_deploy_check.js`(3곳), `tests/run_firebase_live.js` 35줄.
  - 고치지 않아도 되는 것: 원본 파일을 디스크에서 읽는 시험, `tests/device_server.py`·`서버.start_server`로 원본 폴더를 띄우는 브라우저 시험(`run_browser_35`, `run_foundation_browser`, `run_curriculum_browser`, `run_game_hub_browser`, `run_game_stack`, `capture_*` 등), 옛 핫픽스 도구 시험(`test_branch_web_ui_release.py`, `test_teacher_signup_fix.py`, `test_teacher_offline_marker.py`).
- **다른 저장소**: `thinkgrow-admin/scripts/stage05_browser_emulator.py` 521·529줄이 로컬 `…/교사용_프로그램/essay.html`을 연다(로컬 시험용). 미리보기에도 옛 주소 넘기기가 있으니 그대로 동작한다. `thinkgrow-games`는 0곳.

## 3. 교실 PC판과 겹치는 부분

- **재작성 계획 문서는 없다.** `thinkgrow-offline-app/docs`(설치형 앱 문서 9개·`tasks` 3개)와 앱 저장소 `docs/`에 "교실 PC판은 통째로 다시 만들 예정"이라는 메모만 있다(`docs/design/guide-wiki-plan-2026-12-08.md` 9·112줄, `wiki-cards-2026-12-08.md` 17줄).
- **`thinkgrow-offline-app`은 이 한글 폴더를 쓰지 않는다.** 자기 화면(`apps/shared-ui/*`, Tauri)이 따로 있고, 온라인과의 접점은 `offline-register.html?role=…`(영문 주소, 옮길 대상 아님)과 `/api/offline/v1/`뿐이다. `release/bridge.json`의 변경 분류 규칙에도 두 폴더가 없다(기본값 `manual_review`).
- **두 폴더를 함께 쓰는 것은 이 저장소의 LAN 교실 PC판이다.** `서버/start_server.py`가 두 폴더를 한글 경로로 마운트하고(교사 폴더는 localhost·교사 세션만 허용), `essay_bundle_manifest.py`가 같은 js 목록으로 LAN·클라우드 `essay-app.js`를 만든다. `scripts/build_release.py`·`.github/workflows/essay-regression.yml`·`.gitattributes`·`launch.py`가 폴더 이름을 디스크 경로로 쓴다.
- 결론: 폴더 **실제 이름**을 바꾸면 곧 다시 만들 LAN판(서버·설치 꾸러미·CI)까지 지금 건드리게 된다. 온라인 주소만 바꾸면 LAN판은 0곳이다. 실제 이름 바꾸기는 LAN판 재작성(또는 폐기) 때 같이 하는 것이 맞다.

## 4. 방법 비교

- **(가) 내보낼 때만 영문 폴더로** — 원본 폴더는 그대로 두고, `firebase_prepare.py`가 Hosting에 `teacher/`·`student/`로 쓰면서 **Hosting으로 나가는 글 파일 안의 옛 폴더 이름도 새 이름으로 바꿔 쓴다**(이미 이 스크립트가 클라우드 사본만 고치는 방식을 많이 쓴다). 옛 경로는 Hosting 넘기기로 새 경로의 같은 파일에 보낸다.
- **(나) 원본 폴더 이름 자체를 바꾸기** — `git mv`로 `teacher/`·`student/`. 모든 참조(971곳/235파일 + 문서 568곳)를 고친다.
- **(다) 원본 폴더는 두고 원본 링크만 영문으로 + LAN 서버에 영문 별칭** — 공용 폴더 안의 주소를 `/student/…`로 고치고, LAN 서버에 `/teacher/`·`/student/` 마운트를 더한다.

| 기준 | (가) 내보낼 때 바꾸기 | (나) 폴더 이름 바꾸기 | (다) 원본 링크 + LAN 별칭 |
|---|---|---|---|
| 고칠 크기 | 약 20개 파일(설정 2, 빌드 1, 미리보기·서버 링크 5, 학생 화면 1, 시험 약 10) | 235개 파일·971곳 + 문서 160개 | 약 60개 파일(공용 폴더 21, cloud/site 29, 서버, LAN, 시험 다수) |
| 옛 주소(같은 파일로 넘기기) | Hosting 규칙으로 넘김. 같은 빌드에서 나온 같은 파일 | 같음 | 같음 |
| 북마크·저장 로그인·옛 QR | 넘기기로 열림(질의·해시 유지 확인 필요). 로그인·저장값은 출처 단위라 그대로 | 같음 | 같음 |
| 서비스 워커·캐시 | 옛 범위 등록·캐시 지우는 코드 필요(세 방법 공통). LAN에서는 아무 일 안 하게 | 같음, 단 LAN 학생도 범위가 바뀜 | 같음, LAN 학생 범위도 바뀜 |
| 짧은 입구 302 | 도착만 `/teacher/essay.html`·`/student/essay.html`로. 302 유지 | 같음 | 같음 |
| 교실 PC판과의 관계 | **LAN 0곳.** 재작성 전까지 그대로 동작 | LAN 서버·설치 꾸러미·CI·`.gitattributes`까지 지금 고쳐야 함 | LAN 서버를 고침(별칭), 공용 원본이 LAN과 클라우드 두 곳에 맞아야 함 |
| 시험·CI 부담 | 빌드 결과·미리보기·배포 후 시험만. 원본을 보는 시험 수백 곳은 그대로 | 거의 모든 시험·CI 경로 | 원본 문자열을 검사하는 시험 수십 개 |
| 되돌리기 | Hosting 이전 버전으로 롤백하면 끝(넘기기가 302라 브라우저에 남지 않음) | 코드 되돌리기 큼(병합 충돌도 큼) | 중간 |
| 단점 | 원본에는 한글 주소, 실제 서비스는 영문 → "빌드가 바꾼다"는 규칙을 알아야 함. 바꿔 쓰기가 빠뜨린 곳은 빌드 검사로 잡음 | 진행 중인 다른 브랜치와 충돌이 큼. 재작성할 LAN판에 헛수고 | 원본이 LAN·클라우드 두 환경에 동시에 맞아야 해서 실수 여지 큼 |

**추천: (가).** 이유:
1. 고칠 곳이 가장 적고(약 20개 파일), 곧 다시 만들 LAN 교실 PC판을 건드리지 않는다.
2. 바꿔 쓰기는 기계적인 한 가지 규칙(폴더 이름 두 개 → `teacher`·`student`)이고, "Hosting 결과물에 옛 폴더 이름이 하나도 없어야 한다"는 빌드 검사로 빠뜨림을 막는다. `essay-app.js`처럼 따로 만들어지는 파일도 같은 마지막 단계에서 바뀐다.
3. 되돌리기가 쉽다: Hosting 롤백 한 번.
4. 나중에 LAN판을 다시 만들 때 (나)로 넘어가면 바꿔 쓰기 단계를 지우기만 하면 된다(카드 D3B-8).

## 5. 정한 것 (구현 결정)

1. **새 경로 이름**: `교사용_프로그램` → `teacher`, `학생용_프로그램` → `student`. 화면 파일 이름은 그대로(`/teacher/essay.html`, `/student/essay.html`). `essay.html`을 `index.html`로 바꾸지 않는다: 학생 서비스 워커가 `essay.html`만 오프라인 시작 화면으로 캐시하고(`sw.js` `APP_PAGE`), 교사 폴더의 `index.html`은 LAN 전용 옛 대시보드다.
2. **짧은 입구**: `^/teacher/?$` → `/teacher/essay.html`, `^/student/?$` → `/student/essay.html`, **302 유지**(나중에 `essay.html`을 바꿀 여지). 보호자·학교 관리자 3개는 그대로(질문 1).
3. **옛 주소 넘기기**(앱 사이트, 짧은 입구 규칙 **뒤에** 둔다), 처음에는 **302**:
   - `^/(?:교사용_프로그램|%EA%B5%90%EC%82%AC%EC%9A%A9_%ED%94%84%EB%A1%9C%EA%B7%B8%EB%9E%A8)/?$` → `/teacher/essay.html`
   - `^/(?:교사용_프로그램|%EA%B5%90%EC%82%AC%EC%9A%A9_%ED%94%84%EB%A1%9C%EA%B7%B8%EB%9E%A8)/(?P<rest>.+)$` → `/teacher/:rest`
   - 학생도 같은 모양(`학생용_프로그램`, `%ED%95%99%EC%83%9D%EC%9A%A9_%ED%94%84%EB%A1%9C%EA%B7%B8%EB%9E%A8`, → `/student/…`).
   - 한글 그대로와 퍼센트 인코딩을 둘 다 넣는 이유: Hosting이 어느 쪽으로 맞춰 보는지 확실하지 않다. D3B-1에서 확인한 결과에 따라 필요 없는 쪽을 빼도 된다.
   - 302로 시작하는 이유: 301은 브라우저에 남는다. 문제가 생겨 Hosting을 이전 버전(한글 폴더만 있는 버전)으로 되돌리면, 301을 기억한 브라우저는 없는 `/teacher/…`로 가서 404가 난다. 2~4주 문제없으면 301로 바꾼다(D3B-6).
4. **바꿔 쓰기 규칙**(`firebase_prepare.py`, 파일을 쓰기 직전 한 번): Hosting 앱 사이트 결과물 중 확장자 `.html .js .mjs .css`이고, 경로가 `wiki/`로 시작하지 않고 경로 조각에 `vendor`가 없는 파일에서 바이트 문자열 `교사용_프로그램`→`teacher`, `학생용_프로그램`→`student`, 퍼센트 인코딩 두 가지(대문자·소문자 16진수)→같은 영문으로 바꾼다. 그 뒤 **모든** 결과 파일(종류 무관)과 파일 경로에 위 네 문자열이 남아 있으면 빌드를 멈춘다(`ValueError`).
5. **원본은 바꾸지 않는다**: `교사용_프로그램/`·`학생용_프로그램/`·`cloud/site/` 안의 한글 주소는 이번에 고치지 않는다(빌드가 바꾼다). 예외는 학생 화면의 옛 서비스 워커 정리 코드(D3B-4) 하나. `cloud/site` 원본 정리는 하고 싶으면 나중에(D3B-8).
6. **서버가 만드는 링크는 원본을 고친다**(Cloud Run에서 돌아 빌드를 안 거친다): `notifications.py`, `oidc_provider.py`, `api_server.py` `student_direct_url`, `inquiry_service.py`(`cloud/`만, `서버/inquiry_service.py`는 LAN이라 그대로), `server_game_gateway.js`.
7. **배포 순서**: Hosting 먼저(새 경로 + 옛 주소 넘기기), 확인 뒤 Cloud Run(서버 링크). 이 순서면 어느 중간 상태에서도 링크가 깨지지 않는다(Cloud Run이 옛 주소를 줘도 넘기기가 받음). 되돌리기는 거꾸로: Cloud Run 먼저, 그다음 Hosting.
8. **그대로 두는 것**: LAN 교실 PC판 전부(`서버/`, `launch.py`, `START.bat`, `scripts/build_release.py`, `.github/`, `.gitattributes`), 옛 핫픽스 도구(`scripts/publish_*.py`, `firebase_email_verification_release.py` — 지난 배포본용 일회용, 다시 쓰지 않는다), 위키, `cloud/deployment-state.json`, 게임 사이트.
9. Hosting에 함께 올라가는 LAN 전용 옛 화면(`teacher/index.html`, `pico/`, `alley8/`, `donut/` 등)은 지금처럼 그대로 올린다(이름만 바뀜). 빼는 것은 이번 범위가 아니다.

## 6. 작업 카드

순서: D3B-7(사용자 결정으로 먼저) → D3B-1 → 2 → 3 → 4 → 5. 한 작업 폴더·한 브랜치에서 차례로 하고, 검수 뒤 병합. 배포는 사용자가 말할 때(D3B-5의 점검표). D3B-6은 배포 2~4주 뒤, D3B-7·8은 결정이 있을 때만.

공통 규칙(모든 카드): 화면 디자인·문구를 바꾸지 않는다. `.env`·키·인증서·학생·교사 기록·DB 파일을 열지 않는다. `cloud/deployment-state.json`을 고치지 않는다. 배포·푸시 금지. PC가 느리니 시험은 카드에 적은 것만 돌리고 서버·브라우저 시험을 겹쳐 돌리지 않는다.

### D3B-1 Hosting 넘기기 동작 확인 (크기 S)

- **목표**: 5장 3번 규칙이 Firebase Hosting(로컬 에뮬레이터)에서 실제로 어떻게 동작하는지 확인하고 기록한다.
- **할 일**:
  1. 저장소 밖 임시 폴더에 `hosting` 하나짜리 설정과 작은 public 폴더(`teacher/essay.html`, `teacher/x.html`, `teacher/sub/dir/y.js`, `student/essay.html`)를 만든다. 규칙은 5장 3번 그대로 + 짧은 입구 2개.
  2. `firebase emulators:start --only hosting --project demo-d3b`(이 저장소 `cloud/`의 firebase-tools 사용, `scripts/firebase_local.py`가 쓰는 실행 파일과 같게)로 띄운다.
  3. `curl -s -o NUL -w "%{http_code} %{redirect_url}"`로 확인: (a) `/%EA%B5%90…/x.html?view=vote` → 302, 도착 `/teacher/x.html?view=vote`(질의 유지 여부), (b) `/%EA%B5%90…/` 와 `/%EA%B5%90…` → `/teacher/essay.html`, (c) 한글 대안과 퍼센트 대안 중 어느 쪽이 맞는지(하나씩 지운 설정으로), (d) `:rest` 치환이 `sub/dir/y.js`처럼 `/`가 든 값도 그대로 넣는지, (e) `/teacher`·`/teacher/` 짧은 입구.
  4. 결과를 이 문서 끝 "D3B-1 결과"에 표로 적고, 5장 3번 규칙을 결과에 맞게 고친다(예: 한쪽 대안이 안 맞으면 빼기, 질의가 안 이어지면 그 사실과 대책을 적기).
- **건드리지 말 것**: 저장소 코드·설정. 임시 폴더는 끝나면 지운다. 운영 Hosting에 아무것도 배포하지 않는다(미리보기 채널 포함).
- **완료 조건**: 위 (a)~(e) 결과 기록, 에뮬레이터 종료 확인, 문서 커밋.
- **구현 결정**: 에뮬레이터가 실행되지 않으면(자바 없음 등) 억지로 설치하지 말고 "확인 못 함"으로 적는다. 그 경우 D3B-2는 5장 3번 규칙 그대로 진행하고, 실제 동작은 D3B-5 배포 확인에서 본다(302라 되돌리기 안전).
- 질의가 넘기기에서 사라지면: 대책은 D3B-2에서 옛 경로의 **HTML 파일만** 작은 이동 페이지(`location.replace` + `location.search` + `location.hash`)로 남기는 것. 이건 계획을 바꾸는 일이라 그 경우 멈추고 보고한다.

### D3B-2 Hosting 내보내기·넘기기·미리보기 (크기 L)

- **목표**: 빌드가 교사·학생 화면을 `teacher/`·`student/`로 내보내고, 결과물 안의 주소도 영문이며, 옛 주소는 넘긴다. 로컬 미리보기도 같게 동작한다.
- **할 일**:
  1. `scripts/firebase_prepare.py`
     - 맨 위 상수: `ROLE_EXPORT = {"교사용_프로그램": "teacher", "학생용_프로그램": "student"}`와 바꿔 쓸 바이트 쌍(한글 두 개 + 퍼센트 인코딩 대문자·소문자 각 두 개 → 영문).
     - 347줄 `add(folder + "/" + …)` → `add(ROLE_EXPORT[folder] + "/" + …)`, 386줄 `add(folder + "/essay-app.js", …)` → `add(ROLE_EXPORT[folder] + "/essay-app.js", …)`. 원본을 고르는 조건문(`if folder == "교사용_프로그램" …`)과 `essay_bundle()` 안의 `"/교사용_프로그램/inquiry.js"` 비교는 **그대로**(원본 경로 기준).
     - 새 함수 `ascii_role_paths(name, data)`: 5장 4번 규칙대로 바꾼 바이트를 돌려준다. `entries`를 디스크에 쓰기 직전(388줄 `for directory, files, key in …` 앞)에 `entries`의 모든 항목에 한 번 적용한다. 게임 사이트(`game_entries`)는 건드리지 않는다.
     - 새 검사: 바꾼 뒤 `entries`의 모든 이름과 내용에 한글 두 개·퍼센트 인코딩 네 개가 하나라도 있으면 `ValueError("Hosting 결과에 옛 역할 폴더 이름이 남았습니다: <이름>")`.
  2. `firebase.production.json`·`cloud/firebase.json` 앱 사이트 `redirects`
     - 짧은 입구 `/teacher`·`/student` 도착을 `/teacher/essay.html`·`/student/essay.html`로(302 그대로).
     - 짧은 입구 5개 **뒤에** 옛 주소 규칙 4개(5장 3번, D3B-1 결과 반영), 모두 `"type": 302`.
     - `firebase.production.json`의 `/healthz`·`/readyz` 규칙과 순서는 그대로.
  3. `cloud/api_server.py`
     - `preview_redirects()`는 그대로 `(정규식, 도착, 상태)`를 돌려준다.
     - `serve_preview()`에서 맞은 규칙의 도착 주소에 `:이름`이 있으면 `match.groupdict()` 값으로 바꾼다(값은 `quote(값, safe="/")`로 인코딩해 Location을 ASCII로). 질의는 지금처럼 붙인다.
  4. 시험 고치기·더하기
     - `tests/test_domain_switch.py`: `SHORT`의 교사·학생 값을 빌드 결과 경로(`teacher/essay.html`, `student/essay.html`)로 보는 방식으로 바꾼다(원본 존재 확인은 `교사용_프로그램/essay.html`·`학생용_프로그램/essay.html`). 규칙 모양 검사(`\^(/[a-z/]+)/\?\$`)는 짧은 입구 규칙에만 적용하고, 옛 주소 규칙은 따로 검사: 4개, 모두 302, 도착이 ASCII, 짧은 입구보다 뒤. 새 시험: (a) 옛 경로 예시(`/교사용_프로그램/essay.html`, `/학생용_프로그램/lesson-entry.html`, `/학생용_프로그램/vendor/three/three.module.min.js`, `/교사용_프로그램/`)를 미리보기 규칙에 넣으면 새 경로가 나온다, (b) `ascii_role_paths`가 `\/학생용_프로그램\/`(정규식 안 모양)도 바꾼다, (c) 결과에 옛 이름이 남으면 빌드가 멈춘다(작은 가짜 입력으로).
     - `tests/test_firebase_foundation.py`: 빌드 결과 경로 `hosting/교사용_프로그램/…`·`학생용_프로그램/…`(약 25곳)를 `teacher/`·`student/`로. 118줄 요청 경로는 새 경로로 바꾸고, 옛 경로 요청은 302 + Location 확인을 하나 더한다. 새 검사 하나: 결과 전체에 옛 이름 없음.
     - `tests/test_build_patch_anchors.py` 37~38줄, `tests/test_prepare_online_release.py` 135줄(`firebase/hosting/teacher/vote/public/index.html`)
     - `tests/run_firebase_preview.js`: 열고 기다리는 주소 12곳을 새 경로로. 옛 주소 하나(`/교사용_프로그램/essay.html?view=vote`)가 새 주소로 넘어가는지 하나 더한다.
     - `tests/run_edge_offline_service_worker.js` 190줄 → `/student/essay.html`.
- **건드리지 말 것**: `교사용_프로그램/`·`학생용_프로그램/`·`cloud/site/` 원본 파일, LAN(`서버/` 등), 옛 핫픽스 도구와 그 시험, 게임 사이트 설정, `wiki/`.
- **완료 조건**: `python -B scripts/firebase_prepare.py`(기본 출력 `dist/firebase`)가 성공하고 `dist/firebase/hosting`에 `teacher/essay.html`·`student/essay.html`·`teacher/essay-app.js`·`student/essay-app.js`·`student/sw.js`가 있고 한글 폴더가 없다. 통과: `test_domain_switch`, `test_firebase_foundation`, `test_build_patch_anchors`, `test_prepare_online_release`, `test_firebase_build_source`. 마지막에 혼자 `node tests/run_firebase_preview.js` 한 번.
- **구현 결정**: 바꿔 쓰기는 문자열 바꾸기(정규식 아님). 원본 쪽 `must_replace` 고정 문구들은 바꿔 쓰기보다 **먼저** 돌므로 그대로 맞는다. `.svg`·이미지·글꼴은 바꾸지 않는다(검사는 함). 검사가 vendor 파일에서 걸리면 그 파일만 예외로 두지 말고 멈추고 보고한다.
- **이름 붙은 묶음 문법(D3B-1 결과 반영, 2026-12-09 Opus)**:
  - `firebase.production.json`: 문서 형식 그대로 `(?P<rest>.+)`(운영 RE2).
  - `cloud/firebase.json`: `(?<rest>.+)`. 로컬 에뮬레이터(`scripts/firebase_local.py`, re2 없이 자바스크립트 정규식)가 `(?P<`에서 죽기 때문. 두 파일의 옛 주소 규칙은 이 차이 하나만 다르다.
  - `cloud/api_server.py` `preview_redirects()`는 `cloud/firebase.json`을 읽으므로, 컴파일 전에 `(?<이름>`을 `(?P<이름>`으로 바꾼다(파이썬 `re`는 `(?<` 를 뒤쪽 확인으로 읽는다). 뒤쪽 확인 `(?<=`·`(?<!`은 건드리지 않게 `re.sub(r"\(\?<(?=[A-Za-z_])", "(?P<", …)`.
  - 시험(`test_domain_switch`): 두 파일의 옛 주소 규칙이 `(?<` → `(?P<` 바꾼 뒤 같다; 운영 파일은 `(?P<`만, 로컬 파일은 `(?P<`가 없다; 도착 주소의 `:rest`는 규칙에 같은 이름 묶음이 있다.
  - 이 카드에서 에뮬레이터를 띄우지 않는다(무거움). 미리보기 확인은 `serve_preview`와 `run_firebase_preview.js`로.

### D3B-3 서버가 만드는 링크 (크기 S)

- **목표**: Cloud Run이 주는 주소가 새 경로다.
- **할 일**:
  - `cloud/notifications.py` 561~562: `"/teacher/essay.html"`, `"/student/essay.html"`(보호자 `"/guardian.html"` 그대로).
  - `cloud/oidc_provider.py` 122~123: `_TEACHER_LOGIN = "/teacher/essay.html"`, `_STUDENT_LOGIN = "/student/essay.html"`.
  - `cloud/api_server.py` 572: `settings.public_origin + "/student/"`.
  - `cloud/inquiry_service.py` 1866: `f"/student/game-entry.html?…"`(나머지 그대로).
  - `cloud/server_game_gateway.js` 252: `host+'/student/essay.html'`.
  - 시험: `tests/test_oidc_flow.py` 150줄을 새 주소로. `git grep -n "교사용_프로그램/essay.html\|학생용_프로그램/" -- tests/*.py`로 위 다섯 파일의 결과를 검사하는 시험을 찾아(알림·탐구 게임 입장·상태 API) 새 주소로 바꾼다. 원본 파일을 읽는 시험은 고치지 않는다.
- **건드리지 말 것**: `서버/inquiry_service.py`·`서버/start_server.py`(LAN), 클라이언트 원본 파일.
- **완료 조건**: 위 다섯 파일에 옛 폴더 이름 0곳. 통과: `test_oidc_flow`, 고친 시험 파일들, `node --test tests/test_server_game_gateway.js`.
- **구현 결정**: `student_direct_url`은 LAN 서버 쪽 값(`서버/start_server.py` 329~331)과 달라도 된다. 쓰는 쪽(`cloud-learning-ui.js`는 출처만, `essay-foundation.js`는 `lesson-entry.html` 붙임)이 두 값 모두에서 동작한다.

### D3B-4 학생 옛 서비스 워커 정리 (크기 S)

- **목표**: 새 학생 화면을 한 번 열면 예전 경로에 남은 서비스 워커 등록과 그 캐시 항목이 지워진다. LAN에서는 아무 일도 하지 않는다.
- **할 일**: `학생용_프로그램/essay.html`의 서비스 워커 등록 인라인 스크립트(13~21줄) 안, `register('./sw.js')` 뒤에 정리 코드를 더한다.
  - 옛 범위 경로는 실행할 때 만든다: `var legacy = '/' + encodeURI('학생용' + '_프로그램') + '/';` — **글자를 반드시 두 조각으로 나눈다.** 이어 쓰면 D3B-2의 빌드 바꿔 쓰기가 이 값을 `/student/`로 바꿔 버린다.
  - `var own = new URL('./', location.href).pathname;` 이 `legacy`와 같으면(=LAN·옛 주소에서 열린 경우) 아무것도 하지 않는다.
  - 다르면: `navigator.serviceWorker.getRegistrations()`에서 `new URL(r.scope).pathname === legacy`인 등록만 `unregister()`. 그리고 `caches.keys()` 중 `thinkgrow-student-shell-`로 시작하는 캐시마다 `cache.keys()`를 돌며 `new URL(req.url).pathname`이 `legacy`로 시작하는 항목만 `cache.delete(req)`.
  - 모든 단계는 `.catch(function () {})`로 조용히 실패한다. 화면 표시·로그인과 무관하게 `load` 뒤에 돈다.
- **시험**: `tests/test_student_service_worker.js`에 원본 `essay.html`의 인라인 스크립트를 가짜 `navigator.serviceWorker`·`caches`로 돌리는 경우 두 개: (a) 위치가 `/student/essay.html`이면 옛 범위 등록만 지우고 `/student/` 등록과 `/student/…` 캐시는 남긴다, (b) 위치가 옛 경로(퍼센트 인코딩)면 아무것도 지우지 않는다. 그리고 D3B-2 빌드 결과의 `student/essay.html`에 `'학생용' + '_프로그램'`이 그대로 남아 있는지(바꿔 쓰기에 안 걸림) 확인하는 검사를 `test_firebase_foundation.py`에 하나.
- **건드리지 말 것**: `학생용_프로그램/sw.js`(캐시 이름·전략 그대로), 화면 모양, 교사 화면.
- **완료 조건**: 위 시험 통과, D3B-2 빌드 검사(옛 이름 없음) 계속 통과.
- **구현 결정**: 옛 `sw.js` 주소를 넘기기에서 빼서 "스스로 지우는 워커"를 두는 방법은 쓰지 않는다(Hosting 정규식이 앞보기를 못 해 규칙이 복잡해진다). 정리는 새 화면 쪽에서만 한다. 옛 북마크로 오프라인에서 열면 예전 사본이 뜰 수 있는데, 온라인에서 한 번 열면 정리된다.

### D3B-5 배포 후 확인 시험과 배포 점검표 (크기 S)

- **목표**: 배포 뒤 확인 도구가 새 경로와 옛 주소 넘기기를 본다. 사용자가 배포를 말할 때 쓸 순서표가 있다.
- **할 일**:
  - `tests/run_post_deploy_check.js`: 26~27줄 `page`를 `/teacher/essay.html`·`/student/essay.html`로, 136줄을 `/teacher/essay.html#signup`으로. 옛 주소 확인 3개 추가: `/교사용_프로그램/essay.html?view=vote` → 도착 경로 `/teacher/essay.html`이고 `view=vote` 유지, `/학생용_프로그램/lesson-entry.html#token=x` → `/student/lesson-entry.html`이고 해시 유지(그 뒤 학생 로그인 화면으로 가는 기존 흐름은 확인하지 않아도 됨), `/학생용_프로그램/theme.js` → 200.
  - `tests/run_firebase_live.js` 35줄 → `/teacher/essay.html`.
  - 이 문서 7장 점검표를 그대로 두고, 실행 결과 칸만 비워 둔다.
- **건드리지 말 것**: 다른 확인 항목, 기본 주소(`https://thinkgrow.kr`).
- **완료 조건**: 두 파일 문법 확인(`node --check`). 실제 실행은 배포 뒤.
- **구현 결정**: 배포 전에는 이 시험을 운영 주소에 돌리지 않는다(새 경로가 아직 없어 실패한다).

### D3B-6 옛 주소 넘기기를 301로 (크기 XS, 배포 2~4주 뒤)

- **목표**: 문제가 없으면 옛 주소 규칙 4개를 301로 바꾼다.
- **할 일**: 두 설정 파일의 옛 주소 규칙 `"type"`만 301. `test_domain_switch.py`의 옛 주소 규칙 기대값을 301로. 짧은 입구 5개는 302 그대로.
- **완료 조건**: `test_domain_switch` 통과, 다음 Hosting 배포 때 반영.
- **구현 결정**: 이 뒤로는 D-3b 이전 Hosting 버전으로 되돌리면 301을 기억한 브라우저가 404를 본다. 그래서 D-3b 이후 버전끼리만 되돌린다.

### D3B-7 보호자·학교 관리자 경로 (크기 M, 2026-12-09 사용자 "옮겨줘" — D3B-1~5보다 먼저 한다)

- **목표**: 보호자·학교 관리자·학교 이용 신청 화면이 `/parent/`·`/school/`·`/school/apply/`에서 바로 열린다. 옛 주소(`/guardian.html`·`/school-admin.html`·`/school-apply.html`)는 새 주소로 넘어간다. 화면 모양·문구는 그대로.
- **정한 것(구현 결정)**:
  1. **원본 파일 이름은 그대로**(`cloud/site/guardian.html`·`school-admin.html`·`school-apply.html`와 그 css·js). 빌드가 Hosting 결과 경로만 바꾼다. 교사·학생과 같은 방식(가).
  2. **내보내기**: `scripts/firebase_prepare.py`의 `for path, relative in web_files(root / "cloud" / "site"):` 반복(354줄 근처)에서 이름표 `SITE_PAGE_EXPORT = {"guardian.html": "parent/index.html", "school-admin.html": "school/index.html", "school-apply.html": "school/apply/index.html"}`로 결과 경로만 바꾼다(`canonical_cloud_page` 처리는 그대로). 옛 이름으로는 **내보내지 않는다**(옛 주소는 넘기기가 받는다. Hosting은 넘기기가 정적 파일보다 먼저라 둘 다 있어도 넘기기가 이기지만, 헷갈리지 않게 하나만 둔다). 결과에 `guardian.html`·`school-admin.html`·`school-apply.html`가 있으면 빌드를 멈추는 검사를 더한다.
  3. **넘기기 규칙**(`firebase.production.json`·`cloud/firebase.json` 앱 사이트 `redirects`, 모두 302):
     - 짧은 입구 3줄을 바꾼다: `^/parent$`→`/parent/`, `^/school$`→`/school/`, `^/school/apply$`→`/school/apply/`. (지금의 `^/parent/?$`처럼 슬래시 붙은 주소까지 잡으면 새 주소에서 무한 넘기기가 된다. 반드시 슬래시 없는 것만.)
     - 옛 주소 3줄을 짧은 입구 뒤에 더한다: 정규식 `^/guardian\.html$`→`/parent/`, `^/school-admin\.html$`→`/school/`, `^/school-apply\.html$`→`/school/apply/`(JSON 문자열 안에서는 `\\.`로 적는다).
     - 교사·학생 짧은 입구 2줄과 `/healthz`·`/readyz` 규칙·순서는 그대로.
     - 질의(`?invite=…` 등)와 해시(`#me`)가 넘기기 뒤에도 남아야 한다. 해시는 브라우저가 유지한다. 질의는 Firebase Hosting이 넘기기 때 원래 질의를 붙이는지 **로컬 에뮬레이터로 확인**한다(D3B-1 방식: 저장소 밖 임시 폴더, `cloud/`의 firebase-tools, 끝나면 에뮬레이터 종료·임시 폴더 삭제). 에뮬레이터를 못 띄우면 "확인 못 함"으로 적고 진행한다(302라 되돌리기 안전). 질의가 사라지면 멈추고 보고한다.
  4. **링크는 원본을 고친다**(빌드 바꿔 쓰기 없음). 새 주소는 끝에 슬래시를 붙인 모양으로 쓴다:
     - `cloud/site/apps.js` 149 `/school-admin.html`→`/school/`
     - `cloud/site/email-verification.js` 18 `/guardian.html`→`/parent/`
     - `cloud/site/notifications.js` 52 `/guardian.html#me`→`/parent/#me`
     - `cloud/site/school-admin.html` 89 `/school-apply.html`→`/school/apply/`
     - `cloud/site/school-apply.html` 22·97 `/school-admin.html`→`/school/`
     - `cloud/site/index.html`의 짧은 입구 링크(`/parent`, `/school`, `/school/apply`)→슬래시 붙은 새 주소(한 번 덜 넘김). `/teacher`·`/student`는 그대로.
     - `cloud/notifications.py` 563 `"/guardian.html"`→`"/parent/"`
     - 위키 3곳(`wiki/src/content/docs/guardian/index.mdx`, `guardian/signup.mdx`, `start/invite-guardians.mdx`)의 `/guardian.html`→`/parent/`. 위키 원본만 고친다(`wiki/dist`는 git 밖, 배포 전에 `python scripts/wiki_build.py`).
     - 그 밖에 `git grep -n -E "guardian\.html|school-admin\.html|school-apply\.html" -- cloud wiki/src scripts`로 남은 곳을 찾아, **주소로 쓰인 것만** 고친다. 원본 파일 이름(빌드·시험이 디스크에서 읽는 경로), css 주석, 옛 핫픽스 도구(`scripts/publish_*.py`)와 `scripts/live_school_signup_probe.py`의 안내 문구는 그대로.
  5. **세 화면 안 상대 경로 확인**: 세 html과 그 화면이 쓰는 js(`school-admin.js`, `guardian*.js` 등)에서 상대 주소(`./x`, `x.js`, `fetch('api/…')`처럼 `/`나 `http`로 시작하지 않는 것)와 `location.pathname`으로 화면을 가리는 코드를 찾는다. 있으면 절대 경로로 고치거나 새 경로에서도 맞게 고친다(지금 html의 `src`·`href`는 모두 절대 경로로 보임).
  6. **미리보기 서버**(`cloud/api_server.py` `serve_preview`): `/parent/`처럼 슬래시로 끝나는 요청이 결과 폴더의 `index.html`을 주는지 확인하고, 안 주면 그렇게 고친다. 넘기기는 지금처럼 `preview_redirects()`로 처리되고 질의를 붙인다.
  7. **시험**: 원본 파일을 디스크에서 읽는 시험은 그대로 둔다. 주소로 여는 시험만 새 주소로 바꾼다.
     - `tests/test_domain_switch.py`: 짧은 입구 기대값(교사·학생은 지금 그대로, 보호자·학교는 슬래시 주소)과 규칙 모양 검사를 새 규칙에 맞춘다. 새 검사: 옛 주소 3줄이 302이고 짧은 입구 뒤, 짧은 입구 3줄의 정규식이 슬래시 붙은 주소(`/parent/`)와 **맞지 않는다**(무한 넘기기 방지), 빌드 결과에 `parent/index.html`·`school/index.html`·`school/apply/index.html`가 있고 옛 이름 세 개가 없다.
     - 주소로 여는 시험(`tests/test_school_applications_public.py`, `tests/test_guardian_portal_walkthrough.js`, `tests/z7_guardian_site.js`, `tests/test_z7_guardian_school_life.js`, `tests/run_post_deploy_check.js`, `tests/capture_*.js|cjs` 등): `git grep`으로 찾아 열기 주소만 새 주소로. `run_post_deploy_check.js`에는 옛 주소 `/guardian.html?x=1#me`가 `/parent/`로 넘어가는지(질의 유지) 하나를 더한다(실행은 배포 뒤).
     - `tests/test_guardian_engagement_attendance.py` 등 서버 링크를 보는 시험은 `/parent/` 기대로.
- **건드리지 말 것**: 세 화면의 디자인·문구, 교사·학생 경로(D3B-2), LAN(`서버/`), 게임 사이트, `cloud/deployment-state.json`, 다른 저장소(운영자 콘솔·교실 PC 앱 — 확인해 보니 옛 주소 링크가 없다).
- **완료 조건**: `python -B scripts/firebase_prepare.py` 성공, 결과에 새 경로 3개 있고 옛 이름 없음. 통과: `test_domain_switch`, `test_firebase_foundation`, `test_school_applications_public`, `test_guardian_engagement_attendance`, `test_build_patch_anchors`, `test_firebase_build_source`, 고친 Node 시험 파일들(`node --test` 또는 각 파일 실행 방식대로, 하나씩). 마지막에 혼자 `node tests/run_firebase_preview.js` 한 번. 에뮬레이터 확인 결과를 이 문서 끝 "D3B-7 결과"에 적는다.

### D3B-8 원본까지 영문으로 (크기 L, 나중: 교실 PC판 재작성·폐기 때)

- **목표**: 빌드 바꿔 쓰기를 없앤다. LAN판을 다시 만들거나 없앨 때 폴더 실제 이름을 `teacher/`·`student/`로 바꾸고(방법 나) 참조 971곳을 고친 뒤 `ascii_role_paths`를 지운다. D3B-4의 정리 코드도 그때 지운다.
- 원본 정리를 미리 하고 싶다면 `cloud/site`(클라우드 전용, 73곳/29파일)만 먼저 원본을 영문으로 고칠 수 있다. 빌드 결과는 같고, 원본을 검사하는 시험만 바뀐다.

## 7. 배포 점검표 (사용자가 말할 때)

**시작 전**
- [ ] D3B-1~5 검수·병합, 로컬 CI 전체 통과.
- [ ] 되돌릴 곳 적기(읽기 전용): 앱 Hosting 지금 버전, `think-grow-api` 지금 리비전.

**배포**
1. 앱 Hosting 배포(게임 사이트는 바뀐 것 없음): 새 경로 + 옛 주소 넘기기(302).
   - 기록: 운영에서 `(?P<rest>` 규칙이 받아들여지는지(배포 명령이 거절하지 않는지), 한글·퍼센트 중 어느 대안이 맞는지(안 맞는 쪽은 D3B-6 때 뺀다). 결과(2026-12-09 배포): 배포 명령이 `(?P<rest>…)`를 받아들였다. 맞는 쪽은 퍼센트 인코딩 대안(한글 원시 바이트 요청은 404, 브라우저는 늘 퍼센트로 보낸다) → D3B-6 때 한글 대안을 빼도 된다. 앱 Hosting 되돌릴 곳 `f026a45d4902a0fd`, API `think-grow-api-00103-4bl`(되돌릴 곳 `00101-jtd`).
2. 바로 확인: `/teacher`·`/student`가 `/teacher/essay.html`·`/student/essay.html`, 옛 주소 3개(D3B-5)와 `https://schoolclassscorecheck.web.app/교사용_프로그램/essay.html`(옛 출처 → thinkgrow.kr → 새 경로).
3. Cloud Run(`firebase_deploy.py` 기존 절차, 점검 상태 → 확인 → 활성화): 서버 링크(D3B-3).
4. 확인: `node tests/run_post_deploy_check.js`, `node tests/run_firebase_live.js`, 손으로 교사·학생 로그인과 저장 한 번씩, 학생 로그인 QR·수업 입장 카드 QR 새로 만들어 열기, 연동 앱 오류 화면의 로그인 링크, 학생 화면을 한 번 연 뒤 개발자 도구에서 옛 범위 서비스 워커가 없어졌는지.

**되돌리기(거꾸로)**
1. `think-grow-api`를 적어 둔 리비전으로.
2. 앱 Hosting을 적어 둔 버전으로 롤백. 넘기기가 302라 브라우저에 남지 않는다.

## 8. 결정이 필요한 질문

1. ~~보호자·학교 관리자 주소도 옮길까?~~ → **옮김**(2026-12-09 사용자 결정). D3B-7을 먼저 한다.
2. 옛 주소 넘기기를 301로 바꾸는 시점: **추천: 배포 2~4주 뒤 문제없으면**(D3B-6).
3. 교실 PC판(LAN, `서버/start_server.py`) 재작성 계획 문서가 없다. 그리고 `thinkgrow-offline-app`은 이 두 폴더를 쓰지 않는다. LAN판을 다시 만들 때(또는 없앨 때) 폴더 실제 이름 바꾸기(D3B-8)를 그 계획에 넣을까?
4. 배포 시점(D-6처럼 말할 때 한 번에).

## D3B-2 결과

2026-12-09. 바꾼 파일: `scripts/firebase_prepare.py`(ROLE_EXPORT, `ascii_role_paths`, `check_no_old_role_names`), `firebase.production.json`·`cloud/firebase.json`(짧은 입구 도착을 영문으로, 짧은 입구 5개 뒤에 옛 주소 규칙 4개; 운영은 `(?P<rest>.+)`, 로컬은 `(?<rest>.+)`), `cloud/api_server.py`(`preview_redirects`가 `(?<이름>`을 `(?P<이름>`으로 바꿔 컴파일, `serve_preview`가 `:이름`을 묶음 값으로 채움), 시험 `test_domain_switch`·`test_firebase_foundation`·`test_build_patch_anchors`·`test_prepare_online_release`·`run_firebase_preview.js`·`run_edge_offline_service_worker.js`.

- 바꿔 쓰기는 `.html .js .mjs .css`, `wiki/`·`vendor` 제외, 한글·퍼센트(대/소문자) 4종 → 영문. 그 뒤 모든 결과의 이름·내용에 옛 이름이 남으면 `ValueError`.
- 시험: `test_domain_switch`·`test_firebase_foundation`·`test_build_patch_anchors`·`test_prepare_online_release`·`test_firebase_build_source` 47개 통과. `node tests/run_firebase_preview.js` 1회 통과(옛 한글 주소 → `/teacher/essay.html?view=vote` 넘기기 확인 추가; 이 작업 폴더에는 playwright가 없어 `NODE_PATH`를 주 저장소 `node_modules`로 지정).
- 카드에 없던 결정: 원본 `교사용_프로그램/교사용_프로그램.html`·`학생용_프로그램/학생용_프로그램.html`(LAN용 `index.html`로 가는 423바이트 이동 쪽지)은 파일 이름에 옛 이름이 들어 있어 검사에 걸렸다. Hosting 결과에서 이 둘을 뺐다(옛 주소로 열면 404). 또 빌더가 옛 산출물 삭제 뒤 빈 폴더(옛 한글 폴더)도 지우게 했다.
- 남긴 것: Firebase 에뮬레이터는 띄우지 않았다(카드 지시). 운영 Hosting에서 `(?P<rest>` 수락과 한글·퍼센트 중 맞는 쪽은 D3B-5 배포 확인. 원본 한글 주소는 그대로(빌드가 바꿈).

## D3B-3 결과

2026-12-09. `cloud/notifications.py`(푸시 알림 `url` 교사·학생), `cloud/oidc_provider.py`(`_TEACHER_LOGIN`·`_STUDENT_LOGIN`), `cloud/api_server.py`(`student_direct_url` → `/student/`), `cloud/inquiry_service.py`(`launch_url` → `/student/game-entry.html?…`), `cloud/server_game_gateway.js`(학생 돌아가기 → `/student/essay.html`)의 옛 폴더 이름을 영문으로 바꿨다(다섯 파일 모두 옛 이름 0곳, 보호자 `/guardian.html`은 그대로). 시험은 `tests/test_oidc_flow.py` 150줄, `tests/test_server_game_gateway.js` 51·103줄만 새 주소로 바꿨다(다른 시험은 이 다섯 파일의 결과를 옛 주소로 검사하지 않음). `test_server_game_gateway.js`는 학생 돌아가기 주소가 든 시작 화면의 SHA-256(`V3.launch`) 고정값 하나도 새로 계산해 바꿨다(바뀐 것은 주소뿐). 통과: `test_oidc_flow` 7개, `node --test tests/test_server_game_gateway.js` 34개(이 작업 폴더에 `ws`가 없어 `NODE_PATH`를 주 저장소 `cloud/node_modules`로). 배포 순서는 5장 7번(Hosting 먼저, 그다음 Cloud Run).

## D3B-4 결과

2026-12-09. `학생용_프로그램/essay.html` 등록 스크립트의 `load` 안에 정리 코드를 더했다(옛 범위 이름은 `'학생용' + '_프로그램'` 두 조각으로 실행 때 만듦; 자기 위치가 옛 경로면 아무것도 안 함; 모든 단계 `.catch`). `sw.js`·화면 모양·교사 화면은 그대로. 시험: `test_student_service_worker.js`에 (a)(b) 두 경우 추가(전체 12개 통과), `test_firebase_foundation.py`에 빌드 결과에 두 조각 이름이 남았는지 검사 하나. 빌드의 남은 이름 검사도 통과. 통과 숫자는 아래 보고 참조.

## D3B-5 결과

2026-12-09. `tests/run_post_deploy_check.js`: 교사·학생 `page`를 `/teacher/essay.html`·`/student/essay.html`로, 가입 화면 주소를 `/teacher/essay.html#signup`으로 바꾸고 옛 주소 확인 3개를 더했다(교사 `?view=vote` 질의 유지, 학생 `lesson-entry.html#token=x` → `/student/lesson-entry.html`, `/학생용_프로그램/theme.js` 최종 200·`/student/theme.js`). `tests/run_firebase_live.js` 35줄 → `/teacher/essay.html`. 두 파일 `node --check` 통과. 운영 주소에는 실행하지 않았다(배포 전). 7장 점검표는 그대로이고 1번에 운영 `(?P<rest>` 수락·대안 기록 한 줄만 더했다. 남김: `tests/run_game_execution_live.js`(308·315·680줄)의 옛 주소 판단은 보류.

## D3B-1 결과

2026-12-09, 로컬 Hosting 에뮬레이터만(운영 Hosting 아님). firebase-tools 15.19.1(저장소 고정), 자바 21, 포트 5078, 설정 3종(한글+퍼센트 둘 다 / 한글만 / 퍼센트만)과 옛 짧은 입구 설정 1종. 요청은 브라우저처럼 퍼센트 인코딩된 주소를 그대로 보냈고, 모든 넘기기는 302였다. 에뮬레이터는 re2 모듈이 설치되지 않아 자바스크립트 정규식으로 맞춘다(운영은 RE2).

| 항목 | 요청 | 결과 | 운영 확인 |
|---|---|---|---|
| (a) 질의 유지 | `/%EA%B5%90…/x.html?view=vote` | 302 → `/teacher/x.html?view=vote`. `&a=%ED%95%9C`처럼 인코딩된 질의도 그대로 이어짐. (`#h`는 curl이 서버로 보내지 않아 시험 불가, 브라우저가 자체로 유지) | 필요(D3B-5) |
| (b) 폴더만 | `/%EA%B5%90…/`, `/%EA%B5%90…` | 둘 다 302 → `/teacher/essay.html` (학생도 `/student/essay.html`) | 필요(D3B-5) |
| (c) 한글만 설정 | 퍼센트 인코딩 요청 | 넘김(정상). 에뮬레이터는 경로를 먼저 디코딩한 뒤 정규식에 맞춘다 | 필요(D3B-5) |
| (c) 퍼센트만 설정 | 퍼센트 인코딩 요청 | 맞지 않음, 404 | 필요(D3B-5) |
| (d) `:rest`에 `/` 포함 | `/%EA%B5%90…/sub/dir/y.js` | 302 → `/teacher/sub/dir/y.js` (한글 파일 이름도 질의 값도 그대로) | 필요(D3B-5) |
| (e) 짧은 입구 | `/teacher`, `/teacher/`, `/student`, `/student/` | 모두 302 → `/…/essay.html` (영문 도착 주소라 정상) | 불필요 |
| (e) 옛 입구의 이중 인코딩 | 옛 설정(도착 주소가 `/%EA%B5%90…/essay.html`)으로 `/teacher` | 15.19.1에서도 `%25EA%25B5…`로 이중 인코딩됨. 원인: superstatic `redirects.js`가 도착 주소에 `encodeURI`를 한 번 더 건다. 운영은 2026-12-09에 정상 확인됨 | 에뮬레이터와 운영이 다름. 새 규칙의 도착 주소는 영문이라 영향 없음 |
| 기타 | 원시 한글 바이트를 퍼센트 인코딩 없이 보냄(브라우저는 안 이렇게 보냄) | 15.19.1 에뮬레이터가 `URIError`로 죽음(시험 도구 한정) | 해당 없음 |
| 기타 | 규칙의 `(?P<rest>.+)` | 에뮬레이터가 시작 중 `Invalid group` 오류로 죽음(re2 없이 자바스크립트 정규식을 쓰기 때문). `(?<rest>.+)`로 바꾸면 동작 | 운영은 RE2의 `(?P<…>` 문서 형식이라 필요(D3B-5) |

해석:
1. 질의가 넘기기에서 **사라지지 않는다**(a). 질의 때문에 계획(옛 경로 HTML 이동 페이지)을 바꿀 필요 없음.
2. 에뮬레이터 기준으로는 한글 대안만 맞고 퍼센트 대안은 맞지 않는다. 그러나 운영 Hosting이 디코딩 전후 어느 쪽에 맞추는지는 에뮬레이터 결과로 단정하지 못한다(이중 인코딩이 에뮬레이터와 운영에서 달랐던 것처럼). 그래서 5장 3번 규칙은 **두 대안 그대로** 둔다(302라 해가 없고, 안 맞는 쪽은 그냥 쓰이지 않음). 운영에서 어느 쪽이 맞는지 D3B-5 배포 확인에서 보고 D3B-6 때 불필요한 쪽을 뺀다.
3. D3B-2 주의: 5장 3번의 `(?P<rest>…)`는 로컬 에뮬레이터(`firebase emulators:start`, re2 미설치)에서 시작 단계에 에뮬레이터를 죽인다. 운영 Hosting은 RE2라 `?P<`가 문서 형식이다. 따라서 규칙은 그대로 두되, D3B-2는 (1) 로컬 에뮬레이터를 이 설정으로 띄우지 않거나(미리보기는 `serve_preview` 파이썬 정규식으로 가능) (2) 에뮬레이터에서 필요하면 별도 설정을 쓴다. 운영에서 `(?P<…>` 가 받아들여지는지는 D3B-5 배포 전 확인 항목.
4. 시험 정리: 임시 폴더 삭제, 에뮬레이터 종료, 5078·4400·4500 포트 닫힘 확인, 내가 띄운 java 프로세스 없음.

## D3B-7 결과

(D3B-7에서 채움)

### 에뮬레이터 확인 (2026-12-09)

저장소 밖 임시 폴더, Hosting 에뮬레이터만(`demo-d3b7`, 포트 5077), `cloud/firebase.json`의 `redirects`를 그대로 사용. 저장소가 고정한 firebase-tools 15.19.1은 이 작업 폴더에 설치돼 있지 않아 전역에 있던 15.34.0으로 띄웠다(Hosting 에뮬레이터만 사용). 끝난 뒤 에뮬레이터 종료(포트 닫힘)와 임시 폴더 삭제를 확인했다.

| 요청 | 결과 |
|---|---|
| `/guardian.html?invite=INV-1&x=2` | 302 → `/parent/?invite=INV-1&x=2` (질의 유지) |
| `/school-admin.html?a=1` | 302 → `/school/?a=1` (질의 유지) |
| `/school-apply.html` | 302 → `/school/apply/` |
| `/parent`, `/school`, `/school/apply` | 302 → 슬래시 붙은 주소 |
| `/parent/`, `/school/`, `/school/apply/`, `/parent/?invite=INV-1` | 200 (넘기지 않음, 무한 넘기기 없음) |

참고(이 카드 범위 밖, 기존 동작): `/teacher` → 한글 폴더 퍼센트 인코딩 도착 주소가 에뮬레이터에서 한 번 더 인코딩(`%25EA…`)되어 나왔다. D3B-1에서 확인할 부분이다.

### 구현 메모

- `scripts/firebase_prepare.py`: `SITE_PAGE_EXPORT`로 `cloud/site` 반복에서 결과 경로만 바꾸고, 옛 이름이 결과에 있으면 `ValueError`. 원본 파일 이름은 그대로.
- 두 설정 파일: 짧은 입구 3줄을 `^/parent$`·`^/school$`·`^/school/apply$`로, 옛 주소 3줄을 그 뒤에 더함(모두 302).
- 링크 고침: `apps.js`, `email-verification.js`, `notifications.js`, `school-admin.html`, `school-apply.html`, `index.html`, `cloud/notifications.py`, 위키 3곳. 남긴 것: 디스크의 원본 파일 이름을 쓰는 곳, css 주석, `scripts/publish_*.py`·`live_school_signup_probe.py` 안내 문구, `docs/` 옛 기록.
- 세 화면과 그 js의 상대 경로: 없음(html은 모두 절대 경로, `location.pathname`은 자기 자신 주소를 다시 쓰는 데만 사용).
- 미리보기 서버(`serve_preview`): 슬래시로 끝나는 주소에 `index.html`을 이미 주고 있어 고치지 않음. 시험으로 고정(`test_firebase_foundation`).
- 시험: `test_domain_switch`(새 규칙·무한 넘기기 방지·옛 주소 3줄), `test_firebase_foundation`(새 경로 3개 있고 옛 이름 없음, 미리보기 200·옛 주소 302+질의), `test_school_applications_public`, `test_app_launcher`, `run_post_deploy_check.js`(옛 주소 3개 추가, 실행은 배포 뒤).
- 고치지 않은 시험: `test_guardian_portal_walkthrough.js`, `z7_guardian_site.js`, `test_z7_guardian_school_life.js`, `capture_*`는 자체 로컬 서버가 원본 파일 이름(`/guardian.html`)을 디스크에서 읽어 주는 방식이라 주소가 아니라 파일 경로다.
- 위키 원본을 고쳤으므로 `python scripts/wiki_build.py`로 `wiki/dist`를 다시 만들었다(git 밖). 배포 전에도 다시 필요하다.
