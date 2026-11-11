# 생각쑥쑥 기능 보존형 구조 안정화 설계

작성일: 2026-11-09 KST. 조사 기준: 현재 작업 트리, HEAD `dcb1cbc7`.
상태: **설계·정적 조사·선별 회귀 확인 완료. 제품 소스 수정과 정리 삭제는 하지 않음.**
개정: 2026-11-09 11:49 KST 재확인 자료 기준. 사용자 제공 공유 채팅을 비교해 CI 복구·병합 게이트·릴리스 정책·기능별 컨텍스트 명세를 보강했다. 선별 검사 통과와 전체 CI 실패를 구분하며, **구조 변경 착수 전에 W0를 먼저 완료**한다.

## 1. 결정 요약

현재 프로그램은 이미 도메인별 API, 서비스 컨테이너, 평가 보조 모듈, 게임 레지스트리를 갖추고 있다. 이 구조를 유지하고, 변경이 집중되는 내부 책임을 점진적으로 분리하는 것이 적합하다. 목표는 **기존 배포 단위를 유지하면서 기능별 수정 범위를 제한하는 구조**다.

우선순위는 다음과 같다.

1. 현재 실패 중인 브라우저 CI를 복구하고, 기능·지원 환경·회귀 검사·배포 포함 파일을 연결한 보존 기준과 병합·릴리스 정책을 확정한다.
2. 로컬·온라인에 그대로 복제된 문항 규칙의 편집 원본을 하나로 만든다.
3. 교사·학생이 함께 사용하는 `essay.js`의 화면 구성, 통신, 상태, 기능 코드를 단계적으로 분리한다.
4. `LearningExtensionsService`의 기존 진입 계약을 유지하면서 기능별 구현을 위임한다.
5. 생성물·호환 코드·미사용 후보의 소유권을 정리하고, 재발 방지 검사를 붙인다.

현재 단계에서 마이크로서비스 전환, 전면 프레임워크 교체, DB 통합, 일괄 폴더 이동은 선택하지 않는다. 신규 런타임 의존성도 제안하지 않는다. 성능 최적화는 계측 결과가 있을 때 별도 작업으로 진행한다.

버그 발생률 증가의 원인을 통계적으로 입증한 조사는 아니다. 아래는 현재 소스에서 확인한 결합·중복·변경 집중도에 근거한 안정화 설계다. 실제 결함률과 토큰 절감률은 기준선을 수집한 뒤 비교해야 한다.

## 2. 조사 범위와 해석 한계

- 루트 `README.md`, `AGENTS.md`, `docs/architecture.md`, 기존 게임 모듈화 설계와 정리 기록을 확인했다.
- graphify를 먼저 조회하고, 반환한 경로와 그 파일이 가리키는 구현·테스트·빌드 설정을 확인했다. 그래프의 `built_at_commit`은 `2fd57fd185caa90af3d12db5071278feb6d098c0`이므로 수치와 주요 판단은 현재 파일에서 다시 확인했다. wiki index는 없었다.
- 그래프에 등재된 `cloud/`, `서버/`의 현재 Python 157개 파일을 AST로 비교했다. 20줄 이상 함수에서 파일 간 동일 AST 그룹 14개를 찾았다. 이는 전체 저장소의 중복률이나 모든 미사용 코드 목록이 아니다.
- 최근 80개 커밋의 파일 변경 횟수를 조사했다. 커밋 횟수는 코드 품질이나 결함 개수와 같지 않다.
- 제품 DB, 학생·교사 기록, 백업, 인증서·키, 운영 배포 상태를 조사 대상으로 열지 않았다. 기존 시험이 만든 합성 임시 자료만 사용했다.
- 전체 Python 시험, 실제 브라우저·35대 기기 시험, 에뮬레이터, Docker 빌드, 운영 배포 검증은 이번에 실행하지 않았다.
- 공유 채팅 검토 후 GitHub의 현재 main·Actions job/로그·브랜치 보호 응답을 읽기 전용으로 추가 확인했다. 원격 CI 결과는 로컬에서 직접 수행한 시험과 구분해 12절에 기록했다.
- 기존 작업 트리 변경은 보존했다. graphify query/reflect는 조회 캐시·회고 산출물을 갱신할 수 있다. 소스를 수정하지 않았으므로 graphify 전체 업데이트는 하지 않았다.

## 3. 현재 구조에서 유지할 부분

```mermaid
flowchart TB
    UI[교사·학생 공통 화면과 역할별 기능] --> LOCAL[로컬 HTTP/API]
    UI --> CLOUD[온라인 HTTP/API]
    LOCAL --> LS[로컬 도메인 서비스]
    CLOUD --> CS[CloudServices와 온라인 도메인 서비스]
    LS --> SQLITE[(로컬 SQLite)]
    CS --> FIRE[(Firestore / Storage)]
    LS --> RULES[공유 가능한 문항·계산 규칙]
    CS --> RULES
    LOCAL --> LG[로컬 게임 gateway / runtime]
    CLOUD --> CG[온라인 게임 gateway / runtime]
    APPS[B21·B22 독립 앱] --> SSO[기존 앱 진입·SSO 계약]
```

그림의 공유 규칙은 목표 구조다. SQLite와 Firestore의 권한·트랜잭션·저장 구현은 계속 분리한다. 기존 이관 기능도 별도 명시적 흐름으로 보존한다.

| 영역 | 재사용할 현재 경계 | 보존할 핵심 동작 |
|---|---|---|
| 실행·설치 | `launch.py`, `서버/start_server.py` | 기존 실행 명령·주소·설정 경로·패키지 구성 |
| 인증·계정 | 로컬 평가 인증, `cloud/identity.py`, account setup 및 학교·보호자 서비스 | 세션·역할·교사/학급 범위·가입 및 회수 정책 |
| 평가 | `essay_api.py`, `EssayService`, `assessment_routes.py`, `AssessmentDataService` | 배포 스냅샷, 자동저장·제출, 비공개 채점, 별도 공개, 재제출 |
| 학습 확장 | `learning_routes.py`, `LearningExtensionsService`, 이미 분리된 각 서비스 | 기존 action 이름·요청·결과·오류·학급 인가 |
| 미디어·AI·성장·보존 | `evaluation_*` 및 대응 로컬 모듈 | 동의, 정답·개인정보 비공개, 파일 검증, 보존 삭제의 백업·저널·트랜잭션 |
| 탐구·협업 | 로컬/온라인 inquiry, jigsaw 모듈 | 입장·역할·협업·업로드 계약 |
| 학급 도구 | 과제·알림·출석·포인트·좌석·정서·전시·집중모드 등의 기존 서비스 | 기능별 대상과 권한, 기록·알림의 기존 의미 |
| 게임·마켓·변환 | registry/installer/runtime/gateway, game/marketplace/class materials 서비스 | 기존 게임, 격리, 서명·해시, 실행·종료·복구, 게시·설치 경계 |
| 오프라인·이관·백업 | 기존 offline 및 migration/backup 경계 | 기기 보관본, 충돌 확인, 복구, 수동 이관, 실패 후 재시도 |
| 독립 앱 | `apps/`, 앱 카탈로그와 SSO 계약 | 앱별 출처·배포·서버 인가 |

이 표는 보존 영역 목록이다. 모든 기능이 모든 환경에서 제공된다는 뜻은 아니다. 온라인·로컬·오프라인별 지원/제한은 각각 고정한다.

## 4. 확인된 주요 개선 지점

| 우선도 | 현재 근거 | 유지보수 위험 | 설계 결정 |
|---|---|---|---|
| 최우선 | 현재 HEAD의 GitHub Actions 실행 `42550814735`가 35 browsers 단계에서 실패. 이후 주요 브라우저 검사와 패키지 생성이 skip됨 | 선별 시험만으로는 전체 동작 보존 기준선을 확정할 수 없음 | W0-a에서 실제 결함/구형 시나리오/환경 문제를 구분하고 전체 필수 검사를 복구 |
| 최우선 | GitHub main 응답의 `protected:false`, 필수 검사 enforcement off. ruleset 조회에는 요금제 제한 응답 | CI 실패 상태를 기술적으로 병합 차단한다고 볼 수 없음 | W0-c에서 적용 가능한 보호 방식과 임시 병합 절차를 확정 |
| 높음 | `학생용_프로그램/essay.js` 5,571줄. 최근 80커밋 중 17번 변경. 두 역할의 HTML이 각 `essay-app.js`를 사용하고 양쪽 번들러가 이 파일을 포함 | 화면 수정이 역할·환경·저장 흐름까지 영향을 줄 수 있음 | 화면 shell, 통신, 상태, 기능별 controller를 순차 분리 |
| 높음 | `cloud/learning_extensions.py` 7,163줄, 클래스 메서드 171개, READ_ACTIONS 60개·WRITE_ACTIONS 90개 | 새 기능과 기존 기능의 수정 지점이 한곳에 모임 | 기존 facade 뒤에 기능별 서비스 구성. 기존 분리 서비스를 다시 만들지 않음 |
| 높음 | `cloud/question_types.py` 834줄 / `서버/essay_questions.py` 840줄. 모듈 docstring 제외 전체 AST 동일, 함수 9개 | 한쪽만 고치면 채점·정답 비공개 규칙이 달라질 수 있음 | 단일 원본 + 기존 import 경로 호환 |
| 높음 | `cloud/site/cloud-learning-ui.js:29,38,46`이 `el`, `notice`, `api`를 재할당. 1156·1247·1253 부근에서 기존 화면 함수를 감쌈 | 실행 순서에 따라 동작이 달라지고, UI 문구에 정책 보정이 섞임 | 명시적 환경 어댑터·뷰 등록 계약으로 교체 |
| 중간~높음 | `scripts/firebase_prepare.py:92`의 문자열 치환과 `서버/start_server.py:239`의 별도 번들 목록 | 화면 문구·공백 변경이 온라인 빌드와 결합. 목록이 서로 어긋날 수 있음 | 역할별 파일 manifest와 환경 설정을 명시. classic script 실행 의미 보존 |
| 중간 | `서버/essay_service.py:1340`의 EssayService가 14개 기반 클래스를 조합 | 메서드 실제 소유자·호출 순서를 찾기 어려움 | 먼저 소유권·override 목록을 문서화. MRO 일괄 변경 금지 |
| 중간 | 추적되는 `tests/test_*.js` 34개 중 두 workflow 본문에 직접 언급된 것은 8개 | 시험을 추가해도 CI 실행 연결이 빠질 여지가 있음 | 간접 실행·환경 전제까지 포함한 시험 목록과 실행 그룹 관리 |
| 중간 | 소스 포함 조건이 `SOURCE_FILES`, `.dockerignore`, Docker COPY, Hosting 산출·로컬 패키징에 나뉨 | 로컬에서는 되지만 배포본에 새 모듈이 빠지는 문제 | 새 모듈마다 배포 경로 점검. 허용 목록 방식을 유지 |
| 낮음 | `scripts/firebase_prepare.py:42`의 `web_files`는 `rglob("*")`로 순회한 뒤 node_modules 등 제외 경로를 걸러냄 | 제외될 큰 디렉터리까지 탐색하는 비용 | 빌드 파일 목록·심볼릭 링크 거부 계약을 고정한 후 제외 디렉터리 탐색 생략 검토 |

CI 8/34는 정적 문자열 비교다. 나머지 26개가 전부 미실행이라고 단정하지 않는다. 중간 runner가 호출하는 경우를 W0에서 확인한다.

기존 `api_server.py`는 현재 623줄이며 이미 라우트가 분리돼 있다. 이를 다시 해체하는 것보다 위 지점을 먼저 다루는 편이 효과적이다. `game_service.py` 3,618줄, `backup_service.py` 2,679줄, `assessment_data.py` 1,939줄도 크지만 권한·수명주기·원자성의 경계가 있으므로 줄 수만으로 우선 분리하지 않는다.

## 5. 목표 모듈 경계

### 5.1 서버: 기존 공개 진입점을 보존

목표 호출 방향:

`기존 HTTP route → 기존 공개 service/facade → 기능별 내부 구현 → 해당 환경의 저장·외부 연동`

- `read(actor, action, query)`, `write(actor, action, payload)`와 기존 개별 공개 메서드를 유지한다.
- 역할·학급 소유권 검사, 읽기 결과 마스킹, 감사 기록은 해당 업무 연산과 함께 유지한다.
- 파일 추출을 이유로 새로운 Firestore/SQLite 연결이나 트랜잭션을 만들지 않는다. 한 업무를 여러 commit으로 쪼개지 않는다.
- 공통 객체를 통째로 넘겨 모든 private 메서드에 접근하게 하는 새 구조는 피한다. 필요한 조회·인가·쓰기 작업을 좁은 명시적 의존성으로 전달한다.
- 기존 `CloudServices._get`의 지연 생성·동시 요청 안전성을 유지한다. 기존 provider 참조와 실제 서비스 인스턴스의 차이도 보존한다.
- 기존 서비스의 초기화 시점·캐시·복구 부작용을 계약에 포함한다. 예를 들어 `evaluation_materials()`의 보존 삭제 재시도는 기존 시험에서 매 접근 실행으로 고정돼 있다.

`LearningExtensionsService` 분리 후보는 아래 순서다. 파일명은 설계 예시이며 구현 시 충돌을 확인한다.

| 내부 묶음 | 포함 책임 | 분리 순서와 조건 |
|---|---|---|
| `learning_analysis.py` | 응답 정규화·선택형 요약·통계 계산 | 순수 계산부터. 읽기 인가와 학생별 필터는 기존 경계에 유지 |
| `learning_content.py` | 문제 공유·패키지·루브릭 관련 업무 | 패키지 순수 변환 먼저, 소유권·마켓 접근·저장 작업은 뒤에 |
| `learning_lesson_flow.py` | 수업 템플릿·흐름·과정 운영 | 실행/재개·게임/탐구 연결·실패 후 상태 계약을 확인한 뒤 |
| `learning_support.py` | 도움 요청·성찰·지원 프로필 | 교사/학생 읽기 범위와 상태 전이를 먼저 고정 |
| 수업 권한·종료·보존 관련 영역 | grants·수업 종료·개인정보 요청 | 초기 분리에서 제외. 백업·권한·원자성 검토 후 별도 작업 |

이미 있는 points/seating/wellbeing/adaptive/tutoring/interactive/showcase/focus service와 peer review/migration mixin은 재작성하지 않는다. 처음에는 새 mixin을 계속 추가하지 않고 기존 facade가 내부 구현을 명시적으로 호출하게 한다.

### 5.2 화면: 기능별 파일을 읽으면 이해되는 구조

초기에 React/TypeScript/ES modules 전환을 섞지 않는다. 현재 classic script 로딩을 유지하면서 명시적 namespace와 의존성 전달을 도입한다.

```text
학생용_프로그램/essay/                 # 제안 경로
  app-context.js                    # 세션·선택 학급·탐색 상태와 변경 함수
  api-client.js                     # 기존 HTTP·오류·재인증 계약
  view-registry.js                  # 화면 ID → mount/unmount 등록
  shell-navigation.js              # 내비게이션·페이지 전환
  features/
    problem-editor.js
    student-answer.js
    teacher-grading.js
    portfolio.js
cloud/site/
  cloud-essay-adapter.js            # 온라인 필드 변환·환경 차이
```

처음에는 한 기능만 이 구조로 옮기고 `essay.js`의 기존 함수가 위임한다. 파일 수를 늘리는 것 자체를 목표로 삼지 않는다.

제안하는 기능 계약은 `mount(parent, context)`가 정리 함수를 반환하는 방식이다. context에는 그 기능에 필요한 상태 조회·API·탐색·알림만 전달한다. 기능이 다른 기능의 전역 함수나 DOM을 덮어쓰지 않게 한다.

특히 다음 상태를 함께 설계한다.

- 화면 이동 시 타이머·이벤트·녹음·Canvas·미완료 요청을 정리한다.
- 늦게 도착한 이전 학급/과제 응답이 새 화면을 덮어쓰지 않게 요청 세대를 확인한다.
- 저장 중 이동, 재인증, 오프라인 초안, revision 충돌을 유지한다. 서버의 제출·채점 권한을 화면이 대신 판단하지 않는다.
- 클라우드와 로컬의 데이터 필드 차이는 어댑터가 처리하고, 화면의 문구 문자열을 가로채 정책을 바꾸지 않는다.
- 명시적 view 등록에는 중복 ID 검사와 등록 순서가 있다. 범용 plugin/event framework를 새로 만들지는 않는다.

첫 추출은 **내비게이션 shell**이 적합하다. 자동저장·제출·채점은 민감도가 높아 별도 후속 단계로 둔다. 내비게이션에도 beforeNavigate·cleanup 계약이 있으므로 기존 동작 검사를 먼저 고정한다.

### 5.3 공유 규칙: 저장소를 공유하지 않고 계산을 공유

`shared/assessment_rules.py` 같은 데이터 접근 없는 공통 모듈을 두고, 기존 `cloud/question_types.py`와 `서버/essay_questions.py`는 같은 이름을 다시 노출하는 호환 경로로 유지하는 안을 권고한다.

- 함수 시그니처, 오류 클래스, 상수, 정규화, 반환 구조, 정답 마스킹, 매칭용 ID 변환의 의미를 유지한다.
- 난수·비밀값·시간 의존은 합성 고정 입력으로 양쪽 결과를 대조한다. 값 자체를 보고서에 기록하지 않는다.
- 기존 모듈을 직접 monkeypatch하는 시험이나 호출자가 있다면 호환 여부도 확인한다.
- 공통 모듈은 cloud/로컬 service를 역으로 import하지 않는다.
- 현재 Dockerfile은 `cloud/` 등을 명시적으로 COPY한다. 새 `shared/`를 만들면 `SOURCE_FILES`, `.dockerignore`, Docker COPY, 로컬 release 포함 조건을 함께 갱신해야 한다. 단순 파일 이동만으로 완료되지 않는다.
- 아직 통합하지 못한 다른 유사 코드는 계약이 맞을 때까지 유지한다. 공유 모듈을 이유로 환경별 저장·권한 구현을 합치지 않는다.

## 6. 중복·불필요 코드 조사 결과

### 6.1 실제 중복 또는 단일 원본화 후보

| 대상 | 확인 근거 | 처리 제안 |
|---|---|---|
| 문항 규칙 | 두 파일의 모듈 설명 제외 AST 전체 동일. 검증 279줄·자동 채점 240줄 등 9개 함수 | 최우선 단일 원본화. 기존 import 호환 유지 |
| 응답 집계 규칙 | `learning_extensions.py:2312,2372,2395`와 `essay_features.py:1255,1315,1338`의 `choice_options`, `choice_selection`, `response_snapshot` AST 동일 | 문항 규칙 후속. 주변 private helper와 입력 모델까지 확인 후 추출 |
| 프로세스 계측 | `game_module.py:20`, `game_runtime.py:154`의 `process_metrics` 39줄 AST 동일 | game_module의 사용 상태 확정 후 하나의 원본을 import. 기존 patch 경로 유지 |
| AI 문항 정규화 | `cloud/ai_authoring.py:79`, `서버/essay_ai_authoring.py:88`의 `_normalize_authoring_item` 28줄 동일 | 같은 검증·오류 계약인지 확인 후 공유 가능 |
| JPEG 크기 읽기 | `cloud/evaluation_media.py:17`, `서버/essay_stage3.py:45` 20줄 동일 | 파일 보안·MIME·크기 상한은 별도 보존. 작은 중복이므로 우선도 낮음 |
| 명부 helper | `cloud/class_point_store.py:126`, `cloud/seating_chart.py:209`의 `_roster` 24줄 동일 | 저장·인가 문맥 검토 전 단순 공통화 보류 |
| EduRunner 브라우저 game.js | `public/js/game.js`와 `frontend_build/js/game.js`의 SHA-256 일치, 각각 1,722줄 | 생성·복사 관계를 명시하고 원본 한곳만 편집. 현재 배포가 두 경로를 선택하므로 즉시 삭제 금지 |
| 공통 평가 번들 목록 | local `serve_essay_bundle`과 cloud `essay_bundle`가 같은 공통 목록을 별도 소유 | 명시적 공통 목록 + 환경별 추가 목록으로 관리. 출력 순서와 역할별 차이를 시험 |

EduRunner의 확인된 game.js SHA-256: `511B4DE29F2C1C860C211FE1BEA54AF441D15978ECCFC893DD1ECB59F802A0F2`.

### 6.2 이름은 비슷하지만 자동 통합하면 안 되는 것

- `cloud/learning_common.py:21`의 `iso`는 datetime만 처리한다. `cloud/evaluation_common.py:13`의 `_iso`는 `isoformat` 속성이 있는 객체를 처리한다. 동작이 같지 않다.
- 두 text helper도 기본 limit 인자가 다르다. 검증기의 이름이나 짧은 모양만 보고 통합하지 않는다.
- 로컬 SQLite와 온라인 Firestore의 서비스는 의도된 분리다. 같은 사용자 기능이라도 원자성·인가·실패 조건이 다르다.
- 게임 source_games, installed_modules, Hosting 파일, frontend_build는 서로 다른 생명주기를 가진다. 파일 중복과 불필요한 수작업 중복을 구분한다.
- `essay-stage2/3/4`, `essay_features`는 오래된 이름이지만 현재 조합·번들에 사용된다. 이름이 과거형이라는 이유로 삭제하지 않는다.
- 기존 URL 별칭, re-export, fallback은 외부 사용자·이전 설치판과의 호환 계약일 수 있다.

### 6.3 미사용 가능성이 있으나 삭제 확정 전인 것

`서버/game_module.py`의 `StaticGameModule`·`ProcessGameModule`은 확인한 Python 범위에서 정의 파일과 `tests/test_game_module_runtime.py`의 참조만 발견됐다. 현재 실제 runtime 연결이 없는 추상화일 가능성이 있다. **전 저장소의 동적 import, 외부 사용, 패키징·확장 계약까지 입증한 결과는 아니므로 삭제 확정은 아니다.**

또한 `StaticGameModule.health():108`은 엔트리 파일이 없어도 healthy 객체를 반환한다. 그 결과 현재 `status()`의 missing_entry 분기에 도달할 수 없다. 이 클래스의 실제 사용 여부를 먼저 판정하고, 사용한다면 누락 파일 사례를 계약에 추가해야 한다. 현재 운영 장애가 이 코드에서 발생했다고 단정하지 않는다.

제거 후보의 완료 조건은 다음 네 가지가 모두 충족되는 것이다.

1. import·동적 등록·DOM/script·SW cache·manifest·CLI·패키징 경로에서 사용되지 않는다.
2. 기존 URL·설치본·데이터 포맷·외부 확장 호환에 필요하지 않다.
3. 복구 가능한 커밋/보관 근거와 제거할 정확한 파일 목록이 있다.
4. 제거 후 관련 실행·패키징·회귀 검사에서 같은 기능이 유지된다.

`서버/FILE_CLEANUP.md`에는 2026-10-14의 기존 정리와 복구 기록이 있다. 이를 재활용한다. `.mece` 보고서·운영 기록은 중복 소스와 구분하고, `experiments/eduworld-3d-prototype`는 현재 배포 파일 선택과 Docker COPY에 사용되므로 실험 폴더라는 이유로 제거하지 않는다. DB·백업·키·인증서·학생 미디어는 정리 대상에서 제외한다.

## 7. 실행 순서와 완료 조건

각 행은 여러 작은 PR로 나눌 수 있다. 소스 변경은 설계 승인 후 진행한다. 한 PR에는 동작 변경과 구조 변경을 섞지 않는 것을 기본으로 한다. 결함이 확인되면 먼저 별도 재현·수정 작업으로 분리한다.

| 단계 | 작업 범위 | 완료 조건 | 되돌리기 |
|---|---|---|---|
| W0-a CI 복구 | `run_browser_35.js:112` 실패의 재현·분류, 최소 결함 수정 또는 현재 사용자 경로에 맞는 시나리오 수정 | 대상 커밋에서 필수 전체 CI 성공. 후속 브라우저·패키지 단계의 skip도 해소. 이전 성공 기준점·산출물 근거 기록 | 최소 수정만 되돌림. 리팩터링과 분리 |
| W0-b 기능 기준선 | 기능×역할×환경 표, API/오류/상태 전이 계약, 실행 검사 목록, 원본·산출물 지도 | 모든 보존 영역에 대표 흐름·담당 경계·실행 조건이 있음. 소스 SHA와 검증 산출물이 연결됨 | 문서·시험 설정만 되돌림 |
| W0-c 병합·릴리스 기준 | main 필수 검사 적용 가능성, 임시 병합 절차, 4.1 artifact/Release 정책 명시 | 기술적 강제와 운영 규칙을 구분. 현재 버전·문서·게시 조건 일치. 공개 범위 확대 없이 적용 방식 확정 | 설정 적용 전 값을 기록. 이번에는 계획만 변경 |
| W1 규칙 중복 | question_types 두 호환 모듈 + 공유 규칙 + 패키징 | 양쪽 동일 입력 결과·오류·정답 비공개 일치. 로컬/온라인 산출물에 공통 모듈 포함 | 기존 구현으로 코드 단위 복귀. DB 변경 없음 |
| W2 화면 경계 | 공통 파일 manifest, nav shell 추출, 한 화면 등록, cloud adapter 일부 | 로컬 교사/학생·온라인 교사/학생의 화면 이동·세션·API 동작 일치. 전역 덮어쓰기 증가 없음 | 해당 기능 위임을 기존 구현으로 복귀, 자산·SW 호환 함께 확인 |
| W3 학습 서비스 | 순수 분석→content→lesson flow 순, 한 묶음씩 | action과 직접 호출 계약 보존. 역할 거부·재시도·트랜잭션 검증 통과 | 각 내부 위임별로 코드 복귀 |
| W4 소유권 정리 | 게임 생성물, 작은 중복, game_module 사용 상태, 제거 후보 | 원본/생성물 관계 명시. 제거 근거 및 산출물·호환 검사 통과 | 파일 단위 복구. 운영 자료는 작업 범위 밖 |
| W5 지속 관리 | 도메인별 작업 카드, 의존 방향·등록·패키징 검사, 측정 | 새 기능이 기존 경계를 따라 들어오며 한 기능 수정에 읽어야 할 범위가 줄어듦 | 검증 정책을 단계적으로 조정 |

가장 먼저 착수할 구현 묶음은 **W0-a CI 복구 + W0-b 기능 기준선 + W0-c 병합·릴리스 기준 확정**이다. W0-a/b가 완료되고 W0-c의 적용 방식이 정해진 뒤 W1 문항 규칙 중복 제거에 들어간다. W0-b/c 문서 정리는 CI 복구와 독립적으로 진행할 수 있다. 요금제 제약으로 서버 측 보호를 적용할 수 없다면 그 한계를 명시한 임시 병합 절차를 채택할 수 있으며, 이를 기술적 강제와 동일하게 표현하지 않는다. 이어 W2 내비게이션을 진행한다.

W0-a에서 기준 커밋은 커밋 메시지에 '수정 완료'라고 적혀 있다는 이유로 선택하지 않는다. 실제 성공한 필수 CI run ID, 소스 SHA, 산출물 해시·보관 위치를 확인한다. 적절한 이전 성공본이 없으면 복구 후 처음 통과한 커밋을 기준으로 삼는다. 이 과정에서 운영 배포나 실제 DB 복원을 실행하지 않는다.

OpenCode/MECE로 실행할 때는 `.mece/WAVE.md`와 각 셀 지시를 확인하고, 승인된 셀만 `.mece/Run-Cell.ps1`로 실행한다. 공통 진입점·SOURCE_FILES·Dockerfile·같은 manifest를 여러 셀이 동시에 수정하지 않는다. 순수 규칙, 화면, 서비스 셀의 파일 범위를 분리하고, 공통 파일 통합은 별도 순차 셀에서 맡는다. Codex는 보고서와 실제 차이를 대조해 `.mece/SYNTHESIS.md`를 작성한다. 이번 조사에서는 웨이브나 OpenCode 실행을 시작하지 않았다.

## 8. 회귀 방어선

새 테스트를 무작정 늘리지 않고 분리 때문에 깨질 수 있는 실제 경계를 검사한다.

| 검사 층 | 고정할 동작 | 실행 시점 |
|---|---|---|
| 순수 규칙 | 문항 종류별 검증·채점·마스킹·ID 투영, 날짜/집계 | 해당 규칙 변경마다 |
| 서비스 계약 | 역할·학급 격리, 과제 스냅샷, 답안 버전·중복 요청, 채점 비공개·공개 | 해당 도메인 변경마다 |
| HTTP 계약 | 기존 경로·method·Origin·세션·오류 코드·응답 헤더 | route/adapter 변경마다 |
| 화면 흐름 | 로그인→과제→작성→저장/재인증→제출→교사 채점→공개→학생 확인 | 화면 경계 변경마다, 각 지원 환경 구분 |
| 장애 흐름 | 저장 응답 지연, 학급 전환, 중복 제출, 오프라인 재연결, 게임 종료/재접속 | 해당 lifecycle 변경마다 |
| 패키징 | allowlist·Docker import·역할별 번들·기존 URL·SW cache와 자산 | 새 파일·경로 변경마다 |
| 통합/현장 | 실제 emulator, HTTPS/WSS/SSE, 브라우저, 35대·학교 Wi-Fi | release 후보와 현장 승인 단계 |

기존 README/CI의 명령을 기본으로 쓴다. CI는 빠른 순수/정적 묶음, 도메인 묶음, 환경 의존 통합 묶음으로 구분하고 skip 원인과 요구 조건을 표시한다. 테스트 통과를 위해 권한 검증을 완화하거나 예상 오류 코드를 무조건 새 결과에 맞추지 않는다.

UI 회귀 복구에서는 Playwright의 `force:true`, DOM의 직접 click 호출, 타임아웃 증가만으로 사용자가 누를 수 없는 요소를 통과시키지 않는다. 현재 화면에서 사용자가 실제로 거치는 경로를 확인해, 제품 결함이면 화면을 고치고 시험이 구형 구조를 전제하면 경로와 locator를 갱신한다. 기존 메뉴의 키보드 접근·닫힘·inert 검증 목적은 현재 대응 화면에 보존한다. 타이밍 문제로 판명된 경우에도 임의 sleep보다 실제 준비 상태를 기다린다.

병합 후보는 해당 최종 SHA의 필수 검사 결과를 기준으로 판단한다. 관련 검사부터 실행해 빠르게 확인하되 필수 전체 CI를 대체하지 않는다. 필수 시나리오의 skip을 성공으로 합산하지 않고, 선택 통합 검사는 실행 전제와 제외 근거를 기록한다. 병합으로 SHA가 바뀌면 최종 main의 CI도 확인하며, 그 결과와 출처가 확인된 산출물만 배포 후보로 취급한다.

현재 문자열·소스 포함 여부 시험은 build wiring을 검증하는 데 유용하므로 유지한다. 이것만으로 실제 사용자 동작을 대체하지 않으며, 추출한 기능은 입출력·상태 전이 시험으로 보강한다. 공유 코드로 통합한 뒤에는 두 wrapper끼리 비교하는 시험만으로 과거 동작 보존을 입증할 수 없으므로, 전환 전 합성 fixture와 고정 기대 결과를 남긴다.

신규 모듈 포함 검사도 자기 자신에게서 기대 목록을 만들어 비교하지 않는다. 명시적 승인 범위와 import 가능한 실제 산출물, 민감 경로 제외를 함께 확인한다.

배포는 구조 변경의 자동 후속 작업이 아니다. 코드 검증을 통과한 변경 단위별로 기존 배포 절차를 적용한다. DB 스키마·컬렉션명·저장 경로를 유지하므로 기본 롤백은 코드/산출물 복귀다. 단, 이미 실행된 부작용과 오래 열린 브라우저의 자산 혼합은 코드 되돌리기만으로 없어지지 않으므로 요청 호환·캐시·복구 흐름을 함께 검토한다.

## 9. 토큰과 수정 범위를 줄이는 작업 방식

실제 절감은 파일을 작게 쪼개는 것보다 **어느 파일을 읽어야 하는지와 어떤 계약을 지켜야 하는지가 명확할 때** 발생한다.

제안 문서 구조:

```text
docs/maintenance/
  index.md                    # 기능 이름 → 담당 모듈/화면/시험
  modules/<domain>.md         # 짧은 작업 카드
  decisions/                 # 경계·호환에 영향을 준 결정만
```

도메인 작업 카드에는 목적, 현재 진입점, 공개 함수/action, 입력·출력·오류, 의존 방향, 데이터 소유권, 권한·트랜잭션 불변식, 관련 시험, 배포 포함 위치를 적는다. 한 카드가 다시 거대 설명서가 되지 않도록 요약과 정확한 경로를 유지한다.

공유안의 기능별 컨텍스트 패키지를 기존 작업 카드에 통합한다. 별도의 중복 문서 체계를 만들지 않고, Markdown 카드의 YAML front matter로 기계가 읽을 수 있는 항목을 둔다. 아래는 **현재 경로를 기준으로 한 명세 예시**이며 파일이나 자동 선택 도구를 새로 구현한 것은 아니다.

```yaml
feature_id: assessment-question-rules
reviewed_commit: dcb1cbc736580bb5de5738b5ab13362d6049a668
environments: [local, cloud]
entrypoints:
  local: 서버/essay_questions.py
  cloud: cloud/question_types.py
public_contracts:
  - validate_question_config
  - sanitize_question_for_student
  - auto_grade_answer
read_first:
  - 서버/essay_questions.py
  - cloud/question_types.py
  - tests/test_essay_question_types.py
related_checks:
  - tests/test_essay_question_types.py
  - tests/test_firebase_assessment_data.py
  - tests/test_firebase_build_source.py
invariants:
  - 학생 응답에 정답과 교사 전용 자료를 노출하지 않음
  - 기존 정규화·배점·오류·매칭 ID 계약을 보존함
constraints:
  - DB 스키마·인증·트랜잭션을 변경하지 않음
  - 새 공유 원본은 패키징 검증과 함께 등록함
source_ownership:
  current: 두 실행 환경의 편집 원본
  planned: 공유 원본 하나와 기존 경로의 호환 모듈
```

실제 카드는 검사별 실행 조건, 구체적인 변경 허용 파일, 관련 저장·외부 의존성, 원본/생성물/호환 파일 구분도 기록한다. `related_checks`는 모두 즉시 실행 가능한 검사라는 뜻이 아니다. 에뮬레이터·기기·브라우저가 필요한 검사는 해당 문서의 조건을 따라 실행한다. 현재 코드·그래프와 카드가 어긋나면 관련 경로를 다시 확인하고 카드의 검토 SHA를 갱신한다. 작업 범위를 넓힐 때는 이유와 영향받는 계약을 먼저 기록한다.

실제 작업 순서는 `작업 카드 → graphify query/path/explain → 해당 구현·계약·시험만 확인 → 작은 변경 → 관련 검사 → 코드 변경 후 graphify update . → 카드 갱신`으로 고정한다. stage 이름을 당장 모두 바꾸기보다 기능과 stage 파일의 매핑을 먼저 제공한다.

초기 원문 검색은 해당 기능의 경로로 제한한다. `.mece`는 현재 웨이브·셀 지시·보고서가 필요할 때, graphify는 query/path/explain으로 좁힌 결과부터, 과거 보고서는 현재 계약의 근거를 확인할 때 읽는다. `experiments` 전체를 무조건 검색하거나 영구 제외하지 않는다. 실제 런타임인 EduWorld와 빌드 허용 목록이 연결한 경로는 포함한다. 생성된 `essay-app.js`는 검증 대상으로 읽되 직접 편집하지 않고 원본을 수정해 다시 산출한다.

신규 기능의 일반적인 수정 범위 목표는 담당 UI, 해당 route/service, 관련 검사로 한정한다. 기존 기능 확장인데 공통 shell·여러 domain·배포 설정을 계속 함께 고쳐야 하면 경계를 다시 점검한다. 새 파일 등록처럼 필수인 변경은 억지로 숨기지 않는다.

측정할 지표:

- 작업별 읽은 파일 수·읽은 줄 수와 실제 입력 토큰, 수정한 제품 파일 수.
- 변경이 `essay.js`, `learning_extensions.py` 같은 허브에 다시 집중되는 비율.
- 모듈 간 역방향 import와 승인되지 않은 전역 재할당의 신규 발생 수.
- 실제 실행된 관련 회귀, 실패/skip 사유, 배포 후 재수정·롤백 수.
- 중복 구현 그룹 수와 수동으로 동시에 수정해야 하는 원본 수.

먼저 작업 3~5개의 기준선을 모으고 전환 후 유사 작업과 비교한다. 절감률을 현재 숫자 없이 보장하지 않는다. 초기 권고 목표는 신규 역방향 의존 0건, 승인 없는 새 전역 덮어쓰기 0건, 기능마다 원본·계약·시험 연결 누락 0건이다. 파일 줄 수는 검토 신호로만 쓴다.

## 10. 이번 실행한 검증

아래는 최초 설계 조사에서 직접 실행한 기존 검사다. 공유안 반영 단계에서는 시험을 다시 실행하거나 새 시험 코드를 작성하지 않았다. 추가 확인은 GitHub 읽기와 문서 일관성 점검이다. 선별 검사 통과와 12절의 전체 CI 실패는 범위가 다른 결과이며, 전체 안정화가 완료됐다는 뜻이 아니다.

| 명령/검사 | 이번 결과 |
|---|---|
| `python -B -m unittest discover -s tests -p test_cloud_service_container.py -v` | 3개 통과 |
| `python -B -m unittest discover -s tests -p test_write_route_dispatch.py -v` | 샌드박스 루프백 차단 후 허용된 환경에서 재실행, 9개 통과 |
| `python -B -m unittest discover -s tests -p test_essay_question_types.py -v` | 31개 통과 |
| README의 Node 9파일 묶음 | 121개 중 120개 통과, 소켓 제한으로 1개 skip |
| `node --test tests/test_game_security.js` | 허용된 환경에서 재실행, 14개 통과·skip 0. 위 skip 사례 포함 |
| `python -B -m unittest discover -s tests -p test_firebase_build_source.py -v` | 5개 통과, 197.386초. 실제 배포·Docker 빌드는 실행하지 않음 |

Node 9파일: `test_game_security.js`, `test_essay_browser.js`, `test_essay_offline.js`, `test_student_service_worker.js`, `test_picture_password_ui.js`, `test_firebase_cloud_ui.js`, `test_app_launcher.js`, `test_game_hub.js`, `test_game_gateway.js`.

중복 실행된 검사를 합산해 서로 다른 검사 수로 제시하지 않는다. 이 결과는 선별 검사 기준선이며 제품 전체의 무결함 또는 실제 운영 상태를 입증하지 않는다.

## 11. 설계 참고와 적용 판단

기존 공개 경계 뒤에서 구현을 조금씩 전환하는 방식은 [Martin Fowler의 Branch by Abstraction](https://martinfowler.com/bliki/BranchByAbstraction.html)을 참고했다. 이 저장소에서는 이미 있는 service와 route를 전환 경계로 활용하므로 대규모 새 프레임워크를 도입할 필요가 없다는 판단이다.

화면·상태/업무 규칙·통신의 책임 분리는 [Juntao Qiu의 UI 모듈화 사례](https://martinfowler.com/articles/modularizing-react-apps.html)를 참고했다. 글의 React 구현을 가져오는 것이 아니라 현재 vanilla JavaScript의 책임을 나누는 데 원칙만 적용한다. 외부 코드 복사나 새 패키지 채택은 없다.

익숙하지 않은 기능·라이브러리 도입이 실제 구현 범위에 들어오면 AGENTS.md에 따라 유사 GitHub 프로젝트의 최근 유지보수·이슈·라이선스·런타임 호환을 별도 비교한다. 이번 계획은 기존 구현과 도구의 재사용을 전제로 한다.

## 12. 공유 채팅 비교와 추가 반영

검토 대상: 사용자가 제공한 [구조 안정화 설계 공유 채팅](https://chatgpt.com/share/6af13421-1d68-83ee-aca2-afe9e6c68b67). 브라우저에서 본문 전체를 읽었다. 그 채팅은 `main b0c4f413` 기준이며, 아래 판단은 2026-11-09 11:49 KST에 확인한 현재 main `dcb1cbc7` 및 로컬 코드로 보완했다. 공유 채팅의 과거 사실이나 개선 제안을 현재 실행 지시로 취급하지 않는다.

### 12.1 새로 확인한 근거

| 항목 | 재확인 결과 | 해석 |
|---|---|---|
| 공유안이 인용한 CI | [run 42542928389](https://github.com/oswprogram10-tech/school-class-allinone-platform/actions/runs/42542928389), `b0c4f413`, 35 browsers 단계 failure | 공유안의 실패 지적 확인 |
| 현재 main CI | [run 42550814735](https://github.com/oswprogram10-tech/school-class-allinone-platform/actions/runs/42550814735), `dcb1cbc7`, 2026-11-09 11:25 KST 시작, 동일 단계 failure | 과거에만 있었던 문제가 아님 |
| 현재 실패 로그 | [job 128945755553](https://github.com/oswprogram10-tech/school-class-allinone-platform/actions/runs/42550814735/job/128945755553)의 `tests/run_browser_35.js:112:65`, 과제·평가 버튼 클릭 30초 timeout, `element is outside of the viewport` | 실패 증상 확정. UI 결함/구형 시험 경로/환경의 구체적인 원인은 아직 미확정 |
| 후속 검증 | foundation·curriculum·game hub·game stack 브라우저 단계와 패키지 생성·보관 단계 skipped | 앞 단계 성공만으로 최종 회귀·배포 패키지 검증 성공이라고 할 수 없음 |
| main 보호 | [branch API](https://api.github.com/repos/oswprogram10-tech/school-class-allinone-platform/branches/main)의 `protected:false`, required status checks enforcement off | 필수 CI를 서버에서 강제하는 상태로 확인되지 않음 |
| ruleset 적용 전제 | [rulesets API](https://api.github.com/repos/oswprogram10-tech/school-class-allinone-platform/rulesets?includes_parents=true)가 403과 GitHub Pro 또는 공개 저장소 전환 필요 메시지 반환 | 규칙 목록을 읽지 못함. 현재 비공개·요금제 조건을 먼저 확인해야 하며 저장소 공개 전환을 해결책으로 채택하지 않음 |
| 릴리스 조건 | `version.json`은 4.1, `.github/workflows/essay-regression.yml:88`의 자동 Release 게시 조건은 2.0/3.0/3.1. README는 4.1 Actions artifact 수령을 안내 | 4.1 자동 게시 미실행은 확인됨. 자동 게시가 요구사항인지 artifact 제공이 의도인지 정책부터 확정 |

현재 실행의 Release job skipped는 앞 regression 실패의 영향도 받는다. 이를 버전 조건 하나 때문이라고 단정하지 않는다. 다만 regression이 통과해도 현재 조건으로는 4.1 자동 게시가 선택되지 않는다는 정적 판단은 유효하다.

### 12.2 제안별 채택 판단

| 공유안 제안 | 판단 | 반영 위치 |
|---|---|---|
| 기존 구조를 유지하는 모듈형 모놀리스·호환 facade | 기존 설계와 일치, 유지 | 3·5절 |
| 최신 CI 복구를 모듈화보다 선행 | 추가 채택, W0 진입 기준 강화 | 1·4·7·8절 |
| main 보호·필수 검사 | 조건부 채택. 요금제·권한·적용 가능성을 확인하고 강제 여부를 구별 | W0-c, 아래 운영 방안 |
| 버전과 릴리스 조건 정합성 | 추가 채택. 4.1 자동 게시를 바로 켜는 것으로 해석하지 않음 | W0-c, 아래 릴리스 방안 |
| 기능별 컨텍스트 패키지 | 기존 카드에 기계 판독 항목·검토 SHA·범위 규칙 추가 | 9절 |
| 실험·과거 기록의 초기 탐색 범위 제한 | 추가 채택. 실제 런타임·현재 작업 지시 예외 유지 | 9절 |
| 생성 bundle 직접 수정 금지 | 기존 원본/생성물 원칙을 평가 bundle에도 명시 | 9절 |
| 트랜잭션 보존, classic script 유지, 관련 검사 우선·필수 CI 병행 | 기존 방향 유지, UI 회귀 복구 규칙 구체화 | 5·8절 |
| 300~600줄 분리와 89~95% 읽기량 감소 예시 | 참고 수치로만 취급. 파일 크기 목표나 실제 토큰 절감 보장으로 채택하지 않음 | 기존 9절 실측 지표 유지 |
| 거대 파일·폴더 수 기준 정리 | 실제 의존·수명주기·변경 빈도 기준 유지. 공유안의 전체 파일 수를 현황 수치로 재사용하지 않음 | 4·6절 |

### 12.3 병합·릴리스 방안의 구체화

**병합 기준:** 적용 가능한 서버 보호가 있으면 main 직접 push·force push·삭제 제한과 필수 검사 요구를 설계한다. 필수 check 이름은 현재 workflow의 실제 결과와 정확히 연결하고, 경로 필터로 영원히 pending이 되는 검사나 자격 없이 항상 skip되는 검사를 요구 목록에 넣지 않는다. 1인 운영에서 충족할 수 없는 자기 PR 승인 조건도 자동 도입하지 않는다. 보호 설정 변경은 구체적 적용안이 정해진 후 별도 실행 범위로 다룬다.

현재 요금제에서 서버 보호를 적용할 수 없으면 임시로 PR 경유, 최종 후보 SHA의 필수 검사 성공 확인, 미실행/실패 사유 기록, 직접 main push 금지를 운영 절차로 둔다. 이 절차는 우회 가능한 사람·도구의 규칙이며 GitHub가 강제로 막는 보호와 같지 않다. 공개 범위 변경이나 유료 플랜 가입은 이번 계획 반영에 포함되지 않는다.

**릴리스 기준:** 우선 README의 4.1 artifact 제공 방식을 유지하면서 정책을 문서화한다. 정식 Release 게시가 필요한 것으로 결정되면 버전별 하드코딩 조건·게시 스크립트·release notes·패키지 명세를 함께 검토한다. `scripts/publish_release.py`의 현재 main SHA 일치 검사와 기존 tag/Release 덮어쓰기 방지는 유지한다. version/tag/release notes/패키지 이름·해시·시험 커밋의 대응을 검증하고, 모듈화 PR에서 게시 조건을 슬쩍 넓히지 않는다.

이번 반영은 이 설계 문서에 한정한다. 제품 소스·workflow·AGENTS.md·GitHub 설정·공개 범위·배포 상태는 변경하지 않았다.

## 13. Codex 서브에이전트 실행 기록

사용자의 Terra 6.1 High 위임 요청에 따라 W0 범위부터 실행했다. 제품 로그인 초기화 결함 수정, 회귀 복구와 유지보수 카드 작성의 실제 결과 및 미완료 항목은 [1차 실행·검수 기록](maintenance/stabilization-status-2026-11-09.md)에 기록했다. 위 10·12절은 최초 조사/설계 당시의 기록이며 이후 실행 상태는 이 문서를 따른다. 전체 W0 검증과 최종 SHA의 CI가 확보되지 않아 W1 추출·삭제는 아직 착수하지 않았다.
