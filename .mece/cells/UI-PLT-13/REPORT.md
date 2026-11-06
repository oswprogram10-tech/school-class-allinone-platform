# UI-PLT-13 작업 보고

- 브랜치: `task/UI-PLT-13-opencode`
- 시작점: `task/UI-PLT-12-opencode` (`15a6c123`)
- 작업 폴더: `D:/ThinkGrow-Work/thinkgrow-platform-UI-PLT-13-opencode`
- 커밋: 이 보고서를 포함한 커밋 1개 (푸시·병합·배포 없음)

## 구현 요약

`학생용_프로그램/app-dialog.js`의 `appConfirm`/`appAlert`/`appPrompt`로 여섯 파일의 브라우저 기본 창을 바꿨다. 문장, API 호출, 확인 뒤 동작, `null`·빈 값·길이 확인은 그대로다.

| 파일 | 확인·알림·입력 | okLabel |
|---|---|---|
| `essay-extra.js` | 큰 화면 링크 종료 / 공통 피드백 초안 적용 / 전체 재제출 허용 / 보충 문제 배포 / 보충 과제 배정 / 학급 보관 | 종료하기(danger), 적용하기(danger), 허용하기, 배포하기, 배정하기, 보관하기 |
| `essay-extra.js` | 보완 안내 / 확인 취소 사유 / 면제·취소 해제 사유 / 면제·취소 사유 | 요청하기, 전환하기, 재개하기, 처리하기 |
| `essay-stage2.js` | 이해도 미선택 알림 / 버전 복원 / 템플릿 복제 | (appAlert), 복원하기, 복제하기 |
| `essay-stage3.js` | 그림 전체 지우기 / 신고 사유 / 익명 짝 배정 / 반려 지도 메모 | 지우기(danger), 신고하기, 배정하기, 반려하기(danger) |
| `essay-foundation.js` | 공동 권한 철회 / 수업 종료·백업 | 철회하기(danger), 종료하기(danger) |
| `inquiry.js` | 충돌 결론 저장 / 첨부 삭제 / 설명 보고 / 최종 결론 제출 | 저장하기, 삭제(danger), 보고하기, 제출하기 |
| `worksheet.js` | 주석 삭제 | 삭제(danger) |

- 카드 표의 합(27곳)과 실제 파일에서 찾은 기본 창 호출은 **24곳**이었다(10+3+4+2+4+1). 파일 목록과 변환 규칙은 카드대로 지켰고, 여섯 파일에 남은 기본 창 호출은 0건이다.
- `async`가 아니던 것은 `essay-stage3.js`의 그림 전체 지우기 콜백 하나뿐이었고, `async`로 바꿨다. 반환값을 동기로 쓰는 곳은 없었다.
- `app-dialog.js`·`app-dialog.css`는 고치지 않았다.

## 바꾼 파일

- `학생용_프로그램/essay-extra.js`
- `학생용_프로그램/essay-stage2.js`
- `학생용_프로그램/essay-stage3.js`
- `학생용_프로그램/essay-foundation.js`
- `학생용_프로그램/inquiry.js`
- `학생용_프로그램/worksheet.js`
- `tests/test_app_dialog.js` (`CONVERTED`에 여섯 파일 추가)
- `tests/test_essay_browser.js` (1064행 `appPrompt` 흉내)
- `tests/test_inquiry_student_entry.js` (`appConfirm`/`appAlert`/`appPrompt` 흉내)
- `docs/ui-screens/UI-PLT-13/` 사진
- `.mece/cells/UI-PLT-13/REPORT.md`

`app-dialog.js`·`app-dialog.css`, `essay.js`, `cloud/site/`, 게임 화면, 서버 코드, 토큰, `graphify-out/`, `.superdesign/`은 건드리지 않았다.

## 테스트 결과

| 명령 | 결과 |
|---|---|
| `node --test tests/test_app_dialog.js` | 5 tests, 5 pass, 0 fail |
| `node tests/test_essay_browser.js` | 47 tests, 47 pass |
| `node tests/test_inquiry_student_entry.js` | 4 tests, 4 pass |
| `node tests/test_student_inquiry_home.js` | 6 tests, 6 pass |
| `node tests/test_picture_password_ui.js` | 통과 |
| `node tests/test_essay_offline.js` | 21 tests, 21 pass |
| `node tests/test_firebase_cloud_ui.js` | `passed: true`, `checks: 28` (추가 확인) |
| `node tests/test_stage6_ui_assets.js` | 7 tests, 7 pass (추가 확인) |
| `python ... test_design_tokens.py` | Ran 6 tests, OK |
| `python ... test_essay_workflow.py` | Ran 19 tests, OK (547.294s) |
| `python ... test_jigsaw_inquiry.py` | Ran 9 tests, OK (9.657s) |
| `python ... test_essay_stage4.py` | Ran 20 tests, OK (747.167s) |

## 화면 사진

- `docs/ui-screens/UI-PLT-13/worksheet-dialog-light-390.png`: `worksheet.html`(토큰 없음)에서 `appConfirm('이 주석을 삭제할까요?', {okLabel:'삭제', danger:true})`를 띄운 390px 사진. 시스템 색 대체값으로 흰 창·검은 글자·검은 버튼이 읽힌다. `scrollWidth 390 / innerWidth 390`, 버튼 높이 44px.
- `docs/ui-screens/UI-PLT-13/inquiry-prompt-dark-390.png`: `inquiry.html`에 `data-theme="dark"`를 적용하고 `appPrompt('모둠원들에게 설명한 내용을 간단히 남겨주세요 (선택 사항):', {value:'…', okLabel:'보고하기'})`를 띄운 390px 사진. 입력칸이 보이고 어두운 배경에서 글자가 읽힌다. `scrollWidth 390 / innerWidth 390`, 버튼 높이 44px.
- 두 사진 모두 저장소 밖 임시 CDP 스크립트(`C:/Users/oswtv/AppData/Local/Temp/opencode/ui-plt-13-dialog-capture.cjs`)로 소스 트리를 정적 서버에 올려 촬영했고, 합성 값만 사용했다.

## 완료 확인

- [x] 시험 통과(위 표 참고, 실패 없음)
- [x] 여섯 파일에 기본 창 호출이 없음(정적 시험 및 grep 0건)
- [x] 활동지 화면(토큰 없음)에서도 창 글자·버튼이 읽힘(사진·실측)
- [x] `.mece/cells/UI-PLT-13/REPORT.md`, 커밋 1개
