# 단계 보고서 양식

안정화·유지보수 작업마다 `.mece/cells/<셀 ID>/REPORT.md`를 이 순서로 쓴다. 해당 없는 절은 "해당 없음"이라고 적고 지우지 않는다. 근거: [인수인계 §8](claude-code-handoff-2026-11-10.md), [감사 §9](../architecture-stabilization-plan-2026-11-09.md#9-토큰과-수정-범위를-줄이는-작업-방식). 측정 방법은 [W5 측정 기준선](../../.mece/cells/STAB-W5-MEASURE-20261112/REPORT.md).

## 양식

```markdown
# <셀 ID> · <한 줄 제목>

- 작업자, 날짜(KST)
- 기준 SHA: main `<40자>` (어느 PR 병합 후인지)
- 작업 위치: <작업 폴더>, 브랜치 `<이름>`
- 사용자 승인: "<승인 문구 그대로>"
- 카드: [<기능 카드>](../../../docs/maintenance/modules/<카드>.md)
- 자료: 합성 자료만 사용 / 실제 자료를 읽지 않음

## 1. 범위
- 카드 `read_first` 밖에서 추가로 읽은 파일과 이유
- `allowed_edits` 밖에서 고친 파일과 이유, 영향받는 계약
- 하지 않은 것과 이유

## 2. 커밋 (되돌릴 단위)
| 커밋 | 내용 |
|---|---|

## 3. 보존한 계약
카드의 `public_contracts`·`invariants` 중 이번 작업이 닿은 것, 그리고 그것을 무엇으로 확인했는지

## 4. 검사
| 명령 | 환경(OS·Python·Node) | 결과(통과/실패/skip 수) | 실패·skip 분류와 이유 |
|---|---|---|---|
분류는 셋 중 하나: 제품 결함 / 알려진 환경 실패(아래 목록의 항목 이름) / CI 실행기 문제

## 5. CI
| PR | Classroom run | Firebase run | 결과 |
|---|---|---|---|
병합 후 main 검사 run과 결과

## 6. 패키지 (산출물이 바뀔 때)
학교 zip 이름·SHA-256·manifest 파일 수, Cloud Run `SOURCE_FILES` 변경, Hosting 산출 변경

## 7. 리뷰 확인
- [ ] 새 모듈: 포함 목록(`SOURCE_FILES`, `.dockerignore`, 필요하면 `SHARED_FILES`)과 포함 시험, 허용 import 시험
- [ ] 배포 산출물에서 실제로 import되는지(학교 zip 격리 실행, 컨테이너 smoke)
- [ ] 의존 방향: 공유 모듈이 서비스·저장소·세션을 import하지 않음
- [ ] 기능 코드가 공유 화면이나 다른 서비스를 우회해서 부르지 않음
- [ ] 전역 함수 재할당·덮어쓰기를 새로 만들지 않음
- [ ] 같은 원본을 손으로 복사한 사본을 새로 만들지 않음
- [ ] 가드·권한 검사를 완화하지 않았고, 시험 기대값을 일괄로 바꾸지 않음

## 8. 측정
작업 구간, API 호출 수, 출력 토큰, 도구 호출 수(읽기형 셸 포함), 제품 파일 수

## 9. 다음 단계
```

## 알려진 환경 실패

이 목록에 있는 실패는 "알려진 환경 실패"로 분류하고, 같은 증상인지 확인한 근거를 보고서에 적는다. 증상이 다르면 제품 결함 후보로 다룬다.

| 이름 | 증상 | 원인 | 확인 방법 |
|---|---|---|---|
| PDF 고정 자산 줄바꿈 | `test_inquiry_pdf_renderer` 고정 자산 대조 실패 | Windows `core.autocrlf`로 체크아웃한 줄바꿈이 고정 자산과 다름. CI(Linux)는 통과 | 같은 커밋의 Classroom CI 통과 |
| vote express 없음 | `test_vote_service` setUpModule 오류, `express`를 찾지 못함 | 로컬에 `교사용_프로그램/vote/node_modules`가 없음. CI는 `npm ci`로 설치 | 오류 메시지가 모듈 없음인지 확인 |
| inquiry test_13 시간 초과 | `test_firebase_inquiry` `test_13_inquiry_engine_game_entry_join_and_ticket_flow`가 HTTP 5초 시간 초과 | 전체 실행 중 부하. 단독 실행은 통과, 바꾸기 전 코드에서도 같음 | 단독 실행 통과 |
| 백업 에뮬레이터 시간 | 백업 에뮬레이터 묶음에서 `'running' != 'complete'` 2건 | 전체 회귀 직후 이어 실행해 백업이 시간 안에 끝나지 않음. 스크립트가 첫 실패에서 멈춰 뒤 묶음은 실행되지 않음 | 같은 묶음의 Firebase CI 통과 |
| 새 작업 폴더 `dist/` 없음 | `test_game_execution_status` setUpClass 오류 | git이 무시하는 `dist/`가 새 작업 폴더에 없음 | `dist/`를 만든 뒤 통과 |
| CI 결과물 업로드 오류 | 시험 단계는 모두 통과했는데 결과물 업로드 단계에서 `Failed to CreateArtifact ... "<!DOCTYPE "... is not valid JSON`, 5번 재시도 후 실패 | GitHub 결과물 저장 서비스 장애. 그 커밋의 패키지 결과물은 저장되지 않음 | 실패 단계가 업로드뿐인지 확인. 패키지가 필요하면 그 run을 다시 실행하고, 더 새로운 main 검사가 통과했으면 그것으로 대신함(main #114 → #116) |
| CI 우분투 미러 DNS | OCR 설치 단계에서 `Temporary failure resolving 'azure.archive.ubuntu.com'`, 뒤 시험 전부 skip | GitHub 실행기 네트워크 문제 | PR #27부터 [apt_install.sh](../../scripts/ci/apt_install.sh)가 최대 3번 다시 시도. 그래도 실패하면 실패한 작업만 다시 실행 |
