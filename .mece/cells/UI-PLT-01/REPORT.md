# UI-PLT-01 작업 보고서

## 요약

교사·학생 웹 앱이 함께 쓰는 `학생용_프로그램/essay.css`에 `docs/design/tokens.json` 토큰과 밝게·어둡게 전환을 넣고, 공통 요소(본문·제목·버튼·입력칸·카드·알림·표·머리글·메뉴·로그인)를 토큰으로 정리했다. 새 `theme.js`와 화면 사진 스크립트를 추가했고, `firebase_prepare.py`의 빌드 치환은 앵커가 없으면 실패하도록 바꿨다.

## 바꾼 파일

- `학생용_프로그램/essay.css`: 토큰 블록(`:root`, `:root[data-theme="dark"]`), 기존 변수 별칭, 공통 요소 토큰화, 초점 표시 통일, 테마 버튼·로그인 화면 테마 버튼 노출 규칙.
- `학생용_프로그램/theme.js` (새 파일): `localStorage["thinkgrow-theme"]`, 기본 `light`, `#theme-toggle` 연결, `window.ThinkGrowTheme`.
- `교사용_프로그램/essay.html`, `학생용_프로그램/essay.html`: CSS 링크 바로 뒤 `theme.js`, `.header-user`에 `#theme-toggle`.
- `cloud/site/cloud-games.html`, `vote.html`, `student-entry.html`, `email-verification.html`: CSS 링크 뒤 `theme.js`.
- `scripts/firebase_prepare.py`: `must_replace`·`must_replace_any`·`must_sub` 추가, 교사·학생 페이지 치환에 적용. 학생 로그인 도움말 앵커가 실제 마크업(`<p class="login-help">`)과 달라 조용히 건너뛰던 문제를 바로잡았다.
- `tests/test_design_tokens.py`, `tests/test_build_patch_anchors.py` (새 파일).
- `tests/capture_ui_screens.js` (새 파일).

## Audit 요약 (impeccable, Operate)

- **고친 것**: 하드코딩된 초점 색 2종 → `--tg-focus` 하나, 3px/2px 혼용 → 2px 통일. 버튼이 초록 배경 + 흰 글자이던 대비 문제 → `--tg-on-accent`. 입력칸·카드·표·알림이 테마와 무관한 고정 흰색/노랑이던 문제 → 토큰. 로그인 스토리 패널의 고정 검정 + 회색 글자 → `--tg-accent-soft`/`--tg-text` 조합으로 양쪽 테마에서 읽히게. 메뉴 드롭다운 그림자·모서리 → 토큰. 어두운 화면에서 로그인 전 테마 버튼이 사라지던 문제 → `auth-view`에서 머리글을 최소 노출.
- **남긴 것**: 카드 범위 밖 화면별 규칙(대시보드·학생 화면 등)의 하드코딩 색은 UI-PLT-02/03으로 넘겼다. detector가 지적한 `border-left` 강조선(`.observation-item` 등)은 이 카드의 공통 요소 범위가 아니어서 남겼다. 스킬의 "kicker/eyebrow 금지" 제안은 기존 문구·구조를 바꾸지 말라는 카드 규칙과 충돌해 따르지 않았다(색·크기만 정리).
- 감사 점수(정적 기준): 접근성 3, 성능 4, 테마 4, 반응형 3, 구현 일관성 3 → 17/20. 렌더링 기반 대비 검증은 브라우저가 없어 하지 못했다.

## 검증

| 명령 | 결과 |
|---|---|
| `test_firebase_foundation.py` | 15 tests, OK |
| `test_build_patch_anchors.py` | 3 tests, OK |
| `test_design_tokens.py` | 3 tests, OK |
| `test_branch_web_ui_release.py` | 3 tests, OK |
| `node tests/test_firebase_cloud_ui.js` | OK (exit 0) |
| `node tests/test_picture_password_ui.js` | OK (exit 0) |

하드코딩 16진수 색: essay.css 전체 **395 → 385**. 이 카드가 다룬 공통 요소 구간에서는 새 16진수를 쓰지 않았다.

## 화면 사진

`node tests/capture_ui_screens.js --card UI-PLT-01 --screens teacher-login,student-login,teacher-dashboard,teacher-nav-open`을 실행하려 했으나 이 저장소에 Playwright가 설치되어 있지 않아(`Cannot find module 'playwright'`) 실행하지 못했다. 새 패키지 설치 금지 규칙에 따라 설치하지 않았다. `docs/ui-screens/UI-PLT-01/`에 16장은 **아직 없다**. 스크립트는 `tests/run_browser_35.js`와 같은 합성 `device_server.py` 픽스처를 쓰도록 작성했고 `node --check`를 통과했다.

## 완료 확인

- [x] 위 Python 시험 4개, node 시험 2개 통과
- [ ] `docs/ui-screens/UI-PLT-01/`에 16장 — Playwright 미설치로 촬영 불가
- [ ] 어두운 화면에서 읽을 수 없는 글자 없음(사진 확인) — 토큰 대비는 확인했으나 사진 검증 불가
- [ ] 390px 폭에서 가로 스크롤 없음 — 사진 검증 불가
- [x] `.mece/cells/UI-PLT-01/REPORT.md` 기록
- [x] 커밋 1개

## 카드와 다르게 한 것

- `cloud_student_page`의 로그인 도움말 치환 앵커가 실제 HTML과 달랐다. `must_replace`를 적용하면 빌드가 실패하므로 앵커를 실제 마크업으로 맞췄다. 보호 대상 문구 자체는 바꾸지 않았다.
- `:focus-visible`을 "하나의 규칙"으로 합치는 과정에서 기존 개별 초점 규칙을 제거하고 전역 규칙 하나로 대체했다. `theme-high-contrast` 예외는 그대로 두었다.
- 화면 사진을 찍지 못해 카드의 시각 검증 항목은 미완료로 표시했다.
