# Codex 최종 검수 보완 — 2026-11-02

## 판정

**교사용 오프라인 자원팩 업로드→해시 캐시→모듈 설치 연결을 보완했고, 기존 회귀 7개 묶음은 90/90, 교사 화면 흐름은 12/12 통과했다. 온라인 자원팩 제공자는 여전히 미구현이므로 G4 전체 완료 및 릴리스 통합은 승인하지 않는다.** phase5_complete=false, phase6_started=false를 유지한다.

Antigravity의 REPORT-FINAL-CANDIDATE.md는 아래 세부 항목보다 넓게 완료를 주장하므로 이 검수 문서를 최종 기준으로 함께 읽어야 한다.

## 직접 수정한 사항

- 서버/game_resource_packs.py: 설치에 전달된 실제 ZIP 바이트 수와 SHA-256을 매니페스트의 artifact 값과 대조한다. 경로를 ZIP 상대경로로 제한하고 읽기 상한을 유지한다. 저장 팩 루트 및 하위 파일의 symlink/reparse 경계를 확인한다. 교체 중 부분 대상이 생겨도 이전 디렉터리를 복구하고, 정상 커밋 후 스테이징을 제거한다.
- 서버/game_installer.py: 설치 실패 시 이번 시도에서 새로 추가한 참조만 되돌린다. 동일 릴리스 ID의 재설치 실패가 이미 활성화된 참조를 해제하지 않도록 했다.
- 서버/start_server.py: 실제 HTTP 핸들러가 PUT을 받아 game_api.dispatch로 전달하고 허용 메서드에도 PUT을 추가했다. 서버/game_api.py의 교사 전용 PUT /api/games/resource-packs/<sha256>는 ZIP 하나를 원시 바이트로 받아 SHA-256·ZIP 안전 검증 후 digest 기반 로컬 캐시에 원자 저장한다. JSON 파일 경로는 받지 않는다. 게임 패키지 base64 요청 한도를 실제 50MiB 패키지 크기에 맞게 조정하고, 설치된 팩 SHA를 검사 응답에 포함한다.
- experiments/eduworld-3d-prototype/server.cjs: 설정된 팩은 SHA·바이트 수·pack key·정확한 팩 루트가 모두 맞아야 제공한다. 제공할 바이트 자체를 검증해 파일 재열기 TOCTOU를 제거했다. 저장 루트 밖의 팩과 메타데이터 없는 레거시 맵은 404다. 상태 API는 내부 metadata를 자산 수에 포함하지 않고 호스트 저장 경로를 응답하지 않는다.
- Cloud Run 모드에서 pack manifest가 없으면 개발 원본 assets로 fallback하지 않도록 했다. 설치된 자산이 없는 경우 404를 반환하고 핵심 카탈로그만 서명된 기본 모듈 경로로 제공한다.

회귀 검사는 실제 G1 v2 manifest를 호스트 설치기까지 설치하고 resource pack 맵이 생기는 경로를 확인한다. 기존 F6 검사는 실제 브라우저가 아니라 HTTP GET으로 서버 응답만 확인하므로 이름과 설명을 HTTP 통합 검사로 바로잡았다.

## 교사 화면 업로드 연결 후속 구현 — 2026-11-02

- 교사용_프로그램/game-hub.html 및 game-hub.js에 매니페스트가 선언한 자원팩 ZIP 다중 선택을 연결했다. 각 파일은 브라우저에서 SHA-256과 선언 바이트 수가 일치해야 업로드되며, 자원팩이 캐시되기 전에는 모듈 설치 버튼을 사용할 수 없다. 파일은 개별 application/zip PUT으로 전송되어 50MiB 팩을 게임 ZIP base64 본문에 합치지 않는다.
- 서버/game_api.py의 설치 검수·설치 JSON 상한은 72MiB로 조정했다(50MiB ZIP의 base64 확장 허용). 자원팩 업로드 API는 교사 인증, Content-Type, 요청 크기, ZIP 구조, SHA-256, 저장 상한을 검증한다. game_installer는 동일 digest ZIP을 로컬 archive cache에서 검색한다.
- tests/test_eduworld_resource_pack_followup2.py의 실제 HTTP 핸들러 PUT 전달, 교사 권한/해시 업로드 API 검사와 업로드 캐시를 통한 실제 모듈 설치 검사를 포함해 Python 7개 묶음 90/90 통과. tests/test_game_hub.js 교사 화면 검사 12/12 통과. UI 검사는 Node 가상 DOM에서 업로드 순서와 요청 본문을 확인한 것으로, 실제 브라우저 렌더링 검수는 아니다.
- 온라인 Cloud Run 경계에는 자원팩의 전용 수집·digest 검증·릴리스 연결·런타임 제공 API가 없다. 기존 GCS 기반 게임 패키지 저장 경로만으로는 해당 검증과 게임 세션 권한 연결이 보장되지 않는다. Cloud Run 자원팩은 연결 전까지 fail-closed 404로 유지하며, 운영 배포/Phase 5 완료는 보류한다.

## 남은 온라인 연결 차단 항목

cloud/games_runtime.js는 컨테이너에 이미 존재하는 서버/data/resource_packs/mappings/<game>.asset_manifest.json만 게임 프로세스에 전달한다. cloud/Dockerfile에는 resource pack 저장 디렉터리나 설치 초기화가 들어 있지 않다. cloud/server_game_service.py는 서버 게임 package.zip 저장/조회만 제공하며 별도 자원팩 artifact 업로드·해시 고정·버전 취득 경로가 없다. Gateway/API에도 권한 확인 후 게임 자원팩을 제공하는 asset-provider 경로가 확인되지 않았다.

따라서 Cloud Run에서 자원팩 매핑은 현재 만들어지지 않는다. 이번에 fail-closed를 적용했기 때문에 online game은 연결 전까지 pack assets에 대해 404를 내며, 운영에 배포하면 안 된다. 이미지에 모든 자원팩을 기본 포함하는 것으로 우회하지 않는다. 다음 구현에는 마켓플레이스 릴리스에 고정된 pack identity/digest, 별도 보관·취득, 실행 세션 권한 검증, Cloud Run 캐시/수명, 로컬 설치와 동일한 hash/path 검증 및 cloud integration 테스트가 필요하다.

이 작업에서는 GCP bucket/IAM, 운영 API, production trust key, 배포, Git commit/push를 변경하지 않았다. 실제 브라우저에서 GLB/텍스처/실내/에디터를 렌더링하는 검수도 완료하지 않았다.

## 검증

- 7개 Python 테스트 묶음: **90/90 통과**; 교사 UI Node 묶음: **12/12 통과** (총 **102/102**)
- Graphify 최신 색인: **40,438 노드 / 85,423 엣지 / 1,988 커뮤니티**.
- 상세 집계: .mece/runs/g4-resource-pack-install-20261102/codex-final-review/summary.json
- 실행 요약: .mece/runs/g4-resource-pack-install-20261102/codex-final-review/test-summary.md
