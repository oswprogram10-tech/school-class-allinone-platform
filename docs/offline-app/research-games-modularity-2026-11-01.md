# 전체 게임 무료 선택 설치·독립 수정 가능성 조사

> 후속 GitHub 재조사: [최신 분석·실행 계획](game-modularization-plan-2026-11-01.md)을 우선 참조한다. 이 문서의13종·마켓플레이스·예제설치불가 판정은 통합브랜치 기준이다. 원격 최신 main은12종·marketplace.py 부재·예제 can_install=True여서 별도 보정이 필요하다.

조사일2026-11-01 KST. HEAD `9f3cceeed91b213a7bb729c0662fbea8d4997a06`, 브랜치 `codex/integrate-remote-main-20261019`. 정적 소스/기존 보고서 조사, 새 실행시험/운영조회/게시/배포 없음. 기존 다른 작업 변경 보존. 사용자 결정은 온라인판과 설치판 모두 적용한다.

## 판정

**모듈화 기반은 있으나 모든 게임의 독립 배포·업데이트와 기본 설치 0개는 미완성이다.** 게임 소스를 각각 편집할 수 있는 것과 앱 전체 배포 없이 교사가 특정 판본을 선택 설치·갱신하는 것은 다르다.

| 게임군 | 현재 소스 근거 | 독립 수정/배포 판정 |
|---|---|---|
| 정적 4종: drawer-sort, shape-clippers, edu-road, colorful-lab | 게임_서버/source_games의 개별 package.json, 서버/installed_modules의 개별 manifest/runtime/정적자산 | 소스/산출물은 구분됨. 하지만 firebase_prepare STATIC_MODULES로 전부 호스팅에 기본 포함. 기본 제공 없는 마켓 다운로드는 추가 전환 필요. |
| 서버형 5종: alley8, donut, pico, edu-runner-3d, eduworld-3d | 게임별 서버/화면 폴더. 앞4종 교사용 manifest; EduWorld는 experiments 별도 프로젝트. cloud/games_runtime.js SPECS가 경로/포트 하드코딩 | 개별 소스 편집/프로세스 실행 가능. 중앙 map·Docker/source allowlist·공용 이미지와 결합해 완전 독립 다운로드/판본 전환은 아님. |
| 추가 정적 2종: fraction_blitz, word_match | cloud/game_service.py BUILTIN_GAMES, 게임_서버/games의 정적 경로 | 기존 4종 외에도 기본 목록에 들어감. 개별 manifest·패키징·오프라인 적합성 재검수가 필요. |
| 문항형 2종: question-quiz, class-goal | BUILTIN_GAMES content-game, cloud/game_content.py와 공통 teacher/student 화면 | 공용 실행기의 개별 게임 정의/교수 규칙을 패키지로 분리해야 함. 공용 엔진을 남기더라도 해당 게임을 기본 활성화하지 않음. |
| 마켓의 정적 제출/공유 모듈 | cloud/game_service.py install_module/install_game_share/install_submission/rollback_module/uninstall_module | 소유자별 install ID·hash·서명/승인·이전 판본 복원 기반 있음. 현재 builtin ID 교체/rollback은 명시 거부. 내장13종을 이 흐름에 그대로 넣을 수 없음. |
| 업로드 서버 게임 | cloud/server_game_service.py install_server_game/rollback_server_game, image digest·검토/배포 결속 | 계약은 있지만 실제 격리 실행 미검증·차단 상태 유지. 모든 게임 마켓 수록 요구로 활성화하지 않음. |

온라인 BUILTIN_GAMES의 항목은 위13종(문항2+정적4+서버5+추가정적2)이다. 이것은 모두 학습 품질 검수 완료라는 뜻이 아니다. APPROVED_CATALOG의 quiz-cards/speed-math는 `can_install=False`인 미완성 예시여서 실제 무료 설치 게임으로 세지 않는다. 중복 이름/기타 제작중 게임은 새 마켓 인벤토리에서 ID·상태·출처·판본으로 관리한다.

## 확인한 결합 지점

- cloud/game_service.py get_status는 설치가 없어도 BUILTIN_GAMES를 목록에 합친다. `install_module`은 builtin ID 교체를 `BUILTIN_CANNOT_BE_REPLACED`, `rollback_module`은 `BUILTIN_CANNOT_BE_ROLLED_BACK`으로 거부한다.
- scripts/firebase_prepare.py는 STATIC_MODULES4종과 게임_서버/games를 호스팅에 복사한다. 메뉴만 숨겨 기본 미포함이라고 할 수 없다.
- cloud/games_runtime.js SPECS와 서버/game_runtime.py GAMES, 서버/game_registry.py BUILTIN_LEGACY_MODULES가 기존 게임 경로와 연결된다. .dockerignore·scripts/firebase_deploy.py도 게임 원본/자산을 허용 목록으로 선택한다.
- 서버/game_registry.py는 descriptor/runtime/manifest 발견 경계, game_installer.py는 서명/경로/크기 검사와 install/uninstall 경계를 제공한다. 기존 로컬 installer에도 50MiB ZIP/200MiB 해제·파일1000개 한도가 있어 대형 EduWorld 패키지에 그대로 적용할 수 없다. 검증을 없애지 말고 자산 분할·허용 예산을 설계한다.
- cloud/marketplace.py의 게임/서버게임 검색·다운로드와 결제 권한 분기가 함께 존재한다. 2026-10-31 배포 보고서에는 PortOne 테스트 결제 코드 배포·환경 off·실제 결제 미실행이 기록된다. 사용자 게임 무료 결정은 게임 유형에 적용하며 문제 자료 등 다른 상품의 가격 정책을 임의 변경하지 않는다.
- 정적 manifest의 persists_data=false는 자체 업무 DB가 없다는 뜻이다. 교사에게 학습기록이 자동으로 간다는 보장이 아니며 공통 이벤트 브리지·수신 확인을 게임별로 연결해야 한다.

## 목표 전환

1. 공식 마켓 인벤토리에 위13종·제작중 게임을 모두 수록하되 `준비됨/검수중/미완성/격리실행차단/플랫폼미지원`을 구분. 완료되지 않은 게임에 설치 가능 표시 금지. 무료 게임은 결제·구매 없이 받아야 하며 인증/배정/신뢰검사는 유지.
2. 신규 계정·새 학급의 설치 게임0개, 새 설치파일의 게임 콘텐츠0개. 교사가 무료 설치→수업 배정→학생에게 정확한 판본/필수자산을 준비하는 흐름. 기존 설치·수업·기록은 보존하고 새 마켓 설치ID/판본으로 대응시킴. 학생에게 교사가 허용하지 않은 게임을 자동 배포하지 않음.
3. 공통 manifest: id/version/digest, module/host API 범위, 지원 OS와 cloud/classroom/solo 모드, entrypoints/runtime, 권한·기록 이벤트 schema, 파일/의존성/라이선스, 기록 DB schema·migration/rollback 호환성. 모드별 검수 없는 지원표시 금지.
4. 원본 하나→게임별 빌드/시험→불변 패키지와 서버 image digest→서명→마켓 판본. 실행중 수업은 기존 판본에 고정, 업데이트는 별도 다운로드/검증 후 교사 확인. 다른 게임/앱 전체를 재배포하지 않아도 게임 개별 판본 교체가 가능해야 완료.
5. 클라우드의 게임 엔진은 요청 시 해당 승인 image/runtime를 실행하고 교사 PC는 승인된 local module을 실행. 기본 앱에는 공통 host·격리·auth·SDK만 둠. 학생 모바일에 Node/native 서버 코드를 설치하는 방식은 사용하지 않음.
6. 설치/제거와 학습기록 수명 분리. 제거해도 미전송 기록/복원자료를 삭제하지 않음. 실패한 업데이트는 검증된 이전 판본으로 복구, 다른 게임과 다른 교사 설치에 영향 없음.
7. 정적 게임도 시작·단계·점수·완료·연결·문항별 응답/오답 이력 전송. WAN/LAN 단절 때 로컬 저장 후 순번·event ID로 재전송. 기록이 없는 항목을 0으로 꾸미지 않음.

## 모바일 배포 조건

[Apple App Review Guidelines 2.5.2/4.7](https://developer.apple.com/app-store/review/guidelines/)는 코드 다운로드 일반 제한과 HTML5/JavaScript 미니게임 예외·추가 의무를 둔다. 따라서 무료 다운로드 게임의 모바일 구현은 mini-game 규칙·권한/정보 제공·콘텐츠 관리 조건을 만족하도록 검토해야 한다. 임의 native plugin 다운로드나 앱 native API 전체 노출을 허용한다고 해석하지 않는다. 가능성/설계 조사이며 스토어 승인/실기기 설치 완료가 아니다.

## 후속 검수 조건

기본 미설치0/게임파일0, 모든 game ID의 마켓 상태, 무료 설치에 결제 요구0, 한 게임 업데이트·실패·rollback이 다른 게임에 영향0, 기존 기록 보존, 진행중 수업 판본 고정, 손상/서명/지원OS/학생범위 검사, 온라인·교실·solo 이벤트 전달과 약30명 교실 부하를 합성/실기기로 분리 검수한다. 이번에는 제품 시험을 실행하지 않았다. 온라인 변경은 [온라인 인계](online-handoff-game-marketplace-2026-11-01.md)에 범위를 남긴다.
