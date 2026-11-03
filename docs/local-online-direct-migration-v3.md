# 로컬 → 온라인 직접 이관 v3

작성일: 2026-10-29. 지정 작업 공간 `C:\Users\oswtv\Documents\Codex\thinkgrow-platform-integration`, 브랜치 `codex/integrate-remote-main-20261019`에서 구현했다. 기존 미커밋 변경을 보존했다. **로컬 소스 구현이며 운영 배포·실제 자료 이관·GitHub push는 하지 않았다.**

## 사용 순서

1. 로컬 교사 프로그램에서 학급을 선택하고 **계정 → 온라인 자료 이관 → 온라인으로 직접 이관**을 연다.
2. 전송 안내를 확인하고 새 이관을 시작한다. 로컬 서버가 선택 학급의 읽기 스냅샷을 만든다.
3. 온라인 승인 화면을 열어 교사 로그인 계정과 PC의 8자리 확인 코드를 확인하고 승인한다. 로컬 앱에서 승인을 확인한다.
4. 대상 학급을 선택하거나 새 학급 이름을 정한다. 각 학생을 기존 학생에게 명시적으로 연결하거나 새로 생성하도록 선택한다. 동명이인은 자동 연결하지 않는다.
5. 자료 검사·미리보기를 실행한다. 유형별 건수·첨부 용량·학생 연결을 확인한다. 이 단계까지 온라인 학급·학생·문항·답안을 생성하지 않는다.
6. 최종 확인 후 이관을 실행한다. 상태와 처리 위치가 저장되므로 중단 후 같은 PC의 이전 작업에서 재연결할 수 있다.
7. 온라인 결과 검토 화면이나 기존 제출 현황에서 답안·채점·첨부를 확인한다. 검토한 과제만 학생 열람을 허용한다. 결과 목록은 50개씩 조회한다.
8. 점수·피드백 공개는 기존 결과 공개 기능으로, 보호자 공유는 기존 승인된 보호자 연결과 교사가 고른 공유 절차로 별도 처리한다.
9. 필요하면 온라인의 **전송 임시자료 정리**, 로컬의 **PC 임시 이관본 삭제**를 사용한다. 대응표·복원 자료·로컬 원본은 삭제하지 않는다.

이관한 과거 과제는 읽기 전용이다. 새 제출이 필요하면 기존 재배정 기능으로 새 과제를 만든다. 정기·양방향 동기화가 아니다.

## 자료 변환표

| 로컬 원본 | 온라인 저장·사용 | 식별자·주의점 |
|---|---|---|
| `classes` | 기존 담당 학급 연결 또는 `classes` 신규 생성 | 교사·소속 학교 확인은 기존 서비스가 수행. 새 학급 ID는 원본·교사에서 결정하며 미리보기에서 생성하지 않음 |
| `users` 학생 + `class_members` | 기존 학생 연결 또는 `students`, `studentLogins`, `classMemberships` 신규 생성 | 접속 코드는 기존 온라인 생성 경로로 새로 발급. 로컬 계정·코드·해시 복사 금지 |
| `problems`, 평가 기준 | `problems` 초안 | 새 온라인 ID·평가 기준 ID. 학생용 기준 문구 보존. 교육과정 승인·검수 상태는 복원하지 않음 |
| `assignments`, `essay_snapshots` | `assignments.snapshot`에 당시 문항·기준 보존 | 현재 문제은행 내용과 과거 배포본을 구분. 처음에는 `draft`, 검토 후 `closed` |
| `answers` | `answers` | `온라인 과제 ID__온라인 학생 ID`. 현재 판본·제출 상태·과거 제출 시각 보존 |
| `answer_versions` | `answerVersions` | 답안 본문·구조화 답안·판본·저장/제출 시각 보존. 입력 출처는 과거 이관으로 표시 |
| `grading_results` | `gradingResults` | 확정·점수·수준·과거 채점 시각 보존. 온라인 자동 채점으로 위장하지 않음 |
| `grading_scores` | `gradingResults.scores` | 당시 배포본의 기준 순서와 새 기준 ID를 대응. 대응표에 대상 점수 필드도 기록 |
| `feedback` | `gradingResults.feedback` | 원래 공개 여부는 참고값, 온라인 `public=false`. 교사가 다시 공개 |
| `essay_attachments.content` | 비공개 Storage `attachments/{id}` + `attachments` | 기존 파일 검증을 공통 함수로 재사용. 문항과 과제 스냅샷에 첨부 메타데이터 연결 |
| `answer_media.content` | 비공개 Storage `media/{id}` + `answerMedia` | 학생·과제·파일 해시 검증. 기존 미디어 검증·권한 경로 적용 |
| `answer_version_media` | `answerVersionMedia` | 다른 학생·과제의 파일 연결 차단. 음성 피드백은 기존 공개 조건도 적용 |
| 투표·탐구·게임·정책·감사·기타 기존 허용 유형 | `migrationRecords` | 조회용 보존. 학습 점수·현재 활동·공식 승인·신뢰 가능한 서버 감사 기록으로 활성화하지 않음 |
| 계정 비밀값·학교 승인·실시간 접속 자격증명 | 전송 제외 | 새 온라인 인증·승인 절차 유지 |
| 설치형 게임 패키지 | 직접 이관 v3에서는 제외 | 기존 v2의 별도 검토·격리 제출 경로는 유지. 전체 게임 실행 단계에서 별도 검토 |

일반 기능에서 사용하는 복원 문서에는 `migration_job_id`, `migration_origin=local_unverified_history`, `migration_imported_at`을 남긴다. 원본 시각은 답안·판본·채점 등의 기존 시각 필드에 보존한다. 원본에 시각이 없는 항목은 이관 시각을 사용하며 과거 이관 출처를 함께 표시한다. 제출 현황에 출처·이관 시각을 표시한다.

## 인증과 API

모든 신규 API는 `/api/migration/v3/` 아래의 **POST**다. 기존 `/api/essay/migration-preview`, `migration-import`와 v1·v2 파일 형식은 변경하지 않는다.

| 경로 | 입력·인증 | 응답·처리 |
|---|---|---|
| `pair-start` | `challenge`(검증값 SHA-256), `source_key`, `fingerprint`, 선택 `resume_job` | `pair_id`, 600초 만료, 권장 확인 간격 5초. 서버 기준 IP별 연결 생성 제한 적용 |
| `approve` | 교사 `__session` 쿠키 + 정확한 Origin + `pair_id`, `verification_code`, `confirmed=true` | 작업 소유 교사 연결. 재개는 같은 교사·원본 해시만 허용 |
| `exchange` | `pair_id`, 원래 `verifier` | 승인 대기 또는 일회용 교환으로 `access_token`, `job_id`, 900초 만료 |
| `choices` | 작업 Bearer 토큰 + `job_id`, 선택 `class_id` | 담당 학급과 학생 후보. 로컬 브리지가 원본 학생 목록을 함께 표시 |
| `upload` | 작업 Bearer + `job_id`, `items[]` | 항목별 `category`, `source_id`, `data`를 저장. 요청 512KiB, 개별 항목 400KiB 이내 |
| `file-chunk` | 작업 Bearer + 쿼리 `job_id`, `file_id`, `offset`, 원시 바이트 본문 | 1MiB 이하 청크, `next_offset`. 마지막 청크 때 전체 파일 해시·형식 검증 |
| `preview` | 작업 Bearer + `job_id`, `target`, `student_map`, `mapping_confirmed=true` | `preview_hash`, 유형별 `counts`, `attachment_bytes`, 경고. `student_map`의 null은 새 학생 생성 |
| `confirm` | 작업 Bearer + `job_id`, `preview_hash`, `confirmed=true` | 최신 미리보기 확인, 원본·대상 중복 방지 잠금, 실행 상태 |
| `step` | 작업 Bearer + `job_id` | 한 항목씩 처리한 `cursor`, `total`, 상태. 작업 임대 90초로 중복 실행 방지 |
| `status` | 작업 Bearer 또는 교사 쿠키+Origin, `job_id`, 선택 `after_assignment` | 상태·건수·연결 정보·복원 과제 목록 50개·`next_cursor` |
| `cancel` | 작업 Bearer + `job_id` | 추가 처리 중단. 원본·기존 온라인 자료·생성된 초안 보존 |
| `review` | 교사 쿠키+Origin, `job_id`, `assignment_ids` 1~50개, `confirmed=true` | 검토한 과제를 원자적으로 학생 열람 허용. 점수·보호자 공유는 별도 |
| `cleanup` | 교사 쿠키+Origin, `job_id`, `confirmed=true` | 완료·취소 작업의 전송 임시본만 20건씩 정리. `remaining`이 true이면 반복 |

`pair-start`와 `exchange`를 제외한 전송 API는 작업과 교사가 일치하는 단기 토큰만 받는다. 이 토큰은 일반 계정·평가 API에서 사용할 수 없다. 공개·정리는 온라인의 교사 쿠키와 Origin이 필요하다. 서버는 요청마다 교사 활성 상태·대상 학급·연결된 학생의 현재 소속을 재검사한다.

로컬 API는 로그인한 교사와 교사 PC 루프백 요청만 허용하며 `/api/essay/direct-migration-{동작}`으로 접수한다. 온라인 쿠키·비밀번호·전송 토큰·검증값은 브라우저에 전달하지 않는다. 로컬 서버 메모리에만 있는 전송 자격이 만료되면 다시 연결한다. 공개 승인 URL에는 비밀 검증값이 없다.

로컬 서버의 운영 전송 주소는 `https://schoolclassscorecheck.web.app`으로 고정 검증한다. 별도의 개발 모드에서 `THINKGROW_MIGRATION_DEMO=1`, `THINKGROW_MIGRATION_ORIGIN=http://127.0.0.1:5200`만 허용한다. 리다이렉트로 인증 정보를 전달하지 않는다. 합성 HTTP 시험은 테스트 객체에만 별도 루프백 포트를 주입한다.

## 상태·저장·실패 처리

상태는 `uploading → previewed → running → review → completed`이며 완료 전에는 취소할 수 있다. UI 일시 중지는 처리 요청을 멈춘다. 서버 임대가 끝나면 같은 위치에서 다시 처리할 수 있다.

- SQLite 원본은 `mode=ro`로 열고 메모리 DB로 `backup()`하여 일관된 스냅샷을 읽는다. 원본 업무 테이블·스키마를 변경하지 않는다.
- 로컬 스냅샷과 청크 위치는 DB 옆 `.direct-migration-private/{교사 해시}/{스냅샷 ID}`에 보관한다. 숨김 경로라 기존 정적 파일 서버에서 접근할 수 없다. 온라인 자격은 여기에 저장하지 않는다.
- 서버 `migrationV3Jobs` 아래 `items`는 원본 해시, `chunks`는 전송 위치·바이트 해시, `mappings`는 원본 ID·원본 해시·대상 ID/필드 대응을 보존한다. 작업 문서는 학생 연결·대상·상태·단계·커서를 보존한다.
- 일반 복원은 단계별 쿼리와 필요한 원본의 개별 조회만 수행한다. 채점 하위 항목은 해당 채점 ID로 조회한다. 작업마다 전체 이관 자료를 다시 읽지 않는다.
- 미리보기에서는 메타데이터를 모아 참조·판본·점수·학생 연결을 검사한다. 큰 학급의 미리보기 성능은 실측하지 않았으며, 로컬 보조 기록은 100,000건을 상한으로 검사한다. v2의 기존 3,000건 제한은 유지한다.
- 동일 원본 항목을 다시 보내면 건너뛰고, 내용이 바뀌면 충돌시킨다. 원본·교사·대상별 ID와 잠금으로 다른 작업의 중복 생성도 막는다.
- 로컬 앱은 최종 확정 직전에 현재 원본과 스냅샷 해시를 비교한다. 확정 이후에는 확정한 스냅샷을 재개한다. 원본 수정분의 계속 동기화는 하지 않는다.
- 누락된 참조·잘못된 점수·동일 학생으로의 중복 연결·미전송/변조 첨부는 차단한다. 명시된 미지원 자료를 전체 완료 자료로 계산하지 않는다.
- 첨부 제한은 기존 온라인 규칙을 따른다: 문항 첨부 2MB·5개, 답안 미디어 파일당 5MB·과제/학생별 합계 15MB. 지원하지 않는 형식은 차단한다.
- 이관 중 새 과제 알림·푸시·이메일·AI 처리·자동 채점을 호출하지 않는다. 새 감사 기록은 실제 이관 확인·공개 등의 행동에 대해서만 남긴다.
- 학생은 미검토 자료를 목록·직접 API·첨부 경로에서 열 수 없다. 과거 점수의 원래 공개 여부는 학생 공개를 대신하지 않는다.
- 취소 시 이미 만들어진 새 학급·학생·초안은 보존한다. 이후 사용·수정 여부를 확실히 판단할 수 없는 업무 자료를 자동 삭제하지 않는다. 정리 대상은 전송 임시본으로 제한하고 결과에 이를 표시한다.
- 임시본 정리 후에도 복원 과제 목록·건수·대응표와 실제 첨부는 유지된다. 로컬 임시본 삭제는 명시적 확인과 경로 경계 검사 후 수행하며 로컬 원본을 건드리지 않는다.

주요 오류는 401 연결 만료, 403 소유·역할·학급 위반, 409 미리보기 변경/중복 원본/작업 상태/참조 충돌, 413 용량 초과, 429 연결 요청 제한이다. 실패 시 커서는 유지하고 오류 코드만 진단 필드에 저장한다. 답안·이름·비밀값은 진단 로그에 쓰지 않는다.

## 근거와 의존성

[RFC 8628](https://www.rfc-editor.org/rfc/rfc8628)의 별도 브라우저 승인·기기 측 교환·만료 패턴과 [Authlib](https://github.com/authlib/authlib)의 OAuth 구현 구조를 비교했다. Authlib의 [릴리스](https://github.com/authlib/authlib/releases), [커밋](https://github.com/authlib/authlib/commits/main/), [이슈](https://github.com/authlib/authlib/issues)와 BSD-3-Clause 라이선스를 확인했다. 최근 공개 릴리스·변경·이슈를 확인할 수 있었으나 실제 서비스 적용 검증을 대신하지는 않는다.

현재 서버는 `BaseHTTPRequestHandler`와 자체 Firebase 세션을 사용하므로 웹 프레임워크용 OAuth 서버를 추가하지 않았다. 별도 검증값 해시와 일회용 작업 토큰을 갖는 전용 연결 절차를 구현했다. 범용 OAuth/OIDC 제공자나 RFC 8628 완전 호환 API라고 주장하지 않는다. Python 3.12 표준 라이브러리와 기존 Firebase/GCS 의존성을 사용하며 외부 코드를 복사하거나 패키지를 추가하지 않았다. SQLite 스냅샷은 [공식 backup API](https://docs.python.org/3/library/sqlite3.html#sqlite3.Connection.backup)를 사용한다.

## 검증 및 배포 준비

검증 명령과 최종 결과는 `.mece/runs/DIRECT-MIGRATION-V3-20261029/REPORT.md`에 기록한다. 새 통합 시험은 별도 프로젝트 `demo-think-grow-migration`과 임의의 로컬 포트에서 Auth·Firestore·Storage 에뮬레이터를 실행한다. 기존에 실행 중인 에뮬레이터는 재사용하거나 중지하지 않는다.

이번에는 실사용 기기·실제 학급 자료·운영 로그인·원격 전송·대량 학급 성능·브라우저 육안 검사를 하지 않았다. UI 검증은 통제 DOM 흐름과 구문 검사다. 검증된 합성 시나리오를 실제 학교 전체의 운영 검증 완료로 확대 해석하지 않는다.

후속 배포 시 양쪽 앱 코드와 백엔드 원본 목록을 함께 반영하고 `cloud/firestore.indexes.json`의 신규 복합 인덱스·TTL을 적용해야 한다. **이번 작업은 배포하거나 운영 자원을 만들지 않았다.**
