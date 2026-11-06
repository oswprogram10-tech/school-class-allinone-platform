# UI-PLT-14 작업 보고

- 브랜치: `task/UI-PLT-14-opencode`
- 시작점: `task/UI-PLT-13-opencode` (`47db527d`)
- 작업 폴더: `D:/ThinkGrow-Work/thinkgrow-platform-UI-PLT-14-opencode`
- 커밋: 이 보고서를 포함한 커밋 1개 (푸시·병합·배포 없음)

## 구현 요약

교사 앱 번들(`essay_bundle()`)에 함께 들어가는 `cloud/site/cloud-*-ui.js` 11개 파일의 기본 창 43곳을 `appConfirm`/`appAlert`/`appPrompt`로 바꿨다. 문장, API 호출, 확인 뒤 동작, `null`·빈 값·길이 확인은 그대로다.

- `async`가 아니던 콜백 3곳(`cloud-learning-ui.js`의 단원 삭제·차시 삭제·동료 피드백 반려, `cloud-seating-ui.js`의 모든 배치 비우기)은 `async`로 바꿨다. 반환값을 동기로 쓰는 곳은 없었다.
- `cloud/site/*.html`에서 이 11개 모듈을 단독으로 불러오는 페이지는 없었다(0건). 따라서 추가 HTML 연결은 필요 없었다.
- `app-dialog.js`·`app-dialog.css`는 고치지 않았다.

## 파일별 바꾼 곳

| 파일 | 동작 | okLabel | danger |
|---|---|---|---|
| `cloud-learning-ui.js` | 저장된 API 키 제거 | 제거하기 | ✓ |
| `cloud-learning-ui.js` | 선택 학급 보관 | 보관하기 | |
| `cloud-learning-ui.js` | 공동 학급 권한 회수 | 철회하기 | ✓ |
| `cloud-learning-ui.js` | 수업 종료 | 종료하기 | ✓ |
| `cloud-learning-ui.js` | 수업 계획 복제 | 복제하기 | |
| `cloud-learning-ui.js` | 공유 자료 게시 철회 | 철회하기 | ✓ |
| `cloud-learning-ui.js` | 수업 공개/숨김 | 공개하기/숨기기 | 숨길 때 ✓ |
| `cloud-learning-ui.js` | 단원 삭제 | 삭제 | ✓ |
| `cloud-learning-ui.js` | 차시 삭제 | 삭제 | ✓ |
| `cloud-learning-ui.js` | 동료 피드백 신고 사유 | 신고하기 | |
| `cloud-learning-ui.js` | 동료 피드백 반려 지도 메모 | 반려하기 | ✓ |
| `cloud-learning-ui.js` | 익명 짝 재배정 | 배정하기 | |
| `cloud-guardian-teacher-ui.js` | 보호자 관계 승인 | 승인하기 | |
| `cloud-guardian-teacher-ui.js` | 보호자 연결 해제 | 해제하기 | ✓ |
| `cloud-guardian-teacher-ui.js` | 주간 요약 공유 | 공유하기 | |
| `cloud-guardian-teacher-ui.js` | 주간 요약 숨김 | 숨기기 | ✓ |
| `cloud-guardian-teacher-ui.js` | 가정통신문 발행 | 발행하기 | |
| `cloud-guardian-teacher-ui.js` | 가정통신문 발행 취소 | 취소하기 | ✓ |
| `cloud-ai-tutoring-ui.js` | 대화 기록 영구 삭제 | 삭제 | ✓ |
| `cloud-ai-tutoring-ui.js` | 교사 피드백 코멘트 | 저장하기 | |
| `cloud-ai-tutoring-ui.js` | AI 튜터링 활동 제목 | 입력하기 | |
| `cloud-ai-tutoring-ui.js` | AI 튜터링 학습 주제 | 개설하기 | |
| `cloud-ai-tutoring-ui.js` | 배움 성찰 미입력 알림 | (appAlert) | |
| `cloud-wellbeing-ui.js` | 학급 마음 기록 삭제 | 삭제 | ✓ |
| `cloud-wellbeing-ui.js` | 학생 마음 기록 삭제 | 삭제 | ✓ |
| `cloud-wellbeing-ui.js` | 보호자 요약 숨김 | 숨기기 | ✓ |
| `cloud-seating-ui.js` | 모든 배치 비우기 | 비우기 | ✓ |
| `cloud-seating-ui.js` | 이전 배치 복원 | 복원하기 | |
| `cloud-seating-ui.js` | 좌석표 기록 정리 | 정리하기 | ✓ |
| `cloud-backup-ui.js` | 만료 백업 삭제 | 삭제 | ✓ |
| `cloud-backup-ui.js` | 격리 영역 복구 시험 | 시험하기 | |
| `cloud-backup-ui.js` | 누락 자료 복구 | 복구하기 | ✓ |
| `cloud-adaptive-diagnostics-ui.js` | 학급 진단 문항 배정 | 배정하기 | |
| `cloud-adaptive-diagnostics-ui.js` | 배움 안내 메모 | 승인하기 | |
| `cloud-adaptive-diagnostics-ui.js` | 개별 과제 배정 제외 | 제외하기 | ✓ |
| `cloud-network-diagnostics-ui.js` | 연결 확인 세션 만들기 | 만들기 | |
| `cloud-network-diagnostics-ui.js` | 시험 결과 삭제 | 삭제 | ✓ |
| `cloud-class-showcase-ui.js` | 댓글 삭제 | 삭제 | ✓ |
| `cloud-class-showcase-ui.js` | 빈 댓글 알림 | (appAlert) | |
| `cloud-class-points-ui.js` | 포인트 기록 정리 | 정리하기 | ✓ |
| `cloud-class-points-ui.js` | 적립 정정 사유 | 정정하기 | ✓ |
| `cloud-class-focus-ui.js` | 과제 미선택 알림 | (appAlert) | |
| `cloud-class-focus-ui.js` | 활동 제목 미입력 알림 | (appAlert) | |

## 바꾼 파일

- 위 11개 `cloud/site/cloud-*-ui.js`
- `tests/test_app_dialog.js` (`CONVERTED`에 11개 파일 추가)
- `tests/test_network_diagnostics_ui.js` (`appConfirm`/`appAlert`/`appPrompt` 흉내 추가)
- `tests/test_firebase_cloud_ui.js` (`appPrompt`가 '검토 메모'를 돌려주도록 조정)
- `.mece/cells/UI-PLT-14/REPORT.md`

`학생용_프로그램/`, `cloud-games.js` 등 게임 화면, 마켓 파일, `app-dialog.js`·`app-dialog.css`, 서버 코드, 토큰, `graphify-out/`, `.superdesign/`은 건드리지 않았다.

## 테스트 결과

| 명령 | 결과 |
|---|---|
| `node --test tests/test_app_dialog.js` | 5 tests, 5 pass, 0 fail |
| `node tests/test_firebase_cloud_ui.js` | `passed: true`, `checks: 28` |
| `node tests/test_network_diagnostics_ui.js` | `network diagnostic settings UI: passed` |
| `node tests/test_essay_browser.js` | 47 tests, 47 pass |
| `node tests/run_b17_b19_browser.js` | 실행 불가: `Cannot find module 'playwright'` (패키지 설치 금지, 코드 문제 아님) |
| `python ... test_design_tokens.py` | Ran 6 tests, OK |
| `python ... test_firebase_backup_modules.py` | Ran 24 tests, OK (44.053s) |
| `python ... test_firebase_foundation.py` | Ran 15 tests, OK (229.460s) |

- `grep -l`로 위 11개 파일 이름을 담은 `.js` 시험 목록: `tests/test_firebase_cloud_ui.js`, `tests/test_network_diagnostics_ui.js`, `tests/test_essay_browser.js`, `tests/run_b17_b19_browser.js`. 앞 세 개는 통과했고, 마지막은 Playwright가 설치되어 있지 않아 실행하지 못했다.
- 11개 파일에서 맨 `confirm(`/`alert(`/`prompt(` 및 `window.` 붙은 호출은 0건이고, `appConfirm`/`appAlert`/`appPrompt` 호출은 43건이다(정적 시험).

## 완료 확인

- [x] 시험 통과(위 표 참고, Playwright 미설치만 실행 불가로 보고)
- [x] 열한 파일에 기본 창 호출이 없음
- [x] `.mece/cells/UI-PLT-14/REPORT.md`(파일별 표 포함), 커밋 1개
