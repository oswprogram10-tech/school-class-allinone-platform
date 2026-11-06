# UI-PLT-15 작업 보고

- 브랜치: `task/UI-PLT-15-opencode`
- 시작점: `codex/app-converter-release-20261104` (`84b6d9b2`)
- 작업 폴더: `D:/ThinkGrow-Work/thinkgrow-platform-UI-PLT-15-opencode`
- 커밋: 이 보고서를 포함한 커밋 1개 (푸시·병합·배포 없음)

## 구현 요약

- `cloud/site/offline-register.js`의 `response()` 오류 문구 선택에 `OFFLINE_CLASS_NOT_READY`를 더했다.
  - 표시 문구: "고른 수업 중 학교에 연결되지 않은 학급의 수업이 있습니다. 학교 관리자에게 학급을 학교에 연결해 달라고 요청하거나, 수업 선택을 빼고 기기만 등록하세요."
- 기존 `RATE_LIMITED`, `AUTH_REQUIRED` 문구와 기본 문구는 그대로 두었다.
- 서버가 보낸 `error` 원문은 화면에 넣지 않고, 알려진 코드만 우리 문구로 바꾼다.
- 화면 구조와 CSS는 바꾸지 않았다.

## 등록 코드 발급 경로의 오류 코드

`cloud/offline_devices.py`의 `issue_code()` 경로(및 그 안에서 부르는 `scopes()`·`current()`·`_authorize_student_assignment()`)에서 확인한 코드다.

| 코드 | HTTP | 위치 | 교사가 스스로 고칠 수 있나 | 이번 처리 |
|---|---|---|---|---|
| `OFFLINE_CLASS_NOT_READY` | 409 | `offline_devices.py` 130 | 예: 학교에 연결된 학급을 고르거나, 학교 관리자에게 학급 연결 요청 | **문구 추가** |
| `RATE_LIMITED` | 429 | `offline_devices.py` 164 | 예: 30초 뒤 다시 요청 | 기존 문구 유지 |
| `AUTH_REQUIRED` | 401 | 세션 확인 단계 | 예: 해당 역할로 다시 로그인 | 기존 문구 유지 |
| `OFFLINE_DEVICE_INVALID` | 400 | `offline_devices.py` 18 | 아니오(요청 형식·앱 버그) | 기본 문구 |
| `OFFLINE_NOT_CONFIGURED` | 503 | `offline_devices.py` 59, 73, 77, 96 | 아니오(운영자 설정) | 기본 문구 |
| `ACCESS_DENIED` | 403 | `offline_devices.py` 109, 141, 151 | 일부: 역할/앱 불일치를 바로잡으면 해결되나 원인 구분이 어려움 | 기본 문구로 보고만 함 |
| `ACCOUNT_INACTIVE` | 403 | `offline_devices.py` 111 | 아니오(계정 상태·관리자 확인 필요) | 기본 문구 |
| `INVALID_REQUEST` | 400 | 요청 JSON 파싱 / `assessment_data.py` 195, 208 | 아니오(요청·화면 버그) | 기본 문구 |
| `ASSIGNMENT_NOT_FOUND` | 404 | `assessment_data.py` 200 | 일부: 배정이 사라진 경우 | 기본 문구 |
| `CLASS_ACCESS_DENIED` | 403 | `assessment_data.py` 213, 220 | 일부: 배정·공개 상태를 확인하면 해결 가능하나 원인 구분이 어려움 | 기본 문구로 보고만 함 |
| `MIGRATION_REVIEW_REQUIRED` | 403 | `assessment_data.py` 218 | 예: 교사 앱에서 이관 자료 확인을 완료 | 확신이 없어 넣지 않고 보고만 함 |
| `OFFLINE_CODE_REJECTED` / `OFFLINE_CODE_USED` / `OFFLINE_DEVICE_CONFLICT` | 403/409 | `offline_devices.py` 195~219 | 기기 등록(코드 사용) 단계이지 코드 발급 단계 아님 | 범위 밖 |
| `MAINTENANCE_READ_ONLY` / `NOT_FOUND` / `OFFLINE_UNAVAILABLE` | 503/404/503 | `offline_api_server.py` 공통 처리 | 아니오(운영 상태) | 기본 문구 |

- 교사가 스스로 고칠 수 있다고 확신한 코드는 `OFFLINE_CLASS_NOT_READY` 하나였고, 카드가 지정한 문구를 그대로 넣었다. `ACCESS_DENIED`·`CLASS_ACCESS_DENIED`·`MIGRATION_REVIEW_REQUIRED`는 후보가 될 수 있으나 원인 구분이 어려워 넣지 않고 표에만 남겼다.

## 바꾼 파일

- `cloud/site/offline-register.js`
- `tests/verify_offline_registration_ui.mjs`
- `.mece/cells/UI-PLT-15/REPORT.md`

## 테스트 결과

| 명령 | 결과 |
|---|---|
| `node tests/verify_offline_registration_ui.mjs` | `{"status":"passed","checks":10,"synthetic_only":true,"production_server":false,"clipboard_mocked":true}` (기존 9 → 10) |
| `python ... test_design_tokens.py` | Ran 6 tests, OK |
| `python ... test_offline_devices.py` | Ran 12 tests, OK (19.830s) |

- 새 시나리오 `scenario.classNotReady`: `/api/offline/v1/devices/code`가 `409 {"error":"…","code":"OFFLINE_CLASS_NOT_READY"}`를 돌려주고, 수업 하나를 고른 뒤 요청하면 `#status`에 "학교에 연결되지 않은 학급"이 보이고 `#code-panel`은 숨겨진다.
- 기존 코드 문구(`RATE_LIMITED`, `AUTH_REQUIRED`)와 기본 문구는 그대로다.

## 완료 확인

- [x] 시험 통과
- [x] `OFFLINE_CLASS_NOT_READY`에서 안내 문구가 보임, 기존 코드 문구는 그대로
- [x] REPORT에 등록 코드 발급 경로의 오류 코드 표
- [x] `.mece/cells/UI-PLT-15/REPORT.md`, 커밋 1개
