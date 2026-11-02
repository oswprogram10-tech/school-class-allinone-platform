# Codex 검토: G4 자원팩 설치 연결

검토일: 2026-11-02 (Asia/Seoul). 대상 worktree: C:/Users/oswtv/Documents/Codex/thinkgrow-g4-boundary-20261101.
브랜치 codex/g4-server-game-runtime-boundary-20261101, HEAD 69cce2c729f05a3e2daa246e5a3a077420492201의 미커밋 결과를 검토했다.

판정: **완료 불인정 / 최종 릴리스 통합 보류**. Antigravity의 REPORT.md를 덮어쓰지 않고 이 독립 검토로 정정한다. G4 전체 미완료, 6단계 미착수를 유지한다.

## 직접 재실행한 검사

신규 test_eduworld_resource_pack_lifecycle.py: 13/13 PASS, 건너뜀 0. 그러나 이 검사는 설치된 서명 서버 모듈, 생성기→v2 검사기 연결, 실제 동시 설치, 재사용 팩 내용 변조, 필수 카탈로그 요청을 확인하지 않았다. PASS가 보고된 전체 수용 범위의 완료를 뜻하지 않는다.

추가 재현 6건은 모두 임시 합성 자료·시험 키·임시 설치 폴더에서 실행했다. 원문은 .mece/runs/g4-resource-pack-review-20261102/reproductions.json이다. 실제 학생 자료·기존 DB·운영 키를 열거나 바꾸지 않았고 배포·GCP 작업은 하지 않았다.

## 통합을 막는 재현된 문제

### R1 [P1] 설치 직후 서명된 게임이 무효가 된다

서버/game_installer.py:458이 서명 검증 후 staging의 asset_manifest.json을 새로 쓴다. 서버/game_crypto.py의 기존 digest는 이 파일을 포함한 모든 패키지 파일을 서명하므로 결과가 원래 서명과 달라진다.

재현: 임시 신뢰 키로 서명한 node_builtin 모듈은 설치 전 verify=True, install_module success=True, 설치 후 verify=False(다이제스트 불일치)였다. GameRegistry(load_builtins=False)는 그 게임을 등록하지 않았다. 새 검사의 모듈은 unsigned static이어서 이 문제를 놓친다.

수정 방향: 호스트가 생성하는 로컬 절대 경로 매핑을 서명 패키지 바깥의 호스트 관리 상태로 두고 서명된 release/pack 매핑에서 검증해 재구성한다. 서명 검사를 완화하거나 사용자 PC에서 자동 재서명해 우회하지 않는다.

### R2 [P1] 생성기가 만든 자원 의존성이 자체 v2 계약을 통과하지 않는다

scripts/create_eduworld_resource_packs.py:162,173의 산출물은 artifact={archive_sha256,byte_length} 및 total_packs를 쓴다. packages/contracts/game-module-v2.schema.json은 artifact={kind,path,sha256,bytes}를 요구하고 total_packs를 허용하지 않는다.

재현: generate_resource_packs의 결과를 정상 v2 예시 manifest에 넣고 validate_v2_schema를 호출하면 두 팩 모두 필수 필드 누락/추가 필드 위반으로 거절된다. 즉 ZIP 생성, v2 검사, v1 설치가 서로 다른 계약을 사용한다.

수정 방향: 생성기·schema·checker·런타임 validator·설치 입력을 하나의 정식 표현으로 통일하고, artifact 위치/아카이브 해시/길이/서명/파일 목록까지 실제 검증한다. 구버전 호환성과 v2→실제 설치 연결을 시험한다. additionalProperties 제한만 해제해 해결하지 않는다.

### R3 [P1] 동시 설치에서 다른 게임의 공유 팩 참조가 사라진다

서버/game_resource_packs.py:315–371의 commit_packs/release_packs는 공유 JSON의 read-modify-write를 동시 실행 보호 없이 처리한다. 임시 파일 교체는 참조 갱신 트랜잭션을 보장하지 않는다.

재현: A가 참조를 읽은 직후 B의 설치 commit을 끝내고 A의 commit을 재개했다. 두 commit이 성공했지만 참조는 [game-a@1.0.0]만 남았다. A를 제거하면 B가 사용하는 팩 디렉터리까지 삭제됐다.

수정 방향: 서로 다른 프로세스까지 보호하는 잠금 또는 트랜잭션으로 활성화·참조·삭제를 조정하고, 실제 설치 인스턴스/보존된 rollback release/실행 중 참조도 구분한다. 손상된 refs를 빈 목록으로 간주해 정리를 진행하지 않는다. 중간 실패·프로세스 종료 후 복구도 검증한다.

### R4 [P1] 같은 길이로 변조한 팩이 정상으로 재사용된다

서버/game_installer.py:441은 기존 팩을 재사용할 때 존재 여부와 길이만 확인한다. 자원 매핑과 Node 서빙 경로에서도 선언된 파일 해시를 확인하지 않는다.

재현: A에 팩을 설치한 뒤 모델 파일을 같은 바이트 수의 X로 바꾸었다. B는 아카이브를 주지 않아도 그 팩을 정상 설치로 재사용했다. 실제 SHA256은 원래 선언과 다르다.

수정 방향: 재사용·활성화·실행/서빙의 신뢰 경계에서 내용 무결성과 경로/링크/팩 루트 containment를 보장한다. 크기 확인을 서명된 내용 검증으로 표현하지 않는다. 변조된 공유 캐시는 거절하고 다른 설치의 정상 상태를 손상하지 않게 복구한다.

### R5 [P1] 자원팩 모드가 필수 카탈로그를 404로 막는다

experiments/eduworld-3d-prototype/server.cjs:120–127은 assets/ 전체를 자원팩 매핑에서만 찾는다. 기존 STATIC에 있는 assets/asset-catalog.json도 예외 없이 차단된다. 현재 계획의 팩 목록에는 이 카탈로그가 없고, src/assets.js:308은 이 파일을 fetch한다.

재현: 자원 매핑을 주입한 실제 Node 프로세스에서 /assets/asset-catalog.json은 404 FILE_NOT_FOUND였다. 모델 GLB/PNG 두 파일의 HTTP 200 검사는 전체 에디터 로딩을 확인하지 못한다.

수정 방향: 서명된 기본 실행 모듈의 카탈로그와 검증된 팩 파일을 명시적으로 구분해 모두 제공한다. 누락 팩이 원본 개발 assets나 외부 CDN으로 돌아가는 fallback은 계속 막는다. 추출한 실제 실행 모듈에서 카탈로그→모델→텍스처→실내/에디터를 브라우저로 확인한다.

### R6 [P1] 압축 해제 한도를 데이터를 읽은 뒤 검사한다

서버/game_resource_packs.py:151에서 zf.read(info)로 전체 데이터를 메모리에 해제한 뒤 32MiB 합계를 검사한다. 큰 압축 폭탄은 거절 전에 메모리를 소비할 수 있다.

재현: 테스트 한도를 32바이트로 축소한 합성 64바이트 ZIP에서 ZipFile.read가 먼저 호출된 뒤 초과 오류가 발생했다. 실제 거대 파일을 만들거나 메모리를 고갈시키지 않았다.

수정 방향: ZIP 중앙 목록의 개수/파일별 크기/누적 크기 등을 먼저 검사하고, 스트림 읽기에도 실제 바이트 수 상한을 강제한다. 압축 비율·암호화/특수 파일·중복/정규화 경로·검사 후 교체에 대한 규칙도 통일한다.

## 추가로 완료 근거가 없는 범위

- 지정된 제출 폴더에는 summary.json과 test_results.log 두 파일만 있으며 전체 61팩 ZIP 및 실제 생성 보고서가 제출되지 않았다. 새 완결성 검사는 기존 계획 JSON의 수치를 읽는다. 현재 자산을 생성·검증한 증거와 구분해야 한다.
- Node 검사는 원본 저장소 server.cjs에 임시 매핑을 직접 주고 실행한다. 설치된 서명 모듈을 공통 앱에서 시작한 검사가 아니며 WebGL로 해석 가능한 실제 모델/텍스처의 브라우저 오프라인 검수도 아니다.
- 인계 baseline과 비교해 온라인 gateway/service/routes는 바뀌지 않았다. 일반 설치 API는 새 archive 인자를 전달하지 않는다. 온라인 자원 제공 및 일반 앱 설치 흐름의 연결 완료 근거가 없다.
- 실패한 업데이트의 이전판 유지와 사용자가 선택하는 정상 업데이트 후 이전판 rollback은 다른 시나리오다. 후자의 실제 경로/보존/실행 중 팩 참조 검수가 없다.
- 팩별 signing_key_id 표기만으로 신뢰 검증이 되지 않는다. 부모 릴리스와 팩의 서명 신뢰 모델 및 실제 검증 경로가 필요하다. production key 등록/최종 release-lock은 계속 Codex 범위다.

## 후속

CORRECTIONS.md를 Antigravity에 전달해 설치 연결 담당 범위 안에서 보완한다. 기존 미커밋 코드/인계 baseline을 되돌리지 않고 문제를 수정한다. Codex는 수정 보고 이후 재검수하고, 실제 완료 조건을 통과한 뒤 최종 릴리스 통합을 진행한다. 최종 서명/lock 등록만으로 위 문제를 해결한 것으로 처리하지 않는다.
