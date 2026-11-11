# STAB-W2-SHELL-20261110 · 공통 화면과 번들 경계

- 작업자: Claude Code (Opus 5.5), 2026-11-10 KST
- 기준 SHA: `da162a997f508fa6dd87782ed996ccbed046fd61` (PR #10 head). W2가 바꾸는 `서버/start_server.py`, `scripts/firebase_prepare.py`, `학생용_프로그램/essay.js`는 PR #10에서도 바뀐 파일이므로 PR #10 head에서 분기했다. W1과는 파일이 겹치지 않는 별도 브랜치다.
- 작업 위치: `D:/ThinkGrow-Work/thinkgrow-w2-shell-bundle`, 브랜치 `claude/w2-shell-bundle-20261110` → PR #12로 main 병합(`f72bd340`), 최종 main `f5c414f2`에서 Classroom CI #84 통과

## 커밋 (되돌릴 단위)

| 셀 | 커밋 | 내용 |
|---|---|---|
| W2-a | `d807bc9a` | `서버/essay_bundle_manifest.py`에 시작 스크립트 순서를 하나로 두고 `serve_essay_bundle`, `firebase_prepare.essay_bundle`이 함께 사용. 소스 문자열 검사를 새 원본 기준으로 바꾸고 로컬·온라인 순서 동작 검사 추가 |
| W2-b | `796a4c5e` | 기존 코드에서 통과하는 화면 전환 테스트 5건을 먼저 고정 |
| W2-b | `a2d4da55` | `leaveCurrentView()` 도입, `essay.js` 안의 같은 전환 코드 9곳을 이 함수로 교체 |
| W2-c | `8818abac` | 학생 그림 비밀번호 설정 화면을 `학생용_프로그램/essay-picture-password.js`로 이동, 기존 진입 함수는 위임만 수행 |

## 보존한 계약과 확인 결과

- **W2-a 번들:** 변경 직후 로컬·온라인 × 교사·학생 4종 번들의 SHA-256이 `da162a99`와 바이트 단위로 같았다. 기존 `essay-app.js` URL, 문자열 치환, 온라인 전용 스크립트 추가 위치는 그대로다. `python scripts/firebase_prepare.py` 직접 실행도 확인했다(CI 방식).
- **W2-b 전환:** `beforeNavigate`를 먼저 기다리고, 실패하면 이동·`cleanup`·화면 교체를 하지 않으며 두 훅을 남겨 다시 시도할 수 있다. 성공하면 `cleanup`을 한 번 실행하고 두 훅을 초기화한다. `studentAnswer`는 기존처럼 이전 `cleanup`을 초기화하지 않는다(`keepCleanup`). classic script 로딩은 유지했다.
- **W2-b에서 그대로 둔 곳:** 학급 선택(`select.onchange`), 이전 학생 버튼, `essay-extra.js`, `cloud/site/*-ui.js`의 같은 패턴은 의미가 조금씩 달라 바꾸지 않았다.
- **W2-c 화면:** 본문은 그대로 옮겼다. 의존성은 `api`, `notice`, `showError`, `goHome`, UI 기본 함수(`el`, `button`, `card`, `renderPictureButtons`)만 받는다. `{dispose, ready}`를 반환한다.
- **W2-c 동작 변화 1건 (의도):** 화면을 떠난 뒤 늦게 도착한 상태·그림 목록 응답이 떠난 화면을 다시 그리지 않는다. 이전에는 분리된 DOM에 쓰여 화면에는 보이지 않았다. 새 테스트로 고정했다.
- **W2-c 번들:** 새 스크립트는 공통 목록에 들어가 두 역할 번들에 포함된다. 오프라인 서비스 워커는 `essay-app.js` 번들을 캐시하므로 따로 바꿀 것이 없다. LAN ZIP은 `학생용_프로그램/` 전체를 포함한다.
- **cloud-learning-ui 어댑터:** `cloud/site/cloud-learning-ui.js`는 그림 비밀번호 화면을 재할당하지 않아 이번 화면에는 해당 사항이 없다. 재할당하는 화면(`classView`, `assignmentView`, `coursesView` 등)은 다음 화면 PR에서 다룬다.

## 검사 결과 (로컬)

| 검사 | 결과 |
|---|---|
| `test_essay_browser.js` | 60 통과 (새 전환 테스트 5 포함) |
| `test_essay_offline.js` 21, `test_student_service_worker.js` 8, `test_firebase_cloud_ui.js`, `test_week_calendar.js` 8, `test_stage6_ui_assets.js` 7, `test_student_inquiry_home.js` 6, `test_app_dialog.js` 5 | 모두 통과 |
| `test_picture_password_ui.js` | 5개 시나리오 통과 (늦은 응답 무시 신규) |
| `test_essay_assets`, `test_firebase_build_source`, `test_build_patch_anchors`, `test_firebase_foundation`, `test_branch_web_ui_release`, `test_release`, `test_unified_hub`, `test_prepare_online_release`, `test_email_verification_release` | 모두 OK |
| 실제 브라우저 35 시나리오, foundation·curriculum 브라우저, Firebase 미리보기 | CI에서 확인. 35 시나리오는 로컬에서도 기존 Playwright 캐시로 통과 |
| 두 필수 CI | PR #12에서 Classroom #81·Firebase #29 통과. 병합 직후 main #82는 교사 메뉴 클릭 경쟁 조건으로 실패(같은 트리가 #81에서 통과), 테스트 도우미 수정 PR #14 병합 후 main #84 통과 |

함께 병합된 별도 수정: PR #13(교사 로그인 3D 전환을 실제 시간 기준·4초 제한으로 바꿔 35 시나리오 로그인 시간 초과 해결), PR #14(35 시나리오 `openTeacherMenuItem`이 스크롤로 닫힌 메뉴를 다시 열도록 수정).

## 측정

| 항목 | 이전 | 이후 |
|---|---|---|
| 시작 스크립트 순서 정의 | 2곳 (Python 2개 파일) | 1곳 |
| 스크립트 하나를 추가할 때 고칠 제품 파일 | 2 | 1 (W2-c에서 실제로 1개 파일만 수정) |
| `essay.js` 안의 전환 코드 복사본 | 9곳 (2~4줄씩) | 함수 1개 + 호출 9곳(1줄씩) |
| `essay.js` 줄 수 | 5,574 | 5,504 (그림 비밀번호 화면 87줄 파일로 분리) |
| 실제 수정 파일 | — | 제품 5개(신규 2), 테스트 4개 |
| 회귀 실패 | — | 0 (위 표) |

## 다음 단계

1. W1·W2 브랜치 푸시와 PR 생성(사용자 승인 필요). W2는 PR #10 병합 뒤 `main`에 rebase
2. 최종 SHA에서 Classroom(실제 브라우저 35 포함)과 Firebase CI 확인
3. 다음 화면 PR 후보는 `cloud-learning-ui.js`가 재할당하는 `coursesView`이며, 명시적 어댑터를 도입한다
4. 병합 후 `docs/maintenance/modules/shell-navigation.md`, `packaging.md` 카드 갱신
