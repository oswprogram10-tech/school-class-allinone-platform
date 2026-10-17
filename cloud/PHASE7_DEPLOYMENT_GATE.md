# 생각쑥쑥 Firebase 전환 7단계: 최초 설정·배포 게이트

## 2026-10-17 승인 후 적용 변경 — 아래 배포 전 초안보다 우선

사용자가 학교 확인은 계정 최초 설정으로 옮기고 클라우드 자원 생성·배포를 진행하도록 승인했으며, 결제 계정 연결도 완료했다. 학교 승인을 시스템이 대행하거나 법적 적합성을 자동 판정하지 않는다.

- 운영자 책임: 정확한 프로젝트/리전, 결제·예산 알림, IAM, 비밀값, 배포·서비스 상태, 사고 대응.
- 교사 최초 설정: 학교 표시명, 개인정보 목적·항목·보유/백업 기간·문의 담당·삭제/동의 절차, 학교 처리·미국 저장·공개 호출의 승인/미정/거부, 담당자와 근거, 외부 AI 검토, 개인 AI 키/모델, 기기·학교망 시험 결과·로그인 목표.
- 미정/거부 저장을 허용하지만 완료·정책 승인·세 학교 확인 및 근거가 없으면 학생 자료 API는 `409 ACCOUNT_SETUP_REQUIRED`. 승인 철회 시 기존 문서는 지우지 않고 본인·학생·공동 교사·익명 투표의 다음 요청을 차단한다.
- `teacherSetups`/`teacherPolicies`는 서버 세션에서 구한 교사 ID로만 저장한다. 계정 간 위조, 낙관적 버전 충돌, 잘못된 Origin을 차단한다. AI 비밀값은 암호화해 보관하고 빈 입력으로 기존 키를 덮어쓰지 않는다.
- 기기·학교망 기록은 교사의 자기 보고다. 실제 35대 시험·3초 달성으로 자동 인정하지 않는다.
- 초기 Cloud Run은 `THINKGROW_SERVICE_STATE=maintenance`이며 학생 자료 쓰기는 `503 MAINTENANCE_READ_ONLY`. 배포 이미지의 로그인/설정 보안 시험과 실제 Auth 철회 검증 뒤에만 활성화한다. 활성화는 학교 승인을 의미하지 않는다.
- 로컬 demo 설정은 `firebase.json`, 실제 Hosting은 **`firebase.production.json`**으로 분리한다. 로컬 시험은 실서버로 재작성하지 않는다.
- Cloud Run 공개 점검 주소는 `/health`와 `/ready`. 로컬 호환 `/healthz`·`/readyz`는 유지하되 공개 경로에는 쓰지 않는다. Google이 일부 `z` 끝 경로를 예약한다: [공식 알려진 제한](https://docs.cloud.google.com/run/docs/known-issues#reserved-url-paths).
- 보존 기간 미정이므로 백업 버킷은 생성하되 **잠그지 않았다**. 삭제 전 잠금 검증은 유지되며 보존 영구 삭제는 차단된다. 정기 백업·복원 시험은 별도 미완료 작업이다.
- 실제 학생·학교 승인을 가정하는 운영 fixture는 만들지 않는다. 배포 보안 확인에만 고유한 임시 합성 교사 Auth/초기 설정을 만들고 그 ID의 자료만 삭제·재조회한다. 운영 전체 초기화는 금지한다.
- 이번 출시 범위는 **온라인 시범 운영**이며 완전한 로컬 기능 동등성을 뜻하지 않는다. 다인용 게임 엔진, 통계·수업 템플릿 등 미전환 부분은 `site/online-scope.html`과 최종 배포 보고서에 별도 기록한다.

현재 자원·검증 증거는 `deployment-state.json`, 최종 인계 상태는 `DEPLOYMENT_REPORT.md`를 참조한다. 아래 내용의 미배포/미결 문구·예전 검사 수·명령은 **배포 전 설계 이력**으로만 읽는다.

---

## 배포 전 설계 이력 (현행 운영 지침 아님)

작성일: 2026-10-17  
대상 프로젝트: `thinkgrowing` (Firebase 프로젝트 ID: `schoolclassscorecheck`)  
기준 문서: `cloud/BASELINE.md`, `cloud/VALIDATION.md`, `cloud/PHASE6_OPERATIONS.md`, `cloud/PROJECT-INSPECTION.md`, `cloud/api_server.py`, `cloud/config.py`  
현재 시스템 상태: **운영 배포 전 단계 (`production_ready: false`, `/readyz` 503)**  
목적: 실제 Firebase 운영 배포를 무단·성급하게 실행하지 않고, 배포 전에 필요한 결정·관리자 작업·검증·롤백 절차를 빠짐없이 통제하기 위한 게이트 정의.

---

## 1. 운영 배포 3단계 작업 분리 (Work Categorization)

운영 배포에 관련된 작업과 의사결정을 권한과 실행 시점에 따라 명확히 3단계로 분리한다.

```
┌────────────────────────────────────────────────────────┐
│ 1단계: 지금 로컬에서 할 수 있는 일                    │
│ (코드 검증, 빌드 재현, 비파괴적 포트 점검, 템플릿 준비) │
└─────────────────────────┬──────────────────────────────┘
                          ▼
┌────────────────────────────────────────────────────────┐
│ 2단계: 교사 또는 학교 관리자의 결정·승인이 필요한 일    │
│ (소유자 확인, 국외이전 검토, Blaze 예산, 보존기간 미결)│
└─────────────────────────┬──────────────────────────────┘
                          ▼
┌────────────────────────────────────────────────────────┐
│ 3단계: 실제 배포 승인 뒤에만 할 일                     │
│ (클라우드 리소스 생성, 배포, 토큰 철회 검증, 오픈)     │
└────────────────────────────────────────────────────────┘
```

### [카테고리 A] 지금 로컬에서 할 수 있는 일 (Local Preparation & Verification)
1. **에뮬레이터 및 오프라인 회귀 검증 유지 (`cloud/PHASE6_OPERATIONS.md` 기준)**:
   - `scripts/firebase_local.py test`: 기반 smoke 20개 + 회귀 40개(교육과정 11, 서술형 평가 9, Phase 4 평가자료 12, Phase 5 실시간 게임/투표 8) = **총 60개 에뮬레이터 검사 통과** 상태 보존.
   - 전체 오프라인 회귀 `python -B -m unittest discover -s tests -p 'test_*.py'`: **343개 실행, 37개 건너뜀, 실패 0개** 무오류 통과 상태 보존.
   - 비파괴적 포트 사전검사 단위 테스트: `tests/test_firebase_local.py` **4개 전원 통과** 상태 보존.
2. **비파괴적 포트 사전 점검 유지**:
   - `require_ports_available()`: 타 프로세스를 강제 종료하거나 임시 로케이터 파일을 삭제하지 않고, 점유 포트 감지 시 안전 안내 후 비파괴적으로 종료.
   - `require_local_loopback()`: 샌드박스/환경의 localhost TCP 연결 가용성 사전 확인.
3. **외부 정적 게임 4종 클린 빌드 재현성 확인**:
   - `shape-clippers`(4.86초), `drawer-sort`(15.77초), `colorful-lab`(`npm.cmd ci` 23초 ➔ 빌드 0.78초), `edu-road`(`npm.cmd ci` 12초 ➔ 빌드 0.83초) 4종 모두 로컬 클린 빌드 성공 및 `dist/` 산출물과 `서버/installed_modules/` 간 해시 일치 검증 완료 상태 유지.
4. **컨테이너 및 배포 명세 무결성 점검**:
   - `.dockerignore`의 Phase 4/5 모듈 누락 방지 화이트리스트 유지.
   - `cloud/Dockerfile` 및 `cloud/run-service.template.yaml` 템플릿 준비.
5. **준비 상태 및 쓰기 경계 상태 확인**:
   - `cloud/config.py` 및 `cloud/api_server.py`의 `/readyz` 503 및 `production_ready: false` 유지.
   - *유의*: `/readyz` 503은 상태 점검 응답일 뿐 현재 코드상 API 쓰기를 차단하지 않음.

### [카테고리 B] 교사 또는 학교 관리자의 결정·승인이 필요한 일 (Administrative Decisions & Approvals - 미결 사항)
*주의: 아래 항목들은 이미 확정된 학교 정책이나 법률 해석이 아니며, 학교 관리자, 개인정보 보호 책임자, 교육청 담당자의 공식 확인과 승인이 필요한 **미결 사항(Pending decisions)**이다.*

1. **Firebase 프로젝트 ID 및 소유자 계정 확인 (미결)**:
   - 현재 확인된 프로젝트 ID `schoolclassscorecheck` 및 표시 이름 `thinkgrowing`이 학교/기관의 공식 운영 프로젝트가 맞는지, 소유자(Owner) 권한이 있는 관리자 계정이 누구인지 공식 확인 필요.
2. **개인정보 국외 이전 및 미국 리전 저장에 대한 기관 승인 (미결)**:
   - Firestore, Storage, Cloud Run의 저장 위치가 `us-central1`(미국)으로 계획되어 있으므로, 개인정보보호법에 따른 학생·학부모 대상 국외 이전 고지 및 동의 필요 여부, 학교 개인정보 처리 방침 부합 여부에 대해 기관 개인정보 보호 책임자의 공식 유권해석 및 승인 필요.
3. **Blaze 결제 연결 및 예산 알림 한계 인지 (미결)**:
   - 학교 회계/법인 결제수단을 프로젝트에 연결하고 예산 알림(Budget Alert, 예: $20) 설정 여부 및 한도 결정 필요.
   - *한계 필수 인지*: Google Cloud 예산 알림은 관리자 통지 기능일 뿐 사용량이나 지출을 자동으로 차단하지 않으며, Firestore 무료 티어 초과분은 과금될 수 있음을 확인.
   - *비용 대응 원칙*: 비용 급증 시 1차 조치는 Cloud Run 인보커 권한 회수 및 인그레스 차단이며, 프로젝트 결제 비활성화는 모든 리소스 중단 및 복구 불가 위험이 따르므로 관리자 승인 하의 최후 수단으로만 분리 다룸.
4. **학생 평가 자료 및 로그 법정 보존 기간 확정 (미결)**:
   - 학교 학사 규정 및 교육청 지침에 따른 답안, 미디어, 감사 로그의 보존 기간(예: 1년, 5년 등) 확정 필요.
   - *잠금 조건*: 보존 기간 및 백업 요구사항이 공식 확정되기 전에는 절대 Cloud Storage Bucket Lock을 생성하거나 잠그지 않음 (잠금 체결 후 해제 및 기간 단축 불가).
5. **학교 교사 가입 초대 코드 정책 수립 (미결)**:
   - 교사용 웹에서 외부인의 무단 가입을 통제하기 위한 학교 고유 초대 코드 문자열 및 배포 절차 확정 필요.
6. **학교 보안 정책에 따른 Cloud Run 미인증 호출 허용 여부 및 연동 아키텍처 검토 (미결)**:
   - Firebase Hosting과 Cloud Run을 연동하는 구성은 Cloud Run 인프라 레벨에서 미인증 호출(`allUsers` 대상의 `roles/run.invoker`)을 허용하는 구조가 되며, Cloud Run 서비스에 부여된 직접 URL(`https://think-grow-api-....run.app`) 또한 인터넷에 공개 호출 가능한 상태가 됨.
   - 학교/교육청의 정보보안 정책상 인프라 레벨의 미인증 퍼블릭 호출이 허용되는지 확인 필요.
   - 만약 학교 정책상 미인증 공개 호출이 원천 불허될 경우, 현재의 단순 Hosting rewrite 대신 Cloud Load Balancing(외부 HTTPS 부하분산기 + Cloud Armor WAF/IP 제한) 등 연동 아키텍처의 전면 재검토가 필요함.

### [카테고리 C] 실제 배포 승인 뒤에만 할 일 (Post-Approval Cloud Deployment & Live Verification)
1. **Secret Manager 시크릿 생성 및 등록**:
   - 교사 개인 AI 키 암호화용 32바이트 AES-256-GCM 마스터 키(`thinkgrow-master-key`), 확정된 학교 초대 코드, Firebase Web API Key 등록 (`--project schoolclassscorecheck`).
2. **Cloud Storage 잠금형 백업 버킷 생성 및 Bucket Lock 체결**:
   - 학생 미디어 버킷과 분리된 별도 전용 백업 버킷(`schoolclassscorecheck-retention-backups`) 생성 후, 공식 확정된 보존 기간으로 Lock 적용.
3. **Cloud Run 서비스 계정 및 최소 권한(Least Privilege) IAM 설정**:
   - `think-grow-api-sa` 서비스 계정 생성 및 Firestore User, Auth Admin, Storage Object User, Secret Accessor 부여 (백업 버킷에 대한 삭제 권한은 원천 배제).
4. **Cloud Run 컨테이너 빌드 및 운영 배포**:
   - Linux CI 파이프라인 또는 Cloud Build를 통해 컨테이너 이미지 빌드 및 Cloud Run 서비스 배포 (`gcloud run deploy ... --project schoolclassscorecheck`).
   - 서비스 기동 후 `/healthz` 정상 응답 및 인스턴스 프로비저닝 확인.
5. **Firebase Hosting rewrites 연결 및 직접 URL 보안 점검**:
   - Cloud Run 서비스 가용 확인 후, `cloud/firebase.json` 설정 파일을 명시하여 Hosting 배포 (`firebase deploy --only hosting --config cloud/firebase.json --project schoolclassscorecheck` 또는 `cloud/` 폴더에서 실행).
   - Hosting 도메인뿐 아니라 Cloud Run 직접 URL로 호출할 때도 애플리케이션의 인증·권한 검증(세션 쿠키 검증, 권한 격리, Origin 검증)이 엄격히 동작하는지 격리된 시험 환경에서 검증.
6. **실운영 Firebase Auth 세션 토큰 철회 라이브 검증**:
   - 실제 Firebase Auth 환경에서 테스트 계정으로 `revoke_refresh_tokens()` 호출 후 세션 쿠키가 401로 즉시 무효화되는지 최종 확인.
7. **합성 데이터 사전 점검 및 실시간 비용 모니터링 개시 (환경 격리 필수)**:
   - 실제 학생 데이터 투입 전, 운영 Firebase 프로젝트(`schoolclassscorecheck`)와 완전히 분리된 로컬 에뮬레이터(`demo-think-grow`) 또는 별도의 독립 시험(Staging) 프로젝트에서 사전 정의된 테스트 fixture 계정으로 종단간(E2E) 워크플로 확인.
   - 격리된 시험 환경에서 Cloud Run 인그레스 차단(`--ingress internal`) 시 Firebase Hosting rewrite 경로의 구체적인 HTTP 상태 코드 및 차단 동작 양상을 사전에 확인·검증.
   - 직접 Cloud Run URL을 통한 비인가 호출 차단 및 앱 레벨 세션 인증 동작 여부 검증.
   - 실제 운영 프로젝트에 대한 합성 데이터 투입 및 운영 프로젝트 전체 초기화는 절대 금지.
8. **운영 준비 완료 승인**:
   - 모든 게이트 통과 및 쓰기 가드/보안 검증 완료 후 운영 전환 승인.

---

## 2. 운영 배포 게이트 상세 명세서 (Deployment Gates Table)

| 게이트 ID | 게이트 항목명 | 준비 내용 (Scope) | 담당 주체 | 완료 증거 (Evidence) | 선행 조건 (Prerequisites) | 실패/이상 시 복구 및 롤백 방법 (Rollback) |
|---|---|---|---|---|---|---|
| **GATE-01** | 프로젝트 ID 및 소유자 계정 확인 | `schoolclassscorecheck` 프로젝트의 활성 상태 및 관리자 소유권 대조 | 학교 관리자 (미정) | GCP 콘솔 프로젝트 소유자 이메일 확인 및 `.firebaserc` 매핑 대조 | 관리자 Google 계정 확인 | 불일치 시 설정 문서 및 프로젝트 매핑 수정 |
| **GATE-02** | 개인정보 국외 이전 기관 승인 검토 | 미국(`us-central1`) 저장 계획에 대한 학교/교육청 개인정보보호 책임자 검토 및 승인 체계 수립 | 학교 개인정보보호 책임자 / 교사 (미정) | 개인정보 국외 이전 승인 공문 또는 서면 승인 문서 | 학교 개인정보 처리 방침 검토 | 승인 반려 시 국내 리전 이전 검토 (무료 티어 미제공 고려 필요) |
| **GATE-03** | Blaze 결제 및 예산 통제 수립 | Google Cloud 결제 계정 연결, 예산 알림 설정, 비용 차단 한계(통지 전용, 자동 차단 불가) 확인 | 학교 회계/관리자 (미정) | Billing 콘솔 예산 알림 설정 캡처 및 결제 계정 활성화 상태 | 기관 결제 수단 준비 | 과금 급증 시 기본 대응: Cloud Run 인보커 권한 회수, 인그레스 차단, Hosting 프록시 제거. (프로젝트 결제 비활성화는 전체 서비스 중단 및 데이터 손실 위험으로 기본 절차에서 분리하며, 데이터 보호 확인 후 관리자 승인 하의 최후 수단으로만 검토) |
| **GATE-04** | 클라우드 리소스 리전 일치 검증 | Firestore 기본 DB, Storage 버킷, Cloud Run 서비스 위치를 모두 `us-central1`로 통일 | 시스템 배포자 (미정) | `region-plan.json`과 GCP 콘솔 생성 위치 일치 확인 | GATE-01, GATE-03 완료 | *적용 범위 한정*: 리전 불일치 시 삭제 후 재생성은 데이터가 전혀 적재되지 않은 극초기 단계로 엄격히 한정. 데이터가 적재되었거나 Bucket Lock이 체결된 이후에는 임의 삭제를 금지하며 공식 이전(Migration) 및 복구 계획 수립 필수 (단, Firestore 기본 DB는 위치 변경 불가하므로 최초 생성 시 극히 주의) |
| **GATE-05** | 잠금형 백업 버킷 (Bucket Lock) 수립 | 미디어 버킷과 물리 분리된 전용 백업 버킷 생성 및 공식 확정된 보존 기간 잠금 체결 | 시스템 배포자 / 관리자 (미정) | 공식 확인 명령 `gcloud storage buckets describe gs://schoolclassscorecheck-retention-backups --format="default(retention_policy)" --project schoolclassscorecheck`로 보존 기간을 확인하고, 잠금 여부는 출력에 잠금 상태가 표시되는지 확인한다. 출력에서 잠금 여부를 분명히 판별할 수 없으면 GCP 콘솔의 버킷 Protection 탭에서 Locked 상태를 별도로 확인·기록한다. | GATE-02 보존 기간 공식 확정, GATE-03 | *주의*: Bucket Lock 체결 후에는 기간 단축/해제가 불가능하며 객체 만료 전 버킷 삭제도 불가하므로 정책 확정 전 잠금 체결 절대 금지 |
| **GATE-06** | Secret Manager 보안 비밀값 주입 | `thinkgrow-master-key` (AES-256-GCM 32B), 확정된 학교 초대 코드, Web API Key 등록 | 시스템 배포자 (미정) | Secret Manager 시크릿 버전 `latest` 접근 가능 확인 (`--project schoolclassscorecheck`) | GCP Secret Manager API 활성화 | 키 유출/오류 시 새 시크릿 버전 발행 후 Cloud Run 재배포 |
| **GATE-07** | 서비스 계정 최소 권한 (Least Privilege) | `think-grow-api-sa` 생성 및 전용 권한 부여 (백업 버킷에 대한 객체 삭제 권한 원천 배제) | 시스템 배포자 (미정) | IAM 정책 바인딩 출력 (`gcloud projects get-iam-policy schoolclassscorecheck`) | 서비스 계정 생성 권한 | 권한 이상 시 IAM 역할 즉시 회수 및 재부여 |
| **GATE-08** | Cloud Run 이미지 빌드 및 Readiness 확인 | `cloud/Dockerfile` 빌드, Cloud Run 배포, `/healthz` 200 확인, `/readyz` 503 상태 확인 | 시스템 배포자 (미정) | Cloud Run 서비스 상태 `Ready: True`, curl `/healthz` 200 응답 (`--project schoolclassscorecheck`) | GATE-04, 06, 07 완료, Linux CI 또는 도커 환경 | 배포 실패 시 리비전 목록 확인 후 직전 정상 리비전으로 라우팅 복구 |
| **GATE-09** | Firebase Hosting rewrites 연결 및 공개 호출 검증 | Cloud Run 가용 확인 후 `cloud/firebase.json`으로 rewrite 배포. 직접 URL 및 Hosting 경로의 앱 인증·인가 동작 검증 | 시스템 배포자 (미정) | Hosting 도메인 및 직접 Cloud Run URL 양쪽에서 `/healthz` 정상 확인 및 미인증 요청 차단 검증 로그 | GATE-08 성공 완료 필수, 설정 파일 `cloud/firebase.json` 지정 | rewrite 오류 시 `cloud/firebase.json`의 rewrites 제거 후 재배포. 학교 정책상 미인증 공개 호출 불허 시 Cloud Load Balancing 등 아키텍처 재검토 |
| **GATE-10** | 실제 Firebase Auth 세션 토큰 철회 시험 | 실제 Firebase Auth에서 교사 세션 쿠키 발급 후 비밀번호 변경/복구 시 401 차단 확인 | 시스템 배포자 / 교사 (미정) | 테스트 계정의 토큰 철회 성공 로그 및 401 반환 확인 | GATE-09 완료 | 철회 미동작 시 즉시 공개 접근 차단 후 `cloud/identity.py` 쿠키 검증 로직 점검 |
| **GATE-11** | 합성 데이터 E2E 시험 및 격리 환경 검증 | 실제 학생 투입 전, 운영 Firebase 프로젝트(`schoolclassscorecheck`)와 완전히 분리된 로컬 에뮬레이터(`demo-think-grow`) 또는 별도 독립 시험 프로젝트에서만 사전 정의된 fixture로 E2E 시나리오 검증, 인그레스 차단 동작 확인, 직접 URL 앱 인증 검증 | 교사 / 시스템 배포자 (미정) | 격리된 환경에서의 fixture ID 기반 E2E 테스트 통과 로그, 인그레스 차단 상태 코드 확인 결과, 직접 URL 인증 검증 로그 | GATE-10 완료 | *주의*: 실제 운영 프로젝트에 대한 합성 데이터 투입 및 운영 프로젝트 전체 초기화는 절대 금지하며, 격리 시험 환경의 명시적 fixture ID만 정리 |
| **GATE-12** | 최종 운영 전환 승인 | 모든 게이트 증거 검토 및 운영 쓰기 가드 상태 점검 후 실서비스 운영 개시 승인 | 학교 관리자 / 대표 교사 (미정) | 게이트별 완료 증거 서명 문서 및 운영 승인 결재 | GATE-01 ~ 11 전원 완료 및 공식 서명 | 긴급 장애 시 공식 중지 절차에 따라 트래픽 즉시 차단 및 독립 오프라인 LAN 모드 전환 |

---

## 3. 비상 중지, 롤백, 수업 연속성 및 안전 복구 절차

운영 배포 후 예기치 못한 인프라 장애, 보안 사고, 비용 급증 발생 시 대응할 수 있는 절차를 기술한다.

> **[필수 원칙] GCP 및 Firebase CLI 실행 시 명시적 프로젝트 ID 및 설정 파일 지정**:  
> 1. 모든 `gcloud` 명령에는 반드시 `--project schoolclassscorecheck` 플래그를 포함해야 합니다.  
> 2. Firebase 설정 파일은 저장소의 `cloud/firebase.json`에 위치하므로, 모든 `firebase` 명령은 루트에서 `--config cloud/firebase.json --project schoolclassscorecheck`를 지정하거나, `cloud/` 작업 디렉터리로 이동(`cd cloud`)한 뒤 실행해야 합니다.  
> 3. 이를 통해 로컬 터미널의 기본 프로젝트나 설정 파일 누락으로 인해 다른 환경이 변경되는 사고를 원천 방지합니다.

### 3.1 서비스 비상 중지 및 트래픽 차단 절차
- **증상**: 개인정보 유출 의심, 미인가 대량 트래픽, 비인가 API 호출, 비용 급증.
- **조치 절차**:
  1. **현재 서비스 설정 및 유효 IAM 정책 확인**:
     - 현재 Cloud Run 서비스 상태 확인:
       ```bash
       gcloud run services describe think-grow-api --region us-central1 --project schoolclassscorecheck
       ```
     - 서비스의 IAM 정책 확인:
       ```bash
       gcloud run services get-iam-policy think-grow-api --region us-central1 --project schoolclassscorecheck
       ```
  2. **공식 인보커 권한 회수 및 상속 IAM 정책 점검**:
     - Cloud Run 서비스 레벨에 부여된 `allUsers`의 `roles/run.invoker` 바인딩을 즉시 회수:
       ```bash
       gcloud run services remove-iam-policy-binding think-grow-api --region us-central1 --member="allUsers" --role="roles/run.invoker" --project schoolclassscorecheck
       ```
     - **중요 점검 (서비스 수준 권한 회수의 한계)**: 서비스 수준에서 `allUsers` 권한을 회수했다고 해서 퍼블릭 접근 차단이 완료되었다고 단정해서는 안 됨. GCP 프로젝트, 폴더, 조직 상위 레벨에서 상속된 IAM 정책(`roles/run.invoker` 또는 광범위한 역할)이 존재하는지 확인해야 하며, 상속 권한이 유효할 경우 외부 호출이 계속 허용될 수 있음.
  3. **우회 접근 경로 확인 및 인그레스 원천 차단**:
     - Firebase Hosting 프록시를 거치지 않는 직접 Cloud Run 서비스 URL(`https://think-grow-api-...run.app`)에 대한 접근 차단 상태 확인.
     - 트래픽 태그가 부여된 특정 리비전 URL(`https://TAG---think-grow-api-...run.app`)이 살아있는지 확인하고 태그 제거 또는 비활성화.
     - 비상 시 퍼블릭 인그레스를 내부 전용으로 전환하여 인터넷 유입을 원천 차단:
       ```bash
       gcloud run services update think-grow-api --ingress internal --region us-central1 --project schoolclassscorecheck
       ```
     - **[중요 경고] Cloud Run 인그레스 `internal` 변경 시 Firebase Hosting rewrite 중단 안내**:
       - Cloud Run 인그레스를 `internal`로 변경하면 직접 인터넷 접근뿐 아니라 **Firebase Hosting의 `/api/**` 프록시 rewrite 요청도 함께 차단**됩니다.
       - 이는 Firebase Hosting 프록시가 VPC 내부가 아닌 Google 퍼블릭 엣지 네트워크를 거쳐 Cloud Run에 인입되기 때문입니다.
       - 이때 반환되는 구체적인 HTTP 상태 코드나 응답 양상(502 Bad Gateway, 503 등)은 환경과 프록시 계층에 따라 달라질 수 있으므로 반드시 502로 고정 단정할 수 없으며, 격리된 시험 환경에서 실제 차단 동작과 상태 코드를 직접 확인해야 합니다.
       - 따라서 인그레스 차단 시 Hosting을 통한 API 호출까지 중단되는 것은 비상 차단의 정상적 파급 효과이며, 이를 인프라 고장이나 비정상 상태로 오해하지 않아야 합니다.
  4. **Firebase Hosting 트래픽 차단**:
     - `cloud/firebase.json`에서 rewrites 규칙을 제거하거나 유지보수 공지 정적 페이지로 교체 배포:
       ```bash
       # 저장소 루트에서 실행 시
       firebase deploy --only hosting --config cloud/firebase.json --project schoolclassscorecheck
       # 또는 cloud/ 폴더에서 실행 시
       # cd cloud && firebase deploy --only hosting --project schoolclassscorecheck
       ```
- **`/readyz` 응답에 대한 유의사항**:
  - `/readyz`가 503을 반환하는 것은 상태 점검 응답일 뿐, 현재 백엔드 코드(`cloud/api_server.py`)는 POST/PUT/DELETE 등 실제 API 쓰기 작업을 자동으로 차단하지 않음.
  - 따라서 비상 시 `/readyz` 응답에만 의존해 쓰기 차단이 완료되었다고 간주해서는 안 되며, 위와 같은 인프라 레벨의 인보커 권한 회수, 인그레스 통제, 호스팅 프록시 제거를 수행해야 함.
  - 애플리케이션 레벨의 운영 쓰기 차단(Read-Only Maintenance 모드)이 필요할 경우, 진입점에서 쓰기 메서드를 가로막는 별도의 게이트웨이 로직 구현과 검증이 선행되어야 함.

### 3.2 버전 롤백 절차
- **증상**: 신규 배포된 Cloud Run 리비전이나 Hosting 정적 자산에서 치명적인 버그 발생.
- **조치 절차**:
  1. **Cloud Run 리비전 확인 및 롤백**:
     - **주의**: `<SPECIFIC_REVISION_NAME>` 표기는 셸에서 그대로 복사·실행할 수 없는 플레이스홀더(자리표시자)입니다. 꺾쇠괄호(`< >`)를 그대로 실행하면 셸 파일 리디렉션 구문 오류가 발생하므로, 반드시 1단계 리비전 목록에서 확인된 실제 정상 리비전 이름으로 대체한 뒤 실행해야 합니다.
     - 1단계: 실제 배포된 리비전 목록 및 트래픽 현황 확인:
       ```bash
       gcloud run revisions list --service think-grow-api --region us-central1 --project schoolclassscorecheck
       ```
     - 2단계: 목록에서 정상 동작이 검증된 직전 리비전명을 확인한 후 트래픽 100% 전환:
       ```bash
       # [가상의 실행 예시] - 실제 정상 리비전명이 'think-grow-api-00002-abc'로 확인된 경우:
       gcloud run services update-traffic think-grow-api --to-revisions think-grow-api-00002-abc=100 --region us-central1 --project schoolclassscorecheck
       ```
  2. **Firebase Hosting 버전 롤백**:
     - Firebase 콘솔 > Hosting > 릴리스 내역(Release History)에서 이전 정상 배포 버전을 확인하고 롤백 실행.
     - *참고*: `firebase hosting:clone`은 소스 채널과 대상 채널이 명시된 별도 용도(예: 프리뷰 채널 복제)에 사용하며 (`firebase hosting:clone SOURCE TARGET --config cloud/firebase.json --project schoolclassscorecheck`), 일반 릴리스 롤백은 콘솔의 릴리스 이력 복원 기능을 사용함.

### 3.3 로컬 LAN 프로그램의 독립 오프라인 운영 모드 (Classroom Continuity)
- **배경**: 학교 현장 수업 중 클라우드 네트워크 장애가 발생하더라도 수업 진행이 중단되지 않아야 함.
- **주의사항**:
  - 로컬 SQLite 데이터베이스(`서버/data/essay_assessment.sqlite3`, `vote.sqlite3`)는 Firebase Firestore 클라우드 자료를 자동으로 동기화하거나 복구하지 않음.
  - 클라우드 데이터의 공식 내보내기/가져오기(Export/Import) 및 무결성 검증 절차가 입증되기 전까지, 로컬 실행은 클라우드 복구 수단이 아닌 **별도의 독립된 오프라인 교실 운영 모드**로만 간주해야 함.
- **오프라인 수업 전환 절차**:
  1. 교사는 기존 교사용 로컬 PC에서 `launch.py`를 실행하여 교실 독립 LAN 서버(`http://localhost:5000`)를 가동.
  2. 교실 칠판에 로컬 IP 접속 QR 코드를 투사하여 학생들을 교내 로컬망으로 재접속 유도.
  3. 전환 전 보존된 로컬 기초 문항 및 자료를 기반으로 수업 연속성을 유지.

### 3.4 비용 급증 대응과 프로젝트 결제 비활성화의 엄격한 분리 (Last Resort Policy)
- **기본 비용 대응 절차**:
  - 미인가 트래픽이나 과도한 API 호출로 인한 비용 급증 시, 기본 대응은 **서비스 수준의 트래픽 차단**(Cloud Run 인보커 권한 회수, `--ingress internal` 전환, Firebase Hosting rewrite 제거)입니다.
- **프로젝트 결제 비활성화의 분리 및 위험성**:
  - Google Cloud 프로젝트 결제 계정 연결 해제(`gcloud billing projects unlink schoolclassscorecheck`)는 기본 비용 대응이나 일반 롤백 절차에서 **완전히 분리**되어야 합니다.
  - 결제 계정 비활성화 시 해당 GCP 프로젝트에 속한 **모든 서비스(Firestore, Storage, Cloud Run 등)가 즉각 중단**되며, 복구 유예 기간이 지나면 디스크 및 데이터베이스 등 일부 리소스가 비가역적으로 영구 손실될 수 있습니다.
  - 또한 결제 계정을 비활성화하더라도 이미 발생한 사용 요금은 면제되지 않고 그대로 청구됩니다.
  - 따라서 결제 비활성화는 학생 평가 자료 및 감사 로그의 데이터 보호·백업 상태와 권한을 완벽히 확인한 후, 학교 관리자의 공식 승인 아래에서만 검토하는 **최후의 수단(Last Resort)**으로 규정합니다.

### 3.5 비상 차단 후 서비스 정상화 및 안전 복구 절차 (Post-Incident Safe Recovery)
비상 차단이 시행된 후, 서비스를 정상 운영 상태로 재개할 때는 다음 단계적 통제 절차를 엄격히 준수한다.

1. **복구 선행 조건 확인 (절대 생략 불가)**:
   - 보안 침해, 비인가 트래픽 폭증, 데이터 이상 등 **사고 원인이 완전히 규명 및 제거**되었는지 확인.
   - 애플리케이션 및 데이터베이스 무결성(데이터 오염 여부) 검증 완료.
   - **학교 관리자 및 개인정보보호 책임자의 공식 재개 승인(Sign-off)** 획득.

2. **유효 IAM 정책 및 의도된 공개 범위 사전 확인·조건부 복원 (외부 인그레스 복원 전 필수 선행)**:
   - **순서 변경 이유 및 경고**: 외부 인그레스를 개방하기 전에 IAM 정책을 먼저 확인하지 않으면, 비인가 권한이나 과도한 상속 권한이 열려 있는 상태에서 인그레스가 열리자마자 취약한 상태로 노출됩니다.
   - 서비스(`think-grow-api`), 프로젝트(`schoolclassscorecheck`), 상위 리소스(폴더, 조직)의 유효 IAM 정책을 조회:
     ```bash
     gcloud run services get-iam-policy think-grow-api --region us-central1 --project schoolclassscorecheck
     gcloud projects get-iam-policy schoolclassscorecheck
     ```
   - **공개 호출 승인 게이트**: 카테고리 B의 학교 보안 정책에 따른 Cloud Run 미인증 호출 허용 여부가 학교 관리자/보안 책임자의 공식 승인을 받았는지 먼저 확인한다.
   - **승인된 경우에만** 사전 기록한 정상 IAM 설정과 `cloud/run-service.template.yaml`에 맞춰 필요한 권한을 복원한다. 현재 Firebase Hosting–Cloud Run 연동안은 `allUsers`에 `roles/run.invoker`를 부여하는 공개 호출 구성이므로, 이를 복원하면 직접 Cloud Run URL도 인터넷에서 호출 가능해진다. 아래 명령은 해당 공개 범위가 공식 승인되고 상위 리소스의 유효 IAM 정책까지 검토된 경우에만 실행한다:
     ```bash
     gcloud run services add-iam-policy-binding think-grow-api --region us-central1 --member="allUsers" --role="roles/run.invoker" --project schoolclassscorecheck
     ```
   - 공개 호출이 미승인 또는 미결이면 위 권한을 추가하지 않는다. Cloud Run 인그레스는 계속 차단 상태로 두고, Hosting API rewrite도 복원하지 않으며, 학교가 승인한 대체 연동 아키텍처가 준비될 때까지 API 서비스 재개를 보류한다.
   - 공개 호출이 승인된 경우에도 `roles/run.invoker` 외의 광범위한 권한을 부여하지 않는다. 직접 Cloud Run URL에서도 백엔드 애플리케이션(`cloud/api_server.py`)의 세션 인증·권한 검증이 동작하는지 확인한 뒤 다음 단계로 진행한다.

3. **인프라 네트워크 인그레스 안전 복원**:
   - 공개 호출이 공식 승인되고 유효 IAM 정책 및 애플리케이션 인증 검증이 완료된 경우에만 Cloud Run 인그레스를 외부 트래픽 허용 상태(`all`)로 복원. 공개 호출이 미승인 또는 미결이면 이 단계와 Hosting API rewrite 복원을 건너뛰고 차단 상태를 유지:
     ```bash
     gcloud run services update think-grow-api --ingress all --region us-central1 --project schoolclassscorecheck
     ```

4. **Firebase Hosting rewrites 복원 및 재배포**:
   - 앞 단계의 공개 호출 승인이 완료된 경우에만 `cloud/firebase.json`의 `/api/**` rewrite 규칙을 복원하고 배포. 승인 전에는 API rewrite를 복원하지 말고 정적 유지보수 안내 또는 승인된 대체 서비스 상태를 유지:
     ```bash
     # 저장소 루트에서 실행 시
     firebase deploy --only hosting --config cloud/firebase.json --project schoolclassscorecheck
     # 또는 cloud/ 폴더에서 실행 시
     # cd cloud && firebase deploy --only hosting --project schoolclassscorecheck
     ```

5. **복원 후 다중 접근 경로 및 무결성 재검증**:
   - Firebase Hosting 공식 도메인(`https://schoolclassscorecheck.web.app/healthz`)에서 200 OK 응답 및 프록시 정상 동작 확인.
   - 트래픽 태그가 부여된 특정 리비전 URL(`https://TAG---think-grow-api-...run.app`) 및 직접 Cloud Run URL(`https://think-grow-api-...run.app`)에 대해 불필요한 우회 노출이나 비인가 접근 경로가 남아있지 않은지 curl 점검.
   - 직접 Cloud Run URL로 요청할 때도 애플리케이션의 인증·인가 체계(`__session` 쿠키 검증, 권한 분리, Origin 검증)가 정확히 작동하여 비인가 접근을 차단하는지 확인.
   - `/readyz` 응답 상태 및 Cloud Monitoring 로그의 오류율·비용 지표가 정상 범위로 안정화되었는지 최종 확인.

---

## 4. 인계 체크리스트 및 다음 단계 진행 기준

- [ ] **게이트 문서 승인**: 본 `cloud/PHASE7_DEPLOYMENT_GATE.md`의 12개 게이트 항목 및 미결 사항 확인.
- [ ] **로컬 검증 자산 동결**: 60개 에뮬레이터 검사, 4개 포트 사전검사, 343개 오프라인 단위 회귀 통과 상태 보존.
- [ ] **실제 운영 배포 금지 준수**: 사용자 및 학교 관리자의 공식 서면 승인이 있을 때까지 어떠한 실제 GCP/Firebase 자원도 생성·배포하지 않음.
