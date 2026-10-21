# 실제 백업 복원 검증 기록 (2026-10-21)

## 결과

합성 교사 계정으로 운영 백업 복원 흐름을 검증했다. 복원 대상 문항 한 건만 복구되었고, 기존 자료 덮어쓰기·삭제는 없었다. Cloud Run과 Firebase Hosting 모두 후보 버전으로 반영한 뒤 활성 상태와 로그인·권한 경계를 확인했다.

## 코드 보완

- 유지보수 모드에서 POST 방식의 읽기 전용 `/api/essay/backup-preview` 요청이 쓰기 차단에 걸리던 문제를 수정했다.
- 유지보수 중 복구 미리보기와 실제 복원만 통과하도록 경계를 분리했고, 다른 쓰기 요청은 계속 차단된다.
- `maintenance_write_blocked` 회귀 검사를 추가했다.

## 시험 및 배포

- 로컬 회귀: `test_firebase_account_setup.py` 3개 통과, 에뮬레이터 전용 8개 건너뜀; `test_firebase_backup.py` 39개 통과.
- Cloud Run: 이미지 `us-central1-docker.pkg.dev/schoolclassscorecheck/thinkgrowing/api@sha256:b6d5eba8b2f01f29ffc9f6680d0b2d1013f539a79edf84eaf9ec24661df907ab`, 활성 리비전 `think-grow-api-00023-vjr`.
- Firebase Hosting: 릴리스 `sites/schoolclassscorecheck/releases/1792525028258000`. 복구 화면 파일의 온라인 SHA-256이 배포 후보와 일치했다.
- 활성 전환 후 `/ready` HTTP 200, `production_ready=true`, `service_state=active`를 확인했다.
- Hosting 경유 가입·로그인·설정·권한 경계, 인증 세션 폐기 및 시험 계정 정리를 확인했다.

## 실제 복원 증거

- 합성 교사·합성 학급·합성 문항만 사용했고 학생 자료는 사용하지 않았다.
- 시험 백업 실행 ID: `fdbc18b3d7676d3a2eb9896452fcdb26`.
- 복원 전 깊은 해시 확인 통과. 계획은 누락 문서 1건(합성 문항), 누락 첨부 0건, 충돌 0건, 덮어쓰기 0건, 삭제 0건이었다.
- 복원 결과: 문서 1건, 첨부 0건. Firestore 내용 일치와 교사 API 재조회가 통과했고, 복원 후 미리보기에서 누락 0건 및 해시 검증 통과를 확인했다.
- 합성 교사 계정, 인증 사용자, 학급, 문항, 백업 정책은 시험 직후 삭제했고 삭제를 재확인했다.

## 남은 정리 작업

백업 버킷 `schoolclassscorecheck-retention-backups`의 잠금 보존 정책 때문에 이 시험의 백업 실행 레코드와 저장 객체 68개는 아직 제거하지 않았다. 가장 늦은 객체의 보존 만료 시각은 **2026-10-22 04:27:18.993 KST**이며, 버킷에 자동 만료 규칙이 없어 그 시각 이후 수동 정리가 필요하다. 정리할 때는 위 실행 ID에서 객체 목록을 다시 읽고, 합성 실행 소유권과 각 객체의 만료를 재확인한 뒤 해당 실행의 객체와 `backupRuns` 레코드만 삭제해야 한다.

이 작업은 로컬 변경이며 GitHub 커밋·푸시는 하지 않았다.
