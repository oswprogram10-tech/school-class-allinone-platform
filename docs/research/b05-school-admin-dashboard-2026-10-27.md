# B05 학교 관리자 학습 대시보드 구현 기록

- **작성일:** 2026-10-27
- **상태:** 로컬 구현·합성 테스트 완료, 운영 배포·실계정 검증 미실시
- **범위:** 학교 단위 관리자 역할, 학교/학급 집계 대시보드, 최소 집계 기준, 관리자 계정 발급 경로
- **제외:** 학생 개인별 조회, 개별 답안·성취 조회, 교사·플랫폼 운영자 권한 재사용, 실제 학교 명부·실계정 사용

## 1. 배경과 제약

기존 3.0에는 학교 단위 관리자 역할이 없었고 `schoolMemberships`는 교사 소속만 표현했다. 따라서 교사 권한이나 플랫폼 운영자 권한을 재사용하지 않고, 별도 역할 `school_admin`을 추가했다.

요구사항별 처리 방침:

| 요구사항 | 처리 |
| --- | --- |
| 학생 이름·개별 답안·개별 학습 기록 비노출 | 서버 응답에 학생 식별자 자체를 만들지 않음. 집계값만 반환 |
| 역할·학교·학급 소유권 서버 검증 | 세션 역할 + `schoolAdminMemberships` + `schools.status` 3중 확인 |
| 지표는 기존 데이터에서만 산출 | `classes`, `classMemberships`, `students`, `schoolMemberships`, `teachers`, `assignments`, `answers`, `gameActivityLogs` |
| 로그인·게임 이용을 출결·성취로 해석하지 않음 | 로그인 기록 미집계, 게임 기록은 자기보고 활동으로 명시 |
| 소규모 집계 숨김 | 최소 집계 인원 5명 |
| 기존 UI 스타일 준수 | `guardian.css` 계열 색·타이포·카드 패턴 재사용, 반응형 |
| 접근성 | 표 제목·범례·텍스트 요약·스킵 링크·`aria-live` 상태 |

## 2. 역할과 권한 경계

### 2.1 저장 구조

`schoolAdminMemberships/{admin_id}`:

```
schema_version, admin_id, uid, school_id, state, display_name, email,
created_at, updated_at, revision
```

- `admin_id`는 Firebase UID의 SHA-256 앞 32자다. UID를 문서 ID로 직접 노출하지 않는다.
- `state`는 `active` 또는 `disabled`만 사용한다.
- `uidMappings/{uid}`에는 `role: "school_admin"`, `app_user_id: admin_id`가 기록된다.

### 2.2 서버 검증 순서

`SchoolAdminDashboardService.dashboard()`는 다음을 모두 통과해야 데이터를 만든다.

1. 세션 actor의 `role`이 `school_admin`이고 `id`·`school_id`가 존재
2. `schoolAdminMemberships/{id}.state == "active"`
3. 관리자 소속 `school_id`와 세션 `school_id`가 일치
4. `schools/{school_id}.status == "active"`

학급은 `classes.school_id`가 관리자 학교와 같은 문서만 조회한다. 다른 학교 학급 ID를 요청 파라미터로 넘길 경로 자체가 없다(대시보드는 학교 단위 집계만 제공).

### 2.3 계정 발급·해제

- 내부 전용 엔드포인트: `POST /api/internal/admin/school-admins`(발급, `action` 생략 또는 `"provision"`), 같은 경로에 `action: "deactivate"`를 보내 해제한다. 별도 `/deactivate` 경로는 구현되어 있지 않다.
- 외부 학교 레지스트리 서비스 계정의 OIDC 토큰이 없으면 `503 ADMIN_DIRECTORY_UNAVAILABLE`로 즉시 실패한다. 기본 관리자 계정은 만들지 않는다.
- 기존 Firebase 계정이 교사·학생·보호자·운영자 역할이면 `409 ACCOUNT_ROLE_CONFLICT`로 거부한다. 역할 승격은 하지 않는다.
- 다른 학교에 이미 연결된 관리자 계정이면 `409 SCHOOL_MEMBERSHIP_CONFLICT`로 거부한다.
- 해제 요청 본문은 `{"action": "deactivate", "admin_id": "...", "school_id": "..."}`이며, `uidMappings.active=false`, 멤버십 `state=disabled`, Firebase 사용자 비활성화, refresh token 폐기를 함께 수행한다.
- 발급 응답의 `setup_url`은 Firebase 비밀번호 재설정 링크이며 응답에서 1회만 제공된다.

### 2.4 백업 범위에서의 제외

`schoolAdminMemberships`는 교사 백업·복원 대상에서 명시적으로 제외한다(`cloud/backup_scope.py`의 `EXCLUDED_RULES`, `KNOWN_COLLECTIONS`). 학교 관리자 소속·역할은 학교 레지스트리가 소유하는 권한의 원본이므로, 교사 개인 백업을 복원할 때 관리자 계정이 재생성되거나 비활성화된 역할이 되살아나면 안 된다. `RESTORE_COLLECTIONS`에도 포함하지 않으며, `tests/test_guardian_engagement_attendance.py`의 회귀 테스트가 이 경계를 확인한다.

## 3. 지표 정의

집계 기간은 7일·28일·90일만 허용한다. 기간 기준 시각은 요청 시점이며, 과제는 `created_at`(게시 시점)이 기간 안에 있는 것만 센다.

| 지표 | 정의 | 데이터 출처 |
| --- | --- | --- |
| `active_classes` | `active=true`이고 학교 ID가 일치하는 학급 수 | `classes` |
| `active_teachers` | `schoolMemberships.state=active`이면서 `teachers.active=true`인 교사 수(중복 제거) | `schoolMemberships`, `teachers` |
| `active_students` | 활성 학급의 활성 `classMemberships`와 활성 `students`가 모두 확인된 학생 수(중복 제거) | `classMemberships`, `students` |
| `assignments_published` | 기간 내 `created_at`이 있고 상태가 `published`·`active`·`closed`인 과제 수 | `assignments` |
| `assignments_with_submissions` | 위 과제 중 제출 기록이 1건 이상인 과제 수 | `answers` |
| `submission_count` | 위 과제에 `submitted_at`과 제출 상태(`submitted`·`resubmission_complete`·`revision_allowed`)가 기록된 답안 수 | `answers` |
| `participating_students` | 위 과제에 1회 이상 제출한 학생 수(중복 제거) | `answers` |
| `game_events` | 기간 내 게임 활동 로그 건수(자기보고 기록) | `gameActivityLogs` |
| `game_students` | 기간 내 게임 활동 기록이 있는 학생 수(중복 제거) | `gameActivityLogs` |
| `trend` | 과제 게시일 기준 7일 구간별 과제 수와 그 과제의 제출 답안 수 | `assignments`, `answers` |

명시적으로 집계하지 않는 것:

- 로그인·접속 기록, 세션 수, 체류 시간
- 점수·등급·성취도·평가 결과(별도 평가 데이터 없음)
- 출결(교사가 직접 입력한 출결 기록은 B04 범위이며 이 대시보드에서 사용하지 않음)
- 게임 플레이를 학습 참여나 성취로 환산한 값

대시보드 응답에는 `definitions`(위 정의)와 `disclaimer`가 항상 포함된다. 고지 문구는 "게임 이용 기록은 학생이 남긴 활동 기록이며 출결·학습 성취·평가 결과로 해석하지 않습니다. 로그인 기록도 집계하지 않습니다."이다.

## 4. 최소 집계와 보완 억제

- 최소 집계 인원: **활성 학생 5명**
- 학급 표: 활성 학생이 5명 미만인 학급은 행을 만들지 않고 `privacy.hidden_class_count`에 개수만 기록한다. 학급 이름은 응답에 포함하지 않는다.
- 인원·제출·활동 셀: 값이 5 미만이면 `null`로 반환하고 UI는 "표시 안 함"으로 렌더링한다. 0과 구분하기 위해 `null`을 사용한다.
- 추세 구간의 제출 수: 구간 합계가 5 미만이면 `null`.
- **보완 억제(complementary suppression):** 숨긴 학급이 하나라도 있으면(`hidden_class_count > 0`) 학교 전체 인원·제출·활동 합계(`active_students`, `submission_count`, `participating_students`, `game_events`, `game_students`)와 모든 추세 구간의 제출 수를 `null`로 반환한다. 공개 학급 행의 값과 학교 전체 값을 빼서 숨긴 학급의 학생 수·제출 수를 계산할 수 없게 하기 위해서다. 숨긴 학급이 여러 개인 경우에도 같은 규칙을 적용하므로 개별 학급 규모나 합계를 역산할 수 없다.
- `active_classes`, `hidden_class_count`, 공개 학급의 `student_count`는 운영 판단에 필요해 그대로 둔다. 이 값만으로는 숨긴 학급의 인원을 분해할 수 없다.
- **불완전한 스캔:** 학급별 과제 조회는 페이지 단위로 자료를 읽는다. 기간 내 과제 상한 `MAX_ASSIGNMENTS_SCANNED` 또는 과거 자료를 포함한 전체 조회 상한 `MAX_ASSIGNMENT_DOCUMENTS_SCANNED`를 초과하면 부분 값을 전체 값처럼 반환하지 않는다. 이때 응답은 `complete: false`, `warnings`, `privacy.suppressed_metrics`를 포함하고 과제·제출 관련 지표와 해당 학급 셀, 추세의 과제·제출 값을 `null`로 반환한다. UI는 "표시 안 함"으로 렌더링하며 0으로 표시하지 않는다.
- 응답의 `privacy.suppressed_metrics`는 어떤 이유로든 값이 숨겨진 지표 이름을 나열한다. `privacy.complementary_suppression`은 보완 억제 적용 여부다.

## 5. API와 UI

### 5.1 엔드포인트

| 경로 | 메서드 | 설명 |
| --- | --- | --- |
| `/api/essay/school-admin/login` | POST | 이메일·비밀번호 로그인, 세션 쿠키 발급 |
| `/api/essay/school-admin/logout` | POST | 세션 쿠키 삭제 |
| `/api/essay/school-admin/session` | GET | 현재 세션 프로필 |
| `/api/essay/school-admin/dashboard?days=7\|28\|90` | GET | 학교 단위 집계 |
| `/api/internal/admin/school-admins` | POST | OIDC 보호 관리자 발급(`action` 생략/`"provision"`)·해제(`action: "deactivate"`) |

- 로그인·로그아웃은 유지보수 모드에서도 허용 목록에 포함한다(관리자가 상태를 확인하고 로그아웃할 수 있어야 함).
- `/api/essay/school-admin/` 경로는 온보딩 필수 게이트에서 제외한다. 관리자 계정은 교사 온보딩 절차와 무관하다.
- 세션 쿠키는 기존 교사·보호자와 동일한 `__session` 쿠키와 서명 검증 경로를 사용한다.

### 5.2 화면

- `cloud/site/school-admin.html`, `school-admin.css`, `school-admin.js`
- 구성: 로그인 패널 → 요약 지표 카드 → 7일 구간 추세(막대 + 표 + 텍스트 요약) → 학급 표 → 지표 정의 → 고지
- 접근성: 스킵 링크, `aria-live` 상태 영역, 표 `<caption>`, 차트 범례와 각 막대 `title`, 텍스트 요약 제공, 키보드 포커스 링
- 반응형: 640px 이하에서 표 가로 스크롤, 지표 카드 자동 배치, 추세 막대 최소 폭 확대
- `prefers-reduced-motion`에서 전환·애니메이션 제거

## 6. 검증

`tests/test_school_admin_dashboard.py` (26개, 전부 합성 데이터):

- 교사 역할·학교 불일치 거부
- 학교 간 격리(다른 학교 학급·학생 미포함)
- 응답에 학생 이름·`student_id`·`uid`·`login` 문자열 부재
- 기간별 과제·제출 집계와 추세 합계 일치
- 5명 미만 학급 숨김 및 `hidden_class_count` 기록
- 인원·제출·게임 셀 5 미만 `null` 처리
- 숨긴 학급 1개일 때 학교 전체 인원·제출·활동 합계와 추세 제출 수 억제
- 숨긴 학급 2개일 때도 같은 보완 억제가 유지되어 개별·합계 규모를 역산할 수 없음
- 페이지 크기를 작게 강제해도 기간 내 과제를 모두 읽어 집계(페이지네이션)
- `MAX_ASSIGNMENTS_SCANNED` 도달 시 `complete: false`·경고·`null` 지표로 불완전 표시(부분 합계를 전체처럼 반환하지 않음)
- 과거 자료를 포함한 전체 조회 상한을 초과하면 불완전 처리하고, 정확히 상한인 경우는 완전 처리
- 지표 정의·고지 문구 포함
- 지원하지 않는 기간 거부
- 신규 관리자 발급 시 별도 역할·멤버십 생성
- 기존 교사 계정 승격 거부
- 해제 시 매핑·멤버십·Firebase 계정·토큰 처리
- 비관리자 매핑 해제 거부
- 비활성 학교 거부
- OIDC 설정이 없을 때 발급 경로 즉시 실패

실행:

```
python -B -m unittest discover -s tests -p "test_school_admin_dashboard.py"
```

`tests/test_school_admin_firestore_emulator.py`의 두 검사는 `demo-think-grow` 로컬 Firestore 에뮬레이터에서만 실행한다. 실제 Firestore 클라이언트로 작은 페이지 크기, 클래스 격리, 날짜형·문자열 날짜, 과거 자료 조회 상한을 합성 문서로 확인했다. 검증용 문서는 종료 전에 삭제했으며 운영 Firebase에는 접근하지 않았다.

## 7. 플랫폼 운영자의 학교 관리자 지정 (로컬 구현)

- 별도 관리자 앱의 학교 관리 화면에서 플랫폼 운영자가 학교를 고르고, 학교 관리자 이름과 별도 이메일을 입력해 지정한다. `schools.write` 권한과 최근 재인증, CSRF·Origin 검사가 필요하다.
- 관리자 API는 학교 원본의 상태를 확인하고 서비스 계정의 OIDC 호출로 교사 API에 계정 생성을 요청한다. 생성 결과의 비밀번호 설정 링크는 운영자 화면에만 표시하며, 운영자가 대상자에게 안전하게 전달한다. 링크·이메일 원문은 감사 기록에 저장하지 않는다. 전송은 자동화하지 않았다.
- 기존 교사·학생·보호자·플랫폼 운영자의 이메일을 관리자 역할로 승격하지 않는다. 생성 중단 후 같은 학교·이메일의 재시도만 이어갈 수 있다. 권한 해제 후 같은 이메일을 다시 지정하지 않으며, 다른 이메일의 별도 계정을 지정한다.
- 관리자 앱이 등록한 학교가 교사 서비스에 아직 투영되지 않았다면 인증된 지정 요청에서 최소 학교 자료를 생성한다. 대시보드는 매 요청마다 관리자 학교 원본의 상태를 조회하고, 보관된 학교나 원본을 확인할 수 없는 상황에서는 접근을 차단한다. 가입 일시 중단은 기존 학교 관리자의 접근을 유지한다.
- 화면에서 학교별 관리자 목록·권한 해제를 지원하며 생각쑥쑥 홈 하단과 모바일 메뉴에서 학교 관리자 로그인 화면을 열 수 있다.
- 두 서비스의 연동·화면은 로컬 코드에만 반영했다. 운영에서 쓰려면 관리자 API와 교사 API·두 Hosting 화면을 함께 배포하고, 양쪽 기존 서비스 계정·대상 URL 설정과 합성 종단 간 검증을 확인해야 한다. 새 관리자 API를 먼저 배포해야 교사 API의 학교 상태 조회 경로가 준비된다.

## 8. 한계와 남은 결정

- **운영 반영 미완료:** 위 발급 경로는 로컬에서 구현·검증한 상태이며 운영 환경에는 아직 배포하지 않았다.
- **지표 범위:** 학부모·보호자 연계율, 출결, 평가 결과를 관리자 지표로 포함할지는 별도 결정이 필요하다. 현재는 포함하지 않는다.
- **집계 임계값:** 5명은 초기값이다. 학급 규모가 작은 학교·특수학급 정책에 따라 조정이 필요할 수 있다.
- **대시보드 조회 비용:** 과제는 학급별 전체 자료를 페이지 단위로 살펴보되 전체 문서 조회 상한으로 제한한다. 상한을 넘으면 통계는 표시하지 않는다. 과거 날짜에 문자열과 타임스탬프가 혼재할 수 있어 타임스탬프 범위만 검색하면 기록이 누락될 수 있다. 대규모 학교의 효율적인 기간 검색은 자료 형식 확인과 색인·사전 집계 설계가 필요하다(미구현). 게임 기록도 별도 기간 검색이 필요하다.
- **감사 기록:** 관리자 조회 자체는 감사 로그를 남기지 않는다. 조회 감사가 필요한지 정책 결정이 필요하다.
