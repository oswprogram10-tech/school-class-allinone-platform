# 온라인 통합 반영 7단계 — 운영 확인·백업 검증 결과

확인 시각: 2026-10-20 (KST)  
프로젝트: `schoolclassscorecheck`  
웹: https://schoolclassscorecheck.web.app  
서버: Cloud Run `think-grow-api` / `us-central1`

## 판정

실사이트 상태·정적 파일·서버 소스와 합성 자료 기반 백업 코드는 확인했다. 실제 운영 Cloud Storage/Firestore 복원은 학교 보존 정책이 미확정이고 승인된 시험용 교사 정책이 없어 수행하지 않았다. 따라서 백업 재해 복구까지 검증 완료로 보지는 않는다.

## 배포와 소스 대조

| 항목 | 확인 결과 |
|---|---|
| Firebase Hosting | 출시 `1792479873944000` (`2026-10-20T07:04:33.944Z`); 292개, 10,206,051바이트 |
| 공개 파일 확인 | 292/292 HTTP 200; 파일 크기와 SHA-256 모두 `dist/firebase/build-manifest.json`과 일치 |
| Hosting manifest | SHA-256 `3ed027dbd27513a85692e12896767cbc224946c6fdb759695345bda3f5ae5705` |
| Cloud Run | 활성 리비전 `think-grow-api-00018-6g8`, 최신 리비전 트래픽 100% |
| 이미지 | `us-central1-docker.pkg.dev/schoolclassscorecheck/thinkgrowing/api@sha256:35d773e176ae41e0a6c8311f9392b2c00fe5176c62160778173c4d13f8b84ce2` |
| 서버 입력 | 배포용 113개 파일의 Git blob SHA가 GitHub `main` 기준 커밋 `7f7f335b2a4185339874230d0522dfd091b0f343`의 같은 경로와 113/113 일치 |
| Firestore 인덱스 | 기존 5개를 유지하고 3개 추가; 전체 8개 `READY`. Firestore·Storage 규칙은 변경하지 않음 |

Cloud Run `/health`, `/ready`와 Hosting 경유 활성 인증 흐름을 다시 확인했다. 가입·로그인·초기 설정, 학교 확인 전 자료 접근 제한, 잘못된 Origin 차단, 세션 폐기 후 기존 세션 401이 통과했다. 시험용 합성 계정과 정확히 지정한 보조 문서는 정리·부재 확인했다. 실제 교사·학생 기록은 변경하지 않았다.

범위 안내의 백업 문구도 갱신해 새 Hosting 출시로 게시했다. Firebase CLI는 `release complete` 이후 인증/update-check 오류로 종료 코드 1을 반환했지만, Hosting API 출시 확인·292개 파일 해시·활성 실사이트 검증으로 배포 성공을 독립 확인했다. 향후 CLI 명령을 위해 Firebase CLI 재인증이 필요할 수 있다.

## 백업 스케줄과 복원 시험

- Cloud Scheduler `think-grow-account-backups`는 `*/5 * * * *`(UTC)로 활성화되어 있다. 가장 최근 확인한 `2026-10-20T07:05:04.008009Z` 호출은 활성 리비전 `think-grow-api-00018-6g8`에서 HTTP 200이었다.
- 점검 모드 전환 중 이전 리비전에서 503이 기록되었으며, 활성화 후 호출은 200으로 회복했다. HTTP 200은 내부 작업 엔드포인트 호출의 성공이지, 개별 교사의 실제 백업 파일 생성이나 복원 성공을 뜻하지 않는다.
- `test_firebase_backup.py`: 33개 통과. `test_firebase_backup_modules.py`: 23개 통과. 공유·제출 게임의 소유권, 패키지 스냅샷, 해시 검증과 격리 복원 동작을 확인했다.
- `test_firebase_backup_emulator.py`: Firebase Auth·Firestore·Storage의 **demo emulator**에서 6개 통과. 합성 게임 제출물로 실제 SDK 경유 백업, manifest/파일 검증, 별도 namespace 복원·정리를 확인했다. emulator Storage는 운영 Cloud Storage를 대체하지 않는다.
- 학교 보존 기간과 실제 개인정보 근거가 아직 확정되지 않았으므로 운영 데이터로 백업 정책을 만들거나 허위 학교 승인을 입력하지 않았다. 개별 교사의 운영 백업 생성 및 운영 저장소 복원은 미검증으로 남겼다. 백업 정책이 확정되고 승인된 시험 계정이 준비되기 전까지 온라인판만을 유일한 백업으로 사용하지 않는다.

## GitHub 반영 범위

후속 GitHub 변경은 공개 범위 HTML, 배포 보고서, 배포 상태 영수증, 이 결과 문서로 한정한다. 로컬에서 삭제된 `.mece/`와 `.opencode/` 파일은 이번 단계의 배포 기록과 무관하므로 함께 커밋하지 않는다. 코드 배포와 GitHub 문서 변경은 구분한다.

