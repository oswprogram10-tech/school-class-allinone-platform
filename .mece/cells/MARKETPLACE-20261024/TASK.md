# TASK: 홈페이지 진입형 통합 마켓플레이스 (MARKETPLACE-20261024)

계획 원본: `C:\Users\oswtv\Documents\Codex\2026-10-22\thinkgrow-handoff-2026-10-22\outputs\thinkgrow-marketplace-plan-20261024.md`

## 범위

구현(로컬·합성 검증까지). 커밋·푸시·배포·운영 데이터 접근·패키지 설치 없음.

- 홈페이지(`cloud/site/index.html`, `public-home.css`)에 마켓플레이스 진입 추가.
- 신규 통합 화면 `cloud/site/marketplace.html|css|js` (`/marketplace.html`).
- 서버 공통 검색·페이지·다운로드 계층 `cloud/marketplace.py` + `cloud/marketplace_routes.py`, `cloud/api_server.py` 연결.
- 게시 시점 검색 필드 보강(문항 `learning_extensions.py`, 게임 `game_service.py`). 기존 문서 호환 유지.
- 교사 메뉴·게임 관제실·홈페이지 진입 링크, 안전한 로그인 복귀(`essay.js` 제한된 `next` 파라미터).
- 합성 자료 테스트 `tests/test_marketplace.py`, 온라인 빌드 산출물 재생성.

## 기존 자료 계약 (구현 전 확정)

### 문항 공유 (`cloud/learning_extensions.py`, 컬렉션 `problemShares`)

- 게시: `POST /api/essay/problem-share-publish` (`problem-share-publish` 액션). 요건: `rights_confirmed`, `privacy_reviewed` 모두 true, 내 문제은행 소유 문제 1~30개(`INVALID_PROBLEM_BUNDLE`), 스냅샷 512KB 한도, 본문 해시(`content_sha256`) 기반 불변 스냅샷, 동시 게시 멱등(동일 해시 재게시는 `already_published`). 첨부는 게시 시점 스냅샷(`attachments` 컬렉션 + Storage `attachments/{id}`), 게시 실패 시 롤백.
- 조회: `GET /api/essay/problem-shares`(최근 100개 published), `GET /api/essay/problem-share-detail?id=`. 상세는 `package`(format `think-grow-package/v1`, manifest.sha256, 문항 본문·정답·평가 기준·첨부 메타)를 포함하며 교사 세션 필수.
- 철회: `POST /api/essay/problem-share-withdraw` (소유자만). 철회 후 상세 404(`SHARED_PROBLEM_NOT_FOUND`) — 신규 조회·다운로드 차단은 서버에서 이미 강제.
- 가져오기: `POST /api/essay/package-import` (기존 독립 사본 API — 재사용).

### 게임 공유 (`cloud/game_service.py`, 컬렉션 `gameShares`)

- 게시: `POST /api/games/shares/{id}/publish` — 현재 설치된 검증 통과 정적 게임만(`UNSUPPORTED_RUNTIME_TYPE`), ZIP 원본 해시 재검증, 승인 제출 기반 게시는 승인 바인딩 재확인. 스냅샷 불변(`SHARED_GAME_IMMUTABLE`), 동시 게시 멱등.
- 서버형 게임: 현재 공유 게시는 정적 전용. 서버형은 별도 제출·승인(`server_game_routes`, `gameSubmissions`) 경로가 유일하며 이번 셀은 "소스 패키지 수령 vs 온라인 실행 준비"를 화면 표기로 구분(공유 게시 확장은 하지 않음 — 계획서 5장 표기 요건만 충족).
- 조회: `GET /api/games/shares`(published, 최근 100, `_share_submission_is_current`로 승인 철회 시 fail-closed), `GET /api/games/shares/{id}`, `GET /api/games/shares/mine`.
- 설치(계정 복사): `POST /api/games/shares/{id}/install` (`reviewed:true` 필요) — 재사용.
- 철회: `POST /api/games/shares/{id}/withdraw`. 승인 철회 시 `_share_submission_is_current`가 목록·상세에서 자동 차단.
- ZIP 원본: Storage `game-shares/{share_id}/{package_hash}/__package.zip`. 내부 경로는 응답으로 노출 금지.
- 다운로드 한도: `_record_game_download`(일일 바이트 트랜잭션, `GAME_DAILY_DOWNLOAD_QUOTA_EXCEEDED`) — 새 다운로드 경로에서 정확히 한 번 적용.

### 공통 검색·페이지 계약 (이번 셀에서 신설)

- `GET /api/marketplace/search?q=&type=all|problem|game&subject=&grade=&category=&runtime=&bundle=&sort=newest|title&page_size=&cursor=`
  - 응답: `{items:[{type:'problem'|'game', id, title, description, subject, grade_band, category, unit, tags, version, published_at, problem_count|package_bytes, is_owner}], next_cursor}`.
  - 서버에서 게시 상태·승인 바인딩 재검증 후 결과 반환. 페이지 커서는 유형별 Firestore 커서(문서 id+published_at)로 구성해 누락·중복 방지.
  - 검색 대상: 제목·설명·교과·학년·단원·태그의 공개 메타데이터만. NFKC 정규화+소문자+공백 제거(`search_blob`). 게시 시 서버가 갱신. `search_blob` 없는 기존 문서는 응답 필드로부터 즉석 보완(호환 조회) — 운영 일괄 보강은 REPORT에서 dry-run 방안만 제시.
  - 학생 답안·성적·교사 비공개 메모는 애초 공유 스냅샷에 없으므로 검색 인덱스에도 없음(구조로 보장).
- `GET /api/marketplace/item?type=&id=` — 유형 어댑터로 기존 상세 재사용.
- `GET /api/marketplace/download?type=&id=&version=` — 교사 세션·게시 상태·승인 바인딩·버전 재검증 후 파일 응답(문항: JSON 또는 manifest+JSON+첨부 ZIP, 게임: 검증된 ZIP). 파일명·Content-Type·크기·SHA-256 헤더 제공, 내부 경로 비노출, ZIP 경로 탈출·압축 폭탄 검사, 게임 다운로드 한도 정확히 1회 집계.
- 권한: 모든 마켓플레이스 API는 교사 세션 필수(쿠키 세션 재검증). 화면의 버튼 표시 여부는 권한 통제가 아님.

### 로그인 복귀 계약

- 마켓플레이스 화면은 세션이 교사가 아니면 `/교사용_프로그램/essay.html?next=%2Fmarketplace.html%23...`로 이동.
- `essay.js` 로그인 성공 시 `next` 파라미터가 `^/marketplace\.html([?#].*)?$` 정규식과 일치할 때만 `location.assign(next)` — 외부 URL·open redirect 차단. 기존 로그인 흐름·학생 QR·세션 쿠키는 변경 없음.

## 완료 기준

- 합성 101개 이상 게시 자료에서 페이지 이동 누락·중복 없음(두 합성 교사).
- 합성 교사 B가 A의 문항·묶음·첨부·승인 게임을 검색·상세·계정 복사·다운로드 후 재가져오기 성공.
- 게시 철회·승인 취소 후 상세·다운로드·설치 차단(서버 404/403), 기존 사본 보존.
- 깨진/악성 ZIP·권한 거부(학생·비로그인)·버전 불일치 거부, 게임 다운로드 한도 정확히 1회 집계.
- URL에 검색 상태 보존(새로고침·뒤로 가기), 로그인 복귀 후 상태 유지, open redirect 차단.
- PC·태블릿·휴대폰 폭에서 홈 화면과 마켓플레이스 가로 넘침 없음(로컬 브라우저 자동 점검).
- 기존 문항·게임 API 회귀(기존 테스트 실행).
