# 업로드 게임 악성코드 검사 도구 (GAME-M)

교사가 올리는 정적 게임 패키지(zip)를 검사하는 도구 4개입니다. 모두 별도 프로세스(또는 샌드박스 라이브러리)로 실행하며, 업로드된 코드는 실행하지 않습니다. 구현은 `cloud/game_scanning.py`, 규칙은 `cloud/scan_rules/game_js.yar`.

| 도구 | 고정 버전 | 릴리스 날짜 | 라이선스 | 실행 방식 | 단계 |
|---|---|---|---|---|---|
| ClamAV | Debian bookworm `clamav` 패키지(2026-11-16 컨테이너 시험에서 1.4.6) + freshclam 일일 DB | 해당 없음 | GPL-2.0 | `clamscan` 별도 프로세스(코드 결합 없음) | 올릴 때, 승인할 때 |
| YARA-X (`yara-x`) | 1.22.1 (`cloud/requirements.txt`) | 2026-10-26 | BSD-3-Clause | Python 라이브러리 | 올릴 때, 승인할 때 |
| GuardDog (`guarddog`) | 3.2.0 (`/opt/guarddog` 별도 venv) | 2026-08-12 | Apache-2.0 | CLI 별도 프로세스 | 승인할 때 |
| retire.js (`retire`) | 6.1.0 (`/opt/retire`, `--ignore-scripts`) | 2026-10-06 | Apache-2.0 | `node` CLI 별도 프로세스 | 승인할 때 |

고정 기준: 2026-11-16 기준 "14일 이상 전에 나온 최신 릴리스"(기준일 2026-11-02 이전). 같은 날 이후에 나온 yara-x 1.23.0(2026-11-05), retire 6.1.1(2026-11-11)은 제외했습니다.

## retire.js 취약점 목록 출처
- 파일: `jsrepository-v5.json` (retire 6.1.0이 실제로 쓰는 파일명). 출처 `https://raw.githubusercontent.com/RetireJS/retire.js/master/repository/jsrepository-v5.json`.
- 이미지 **빌드 때** 받아 `/opt/retire/jsrepository.json`에 저장하고, 실행 때는 `--jsrepo <로컬 경로>`만 씁니다(런타임 네트워크 없음). 목록이 30일을 넘으면 결과에 `retire_repository_stale`(low) 경고가 붙습니다. 목록 최신화는 이미지를 다시 빌드해야 합니다.

## 동작 요약
- 올릴 때: ClamAV(파일마다) + YARA-X. 걸리면 400 `GAME_SCAN_BLOCKED`, 도구를 쓸 수 없으면 503 `GAME_SCAN_UNAVAILABLE`.
- 승인할 때: ClamAV + YARA-X 재검사 + GuardDog + retire.js. 하나라도 돌지 않거나 ClamAV 탐지·YARA high·retire high/critical이면 승인하지 않는다(409/503). GuardDog 적중은 증거로만 남는다.
- `settings.mode == "cloud"`에서는 `THINKGROW_GAME_SCAN_MODE`와 무관하게 항상 검사한다. 에뮬레이터에서만 기본 `off`.
- GuardDog은 npm registry를 조회하는 메타데이터 규칙을 끄고(`-x`) 소스 규칙만 돌린다. 커널 샌드박스를 먼저 시도하고, 플랫폼이 지원하지 않으면 `--no-sandbox`로 한 번 재시도한다(검사 결과에 `sandbox` true/false 기록). 시작할 때 캐시 갱신용 네트워크 접근을 시도하지만 실패해도 결과에는 영향이 없다.
- 스캐너 프로세스에는 API 비밀값이 들어 있지 않은 최소 환경변수만 전달한다.
- YARA 규칙은 우리가 직접 작성했다(외부 규칙 세트 미사용). 외부 규칙(signature-base 등)을 쓰게 되면 그 라이선스 고지를 이 문서에 추가한다.
