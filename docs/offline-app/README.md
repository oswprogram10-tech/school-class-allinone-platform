# 생각쑥쑥 설치형 오프라인 앱 조사·설계

작성일: 2026-10-30 KST. 앱 구현·설치·실기기 검증 전.

실제 조사 저장소: `C:\Users\oswtv\Documents\Codex\thinkgrow-platform-integration`.
브랜치: `codex/integrate-remote-main-20261019`.
확인 HEAD: `6e0067037f4ff89fa22eeab7878badca28998944`.
시작 상태: 추적 파일 변경 없음, 기존 미추적 항목 76개. 모두 보존했다.

루트 AGENTS.md, README.md, cloud/README.md, docs/architecture.md와 .mece/WAVE.md를 읽었다. 업무 소스·자료·DB·키·인증서·배포·브랜치를 변경하지 않았다. 이 문서들은 실제 저장소를 조사한 결과이며 채팅 기본 폴더를 구현 저장소로 사용하지 않는다.

온라인은 설치 없이 서버 중심으로 운영한다. 쿠키·일반 HTTP 캐시와 의도적 수업·답안 로컬 DB를 구분한다. 현재 온라인 B09의 IndexedDB·서비스 워커는 원래 온라인 세션이 안전하게 분리해야 한다. 기존 미전송 초안 회수 전 삭제하지 않는다.

오프라인은 교사 Windows 앱과 학생 Windows·Android·iPad 설치형 앱이다. 교실망, 모든 망이 없는 학생 단독 학습, 온라인 복귀를 모두 지원하는 설계다. 첫 출시는 준비된 자료·첨부·답안·교사 수합·수동 채점과 호환 게임이다. 새 수업·문항·과제의 오프라인 제작은 후속이다.

권고안은 Tauri 2 공통 셸과 네이티브 SQLite·파일·보안 저장소다. 교사 Windows 앱에서 기존 Python·Node 런타임을 재사용하고, 학생 앱에는 이 서버들을 이식하지 않는다. 모바일 필수 기능 검증을 통과해야 확정하며 Capacitor를 대안으로 둔다.

최신 배포 보고서는 2026-10-30 Cloud Run think-grow-api-00049-hqw와 Hosting 출시 1793319106448000을 기록한다. 이번 세션에서 운영 상태를 재실측하지 않았다. 이관 v3·알림·게임 변경은 배포됐지만 실제 교사 자료 이관 미수행, 알림 발송 키 부재, 임의 업로드 서버 게임 격리 실행 차단/미검증 상태는 유지한다.

사용자는 Windows·Android·iPad를 보유한다. iPad는 당장 사용할 수 없다. 모델·OS·Mac·배포 계정·MDM은 미확인이다. 설치형 앱의 실제 기기 검증은 모두 미실행이다.

| 요구 | 문서 |
|---|---|
| A. 기능 대응 | [기능표](feature-matrix.md) |
| B. 기술·배포 | [기술안](technology-and-distribution.md) |
| C. 공통 저장·전송 | [계약](storage-and-sync-contract.md) |
| D·E. 배치·개발·검수 | [단계별 계획](implementation-and-validation.md) |

이전 상세 계획의 브라우저 IndexedDB는 앱 SQLite·암호화 첨부로, 서비스 워커는 설치 번들로, origin 간 전달은 명시적 전송 저널로 대체한다. 7일은 자격 유효기간이며 미전송 자료를 삭제하는 TTL이 아니다. 3수업·50/150 MB는 기존 브라우저 참고 예산으로 남기고 설치형 예산은 사용자 확인 전 제안으로 다룬다. 도메인 구매를 전제하지 않는다.

검수 근거는 [source-evidence.json](source-evidence.json)에 기록했다. 27개 온라인 라우트를 포함한 주요 파일 46개의 SHA-256과 함수·API 선언을 확인했으며, 문서 내부 링크 오류는 0건이다. 제품 동작 시험·native 빌드·운영 접속·실기기 검수 결과가 아니다.

최종 확인 시 공유 체크아웃에서 다른 작업의 변경이 관측됐다: tests/run_eduworld_perf_phase2.js와 .mece/runs/game-execution-phase2-20261030/의 eduworld-perf-result.json/.md, server-game-lifecycle-result.json/.md. 이 세션은 해당 파일을 수정하지 않았으며 변경을 그대로 보존했다. 시작 시와 최종 상태의 차이를 이번 문서 작업의 소스 변경으로 간주하지 않는다. HEAD와 브랜치는 위 기준을 유지했다.
