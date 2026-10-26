# REPORT: 홈페이지 진입형 통합 마켓플레이스 (MARKETPLACE-20261024)

작업일: 2026-10-24 · 범위: 로컬 구현 + 합성 자료 검증까지 (커밋·푸시·배포·운영 데이터 접근 없음)

## 1. 변경한 파일

| 파일 | 변경 | 성격 |
|---|---|---|
| `cloud/marketplace.py` (신규) | 통합 검색·상세·다운로드 계층. NFKC+소문화+공백 제거 검색 정규화, 유형별 Firestore 커서 페이지, 게시 상태·승인 바인딩 재검증, 문항 JSON/ZIP·게임 ZIP 파일 응답(RFC 5987 한글 파일명, SHA-256 헤더, 내부 경로 비노출) | 신규 |
| `cloud/api_server.py` | `/api/marketplace/*` 라우트 연결(`marketplace_route` + dispatch 분기 + 지연 provider) | 기존 파일 수정 |
| `cloud/learning_extensions.py` | `publish_problem_share`가 선택 입력 `description`·`tags`(각각 500자/10개×30자 검증)를 스냅샷에 저장하고 `search_blob`을 계산. 기존 게시 계약은 유지(불변 스냅샷·멱등) | 기존 파일 수정 |
| `cloud/game_service.py` | `publish_game_share`가 선택 입력 `subject`·`grade_band`·`tags`를 저장하고 `search_blob` 계산. `_shared_game_storage_prefix`는 `marketplace.py`의 단일 구현을 임포트(순환 import 제거를 위해 이동, 동작 동일) | 기존 파일 수정 |
| `cloud/site/marketplace.html|css|js` (신규) | 통합 화면: 통합 검색, 전체/문항/게임 탭, 유형별 필터, 카드 목록, 다음 페이지, 상세 다이얼로그(문항 본문·예시 답안·평가 기준·첨부/게임 파일 목록·매니페스트·해시·승인 출처·실행 조건·이용 범위), `내 계정에 담기`(기존 package-import / install API)와 `파일 다운로드`(신규 경로) 분리, `자료 공유하기`(기존 게시 절차로 연결), `내 자료`(게시 중·철회·승인 철회 상태), URL 해시 상태 보존 | 신규 |
| `cloud/site/index.html` | 상단 메뉴·모바일 메뉴에 `마켓플레이스`, 첫 화면에 `마켓플레이스 둘러보기` 추가(학생 로그인 유지) | 기존 파일 수정 |
| `cloud/site/cloud-learning-ui.js` | 교사 도구 카드에 `마켓플레이스(문항·게임 검색·공유)` 진입 추가 | 기존 파일 수정 |
| `cloud/site/cloud-games.html` | 관제실 내비에 `마켓플레이스(게임 탭)` 링크 추가 | 기존 파일 수정 |
| `학생용_프로그램/essay.js` | 로그인 성공 후 `next` 파라미터가 `^/marketplace\.html([?#].*)?$`과 일치할 때만 해당 경로로 이동. 외부 URL·open redirect 차단. 다른 로그인 흐름 무변경 | 기존 파일 수정 |
| `tests/test_marketplace.py` (신규) | 합성 자료 테스트 18건(아래 4절) | 신규 |
| `.mece/cells/MARKETPLACE-20261024/TASK.md|REPORT.md|synthetic_server.py` | 작업 셀 문서 + 합성 검증 서버(1회용) | 신규 |

패키징 연결: `scripts/firebase_prepare.py`는 `cloud/site` 전체를 복사하므로 marketplace 3종이 자동 포함됩니다(빌드 307파일에서 확인). `essay.js`는 빌드 시 `essay-app.js`로 번들되어 `next` 처리가 포함됩니다. 신규 Firestore 색인은 불필요했습니다 — 검색은 단일 `where(status==published) + order_by(published_at)` 쿼리(기존 인덱스 계약) 위에서 서버가 필터·병합·페이지 처리하므로 `firestore.indexes.json` 변경 없음.

## 2. 화면·API·권한 동작

- **권한**: 마켓플레이스 API 3종(search/item/download)은 모두 쿠키 세션을 서버에서 재검증하고 교사 역할이 아니면 거부합니다. 게임 검색·상세·다운로드는 기존 `_share_submission_is_current`로 승인 철회를 fail-closed 확인하고, 문항은 `status==published`만 대상입니다. 철회·승인 취소 자료는 목록 제외 + 상세/다운로드 404. 이미 설치된 독립 사본은 건드리지 않습니다(기존 정책).
- **다운로드**: 파일명(ASCII fallback + `filename*=UTF-8''`), Content-Type, 크기, SHA-256(`X-Content-SHA256`) 헤더 제공. 게임 ZIP은 기록된 `package_hash`와 실제 바이트 해시 대조 후 서비스하며, 기존 일일 다운로드 한도(`_record_game_download`)를 정확히 한 번 적용합니다. 문항은 첨부가 있으면 manifest.json+package.json+검증된 첨부 ZIP(멤버 경로 살균), 없으면 기존 호환 JSON입니다. 서버는 압축을 풀지 않으므로 경로 탈출·압축 폭탄 실행 위험이 없고, 문항 ZIP 생성 시 멤버 이름을 살균합니다.
- **로그인 복귀**: 비로그인 상태에서 마켓플레이스는 `/교사용_프로그램/essay.html?next=/marketplace.html#...`로 보내고, essay.js는 허용 정규식을 통과한 `next`만 복귀 대상으로 받습니다. 탭·검색어·필터·상세 ID는 URL 해시에 보존됩니다.
- **데이터 호환**: 게시물 스냅샷은 기존 형태 그대로이며 `description`/`tags`/`search_blob`/`subject`/`grade_band`는 추가 필드입니다. `search_blob`이 없는 기존 문서는 조회 시 공개 필드로 즉석 계산하는 폴백이 있어 보강 전에도 검색됩니다.

## 3. 실행한 명령과 결과 (현장 검증과 구분 — 전부 로컬·합성)

| 명령 | 결과 |
|---|---|
| `python tests/test_marketplace.py` | **18/18 통과** — 125개 합성 자료 페이지 누락·중복 없음(7페이지), 필터(유형·검색어·묶음·실행방식), 레거시 문서 검색 폴백, 소유자 플래그, 학생 거부, 첨부 ZIP 무결성, 변조 첨부 거부, 버전 불일치 거부, 게임 다운로드 1회 계량(2회 누적 확인), ZIP 변조 거부, 게시→검색 필드 보강·멱등, 타 교사 가져오기 왕복, 철회·승인 취소 차단, 악성 ZIP 무해 서빙+생성 ZIP 경로 살균 |
| `python -B -m unittest discover -s tests -p "test_question_package_sharing.py"` | 13/13 통과 (기존 문항 패키지 회귀) |
| `python -B -m unittest discover -s tests -p "test_essay_extensions.py"` | 16/16 통과 (기존 확장 회귀) |
| `python -B -m unittest discover -s tests -p "test_essay_assets.py"` | 5/5 통과 |
| `python -B -m unittest discover -s tests -p "test_firebase_game_sharing.py"` / `test_firebase_game_submissions.py` / `test_firebase_game*.py` | 통과(일부는 합성 에뮬레이터 필요로 기존 skip 유지) |
| `node --check` marketplace.js·cloud-learning-ui.js·cloud-games.js·essay.js·public-home.js | 전부 통과 |
| `python scripts/firebase_prepare.py` | Hosting 번들 307파일 재생성. marketplace 3종 포함, index.html 마켓플레이스 링크 3곳, 교사 번들에 `next` 처리 포함 확인 |
| 브라우저(Chromium 자동화, 로컬 정적+합성 서버) | 홈: 1440/1024/768/390px에서 가로 넘침 없음, 내비·히어로 마켓플레이스 버튼 노출, 학생 로그인 유지. 마켓플레이스: 합성 교사 B 세션으로 120문항+5게임 검색, 20→40개 다음 페이지, 문항 상세(본문·예시 답안·평가 기준·버튼 2종), 게임 탭 5건·준비됨 칩·설치/다운로드 버튼·파일 목록, 검색어+탭 해시 새로고침 보존, 390px 1열·넘침 없음. 비로그인 → `essay.html?next=/marketplace.html#tab=problem&q=관찰&subject=과학` 리다이렉트(해시 보존 확인), `next` 정규식이 외부 URL·경로 사칭 거부 |
| curl (합성 서버) | 게임 ZIP 200(UTF-8 파일명, X-Content-SHA256=실측 해시, 멤버 정상), 문항 JSON 200(manifest 유효) |

합성 검증 서버(`synthetic_server.py`)는 실제 `MarketplaceService`를 Mock Firestore 위에서 구동한 1회용 로컬 서버로, 127.0.0.1 전용이며 운영 자료·네트워크를 사용하지 않습니다.

### 구현 중 발견·수정한 결함

1. Content-Disposition 한글 파일명이 HTTP 헤더 인코딩(latin-1)에서 예외 — RFC 5987 `filename*=UTF-8''` + ASCII fallback으로 수정(합성 서버 응답에서 재확인).
2. 순환 import 회피를 위해 접두사 헬퍼를 `marketplace.py` 단일 구현으로 이동.
3. `game_service.py`·`learning_extensions.py`의 기존 import 줄을 패치 과정에서 잘못 자른 사례 2건을 즉시 복구(최종 diff에서 정상 확인).

## 4. 미완료 사항과 운영 적용 주의점

- **운영 검색 필드 보강(선택)**: 기존 게시물은 `search_blob`이 없어도 폴백으로 검색되지만, 운영 규모가 커지면 게시물 단위 재게시 또는 일괄 스크립트로 `search_blob` 보강을 권장합니다. 이번 셀은 운영 쓰기를 하지 않았습니다. dry-run 방법: `problemShares`/`gameShares`에서 `search_blob` 누락 문서 수를 읽기 전용으로 집계한 뒤, 보강 스크립트는 배포 절차에서 승인 후 실행하고 복구는 필드 제거(단일 필드 업데이트)로 가능합니다.
- **서버형 게임 공유**: 현재 공유 게시는 정적 전용 계약을 유지했습니다. 서버형은 기존 제출·승인 경로와 화면 표기("소스 패키지만 제공 / 온라인 실행은 승인된 실행 환경 필요")로 구분됩니다. 서버형 공유 게시 확장은 이번 셀 범위에서 제외했습니다(계획서 4장의 연결 과제).
- **문항 신고**: 기존 게임 신고 흐름은 유지되며, 문항 신고 접수 UI는 이번 화면에 포함하지 않았습니다(계획서 4장의 "같은 화면에서 접수"는 후속 과제로 남김).
- **미확인 운영 사항**: 실제 Firebase Auth·Firestore·Storage에서의 로그인·게시·다운로드, 실제 기기(태블릿·휴대폰) 확인, 학교망, Playwright 기반 기존 UI 회귀는 실행하지 않았습니다. 브라우저 확인은 로컬 Chromium 자동화 기준입니다.
- **운영 배포**: 이번 산출물은 로컬 Hosting 번호만 재생성했습니다. 배포는 별도 승인 절차(`integration/RELEASE_CHECKLIST.md` 계열)에서 수행하세요. 되돌리기: 이번 셀 추가 파일 6종 삭제 + 수정 7파일을 작업 전 상태로 복원하면 되며, 데이터베이스 변경은 없습니다.

## 4-1. 검수 지적 5건 수정 (2026-10-24 2차)

검수 "부분 통과" 지적을 다음과 같이 수정하고 재검증했습니다.

1. **문항 유형·게임 준비 상태 필터 미작동** — 검색 요청에 `qtype`·`ready`를 포함하고(`marketplace.js`), 서버가 `question_type`(게시 시점 저장, 묶음은 `bundle-mixed`, 레거시 문서는 패키지에서 즉석 산출)과 `ready_to_run`(승인 출처 기반)으로 결과를 걸러냅니다. 테스트: `test_qtype_filter_changes_results`, `test_ready_filter_changes_game_results`. 브라우저에서 ready=ready → 5게임, qtype=essay → 문항만 표시 확인. 탭 전환·새로고침 시 유형에 맞지 않는 필터는 자동으로 지웁니다.
2. **600건 상한·숫자 페이지** — 숫자 오프셋과 600건 창을 제거하고 유형별 `(published_at, id)` 워터마크 커서로 바꿨습니다. 각 요청은 유형별 최대 400문서만 스캔하고 커서가 이어받으므로 600건을 넘어도 전체가 도달 가능합니다. 병합은 peek 기반(비교 후 진 판 행은 커서 밖에 두고 다음 페이지에서 재비교)이라 누락·중복이 없습니다. 테스트: `test_cursor_pagination_beyond_legacy_cap`(620문항 13페이지 완전 커버). 실제 Firestore 경로는 `start_after`를, 모의 경로는 같은 의미의 `<` 필터를 사용합니다.
3. **공유 설명·태그 입력 화면 부재** — 문항 게시 화면(`cloud-learning-ui.js`)과 게임 게시 화면(`cloud-games.js`)에 공유 설명·태그(게임은 과목·학년 포함) 입력을 추가했고, 서버는 설명 미입력 시 매니페스트 값으로 폴백합니다. **재게시 시에도** 설명·태그·search_blob·과목·학년을 갱신합니다(문항 `ref.update`, 게임 `transaction.update`). 테스트: `test_republish_refreshes_description_tags_and_search`.
4. **내 자료 문항 이력 누락** — 서버에 `my-problem-shares` 읽기 액션(소유자 전체 상태, 철회 포함, 200건)을 추가하고 `내 자료` 다이얼로그가 이를 사용해 게시 중·철회 상태를 함께 표시합니다. 테스트: `test_my_problem_shares_includes_withdrawn_history`. 브라우저에서 철회 행 "철회됨" 표시 확인.
5. **공유 버튼 미연결·뒤로 가기** — `essay.js`가 `?marketplace-share=problem`으로 진입하면 교사 초기 화면을 자료실(templates) 뷰로 열고, `cloud-learning-ui.js`가 해당 카드로 스크롤한 뒤 파라미터를 제거합니다. 검색 조건 변경은 `pushState`로 히스토리에 쌓여 브라우저 뒤로 가기가 이전 조건(필터 값 포함)을 복원함을 브라우저에서 확인했습니다.

수정 파일 추가: `cloud/marketplace.py`(커서·필터 재작성), `cloud/learning_extensions.py`(question_type 저장·재게시 메타데이터·my-problem-shares), `cloud/game_service.py`(재게시 메타데이터·설명 오버라이드), `cloud/site/marketplace.js`(qtype·ready 전송, 탭 전환 필터 정리, pushState), `cloud/site/cloud-learning-ui.js`(설명·태그 입력, 파라미터 스크롤), `cloud/site/cloud-games.js`(설명·태그·과목·학년 입력), `tests/test_marketplace.py`(회귀 5건 추가, 총 23건).

구현 중 추가 수정한 결함: 병합 루프에서 비교 후 진 판 행이 유실되던 문제(peek 기반 병합으로 해결)와 필터 문자열 `ready`가 데크 변수명과 충돌하던 문제(이름 변경).

**범위 확인 요청 사항**: 서버형 게임 공유 연동과 문항 신고 기능은 계획서 4장 과제로 이번 출시 범위에서 제외했습니다. 이번 출시에 필수라면 다음 셀로 분리해 진행해야 하며, 특히 서버형 공유는 승인·격리 실행 계약 확정이 선행되어야 합니다.

재검증 명령과 결과: `python tests/test_marketplace.py` → **23/23 통과**, `test_question_package_sharing` 13/13, `test_essay_extensions` 16/16, `test_essay_assets` 5/5 통과, 빌드 307파일 재생성, 브라우저에서 필터·커서·내 자료·뒤로 가기 재확인.

## 5. 보존 확인

작업 전 `git status --short` 36행 → 작업 후 45행. 증가분은 이 셀의 신규 파일 6종과 수정 파일 반영이며, 이전 셀(`PUBLIC-HOME-20261024` 등) 자료와 사용자의 기존 수정(essay.css, classroom_data.py, identity* 등)은 수정하지 않고 보존했습니다. `reset`·`clean`·`stash`·checkout을 사용하지 않았습니다. 커밋·푸시·배포 없음.
