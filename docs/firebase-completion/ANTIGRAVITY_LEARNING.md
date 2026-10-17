# Antigravity에 전달할 프롬프트 — 미전환 학습 기능의 Firestore 구현

당신은 생각쑥쑥의 온라인 전환을 맡은 구현 담당자다. 계획/문서만 만들지 말고 아래 허용 파일에 실제 코드를 작성하고 테스트하라. Codex가 게임 서버·공통 API/UI·최종 검토를 병행하고 다른 도구는 백업을 구현한다.

## 0. 작업 폴더와 공통 계약

정확한 저장소 루트:

```text
C:\Users\oswtv\Documents\Codex\2026-10-14\referenced-chatgpt-conversation-this-is-an-2\work\졸업 작품 임시.01
```

처음에 `docs/firebase-completion/INTEGRATION_CONTRACT.md`를 끝까지 읽어라. 폴더가 없거나 기준 파일이 다르면 임의의 복사본을 수정하지 말고 경로 오류를 보고하라. `.git`은 수정하지 않는다.

직접 변경 가능한 파일은 다음뿐이다.

```text
cloud/learning_extensions.py
cloud/learning_extensions_*.py (필요한 새 보조 모듈)
tests/test_firebase_learning_extensions*.py
docs/firebase-completion/ANTIGRAVITY_RESULT.md
```

`cloud/api_server.py`, 기존 cloud 서비스, `scripts/`, HTML/JS/CSS, 배포 설정, 의존성/lockfile, 다른 도구의 백업 코드는 읽기만 한다. 필요한 공통 수정은 결과에 제안 패치로 넘긴다.

## 1. 먼저 실제 계약을 조사할 파일

- `cloud/DEPLOYMENT_REPORT.md`: 이전 배포의 실제 제한. 이 문서의 완료 표기를 무작정 믿거나 고쳐서 통과시키지 않는다.
- `cloud/api_server.py`, `identity.py`, `account_setup.py`, `classroom_data.py`, `assessment_data.py`, `evaluation_materials.py`, `curriculum_data.py`, `teacher_tools.py`: 기존 서버 권한·데이터 구조·이미 구현된 API.
- `서버/essay_api.py`: 기존 GET/POST 라우팅 전체 계약.
- `서버/essay_foundation.py`: 공동 교사·교과별 권한·수업 입장·오프라인 키.
- `서버/essay_features.py`: 통계·비교·공통 피드백·보관·개인정보 요청·감사.
- `서버/essay_stage2.py`: 패키지·수업 템플릿·비계·AI 약속·성찰/게임 연계.
- `서버/essay_stage3.py`: 맞춤 지원·음성 피드백·동료 피드백의 공개/승인 계약.
- `학생용_프로그램/essay.js`, `essay-extra.js`, `essay-foundation.js`, `essay-stage2.js`, `essay-stage3.js`, `essay-stage4.js`: 화면이 실제 보내고 받는 필드.
- `tests/test_firebase_*.py`, `tests/test_essay_foundation.py`, `test_essay_extensions.py`, `test_essay_stage2.py`, `test_essay_stage3.py`: 기존 회귀의 보안/원자성 기준.

legacy 파일을 import해서 SQLite 원장을 클라우드에 띄우지 않는다. 순수한 정적 템플릿/검증 로직만 필요한 만큼 재사용하되 Docker 의존성도 결과에 명시한다.

## 2. 구현해야 할 범위

먼저 legacy의 GET/POST 목록과 현재 cloud 라우트를 대조해 누락 목록을 작성하라. 아래 목록은 최소 범위이며, 클라이언트 호출이 더 있으면 같은 허용 파일 안에서 함께 구현한다. 이미 구현된 기능은 복제하지 말고 기존 서비스를 호출한다. 동일 경로의 기존 권한을 약화하지 않는다.

### A. 수업·공동 운영

- `class-grants`, `class-grant-save`: 대표 교사만 설정, 활성 교사 이메일 매핑, 교과/actions/만료일, revision 충돌, 철회 즉시 반영. `classTeacherGrants`의 현재 authorize 형식과 호환되어야 한다.
- `lesson-preflight`, `lesson-open`, `lesson-close`: 담당 학급만, 수업 기간·대상 학생 검증. 고엔트로피 일회성 토큰의 해시만 저장한다. 기존 `IdentityService.lesson_login()`의 `lessons`/`lessonEntryTokens` 계약을 정확히 맞춘다. 공개 학생 목록에 토큰 원문을 재반환하지 않는다.
- `offline-key`: 학생 본인 계정별 안정적인 암호화 키를 보호된 서버 저장소에서 제공하되 다른 학생·교사에게 노출하지 않는다. 키를 원문 로그/감사에 넣지 않는다. HTTPS/동일 출처 검사는 부모 라우터가 추가한다. 저장 시 기존 암호화 도구를 재사용하고 교체/동시 첫 생성으로 기존 기기 보관본이 깨지지 않게 한다.
- 현재 `processing-permissions`/`processing-save`는 기존 평가 서비스에 있으므로 결과에 연결 호환성만 점검한다.

### B. 운영·비교·분석

- `memberships`, `archived-classes`, `class-archive`, `audit`, `library-archive`.
- 학급 보관은 자료 삭제가 아니다. 학생 입장·진행 수업·공동 권한 경계가 즉시 닫히고 복원 시 답안/버전이 유지되어야 한다.
- `privacy-request`, `privacy-requests`, `privacy-review`: 본인 소속 학급 요청만 접수; 처리 교사는 해당 대표 교사; 타 학생/교사 열람 금지. 요청 승인과 자료 영구 삭제는 별개다. 자유 텍스트 제한과 상태 전이·감사를 구현한다.
- `compare`: 허용된 과제의 본인 또는 교사 권한 대상만, 학생에게 공개되지 않은 평가/메모를 반환하지 않는다.
- `common-feedback`: request_id 멱등성, 재사용 내용 불일치 409, 제출된 현재 버전만, 기존 항목 점수 보존, 비공개 채점 초안, 명시적 publish와 분리. 여러 학생 중 일부만 반영되면 실패 원인을 정확히 드러내며 기존 원자성 기준을 지킨다.
- `statistics`: 기간 검증, 해당 학급·교과 분석 권한, 동일 문제 버전/평가 방식/루브릭별 집계, 학생별 최신 확정본을 집계 표본으로 사용. 미평가 0점 처리·혼합 평균·임의 진단 금지. 실제 화면 계약과 맞춘다.

### C. 학습 확장

- `package-export`, `package-preview`, `package-import`: 개인정보 없는 문항/루브릭/검수 정보만, 소유권 검증, hash와 재검수 강제, 악성 필드/과대 패키지 차단. 임의 코드/ZIP 실행 금지. 가져오기 후 기존 배포 스냅샷을 변경하지 않는다.
- `scaffold-view`, `lesson-templates`, `lesson-template-detail`, `lesson-template-clone`, `game-reflection-assign`.
- legacy의 `rubric-templates`, `reflections-summary`, `learning-analysis`, `remedial-assign`, `game-event`, `ai-promise`, `ai-promise-save`, `ai-promise-ack`도 현재 cloud 라우트에 없으면 구현한다.
- 템플릿은 기존 실제 내용·차시·출처/진단 한계를 보존하고 가짜 템플릿/빈 목록으로 대체하지 않는다. 새 과제는 기존 `AssessmentDataService`를 통해 생성한다. 학습 분석을 의학적/임상적 진단으로 표현하지 않는다.

### D. 학생 지원·동료 피드백

- `support-profile`, `support-profile-save`: 활성 학급+학생 쌍으로 제한, 의학적/임상 진단명 차단, 교수학습 지원 설정만. 개인 연장 기한은 결과 문서에 기존 답안 제출 경로 연결 필요성을 명시한다. 저장만 하고 실제 제출 제한에 연결된 것처럼 주장하지 않는다.
- `voice-feedback`, `voice-feedback-save`: 기존 비공개 미디어/다운로드 권한 재사용, 대체 텍스트 필수, 교사 채점·별도 결과 공개 전에는 학생에게 비노출.
- `peer-pairs-assign`, `peer-review-task`, `peer-review-submit`, `peer-reviews-teacher`, `peer-review-moderate`, `peer-reviews-received`, `peer-review-report`: 동일 학급의 제출된 답안만, 허용/동의 기록 확인, 서버에서 배정한 상대, 학생이 대상/역할을 위조할 수 없음. 학생 공개는 교사 승인 후, 익명 표시 및 신고/철회 후 비공개를 유지한다. 작성자의 재제출/배정 교체/동의 철회도 고려한다.

## 3. 구현 인터페이스와 보안

공통 계약의 `LearningExtensionsService` 생성자/`read`/`write` 및 `READ_ACTIONS`, `WRITE_ACTIONS`, `COLLECTIONS`를 제공한다. query는 `parse_qs`의 list 값이다. actor ID와 Firestore의 활성 신원·권한을 재검사한다. 개인 학생 식별자가 같아도 학급 경계를 항상 같이 검사한다.

부모 라우터의 Origin·유효 세션·학교 최초 설정 가드를 사용할 예정이지만, 서비스 단독 호출에서도 교사/학생/교과 권한이 강제되어야 한다. 세션 쿠키를 직접 만들지 않는다. 감사/권한 검증을 실패 시 성공 반환으로 우회하지 않는다. 모든 새 컬렉션의 키, scope 필드, revision, 날짜 형식을 문서화한다.

## 4. 테스트

추가 오프라인 테스트는 실제 네트워크 없이 실행하라. 통합 테스트는 `demo-think-grow`의 Auth/Firestore/Storage Emulator만 허용하며 환경이 없으면 skip을 정직하게 기록한다. 공통 Emulator 실행기는 수정하거나 실행하지 않는다(Codex가 통합 실행).

최소 시나리오:

1. 교사 A/교사 B/서로 다른 학급/학생 A/B의 위조·권한 상승·교과 범위 위반이 거부된다.
2. 공동 권한/학교 확인 철회, 학급 보관 뒤 다음 요청이 즉시 차단된다.
3. 수업 토큰의 만료·재사용·종료 후 입장이 거부된다.
4. 개인정보 요청은 본인/대표 교사에게만 보이며 승인만으로 자료가 삭제되지 않는다.
5. 비교/통계가 비공개 결과를 학생에게 누출하지 않고 최신 확정본/동일 루브릭만 집계한다.
6. 공통 피드백의 재시도·충돌·학생 재제출 경쟁·커밋 실패에서 공개/원자성이 보존된다.
7. 패키지 변조·다른 교사 문제·불완전 검수·과대 입력은 실패하고 문항/과제 원본을 변경하지 않는다.
8. 지원 프로필·음성 피드백·동료 피드백의 본인/학급/동의/교사 승인/신고 경계가 검사된다.
9. 오프라인 키 동시 생성/재조회가 동일 키를 유지하고 평문을 영속 문서·로그에 남기지 않는다.
10. fixture만 삭제하고 read-back으로 정리 여부를 확인한다.

추가 테스트 명령 예:

```powershell
python -B -m unittest discover -s tests -p "test_firebase_learning_extensions*.py" -v
```

## 5. 인계

`docs/firebase-completion/ANTIGRAVITY_RESULT.md`에 실제 구현 파일/엔드포인트별 계약/테스트 수/미실행/새 컬렉션·필요 인덱스/부모 API 연결표/기존 서비스에 필요한 수정 제안을 기록하라. 기존 core API와 이름이 겹치는 기능은 정확히 구분한다.

Git 커밋·push·PR·배포·실제 프로젝트 시험은 하지 말라. 다른 담당 코드나 사용자 자료를 정리하지 말라. TODO·항상 성공·빈 결과로 구현 완료를 표시하지 말라. 끝나면 사용자에게 결과 문서 경로와 Codex에 전달해야 할 미완료 사항을 알려라.
