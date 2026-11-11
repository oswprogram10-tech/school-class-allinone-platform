# STAB-W0-GATE-20261109 보고서

## 결과

- `docs/maintenance/validation.md`: README와 두 workflow의 직접 실행 범위, 간접 실행·미확인, 환경 제약, W0 및 후속 변경 게이트, 제공된 실패 스냅샷을 문서화했다.
- `docs/maintenance/merge-release.md`: PR 최종 SHA와 병합 후 검증, 서버 보호 부재에 대한 임시 운영 절차, 4.1 artifact 정책과 자동 Release 조건을 문서화했다.
- 위 문서들은 정책·계획이며 W0 전체 통과나 원격 현재 상태 확인을 주장하지 않는다. 원격 조회, 테스트, 설치, 배포, 설정 변경, 커밋은 하지 않았다.

## W1 공유 문항 규칙 추출: 패키징 준비 상태 (읽기 전용)

제안된 루트 `shared/assessment_rules.py`는 현재 패키징 경계에 자동 포함되지 않는다. 실제 추출은 W0 전체 기준을 충족한 뒤 현재 승인된 안정화 계획의 다음 웨이브에서 진행한다.

1. `scripts/firebase_deploy.py:32`의 명시적 `SOURCE_FILES`에는 기존 `cloud/question_types.py`가 있다. `build_source_files()`가 이 목록을 기반으로 만들고 소스 tar 작성 시 각 파일을 추가한다. 새 shared 경로를 명시하고 실제 source tar 포함 및 민감 경로 제외를 확인해야 한다.
2. `.dockerignore`는 `**` 전체 제외 후 경로별 허용이며 `!cloud/question_types.py`가 있다. 새 `shared/` 부모와 필요한 파일의 예외가 필요하다. `cloud/Dockerfile`의 `COPY cloud/ /app/cloud/`는 루트 shared를 복사하지 않으므로 별도 COPY가 필요하다. source 선택, Docker context, 이미지 내 import를 모두 확인해야 한다.
3. `scripts/build_release.py`의 `ROOT_DIRS`는 `서버`, `교사용_프로그램`, `학생용_프로그램`, `게임_서버`, `docs`뿐이며 `git ls-tree HEAD`/`git cat-file`로 커밋된 blob만 패키징한다. 루트 shared를 선택하면 명시적 허용 조건과 실제 커밋 산출물 import 검증이 필요하다. 개인정보·키·DB 제외와 기존 local import 경로를 보존한다. 작업 트리에 파일만 두고 빌드해도 포함되지 않는다.
4. `tests/test_firebase_build_source.py`는 `SOURCE_FILES`가 결과에 들어가는 검사뿐 아니라 주요 경로의 명시적 목록과 민감 파일 제외도 확인한다. 새 파일의 독립적인 기대 경로, cloud 이미지 및 LAN ZIP에서의 실제 import와 제외 경계를 추가로 검증해야 한다. source 목록과 자기 자신만 비교해서 충분하다고 판단하지 않는다. 기존 두 wrapper의 공개 이름·오류·호출 및 patch 호환, 추출 전 합성 고정 기대 결과도 필요하다.
5. `scripts/firebase_prepare.py`는 Hosting 웹 자산을 별도 생성한다. 서버 Python 규칙을 웹 자산으로 노출하는 경로는 확인되지 않았으며 Hosting 빌드 성공만으로 Cloud Run Python import를 입증할 수 없다.

## 근거와 실행 기록

- `graphify query "validation CI workflows release packaging current4.1 artifact branch protection" --budget 3000` 및 `graphify query "SOURCE_FILES cloud source allowlist deployment packaging" --budget 2500`: 경로 탐색; 결과가 각각 잘렸으므로 결론은 지정 문서와 실제 workflow/packaging 파일의 정적 확인으로 보완했다. query가 graphify 캐시를 갱신할 수 있다.
- 루트 `AGENTS.md`, `README.md`, `.mece/WAVE.md`의 STABILITY-W0, 셀 PROMPT/INPUT, `docs/architecture-stabilization-plan-2026-11-09.md` 확인. 두 workflow, `cloud/Dockerfile`, `.dockerignore`, `scripts/firebase_deploy.py`, `scripts/firebase_prepare.py`, `scripts/build_release.py`, 관련 runner와 `tests/test_firebase_build_source.py`를 읽기 전용 확인.
- 제공 스냅샷: main `dcb1cbc7`, run `42550814735`의 browser35 112행 실패 및 뒤 단계 skipped; main 보호 false, 필수 contexts 빈 목록, rulesets 403. 실시간 재조회하지 않았다.
- 이 셀은 테스트를 실행하지 않았다. workflow 전체 성공, 실기기·실운영, 실제 Docker 이미지와 ZIP 내 shared import, branch 보호의 현재 상태는 미검증이다. W0 CI 수정 및 총괄 검수는 다른 셀이 담당한다.
