# 로컬 Firebase 에뮬레이터 안전 사용 안내 (Windows, demo 전용)

> 범위: `demo-think-grow` 로컬 에뮬레이터만 사용. 실제 Firebase 프로젝트(`thinkgrowing` 언급 프로젝트 포함)·실제 `schoolclassscorecheck` 계열 운영 자원에는 연결·로그인하지 않음.
> 이 안내서의 명령은 승인된 로컬 demo 검증용이다. 현재 실행한 결과와 미검증 항목은 `cloud/VALIDATION.md`에 기록한다.
> 근거 파일: `cloud/README.md`, `cloud/VALIDATION.md`, `cloud/firebase.json`, `cloud/package.json`, `scripts/firebase_local.py`, `scripts/firebase_emulator_smoke.py`, `tests/test_firebase_curriculum_data.py`, `tests/test_firebase_assessment_data.py`, `cloud/config.py`, `cloud/IDENTITY_SCHEMA.md`.
> 금지 경로(`서버/data/`, `서버/data/backups/`, `backups/`, SQLite/DB, `.env`, `node_modules`, `dist`, `tmp`)의 내용은 열거나 목록화하지 않았으며, 아래에는 위치와 주의사항만 기재한다.

## 1. 무엇을 쓰는지, 무엇을 건드리지 않는지

- 로컬 시험 대상은 `demo-think-grow`뿐이다 (`scripts/firebase_local.py:23-24`, `cloud/package.json:8-9`, `cloud/README.md:26`).
- 테스트 데이터는 합성·일회용 레코드뿐이다 (`scripts/firebase_emulator_smoke.py:1,35`).
- 기존 SQLite와 운영 DB를 이전·수정하지 않는다. 스모크는 에뮬레이터 내 합성 문서만 만들고 정리한다. `VALIDATION.md:38`도 합성 계정·문서를 종료 시 정리한다고 명시한다.
- 정리 동작(스크립트에서 확인한 사실만, 추정 없음):
  - 교육과정 회귀는 각 테스트가 만든 교사 소유 기준·개정판·문제·감사 기록, 학급·학생·명부·로그인 매핑과 교사/학생 Auth UID를 삭제하고 실제 제거 여부를 다시 읽어 확인한다. 정리 실패는 테스트 실패로 처리한다 (`tests/test_firebase_curriculum_data.py`: `_cleanup`).
  - 서술형 평가 회귀는 추적하는 클래스·과제·답안·채점·교육과정·감사 문서와 Auth 계정을 정리한다 (`tests/test_firebase_assessment_data.py`: `_cleanup`). 다만 묶음 과제 테스트가 만드는 `assignmentBundles` 문서는 정리 대상에 포함되지 않아, 해당 테스트 종료 후 일회용 에뮬레이터가 살아 있는 동안 남을 수 있다. 정리 코드 보완 전에는 상태를 보존하는 에뮬레이터에서 이 회귀를 실행하지 말 것.
  - 트랜잭션 실패 시나리오는 충돌용 감사 문서를 테스트 종료 정리 콜백으로 제거한다 (`tests/test_firebase_assessment_data.py`: `test_assessment_transaction_failure_rolls_back_documents_and_audit`).
  - `identity_smoke` 종료 시 해당 교사 `auditLogs` 삭제, 수집된 `cleanup_refs` 역순 삭제, 생성된 Auth UID 삭제, 임시 API 서버 종료 (`scripts/firebase_emulator_smoke.py:349-368`).
  - `run` 종료 시 Firestore 기초 확인 문서 `DELETE`, 기초 확인용 Auth 토큰 계정 삭제 (`scripts/firebase_emulator_smoke.py:424-427`).
- 실제 학교 데이터·API 키·인증서·비밀번호를 에뮬레이터 시험에 사용하지 말 것.

## 2. 데이터와 산출물 위치

| 항목 | 경로 | 주의 |
|---|---|---|
| 로컬 평가 데이터 기본 경로 | `서버/data/essay_assessment.sqlite3` | 내용 미열람. Firebase 로컬 도구는 이 DB를 열지 않음 |
| 외부 DB 지정 변수 | `ESSAY_DB_PATH` | 로컬 Firebase 도구(`scripts/firebase_local.py:18-21`)는 실행 환경에서 이 변수를 제거하므로 전달되지 않음. Cloud 모드에서는 이 변수가 있으면 시작 거부 (`cloud/config.py:60-61`) |
| 기존 DB 백업 | `서버/data/backups/` | 위치만 참조, 내용 미열람 |
| 비공개 Firebase 기준선 백업 | `backups/firebase-baseline-20261016T072254869480Z/` | 민감 가능. 절대 열거나 목록화하지 말 것 |
| 에뮬레이터 도구 캐시·Java 경로 | `tmp/firebase-runtime/` (작업 폴더 전용 Java는 `tmp/firebase-runtime/java21/<배포판>/bin/`) | Firebase CLI 에뮬레이터 바이너리·도구 설정 캐시 및 별도 Java 위치다. 에뮬레이터의 Auth/Firestore/Storage 레코드나 백업 파일이 아니며, PC 기본 Java를 바꾸지 않음 (`cloud/README.md:11`, `scripts/firebase_local.py:18-30`) |
| 에뮬레이터 레코드 | 별도 지속 저장 경로 미설정 | `cloud/firebase.json`에 import/export 경로가 없고 `scripts/firebase_local.py`도 `--import`/`--export-on-exit`을 전달하지 않음. 아래 구분 설명 참고 |
| 로컬 Hosting 미리보기 산출물 | `dist/firebase/hosting/` | `scripts/firebase_prepare.py`가 허용된 웹 파일만 생성. 목록·SHA-256은 `dist/firebase/build-manifest.json` (비공개 측) (`cloud/README.md:50`) |
| 에뮬레이터 검사 결과 | `tests/device-results/firebase-emulator-smoke.json` | 스모크가 생성. `production_ready: false` 포함 (`scripts/firebase_emulator_smoke.py:428-432`, `cloud/VALIDATION.md:42`) |

구분: `tmp/firebase-runtime/`은 실행 도구를 준비하기 위한 디스크 캐시이지, 에뮬레이터가 시험 중 다루는 합성 레코드의 저장 위치가 아니다. 이 저장소의 `test`/`start` 실행 경로에는 에뮬레이터 상태를 파일로 내보내거나 다음 실행에 다시 가져오는 설정이 없으므로, 시험 중 만들어진 상태를 장기 보존·복구할 수 있다고 간주하면 안 된다. 정상 종료 시 스모크 정리 코드는 §1에 적힌 합성 레코드 삭제를 시도하지만, 이는 백업을 대신하지 않으며 비정상 중단 시 정리 완료를 보장하지 않는다. 실제 학생·학교 자료는 에뮬레이터에 입력하지 말 것.

## 3. 포트 (직접 확인한 값만)

`cloud/firebase.json:20-28` 에뮬레이터 포트:

- Auth `9099`, Firestore `8085`, Storage `9199`, Hosting `5100`, Hub `4401`, Logging `4501` (`singleProjectMode: true`, UI 비활성).
- 동일 값이 `cloud/config.py:7-11` `EMULATOR_HOSTS`와 일치한다.

나머지 값(`scripts/firebase_local.py`, 설정에서 확인):

- 준비 화면·API 서버: `http://127.0.0.1:5200/` (`scripts/firebase_local.py:23-24` `PORT="5200"`, `THINKGROW_PUBLIC_ORIGIN="http://127.0.0.1:5200"`, `cloud/README.md:23`).
- Hosting 정적 파일: `http://127.0.0.1:5100/` (`cloud/README.md:24`).
- Firestore 내부 UI WebSocket은 CLI 기본 포트 `9150`을 사용할 수 있다 (`cloud/README.md:25`).
- 스모크 내부 확인용 임시 API 서버는 고정 포트가 아닌 빈 포트(`0`)를 사용한다 (`scripts/firebase_emulator_smoke.py:43,408`).

## 4. 필수 버전

- Python `3.12`, Node.js `24`, Java `21` 이상 권장 (`cloud/README.md:11`).
- 개발용 Firebase CLI는 `15.19.1`로 고정 (`cloud/README.md:11`, `cloud/package.json:6`, `scripts/firebase_local.py:42,62` 버전 일치 검사).
- 작업 폴더 전용 Java가 있으면 우선 사용하고 기존 Java 설치는 수정하지 않음 (`cloud/README.md:11`, `scripts/firebase_local.py:27-30`, `:49-55` 검사만 하고 수정 없음).
- `firebase-admin`은 `cloud/requirements.txt` 고정 버전을 사용한다 (`cloud/README.md:46`).

## 5. PowerShell 절차 (실행하지 말고 순서만 따를 것)

```powershell
npm ci --prefix cloud --ignore-scripts --no-audit --no-fund
python -m pip install -r cloud/requirements.txt
python -B scripts/firebase_local.py check
python -B scripts/firebase_local.py test
python -B scripts/firebase_local.py start
```

출처: `cloud/README.md:13-19` 절차, `cloud/VALIDATION.md:23-33` Windows 재현 명령.

| 명령 | 목적 | 종료 |
|---|---|---|
| `check` | CLI·Java 실행 도구 검사. `runtime` 미검사 모드에서는 의존성 검사를 생략하고, `test`/`start` 시 `firebase_admin` 유무를 검사한다 (`scripts/firebase_local.py:48-62,70`) | 검사 결과 JSON 출력 후 즉시 종료 |
| `test` | 기반 smoke와 교육과정 11개·서술형 평가 9개 회귀를 실행한다. 평가 회귀는 과제·묶음·답안 버전·동시성·대리 입력·채점/공개·고쳐 쓰기·성찰·예외·재응시 및 트랜잭션 롤백을 확인한다. 교육과정 회귀는 정리·삭제를 검증한다. 평가 회귀의 정리 루틴은 `assignmentBundles`를 누락해 보완이 필요하다 (`scripts/firebase_emulator_smoke.py`, `tests/test_firebase_curriculum_data.py`, `tests/test_firebase_assessment_data.py`) | demo 에뮬레이터 일회 실행(`emulators:exec`) 후 자동 종료. 최신 결과는 기반 smoke/integration 18개, 교육과정 11개, 평가 9개 통과이며 세션 토큰 철회 하위 시나리오는 별도 미검증으로 기록 |
| `start` | 에뮬레이터와 준비 화면/API 서버를 유지한다 (`cloud/README.md:21`, `scripts/firebase_local.py:81-94`) | `Ctrl+C`로 종료. API 자식 프로세스는 스크립트가 정리한다 (`scripts/firebase_local.py:86-94`) |

참고: `test`는 `dist/firebase` 미리보기 산출물을 먼저 준비한다 (`scripts/firebase_local.py:74`). `start`도 동일하게 준비 후 `cloud.api_server --static-root dist/firebase/hosting`과 `emulators:start`를 함께 유지한다.

## 6. demo 전용·합성 데이터 경계

- 로컬 도구는 실제 프로젝트 ID·자격 증명을 전달하지 않고 작업 폴더 캐시를 사용한다 (`cloud/README.md:26`, `scripts/firebase_local.py:18-31` 환경에서 `GOOGLE_APPLICATION_CREDENTIALS`·`FIREBASE_TOKEN` 제거, `THINKGROW_ENV=emulator` 고정).
- 로컬 시험에 Firebase 로그인과 결제 계정이 필요하지 않다 (`cloud/README.md:26`).
- 에뮬레이터 모드에서는 demo 프로젝트와 메모리 내 임시 서명 키만 사용한다 (`cloud/README.md:46`).
- Hosting 에뮬레이터는 정적 파일만 검증하고, `5200` 준비 서버가 같은 출처에서 HTTP API를 함께 확인한다. Cloud Run 재작성은 원격 프로젝트·리전 확정 후 추가하며 현재 로컬 설정이 실제 Cloud Run에 요청하지 않는다 (`cloud/README.md:27`).
- 스모크가 다루는 이메일·계정·문서는 `@example.invalid` 합성 값과 일회용 UUID이며, 종료 시 위 §1 정리 동작으로 제거된다 (`scripts/firebase_emulator_smoke.py:71-80,390-393`).
- `/readyz`는 `503`이며 운영 준비 완료가 아니다 (`cloud/README.md:32-35`, `cloud/IDENTITY_SCHEMA.md:42`).

## 7. 알려진 제한 (미검증)

- Auth 에뮬레이터의 세션 토큰 폐기 결과는 미검증이다. `revoke_refresh_tokens` 후에도 에뮬레이터가 기존 세션 쿠키를 유효하다고 응답했으므로 로컬 결과로 입증되지 않았다 (`cloud/VALIDATION.md:38`, `cloud/IDENTITY_SCHEMA.md:3`, `cloud/README.md:3,21`, `scripts/firebase_emulator_smoke.py:337-341`).
- 운영 코드는 `check_revoked=True`를 유지하며, 실제 Firebase 또는 동등한 통합 환경에서 추가 검증해야 한다 (`cloud/IDENTITY_SCHEMA.md:46`, `cloud/VALIDATION.md:38`).
- 실제 Firebase 프로젝트·학교망·실물 기기, 실제 Cloud Run 이미지 빌드(이 PC에 Docker 없음)는 미실행이다 (`cloud/VALIDATION.md:16-17`).
