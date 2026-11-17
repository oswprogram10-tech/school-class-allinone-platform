# 게임 제품·버전 이전 실행 절차서 (GAME-P2)

이 문서는 기존 게임 설치본(교사별 복사본)을 "제품·버전·공용 파일" 구조의 포인터 설치로 옮기는 `scripts/migrate_game_products.py`를 **실제 프로젝트**에서 돌릴 때 따르는 순서입니다. 관련 계획은 `docs/game-modules/game-platform-plan-2026-11-15.md`, 카드는 `docs/game-modules/tasks/GAME-P1.md`, `GAME-P2.md`입니다.

- 아래 명령의 `<프로젝트 id>`는 실제 Firebase 프로젝트 id로 바꿔 쓰세요. 이 문서에는 실제 id를 적지 않습니다.
- 이전은 **사용자가 직접** 실행합니다. 에이전트나 자동 작업이 실제 프로젝트에 돌리지 않습니다.
- 이 스크립트는 Firestore 문서만 바꿉니다. 옛 Storage 파일은 지우지 않습니다.

## 1. 전제

1. P1·P2가 들어간 서버가 Cloud Run에 **배포되어 있어야** 합니다.
   - 배포 전에 이전하면 옛 서버가 포인터 문서(`storage_layout: product-pointer-v1`)를 읽지 못해 이전된 교사의 게임이 열리지 않습니다.
2. 교사 화면(`cloud-games.html`)도 같이 배포되어 있어야 "버전 관리"를 확인할 수 있습니다.
3. 이전하는 동안에는 게임 업로드·제출·승인·철회를 하지 않도록 운영자에게 알립니다(7번 참고).
4. 스크립트를 돌리는 PC에는 서버와 같은 프로젝트 접근 권한(기본 자격 증명)과 `GCLOUD_PROJECT` 환경변수가 필요합니다.
   - 환경변수를 `FIRESTORE_EMULATOR_HOST` 없이 `GCLOUD_PROJECT`만 두면 실제 프로젝트로 연결됩니다.

## 2. 백업

이전 **직전에** 백업을 만듭니다. 저장소에 있는 백업 수단은 아래와 같습니다.

- 교사 계정별 백업(화면): 교사 화면 **설정 → 계정·데이터·백업**에서 **내 자료 지금 백업 · 이어서 진행**을 누릅니다. 끝나면 **백업 무결성 검증**으로 확인합니다.
  - 이 백업은 교사 한 명의 자료(게임 설치 문서·제출·공유 문서 포함)를 담습니다. 이전 대상 교사가 많으면 운영자가 교사별로 요청하거나, 이미 있는 정기 백업(`run-due`)의 최신 실행 기록이 최근인지 확인합니다.
  - 학교 확인·온라인 백업 정책이 없는 교사는 이 버튼을 쓸 수 없습니다.
- 운영 도구 `scripts/firebase_backup.py`는 demo 프로젝트 전용이며, 실제 프로젝트에서는 읽기 전용 명령(`inspect`, `preview`)만 됩니다. 실제 프로젝트의 백업을 만드는 데는 쓰지 않습니다.
- **프로젝트 전체 Firestore 내보내기(export) 명령은 이 저장소에 없습니다.** 필요하면 Google Cloud 콘솔의 Firestore 내보내기 기능이나 `gcloud firestore export`를 운영자가 따로 준비하세요. 이 절차서는 그 명령을 대신 정하지 않습니다.

이 스크립트 자체의 안전장치도 있습니다. `--apply`는 지워지는 옛 필드(`storage_layout`, `storage_prefix`, `package_bytes`, `package_hash`, `version`, `entry_file`, `endpoints`)를 각 포인터 문서의 `legacy_copy`에 보관하므로, 6번의 되돌리기로 원래 문서 모양을 복원할 수 있습니다. 그래도 백업은 만드세요.

## 3. dry-run (아무것도 쓰지 않음)

```powershell
$env:GCLOUD_PROJECT = "<프로젝트 id>"
python -B scripts/migrate_game_products.py
```

`--apply`가 없으면 읽기만 합니다. 출력(JSON 보고서)에서 확인할 것:

| 항목 | 뜻 | 확인 |
| --- | --- | --- |
| `mode` | `dry-run`이어야 함 | 다른 값이면 중단 |
| `submissions.to_migrate` / `already_migrated` | 제품·버전·공용 파일을 새로 만들 제출 수 / 이미 된 수 | 예상한 승인 게임 수와 맞는지 |
| `products.to_migrate` | 새로 만들거나 최신 버전을 맞출 제품 수 | |
| `modules.to_migrate` | 포인터로 바뀔 교사 설치 수 | 예상한 설치 수와 맞는지 |
| `modules.already_migrated` | 이미 포인터인 설치 수 | |
| `submissions.skipped`, `modules.skipped` | 건너뛸 항목과 이유(`reason`)별 수 | 이유별로 훑어보기. 예: `not_from_a_submission`, `installed_version_differs_from_submission`, `submission_not_migrated`, `not_installed`, `submission_record_incomplete` |
| `shares.legacy_without_submission` | 제출 없이 올라간 예전 방식 공유(`source_submission_id` 없음)의 수와 id | 이 공유에서 설치한 복사본은 이전되지 않고 그대로 남습니다 |
| `modules.legacy_private` | 제출 없이 직접 올린(신뢰 서명 등) 정적 설치본 수 | 이 설치본도 그대로 남습니다 |
| `modules.catalog_copies` | 운영자 승인 카탈로그에서 설치한 정적 복사본 수 | 이번 이전 대상이 아닙니다. 예전 방식 복사본 그대로 둡니다(나중 카드에서 정리) |

카탈로그에서 설치한 게임은 이번 이전 대상이 아니며 예전 방식 복사본 그대로 둡니다(나중 카드에서 정리). 교사 화면에도 "예전 방식 설치본" 표시가 붙지 않습니다.

`skipped`는 오류가 아니라 "이번에 옮기지 않는다"는 뜻입니다. 이유가 예상 밖이면 `--apply` 전에 멈추고 원인을 확인하세요.

## 4. 적용

dry-run 결과가 예상과 맞으면 실행합니다. 실제 프로젝트에서는 `--project-confirm`이 `GCLOUD_PROJECT`와 **같아야** 하며, 아니면 종료 코드 2로 끝나고 아무것도 쓰지 않습니다(Firestore 연결도 만들지 않습니다).

```powershell
$env:GCLOUD_PROJECT = "<프로젝트 id>"
python -B scripts/migrate_game_products.py --apply --project-confirm "<프로젝트 id>"
```

- 두 번 실행해도 결과는 같습니다. 이미 된 항목은 건너뜁니다.
- 끝난 뒤 보고서의 `submissions.migrated`, `modules.migrated`가 dry-run의 `to_migrate`와 같은지 봅니다.

## 5. 확인

1. 교사 화면: 이전된 설치 카드에 "버전 X에 고정되어 있습니다"가 보이고, **버전 관리**를 누르면 승인 버전 목록이 나옵니다. 이전된 설치는 **현재 설치된 버전에 고정**되어 있으므로 화면의 버전이 바뀌면 안 됩니다. 새 버전이 있으면 "새 버전 X가 있습니다"가 함께 보입니다.
2. 학생 실행 1회: 시험용 학급에서 게임 방을 열고 학생(또는 시험 학생 계정)이 게임이 열리는지 확인합니다.
3. 방 열기·닫기: 교사 화면에서 방을 열고 닫습니다. 방이 열려 있을 때 **적용**을 누르면 "방이 열려 있어" 거부(409)되는 것이 정상입니다.
4. 문제가 보이면 6번으로 갑니다.

## 6. 문제가 있을 때 되돌리기

되돌리기는 `migrated_from_layout`이 있는 포인터 문서만 대상으로 하며, `legacy_copy`로 옛 문서 모양을 복원합니다. 제품·버전·공용 파일은 지우지 않고 남겨 둡니다(다시 이전할 때 재사용됩니다). `legacy_copy`가 없는 문서는 `skipped`에 `no_legacy_copy`로 남고 건드리지 않습니다.

먼저 dry-run(기본)으로 되돌릴 수를 봅니다.

```powershell
$env:GCLOUD_PROJECT = "<프로젝트 id>"
python -B scripts/migrate_game_products.py --revert
```

`mode`가 `revert-dry-run`이고 `modules.to_revert`가 예상과 맞으면 실행합니다.

```powershell
python -B scripts/migrate_game_products.py --revert --apply --project-confirm "<프로젝트 id>"
```

끝난 뒤 5번과 같이 교사 화면·학생 실행을 다시 확인합니다. 되돌린 설치는 옛 경로로 콘텐츠를 냅니다.

## 7. 하지 말 것

- **옛 Storage 파일을 지우지 않습니다.** `game-modules/` 아래 복사본은 되돌리기와 옛 경로가 쓰므로 옛 경로 제거 카드(P3)가 끝나기 전에는 남깁니다.
- 이전을 돌리는 동안 **게임 업로드·제출·승인·철회를 하지 않습니다.** 최신 버전 계산이 중간에 바뀔 수 있습니다.
- `--project-confirm`에 `GCLOUD_PROJECT`와 다른 값을 넣어 우회하려 하지 않습니다. 틀리면 종료 코드 2가 정상입니다.
- 되돌린 뒤 `legacy_copy`나 제품 문서를 손으로 고치지 않습니다.

## 8. 개인 정보

모든 명령은 게임 기록(제출·공유·설치·제품·버전)의 **id와 개수**만 출력합니다. 학생·교사 이름, 답안, 학급 자료는 읽지도 출력하지도 않습니다. 보고서를 공유해도 개인 정보가 들어 있지 않지만, `GCLOUD_PROJECT` 값이 붙은 터미널 화면 캡처는 필요한 사람에게만 공유하세요.
