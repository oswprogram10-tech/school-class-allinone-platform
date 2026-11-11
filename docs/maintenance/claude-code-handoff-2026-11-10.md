# 생각쑥쑥 구조 안정화 Claude Code 인수인계

작성일 2026-11-10 KST. 이 문서는 W0 검증 결과를 이어받아 W1부터 단계적으로 구현할 작업 계획이다. 원래 작업 폴더는 `D:/ThinkGrow-Work/thinkgrow-converter-release-20261104`다. 새 체크아웃에서 이 문서나 실행 기록을 찾을 수 없으면 원래 폴더의 파일을 참조한다. [기존 설계](../architecture-stabilization-plan-2026-11-09.md) · [기능 지도](index.md)

## 1. 확인된 기준점

| 구분 | 2026-11-10 확인 결과 |
|---|---|
| 현재 원격 `main` | `dcb1cbc736580bb5de5738b5ab13362d6049a668` |
| 검증 PR | #10, open draft, 미병합. 브랜치 `codex/stability-validation-20261110` |
| PR head | `da162a997f508fa6dd87782ed996ccbed046fd61` |
| CI의 PR merge checkout | `9b4d7386b48e86f82136318e64f0f3933ae720f2` |
| Classroom | run `42667970646` 성공. TLS, 35 브라우저, foundation, curriculum, 게임 허브·스택, 패키지 보관까지 통과 |
| Firebase | run `42667970645` 성공. `local-cloud-checks`와 `container-smoke` 모두 통과 |
| 4.1 ZIP | artifact `13697339359`. SHA-256 `bcfb791ca05f8a82d3d0584322b44fc7112c91273ecb58ab3e90110ae6369259`. 매니페스트와 실제 checkout을 대조했고 797개 파일이 후보 Git blob과 일치 |

CI의 PR merge checkout SHA는 GitHub가 후보와 기준 브랜치를 합쳐 검사한 커밋이다. 실제 병합 뒤에는 `main` SHA를 새로 확인하고 그 SHA의 CI와 산출물을 기록한다. 기존 작업 폴더의 `HEAD`와 원격 PR head는 서로 다르며, 작업 폴더에 미커밋 변경과 생성물이 있다. 작업 범위 확인에는 PR diff와 Git 커밋을 사용하고 기존 폴더에서 일괄 `git add .`, `reset --hard`, `clean`을 실행하지 않는다. [PR #10](https://github.com/oswprogram10-tech/school-class-allinone-platform/pull/10) · [Classroom](https://github.com/oswprogram10-tech/school-class-allinone-platform/actions/runs/42667970646) · [Firebase](https://github.com/oswprogram10-tech/school-class-allinone-platform/actions/runs/42667970645) · [전수 검증](../../.mece/runs/STAB-W0C-20261110/ci-package-final/package-verification.json)

W0에서는 테스트가 평가 DB와 투표 DB를 따로 쓰게 했고, 기본 자료 경로가 있으면 게임 통합 실행을 거부하게 했다. 이 가드와 TLS의 임시 투표 경로를 보존한다. Firebase 미승인 교사에게 개인 백업 정책 화면은 열되 학생·학급 자료와 백업 실행·기록·복구는 차단하는 회귀도 보존한다. Python discover의 조건부 제외 149건과 Firebase 세션 폐기 관련 에뮬레이터 미확인 1건은 별도 기록이다. 학교 실기기·Wi-Fi, Windows Edge 오프라인과 현장 설치는 출시 검증 항목으로 추적한다. [W0 상세 결과](../../.mece/runs/STAB-W0C-20261110/RESULT.md) · [검증 기준](validation.md)

## 2. Claude Code 작업 순서와 안전 경계

1. `AGENTS.md`, `README.md`, 이 문서와 현재 웨이브 지시를 읽는다. `graphify-out/graph.json`이 있으면 새 코드 탐색 전에 `graphify query`로 관련 심볼을 찾고 카드가 가리키는 파일과 줄을 읽는다. 코드 수정 후에는 `graphify update .`를 실행한다.
2. `git status --short`, `git rev-parse HEAD`와 PR의 최신 head/base를 대조한다. 코드 작업은 승인 후 검증된 기준 SHA의 새 worktree 또는 깨끗한 체크아웃에서 시작한다. 원래 폴더의 미커밋 변경과 실행 증거를 보존한다.
3. 작업 단위를 순수 규칙, 배포 설정, 검증 등 파일 범위가 겹치지 않는 셀로 나눈다. `.mece/WAVE.md`와 셀의 지시·입력·보고서에 허용 파일, 바꾸면 안 되는 계약, 검증 명령과 완료 조건을 남긴다. 같은 파일은 한 셀만 수정한다. Codex에서 사용한 Terra 구성은 이전 검증 기록이다. Claude Code에서는 동일한 파일 경계와 총괄 검수 절차를 적용한다.
4. 승인받은 변경 범위에서 한 단계씩 실행한다. 합성 계정·임시 DB·격리 에뮬레이터를 사용한다. 학생·교사 실자료, DB·백업·키·인증서, 배포 상태는 보존한다. 소스 수정, 원격 병합과 배포는 각각 이미 받은 승인 범위를 확인한다.
5. 관련 검사부터 실행하고 최종 PR SHA에서 필수 CI 두 개를 확인한다. 실패·skip·미실행의 이유와 실제 결과를 구분한다. 예상 밖 변경이 필요하면 영향받는 계약과 파일을 먼저 기록한다. 검증을 위해 가드·권한 검사를 완화하거나 테스트 기대값을 현재 출력에 맞춰 일괄 갱신하지 않는다. [병합·릴리스 기준](merge-release.md)

## 3. W0 마무리와 W1 시작 조건

1. PR #10의 실제 diff를 검토한다. 마지막 검증 이후 head 또는 base가 바뀌었으면 새 조합에서 두 CI 결과를 확인한다. 이전 결과를 새 SHA에 재사용하지 않는다.
2. 사용자 승인 후 초안을 검토 가능 상태로 전환하고 병합한다. 병합 전에 필수 검사 결과와 변경 범위를 확인한다. 서버 측 보호 적용 가능성은 별도로 확인하고, 적용 전에는 PR 경유와 SHA 확인을 운영 절차로 사용한다.
3. 실제 `main` SHA에서 Classroom 결과를 확인한다. Firebase는 `main` 푸시 자동 실행이 없으므로 해당 SHA가 checkout 되도록 수동 실행하고 `local-cloud-checks`, `container-smoke` 성공을 각각 확인한다. Classroom의 패키지 artifact와 내부 manifest의 `commit`도 같은 SHA인지 확인한다.
4. 확정한 `main` SHA, 두 run ID, ZIP 이름·해시, 조건부 제외 목록을 유지보수 기록에 연결한다. 4.1은 성공한 Actions의 `think-grow-4.1-package` artifact를 기준으로 한다. 정식 Release 자동 게시 조건 변경은 별도 작업으로 다룬다.
5. W1 계획과 호출자 조사는 이 확인과 병행할 수 있다. 첫 코드 변경은 확정된 기준점에서 분기하고 W2 이후와 PR을 나눈다. [병합·릴리스 기준](merge-release.md)

## 4. W1 첫 구현 PR · 문항 규칙 단일 원본

### 목표와 파일 범위

`서버/essay_questions.py`와 `cloud/question_types.py`를 검증된 `da162a99`에서 비교했다. 모듈 설명문을 제외한 AST가 동일하며 함수 9개와 `QuestionValidationError`가 있다. W1에서 규칙의 편집 원본을 하나로 만든다. `shared/assessment_rules.py`는 후보 경로이며 새 기준 SHA에서 이름 충돌과 import 가능성을 확인한 뒤 확정한다. [문항 규칙 카드](modules/assessment-rules.md)

| 셀 | 수정 후보 | 작업 |
|---|---|---|
| 규칙·호환 | 두 기존 모듈, 새 공유 규칙 파일, 필요 시 최소 패키지 초기화 파일 | 규칙을 그대로 이동하고 기존 모듈 경로에서 공개 이름을 명시적으로 내보낸다. 두 모듈의 호출자·예외 처리·패치 경로를 조사한다. |
| 패키징 | `scripts/build_release.py`, `scripts/firebase_deploy.py`, `.dockerignore`, `cloud/Dockerfile` | 선택한 공유 파일과 필요한 부모 경로를 명시한다. LAN ZIP, Cloud Run 소스 선택, Docker 컨텍스트와 이미지의 경계를 따로 확인한다. |
| 검증 | `tests/test_essay_question_types.py`, `tests/test_firebase_build_source.py`. 이미지 import를 CI에 넣어야 하면 `.github/workflows/firebase-foundation.yml`의 해당 검사 단계도 승인 범위에 명시 | 추출 전 고정 기대값과 추출 후 공개 경로 호환, 실제 산출물 import를 검증한다. 읽기 전용 참고 파일은 수정 범위와 구분한다. |

기본 호출자는 로컬 `서버/essay_service.py`와 온라인 `cloud/assessment_data.py`다. 이 PR에서는 기존 서비스·HTTP 경계에서 공개 이름이 어떻게 쓰이는지 확인한다. 서비스 트랜잭션·인가, DB 스키마, URL, 화면과 채점 정책은 기존 계약을 기준으로 검증한다. 공유 규칙은 `서버`나 `cloud`의 서비스·DB·인증을 역으로 import하지 않는다. [패키징 카드](modules/packaging.md)

### 순서와 계약

1. 새 기준 SHA에서 두 파일을 다시 비교한다. 차이가 있다면 함수별 동작과 호출 조건을 비교한다. 설명문 외 의미 있는 차이가 확인되면 동일 동작으로 덮어쓰기 전에 보고하고 구현 범위를 재검토한다.
2. 기존 import와 patch 사용처를 확인한다. `QUESTION_TYPES`, `QuestionValidationError`, `validate_question_config`, `sanitize_question_for_student`, `auto_grade_answer`, `format_answer_body`, 매칭 ID 함수와 `normalize_text`의 사용처를 기록한다. 반환 자료형, 오류 타입·메시지, 인자 기본값과 기존 모듈을 통한 import·patch 동작을 대조한다. 함수 이동으로 내부 전역이 다른 모듈을 참조하므로 단순 재노출이 기존 패치 동작을 보존하는지 확인한다.
3. 이동 전에 기존 테스트의 합성 fixture를 재사용해 대표 기대 결과를 고정한다. 각 문항 유형의 유효·무효 설정, 정규화, 자동 채점 점수와 부분 정답, 학생용 정답 제거, 매칭 ID 투영·복원, 기존 저장 형태의 답안 표시를 확인한다. 매칭 검사는 기존 테스트처럼 합성 고정 비밀값과 식별자를 사용한다. 두 호환 모듈이 같은 함수를 호출하게 된 뒤에는 양쪽 결과 비교와 함께 추출 전 고정값을 검사한다.
4. 공유 원본과 호환 모듈을 적용한다. 오류 메시지, 순서, 매칭 ID 생성, 배점과 마스킹은 구조 이동 중에 재설계하지 않는다. 예외 클래스의 재노출로 기존 import 및 `except`가 계속 동작하는지 확인한다. 동작을 바꾸어야 해결되는 기존 문제는 별도 변경으로 기록한다.
5. 패키징을 연결한다. LAN `ROOT_DIRS` 밖에 공유 파일을 둘 경우 파일 단위 포함 조건을 정한다. Cloud Run `SOURCE_FILES`, `.dockerignore`, Docker COPY에 같은 선택 경로를 반영한다. 웹 Hosting은 별도 산출 경계이며 서버 규칙을 브라우저 자산으로 배포할 필요가 없다. 기존 자료·키·백업 제외와 심볼릭 링크 검사도 확인한다.

### 실행할 검사와 수락 조건

```powershell
python -B -m unittest discover -s tests -p 'test_essay_question_types.py' -v
python -B -m unittest discover -s tests -p 'test_firebase_build_source.py' -v
```

- **에뮬레이터** · 격리된 `demo-think-grow` 환경에서 `python -B scripts/firebase_local.py test`를 사용한다. 로그에서 `test_firebase_assessment_data.py`의 실제 실행과 결과를 확인한다. 에뮬레이터 없이 해당 파일만 돌려 나온 skip은 별도로 기록한다.
- **LAN ZIP** · 후보의 커밋된 트리에서 `python scripts/build_release.py --output <별도_임시_경로>`로 만든다. ZIP을 격리 폴더에 풀어 그 폴더의 Python에서 `서버.essay_questions`와 공유 파일의 import 및 합성 호출을 확인한다. 작업 트리가 `sys.path`에 섞여 누락을 가리지 않도록 실제 모듈의 `__file__` 경로도 확인한다. ZIP 내 공유 파일, 제외 경로, manifest SHA와 체크섬을 대조한다.
- **Cloud Run** · `build_source_files()` 결과와 소스 묶음에 공유 파일이 포함됐는지 확인한다. Firebase CI가 만드는 Docker 이미지에서 네트워크를 차단하고 Python을 직접 실행해 `cloud.question_types`와 공유 모듈의 import 및 합성 호출을 확인한다. `healthz`와 준비 전 `readyz` 503, Hosting 미리보기 역시 기존 CI 계약으로 검증한다.
- **수락** · 고정 합성 결과와 기존 호출 계약이 일치하고, LAN ZIP과 Docker 이미지 모두 공유 원본으로 실행되며, 최종 SHA의 두 workflow가 성공하면 완료다. 어느 산출물에서든 import가 실패하거나 채점·마스킹 결과가 달라지면 병합을 멈춘다. 복구 단위는 W1의 공유 원본·호환 모듈·포함 설정을 묶은 커밋이다.

## 5. W2 · 공통 화면과 번들 경계

1. **W2-a 번들 목록** · `서버/start_server.py`의 `serve_essay_bundle`과 `scripts/firebase_prepare.py`의 `essay_bundle`에서 공통 스크립트와 로컬·온라인 추가 스크립트를 분리해 기록한다. 교사·학생 역할별 순서, 기존 `essay-app.js` URL, 문자열 치환 결과를 먼저 고정한다. 공통 목록만 단일 원본으로 옮기고 네 조합의 산출물을 대조한다.
2. **W2-b 화면 전환** · `학생용_프로그램/essay.js`의 내비게이션과 전환 생명주기를 좁은 경계로 분리한다. `beforeNavigate`가 저장을 기다리고 실패 시 이동을 막는 순서, `cleanup`, 재인증, 학급 전환과 오래된 응답 처리, 메뉴 포커스와 닫힘을 검증한다. 현재 classic script 로딩을 유지한다.
3. **W2-c 화면 하나** · 의존성이 좁은 화면 한 곳을 선정해 기존 진입 함수가 새 모듈로 위임하게 한다. 화면은 필요한 상태 조회·API·탐색·알림만 받아 정리 함수를 반환한다. 온라인 `cloud/site/cloud-learning-ui.js`의 전역 재할당은 해당 화면에서 필요한 것부터 명시적 어댑터로 바꾼다. 나머지 화면 이동은 후속 PR로 분리한다.
4. **수락** · `test_essay_browser.js`, `test_essay_offline.js`, `test_student_service_worker.js`, `test_firebase_cloud_ui.js` 중 영향받는 검사를 선행한다. 로컬 교사·학생 및 온라인 교사·학생의 진입·메뉴·저장 흐름, 생성 번들과 오프라인 캐시 호환을 각각 확인한다. 마지막에 양쪽 CI를 통과시킨다. [화면 카드](modules/shell-navigation.md)

## 6. W3 · 학습 확장 서비스 내부 분리

1. `cloud/learning_routes.py`의 dispatch와 `cloud/learning_extensions.py`의 `READ_ACTIONS`, `WRITE_ACTIONS`, `read`, `write` 및 직접 호출 지점을 먼저 기록한다. 첫 PR은 응답 정규화·선택형 요약 같은 순수 분석을 추출한다.
2. 콘텐츠 묶음에서는 공유 문제·패키지·루브릭의 순수 변환부터 옮긴다. 학급 소유권, 마켓 접근, 저장은 기존 서비스 경계에서 검증한다. 이후 수업 흐름의 실행·재개·실패 복구를 분리하고, 도움 요청·성찰·지원 프로필은 권한·상태 전이를 고정한 뒤 별도 검토한다.
3. 각 단계에서 기존 facade와 서비스 인스턴스 생성 방식을 유지한다. `CloudServices._get`의 지연 생성과 동시성, 예외·감사, 학생별 데이터 필터, 원자성·중복 요청·실패 후 재시도를 대조한다. 이미 분리된 포인트·좌석·정서·튜터 서비스는 현재 경계를 사용한다. 학급 권한, 수업 종료·보존·복구를 다루는 고위험 묶음은 별도 승인과 재현 근거를 갖춘 뒤 검토한다.
4. **수락** · `test_cloud_service_container.py`, `test_write_route_dispatch.py`와 해당 기능 테스트를 선행하고, `test_firebase_learning_extensions.py`가 합성 에뮬레이터에서 실제 실행됐는지 확인한다. 허용·거부·부분 실패·재시도 사례와 두 CI를 통과한다. [학습 서비스 카드](modules/learning-services.md)

## 7. W4 · 중복, 생성물, 미사용 후보

| 후보 | 확인 순서와 처리 |
|---|---|
| EduRunner `public/js/game.js`와 `frontend_build/js/game.js` | 기존 조사에서 해시가 같았다. 현재 생성 관계와 양 경로를 소비하는 실행·배포를 확인한 뒤 한쪽만 편집 원본으로 지정한다. 두 배포 경로는 의존성을 정리할 때까지 유지한다. |
| `서버/game_module.py` | `StaticGameModule`, `ProcessGameModule`의 정적 import, 동적 등록, CLI, 외부 확장, 설치본과 패키징 사용 여부를 확인한다. 쓰인다면 누락 엔트리의 health 계약을 검증한다. 미사용이 확인되면 정확한 제거 목록과 복구 커밋을 남기고 게임 회귀를 수행한다. |
| `process_metrics`, 응답 집계, AI 문항 정규화, JPEG 크기 읽기, 명부 helper | 호출자, 기본값, 오류, 입력 검증과 권한 경계를 대조한다. 계약이 일치하는 부분만 하나씩 묶는다. 평가 문항 규칙 외 중복은 W1에 포함시키지 않는다. |
| 역사적 파일명과 실험 폴더 | `essay-stage*`, `installed_modules`, EduWorld의 실제 번들·런타임·Docker 참조를 확인한다. 이름이나 동일 해시만으로 삭제 여부를 판정하지 않는다. |

삭제 수락 기준은 실행 참조 부재, 이전 URL·설치본·데이터 및 확장 호환 확인, 복구 근거, 제거 후 패키지·회귀 통과다. 충족 여부를 파일 단위로 기록한다. [기존 중복 조사](../architecture-stabilization-plan-2026-11-09.md#6-중복불필요-코드-조사-결과) · [게임 카드](modules/game-runtime.md)

## 8. W5 · 유지보수 작업 방식 정착

- `docs/maintenance/index.md`에서 기능별 카드로 들어간다. 카드에 검토 SHA, `read_first`, 허용 수정 파일, 공개 계약, 역할·데이터 불변식, 실행 검사와 배포 경로를 갱신한다.
- W1부터 각 PR에 읽은 파일 수·줄 수, 확인 가능한 입력 토큰, 실제 수정 파일 수와 회귀 실패를 남긴다. 비교할 수 있는 작업 3~5건을 모아 변경 전후를 비교한다. 파일 크기나 추정 토큰만으로 개선율을 산정하지 않는다.
- 새 모듈은 필요한 포함 목록, 실제 배포 산출물 import, 의존 방향을 기존 검증에 연결한다. 기능 담당 코드에서 공유 화면이나 다른 서비스로 우회하는 호출, 전역 재할당, 동일 원본의 수작업 복사 여부를 리뷰한다.
- 단계별 보고서에는 기준 SHA, 실제 수정 파일, 보존한 계약, 명령과 환경, 통과·실패·skip, CI run ID, 패키지 manifest와 해시, 되돌릴 커밋을 기록한다. 반복되는 CI 환경 실패와 제품 결함은 다른 항목으로 분류한다. [측정 기준](../architecture-stabilization-plan-2026-11-09.md#9-토큰과-수정-범위를-줄이는-작업-방식)

## 9. Claude Code에 넣을 첫 메시지

```text
생각쑥쑥 안정화 작업을 인수받아 줘.
먼저 원래 작업 폴더 D:/ThinkGrow-Work/thinkgrow-converter-release-20261104의
AGENTS.md, README.md, docs/maintenance/claude-code-handoff-2026-11-10.md를 읽어.
코드 탐색 전 graphify query를 사용하고 기존 작업 트리와 실제 자료를 보존해.

먼저 읽기 전용으로 PR #10과 최신 main SHA를 재확인해.
검증된 PR head는 da162a997f508fa6dd87782ed996ccbed046fd61이야.
PR이 미병합이면 승인에 필요한 diff와 CI 근거, 병합 후 확인 항목을 정리해.
이미 병합됐으면 실제 main SHA의 Classroom·Firebase 결과와 4.1 artifact를 확인해.

첫 구현은 W1 문항 규칙 중복 제거 한 건만 계획해.
두 기존 모듈과 호출·patch 경로, 합성 고정 기대값, LAN ZIP·Cloud Run 포함 경계를 조사하고
수정할 파일, 검증 명령, 중단 조건을 작은 셀로 제시해.
소스 수정은 해당 범위의 승인 후 시작하고 W2 이후는 인수인계 순서대로 분리해.
병합, 배포, 공개 전환, 실자료 조작은 각각 승인 범위를 확인해.
```
