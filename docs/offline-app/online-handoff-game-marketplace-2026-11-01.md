# 온라인 담당 인계 — 모든 게임 무료 마켓 선택 설치

> 후속 GitHub 재조사: [최신 분석·실행 계획](game-modularization-plan-2026-11-01.md)을 우선 참조한다. 이 문서의13종·마켓플레이스·예제설치불가 판정은 통합브랜치 기준이다. 원격 최신 main은12종·marketplace.py 부재·예제 can_install=True여서 별도 보정이 필요하다.

2026-11-01 사용자 결정. 설계/인계만 작성했으며 온라인 소스 수정·게시·서버 자원 생성·게임 제거·운영 배포는 하지 않았다.

- 온라인판과 설치판 모두 게임은 기본 0개. 기존 기본13종과 신규/제작중 게임을 개별 ID·version·상태로 마켓 관리. 준비된 게임은 무료 다운로드/설치하며 결제 요구 없음. 미완성·미검증은 상태를 명시하고 실행 가능으로 꾸미지 않음.
- 대상 경계: cloud/game_service.py BUILTIN_GAMES·설치/rollback 거부, cloud/marketplace.py 게임 가격/접근 분기, cloud/games_runtime.js SPECS, game_content.py 공용게임 정의, scripts/firebase_prepare.py의 STATIC_MODULES/게임복사, firebase_deploy.py/Docker 선택, 온라인 관제·/play·학생 배정 경로.
- 앱의 게임 목록만 숨기지 않고 새계정/새학급 기본설치와 실제 payload·런타임 선포함을 각각 제거하는 전환계획 필요. 새 game registry/선택설치권한·불변 game image/package·호환host 계약을 도입한다. 직접URL/옛티켓으로 미설치 게임 실행 우회 금지.
- 기존 수업·답안·게임기록·설치본·정상 진행 세션 보존. 기존 builtin ID를 새 install ID·판본에 대응하고 검토된 전환 전 일괄삭제/재설정 금지. 수업중 판본 고정, 개별 업데이트/rollback·기록schema 호환.
- 무료라는 결정은 게임 유형에 적용. 기존 PortOne 테스트 결제/다른 문제자료의 정책을 무단 삭제/변경하지 않음. 학생/교사 인증·학교권한·서명/콘텐츠검사는 무료여도 유지.
- 서버형은 온라인에서 승인 실행환경으로, 오프라인은 교사 PC에서 받은 모듈로 실행. 임의 업로드 서버게임 격리는 여전히 차단/미검증. 현재5종은 기본번들 결합을 풀어야 함.
- 실시간 교사현황은 기본 진행/점수/완료/연결+문항별응답/오답 전부 포함. 이벤트영속·순번·중복/재전송·source 구분. 학생단독은 나중에 전달.

조사 상세: [모듈 조사](research-games-modularity-2026-11-01.md). 온라인 저장소/설치판 저장소는 두 GitHub repo로 분리하며 명칭·실제추출/생성/push는 추후 작업이다.
