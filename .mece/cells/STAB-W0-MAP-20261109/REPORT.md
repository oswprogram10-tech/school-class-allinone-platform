# STAB-W0-MAP-20261109 보고서

## 결과

`docs/maintenance/index.md`와 `modules/`의 shell-navigation, assessment-rules, learning-services, game-runtime, packaging 카드 5개를 작성했다. 역할·환경별 기능 지도, 진입 경로, 공개 계약·불변식, 관련 시험, 원본/생성물 및 삭제 보류 사유를 연결했다. 별도 셀 소유의 `validation.md`와 `merge-release.md`를 링크했다. 제품·시험 파일은 수정하지 않았다.

근거는 README와 `docs/architecture-stabilization-plan-2026-11-09.md`의 2026-11-09 정적 감사다. 특히 두 문항 규칙의 AST 일치와 EduRunner game.js 해시 일치는 그 감사 결과를 인용하며 이번 셀에서 다시 계산하지 않았다. 기준 HEAD는 `dcb1cbc736580bb5de5738b5ab13362d6049a668`; graphify는 감사보다 오래된 그래프일 수 있다. 문서는 기능 통과 인증이 아니다.

## 수행 및 확인

- `graphify query "class platform feature roles environment source generated ownership validation tests" --budget 2500`: 조회 성공, 결과 554개 중 64개로 잘림. 세부 결론은 감사 문서와 README의 명시적 근거를 사용했다.
- README, 웨이브의 STABILITY-W0 절, 셀 PROMPT/INPUT 및 감사 문서의 관련 절을 읽었다. `git rev-parse HEAD`로 기준 SHA를 확인했다.
- PowerShell `Test-Path`로 카드의 일부 구현·시험 경로와 타 셀 문서 경로를 확인했다. 작성 시 `validation.md`는 존재, `merge-release.md`는 아직 없었으며 병렬 소유 셀의 산출물이다.
- 제품 코드 변경이 없어 graphify update를 실행하지 않았다. 시험, 빌드, 설치, 네트워크·운영 데이터 접근, 배포, 커밋 및 푸시는 수행하지 않았다.

## 미검증·남은 위험

모든 기능·환경의 동작, 각 action의 구체적인 오류와 오프라인 지원 및 실제 배포 상태는 이번에 검증하지 않았다. 해당 변경 전에 구현과 검사 조건을 다시 확인해야 한다. 전체 CI 통과·성공 산출물은 이 문서로 확정되지 않는다. `merge-release.md` 링크는 별도 셀 완료 후 총괄이 확인해야 한다. 테스트 경로는 실행 필요성·환경 조건을 뜻하지 않으며 별도 검증 안내를 따른다.

## 총괄 검수 후 보완

각 카드에 실제 원본·심볼과 경계·시험을 연결한 변경 지도 5~6행을 추가했다. graphify query 세 건으로 화면·학습 서비스·패키징 경로를 조회한 뒤 `start_server.py`, `firebase_prepare.py`, `essay.js`, `learning_routes.py`, `learning_extensions.py`, `service_container.py`, `firebase_deploy.py`, `cloud/Dockerfile`, `.dockerignore`, 양 문항 규칙 및 게임 runtime/module의 관련 부분을 읽었다. 두 번들러의 역할별 순서, 화면 이동 guard/cleanup, action 목록·dispatch와 전문 서비스 위임, `scripts/firebase_deploy.py`의 `SOURCE_FILES`/`build_source_files`를 직접 대조했다. 전체 action 감사나 실행 검증은 하지 않았다. index의 그래프 커밋 단정도 현재 코드 완전 검증을 의미하지 않는다는 문구로 교체했다.

Markdown 상대 링크 존재 확인을 Python 읽기 전용 스크립트로 실행한 결과 모두 확인됐다. 이때 `merge-release.md`도 존재했다. 테스트·빌드·코드 변경·graphify update는 수행하지 않았다.
