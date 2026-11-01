# B13 감정 체크인·지원 후속 관리·보호자 요약 구현 기록 (2026-10-27)

## 목적과 경계

B13는 학생이 **하루 한 번 고정 선택지로 마음을 남기고**, 교사·허용된 지원 담당자가 **지원 내용과 다음 단계를 기록하며**, 학급 담당 교사가 **직접 작성한 요약만 보호자에게 공유**하는 최소 기능이다.

- 진단·위험 점수·자동 위험 감지·자동 위기 알림을 만들지 않는다. 교사가 직접 남기는 `확인 필요` 표시만 있다.
- 감정 체크인 원문·메모·지원 기록은 보호자에게 자동으로 복사되지 않는다. 보호자에게는 교사가 별도로 작성하고 확인한 요약만 보인다.
- 민감 기록은 일반 통계·공개 대시보드·순위·성적·포인트·과제 접근과 분리한다.
- 열람자는 **학급 담당 교사**와 **학급 담당 교사가 명시적으로 허용한 지원 담당 교사**뿐이다. 지원 담당 권한은 기존 `classTeacherGrants`와 분리해 성적·과제 권한을 넓히지 않는다.
- 학생은 본인의 최근 14일 체크인만 본다. 다른 학생의 이름·감정·메모·지원 기록은 API 응답에도 넣지 않는다.
- 저장하는 학생 입력은 `student_id`, 날짜, 고정 감정 값, 선택 메모(200자)뿐이다.

### 사용자가 확정한 범위

| 항목 | 결정 |
| --- | --- |
| 범위 | 감정 체크인 + 지원 담당자·상담 사례 관리 + 보호자 요약 공유 |
| 학생 입력 | 고정 감정 선택지 + 선택 메모 200자 |
| 열람자 | 학급 담당 교사 + 담당 교사가 허용한 지원 담당자(별도 권한) |
| 보존·삭제 | 교사가 기록한 학기 종료일 + 30일이 지난 뒤 다음 웰빙 접속 때 삭제, 교사 즉시 삭제 |
| 위기 표시 | 교사 전용 수동 `확인 필요`, 자동 감지·점수·알림 없음 |

## 비교 참고(구현 전 조사)

| 참고 | 확인 내용 | 적용/배제 |
| --- | --- | --- |
| [GibbonEdu/core](https://github.com/GibbonEdu/core) | GPL-3.0, 활발히 유지보수되는 학교 운영 시스템. 학생 노트에 범주·필터가 있고, 작성자 본인 수정 권한과 전체 수정 권한을 구분하며, "학부모에게 공유되지 않는다"는 경고를 화면에 둔다. | 범주·권한 분리·보호자 비공유 경고 패턴만 참고. GPL 코드는 복사하지 않음. |
| [frappe/education](https://github.com/frappe/education) | GPL-3.0, 활발한 교육 ERP. Student Log에 고정 유형(General/Academic/Medical/Achievement), 학년도·학기, 역할 기반 권한이 있다. | 고정 선택지·학기 단위 보존·역할 권한 아이디어만 참고. 코드 미사용. |
| [lumenworksco/CalmCampus](https://github.com/lumenworksco/CalmCampus) | MIT, 유지보수 중인 개인정보 우선 정신 건강 체크인 앱. 기기 내 처리, 가벼운 체크인, 건너뛸 수 있는 질문, 임상 선별·자해 문항 없음, 의료 진단이 아닌 웰니스 표현, 사용자 삭제를 강조한다. | 고정 선택지·건너뛰기·비임상 표현·즉시 삭제 패턴만 참고. 코드 미사용. |
| 기타 웰빙·체크인 저장소 | 다수가 라이선스 파일이 없거나 유지보수가 멈춘 프로토타입이었다. | 아이디어 비교 대상에서 제외. |

공통 결론: 라이선스가 명확한 구현도 이 저장소의 인증·학급 격리·백업 구조와 다르고, 저장소 루트에 라이선스 고지 파일이 확인되지 않았다. 따라서 **검증된 설계 패턴만 참고하고 코드·의존성은 복사하지 않았다.** 서버 측 권한·최소 수집·학급 격리는 기존 `IdentityService`·`backup_scope` 패턴으로 새로 구현했다.

## 개인정보·보존 계약

| 항목 | 구현 |
| --- | --- |
| 수집 목적 | 학생의 그날 마음 확인, 교사의 지원 후속 기록, 교사가 승인한 보호자 요약 공유 |
| 학생 입력 | `good`·`okay`·`tired`·`hard` 중 1개, 선택 메모 0~200자 |
| 교사 기록 | 지원 상태(지원 중·지켜보는 중·종료), 지원 유형(5개 고정), 지원 내용 1,000자, 다음 단계 300자, 다음 확인일 |
| 금지 입력 | 진단명·위험 점수·위험 등급·임상 점수. 지원 기록 텍스트에 진단 용어가 들어가면 `400 WELLBEING_DIAGNOSIS_NOT_ALLOWED` |
| 열람 범위 | 학급 담당 교사 전체, 허용된 지원 담당자는 기록이 있는 학생만 |
| 학생 공개 | 본인 최근 14일 체크인만. `확인 필요`·확인 메모·지원 기록은 학생 응답에 없음 |
| 보호자 공개 | 교사가 작성·확인한 요약만, 살아 있는 보호자 연결의 revision과 일치할 때만 |
| 보존 기간 | 학기 종료일 + 30일. 종료일 당일까지 보존하고, 그 이후 첫 웰빙 접속 때 파기 |
| 즉시 삭제 | 학급 담당 교사가 학급 전체 또는 학생 1명의 체크인·지원 기록·보호자 요약을 삭제 |
| 감사 기록 | 행위자·동작·학급·대상 ID·상태·건수만. 메모·지원 내용 원문은 감사 로그에 넣지 않음 |

파기는 `wellbeingSettings/{class_id}`의 `semester_end`에서 계산한다. 설정 저장, 교사·학생의 웰빙 조회 시 `_purge_if_expired`가 만료를 확인하고, 만료됐으면 체크인·지원 기록·보호자 요약을 함께 지운 뒤 감사 기록을 남긴다. 같은 날짜에는 한 번만 파기한다. **백그라운드 스케줄러가 없으므로 만료일 다음 날 즉시 실행되는 것이 아니라, 그 이후 첫 웰빙 요청 때 실행된다.** 학생·교사 화면과 문서는 이 동작을 "다음 웰빙 접속 때 삭제"로 안내한다.

## 데이터 모델

| 컬렉션 | 문서 ID | 내용 |
| --- | --- | --- |
| `wellbeingCheckins` | `{class_id}__{student_id}__{YYYY-MM-DD}` | 날짜, 고정 감정, 선택 메모, 교사 전용 `needs_attention`·`attention_note`·표시자·시각 |
| `wellbeingCases` | `{class_id}__{student_id}` | 지원 상태·유형·내용·다음 단계·다음 확인일·revision·열람자 |
| `classWellbeingGrants` | `{class_id}__{teacher_id}` | 지원 담당자 허용. `owner_id`, 만료일, `revoked`, revision |
| `wellbeingSettings` | `{class_id}` | 학기 종료일, 30일 보존, revision, 마지막 파기·삭제 요약 |
| `guardianWellbeingSummaries` | UUID | 교사 작성 요약, 기간, 보호자 연결 ID·revision, 상태 |

### 불변식

1. 학생 1명은 KST 날짜당 체크인 1개만 가진다. 같은 날 다시 저장하면 기존 문서를 수정한다.
2. 감정은 4개 고정 값만 허용한다. 메모는 200자를 넘으면 거부한다.
3. 지원 기록은 현재 학급 구성원이거나 이미 기록이 있는 학생에 대해서만 열 수 있다.
4. 지원 기록 저장은 `expected_revision`이 현재 revision과 같아야 한다. 다르면 `409 WELLBEING_CASE_CONFLICT`.
5. 보관 설정 저장도 revision 충돌을 검사한다. 다르면 `409 WELLBEING_SETTINGS_CONFLICT`.
6. 지원 담당자 허용은 학급 담당 교사만 추가·취소할 수 있고, 자기 자신은 지정할 수 없다.
7. 보호자 요약은 최대 31일 기간, `confirmed: true`, 활성 보호자 연결이 있어야 한다.
8. 보호자 연결의 `link_revision`이 바뀌거나 연결이 비활성화되면 기존 요약은 즉시 보이지 않는다.

## API와 권한

| 액션 | 방식 | 권한 |
| --- | --- | --- |
| `wellbeing-classes` | GET | 교사: 담임 학급 + 허용된 지원 학급 |
| `wellbeing-state` | GET `class_id` | 교사(담임/지원) 또는 학생(본인 학급) |
| `wellbeing-student` | GET `class_id`, `student_id` | 담임 교사 또는 허용된 지원 담당자 |
| `wellbeing-checkin-save` | POST | 학생 본인, 활성 학급 구성원 |
| `wellbeing-flag` | POST | 담임 교사 또는 허용된 지원 담당자 |
| `wellbeing-case-save` | POST | 담임 교사 또는 허용된 지원 담당자 |
| `wellbeing-grant-save` | POST | 학급 담당 교사만 |
| `wellbeing-settings-save` | POST | 학급 담당 교사만 |
| `wellbeing-delete` | POST | 학급 담당 교사만, `confirmed: true` |
| `guardian/wellbeing-summaries` | GET `class_id` | 학급 담당 교사만 |
| `guardian/wellbeing-summary` | POST | 학급 담당 교사만 |
| `guardian/wellbeing-summary-revoke` | POST | 학급 담당 교사만 |

- 기존 `/api/essay/*` 학습 확장 라우터를 사용하며, 쓰기는 기존 `Origin` 검사와 본문 크기 제한을 받는다.
- Firestore 보안 규칙은 기존과 동일하게 직접 클라이언트 접근을 허용하지 않는다. 서버의 `IdentityService`와 `WellbeingService` 권한 검사가 기준이다.
- 지원 담당 권한은 `classTeacherGrants`를 만들거나 수정하지 않는다. 따라서 성적·과제·포인트 권한이 함께 열리지 않는다.
- 학급 담당 교사가 아니면 보관 설정·즉시 삭제·보호자 요약 공유·권한 관리를 할 수 없다.

## 화면

`cloud/site/cloud-wellbeing-ui.js`를 교사·학생 클라우드 번들에 추가했다.

- 교사: 학급 선택, `확인 필요`·진행 중 지원 건수, 학생별 최근 기록, 학생 상세(14일 체크인·메모·지원 기록), 수동 `확인 필요` 표시와 메모, 지원 기록 저장, 지원 담당자 허용·취소, 학기 종료일·보관 만료일(다음 웰빙 접속 때 삭제), 학급/학생 즉시 삭제, 보호자 요약 작성·공유·취소.
- 지원 담당자: 허용된 학급과 기록이 있는 학생만 본다. 권한 관리·삭제·보관 설정·보호자 공유 버튼은 보이지 않는다.
- 학생: 4개 감정 선택, 선택 메모 200자, 본인 최근 14일 기록, 보관 안내. `확인 필요`·지원 기록·다른 학생 정보는 표시하지 않는다.
- 보호자 화면(`cloud/site/guardian.js`): `마음 지원 요약` 카드에 교사 작성 요약과 기간만 표시하고, 원문·메모가 포함되지 않았음을 명시한다.
- 모든 입력은 `textContent` 기반 DOM으로 만들고 HTML을 주입하지 않는다. 저장·삭제 후에는 화면 루트를 비우고 다시 그려 중복 카드가 쌓이지 않게 했다.

## 백업·감사

- `wellbeingCheckins`, `wellbeingCases`, `classWellbeingGrants`, `wellbeingSettings`, `guardianWellbeingSummaries`를 `backup_scope.py`의 학급 범위 규칙과 `KNOWN_COLLECTIONS`에 등록했다.
- 백업에는 포함하지만 **활성 복구(`RESTORE_COLLECTIONS`)에서는 제외**한다. 과거 백업이 현재 지원 기록·보호자 요약을 되살리지 않게 하기 위해서다.
- 감사 동작: `wellbeing_checkin_saved`, `wellbeing_checkin_flagged`, `wellbeing_case_saved`, `wellbeing_settings_saved`, `wellbeing_grant_added`, `wellbeing_grant_revoked`, `wellbeing_records_deleted`, `wellbeing_retention_purged`, `guardian_wellbeing_summary_published`, `guardian_wellbeing_summary_revoked`.
- 자동 파기 감사는 학급 담당 교사를 행위자로 기록하고 `triggered_by`에 실제 요청자를 남겨, 기존 교사 소유 범위 감사·백업에서 빠지지 않게 했다. 자동 파기라는 이름을 쓰지만 실제 실행은 다음 웰빙 요청 시점이다.
- Firestore 복합 인덱스: `wellbeingCheckins(class_id,date)`, `wellbeingCheckins(class_id,student_id,date)`, `wellbeingCases(class_id,status)`, `guardianWellbeingSummaries(class_id,teacher_id)`, `guardianWellbeingSummaries(guardian_link_id,period_end DESC)`.

## 검증

- `tests/test_firebase_wellbeing.py` — 로컬 Auth/Firestore 에뮬레이터에서 합성 교사·학급·학생·보호자 연결만 사용. **10개 통과.**
  - 고정 감정 4개, 같은 날 upsert, 메모 200자 경계·201자 거부, 다른 학생 비노출.
  - 다른 학급 학생·교사·익명 요청 거부, Origin 거부, 지원 담당자 허용 전 거부.
  - 지원 담당 권한이 `classTeacherGrants`를 넓히지 않음, 취소·만료 후 거부, 지원 담당자의 설정·삭제·권한 관리 거부.
  - 수동 `확인 필요` 표시, 학생 응답에서 플래그·메모 비노출, 지원 기록 revision 충돌, 진단 용어·`risk_score`·잘못된 날짜 거부.
  - 교사 작성 보호자 요약만 공유, 원문 메모 비노출, 공유 취소·연결 revision 변경 시 즉시 비노출.
  - 학기 종료일 + 30일 경계(당일 보존, 다음 웰빙 접속 때 파기), 파기 후 체크인 거부, 교사 즉시 삭제와 확인값 요구.
  - 보관 설정 날짜 형식·revision 충돌.
  - 백업 범위·복구 제외, 번들/배포/Docker/인덱스 포함, UI·보호자 화면의 비진단·비원문 문구.
- `tests/test_firebase_cloud_ui.js` — 통제된 DOM/VM에서 교사·지원 담당자·학생 화면과 보호자 요약 payload를 검증. **22개 시나리오 통과**(B13 시나리오 포함, 실제 네트워크·에뮬레이터 미사용).
- 관련 회귀: `test_guardian_engagement_attendance`, `test_firebase_learning_extensions`, `test_firebase_backup`, `test_firebase_backup_consistency`, `test_firebase_backup_modules`, `test_firebase_seating_chart`, `test_firebase_class_store`, `test_firebase_build_source` — **237개 통과.**

## 알려진 제한

1. 파기는 백그라운드 스케줄러가 아니라 웰빙 요청 시 지연 실행된다. 만료 후에도 아무도 웰빙 화면을 열지 않으면 실제 삭제가 다음 접근까지 늦어질 수 있다. 화면·문서는 이를 "다음 웰빙 접속 때 삭제"로 안내한다. 교사 즉시 삭제는 항상 가능하다.
2. 자동 위험 감지·점수·위기 알림·외부 상담기관 연계는 의도적으로 없다. 교사가 직접 확인하고 지원 기록을 남기는 범위다.
3. 보호자 요약은 단방향 공유다. 보호자 확인·회신·동의 수집은 기존 가정통신문/메시지 기능과 별개다.
4. 지원 담당자는 전체 명단이 아니라 기록이 있는 학생만 본다. 이는 최소 노출을 위한 선택이며, 전체 명단이 필요한 운영은 별도 권한 설계가 필요하다.
5. 백업에는 포함되지만 활성 복구에서는 제외된다. 재해 복구로 과거 지원 기록을 되살리는 절차는 운영 정책과 함께 별도로 정해야 한다.
6. 감사 로그에는 메모·지원 내용 원문을 저장하지 않는다. 따라서 감사 로그만으로 지원 내용을 재구성할 수 없다.
7. 반 전체 통계·공개 대시보드·내보내기·순위는 없다. 민감 기록을 일반 통계와 섞지 않기 위한 제외다.
8. 실제 학교 계정·실제 학생 데이터·실제 보호자·실제 기기·운영 배포 환경에서는 검증하지 않았다.
