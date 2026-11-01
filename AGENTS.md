# 프로젝트 지침

이 저장소는 생각쑥쑥 3.0 학급 플랫폼을 담고 있습니다. 설정과 프로젝트 규칙을 따를 때는 루트의 README.md를 확인하세요.

## OpenCode와 MECE 작업 방식

- Codex가 총괄하고 OpenCode는 별도로 실행하는 작업 에이전트로 사용합니다. OpenCode가 Codex의 기본 하위 에이전트로 자동 등록되지는 않습니다. 승인된 셀을 Codex에서 실행할 때는 프로젝트 루트의 `.mece/Run-Cell.ps1`을 호출하세요.
- 웨이브를 서로 겹치지 않는 파일 범위의 셀들로 나누세요. 셀마다 `.mece/cells/<CELL-ID>/` 아래에 고유 작업 지시, 입력, 보고서를 둡니다.
- 웨이브를 시작하기 전에 `.mece/WAVE.md`, 각 작업 지시, 프로젝트 지침을 확인하세요. 셀은 배정된 파일 범위에서만 작업해야 합니다. 소스 코드를 바꾸려면 해당 작업에 대한 사람의 승인을 먼저 받으세요.
- 기존 소스 파일, 학생·교사 기록, 데이터베이스, 백업, 키, 인증서, 배포 상태를 보존하세요. 연결 테스트에서는 비밀 정보와 개인 학생 데이터를 열지 마세요. MECE 셀로 실제 데이터 변경, 배포, 공개, 푸시, 패키지 설치, 데이터베이스 마이그레이션을 하지 마세요.
- 각 셀의 보고서를 작업 지시 및 결과 차이와 대조해 확인하세요. `.mece/SYNTHESIS.md`는 Codex가 작성하고, 확인 근거와 충돌 및 사람의 판단이 필요한 사항을 기록하세요. 보고서가 없거나 불완전하면 해당 셀은 완료된 것이 아닙니다.
- OpenCode 공급자와 모델은 사용자가 직접 인증한 계정에 따라 선택합니다. 공급자 비밀 키를 요청하거나 저장소에 보관하지 마세요.

## 검증

- 관련 프로젝트 문서에 기재됐거나 별도로 승인된 작업에 포함된 검증 절차만 사용하세요.
- 최초 MECE 연결 테스트에는 합성 입력만 사용합니다. 테스트는 각 셀의 `REPORT.md`, `.mece/runs/` 로그, `.mece/SYNTHESIS.md`에만 기록할 수 있습니다.

## 익숙하지 않은 기능을 구현하기 전 조사

- 익숙하지 않은 기능을 만나면 제로 베이스로 바로 구현하지 마세요. 먼저 GitHub에서 유사한 오픈소스 프로젝트를 찾아 구현 아이디어, 의존성, 알려진 문제를 비교하세요.
- 프로젝트가 활발히 유지보수되는지 최근 커밋·릴리스와 이슈 활동을 살피고, 라이선스가 명확한지와 이 저장소의 기술 스택·런타임에 호환되는지를 확인하세요.
- 검증된 설계와 구현 패턴은 참고하되, 호환되지 않거나 라이선스·출처가 불분명한 코드는 복사하지 마세요. 코드를 가져와야 한다면 라이선스 호환성을 확인하고 출처와 고지 조건을 기록하세요.
- 비교 결과와 선택 이유, 적용할 의존성, 알려진 제한을 구현 계획이나 작업 보고서에 간단히 남기세요.

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

When the user types `/graphify`, use the installed graphify skill or instructions before doing anything else.

Rules:
- When graphify-out/graph.json exists, run `graphify query "<question>"` before your first grep, search or source-file read for a codebase question, and put this rule in every subagent prompt that explores code. Read raw files only for lines the graph or an earlier read already located. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- Dirty graphify-out/ files are expected after hooks or incremental updates; dirty graph files are not a reason to skip graphify. Only skip graphify if the task is about stale or incorrect graph output, or the user explicitly says not to use it.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).
- A committed graphify-out/graph.json is rewritten whole on every build, so a large diff to it in a pull request is expected. Do not flag it as churn or suggest skipping the graph rebuild or its hooks.
