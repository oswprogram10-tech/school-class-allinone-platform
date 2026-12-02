# 게임 플랫폼 계획 — 스팀처럼 다루기 (2026-11-15)

목표: 게임을 본 앱 코드와 떼어 내어, **버전이 있는 독립 패키지**로 올리고·검사하고·배포하고·회수한다.
범위: 공통 문항 퀴즈(question-quiz)는 앱에 남긴다. 브라우저 게임 6개(drawer-sort, shape-clippers, edu-road, colorful-lab, fraction_blitz, word_match)부터 옮긴다. 게임은 **게임 전용 저장소 1개**에 모은다.

---

## 1. 지금 상태 (코드로 확인함)

### 1-1. 샌드박스 적용 여부

| 경로 | 무엇이 나가나 | 샌드박스 | 네트워크 제한 | 인증 |
|---|---|---|---|---|
| `GET /api/games/{id}/content/*` (`cloud/game_routes.py` 143~157) | 교사가 올린 정적 게임 | `CSP: sandbox allow-scripts allow-forms` 있음 | **없음** (default-src·connect-src 미지정 → 아무 주소나 호출 가능) | **없음** — `serve_module_content`(`cloud/game_service.py:3602`)는 요청자를 받지 않음. `gameModules` 상태가 installed면 누구나 받음 |
| Hosting `/play/**` (`cloud/firebase.json`) | 기본 게임 일부 | `sandbox allow-scripts allow-forms` 있음 | `default-src 'self' 'unsafe-inline' data: blob:; connect-src 'self'` | 정적 공개 + `Access-Control-Allow-Origin: *` |
| Hosting `/games/**` | fraction_blitz, word_match | **없음** (SDK 쿠키 때문에 같은 출처 필요) | 전역 헤더뿐 (`frame-ancestors 'self'; object-src 'none'; base-uri 'self'`) | 정적 공개 |

### 1-2. 회수(revoke) 구멍
- `start_game`은 **서버 게임만** 상태를 다시 확인한다. 정적 게임은 공유를 취소해도 교사별 복사본(`gameModules`)이 남아 계속 실행된다.
- 정적 게임은 `gameSubmissions → gameShares → 교사마다 gameModules 복사본` 구조라, 한 번 퍼지면 일괄로 막을 방법이 없다.

### 1-3. 악성코드 검사
- `cloud/installer_security.py`의 ClamAV 검사는 **설치 파일(.exe/.msi/.apk)에만** 쓰인다(`cloud/class_materials.py` `check_code_signature`).
- 게임 업로드(HTML/JS)는 **AV 검사가 전혀 없다.** 일반 문서도 검사 없이 "clean"으로 표시된다.
- 컨테이너에는 `freshclam --daemon --checks=12`로 ClamAV DB가 갱신되고, DB가 48시간보다 오래되면 scanner_unavailable 처리된다 → 이 장치는 게임에 그대로 재사용 가능.

---

## 2. 샌드박스 계획 (단계 S)

### S0. 샌드박스 점검 자동화 (먼저)
게임이 나가는 모든 경로에 대해 아래를 검사하는 테스트를 만든다. 지금 상태가 실패로 드러나야 하고, 각 단계가 끝날 때마다 통과로 바뀐다.
- 응답 헤더에 `Content-Security-Policy: sandbox`가 있는가 (`allow-same-origin` 없음).
- `default-src`·`connect-src`가 지정돼 있고, 외부 주소가 허용 목록 밖이면 막히는가.
- `frame-ancestors`가 앱 출처만인가.
- 로그인하지 않은 요청, 다른 학급 요청, 회수된 게임 요청이 거부되는가.
- 브라우저 확인: 게임 iframe 안에서 `document.cookie`, `parent.document`, `localStorage`, 외부 `fetch`가 실패하는가 (로컬 서버 + 브라우저 창으로 확인).

### S1. 게임 전용 출처 분리
- 게임 파일은 앱과 **다른 출처**(예: 별도 Hosting 사이트 `games-<프로젝트>.web.app` 또는 별도 도메인)에서 내보낸다.
- 출처가 다르면 샌드박스가 뚫려도 앱 쿠키·DOM에 닿지 못한다. `/games/**`가 같은 출처를 요구하던 문제(SDK 쿠키)는 S3의 결과 통로로 대체한다.

### S2. 실행 셸(호스트 페이지)
- 앱 쪽에 게임 실행 셸 페이지 하나를 둔다. 셸이 `<iframe sandbox="allow-scripts allow-forms">`로 게임 출처를 띄운다.
- 셸만 앱 세션을 가지며, 게임에는 **짧은 실행 토큰**(세션·학생·게임 버전에 묶임, 수 분 만료)만 넘긴다.

### S3. 강한 CSP
게임 출처 응답 헤더:
```
Content-Security-Policy: sandbox allow-scripts allow-forms;
  default-src 'self' data: blob:; script-src 'self'; style-src 'self' 'unsafe-inline';
  connect-src 'none'; frame-ancestors <앱 출처>; object-src 'none'; base-uri 'none'
```
- 게임은 네트워크를 직접 쓰지 않는다. 결과·저장은 `postMessage`로 셸에 보내고 셸이 API를 부른다(5장).
- `unsafe-inline` 스크립트는 허용하지 않는다(6개 게임 이전 때 인라인 스크립트를 파일로 뺀다).

### S4. 인증·학급 범위가 있는 콘텐츠 URL
- 콘텐츠 요청은 실행 토큰(또는 서명 URL)을 요구한다. 토큰에는 학급·게임·버전이 들어 있고, 서버는 매 요청에서 확인한다.
- `serve_module_content`에 요청자/토큰 인자를 추가하고, 없으면 401.

### S5. 회수가 즉시 반영
- 실행 시작과 콘텐츠 요청 때마다 **제품·버전 상태**를 다시 읽는다(정적 게임 포함).
- 회수된 버전은 새 실행이 막히고, 진행 중인 실행은 다음 콘텐츠 요청에서 끊긴다.

---

## 3. 악성코드 검사 계획 (단계 M) — 4개 도구 모두 사용

| 도구 | 라이선스 | 언제 | 무엇을 | 결과 처리 |
|---|---|---|---|---|
| **ClamAV** | GPL-2.0 (별도 프로세스로 실행, 코드 결합 없음) | 업로드 직후, 자동 | 패키지 안 **파일 하나하나** | 탐지 시 즉시 거부. DB 48h 초과·실행 실패 시 "검사 불가"로 보류(통과 아님) |
| **YARA-X** (VirusTotal) | BSD-3 | 업로드 직후, 자동 | HTML/JS/JSON 파일 | 우리가 고른 JS 규칙(채굴기, 난독화 eval, 피싱 폼, 외부 비콘 등). 높은 등급 → 거부, 낮은 등급 → 검토자에게 표시 |
| **GuardDog** (Datadog) | Apache-2.0 | 검토 단계, 자동 실행 | 패키지 전체 (`package.json` 의존성 포함) | 위험 신호 목록을 검토 화면에 증거로 첨부. 단독으로 거부하지 않음 |
| **retire.js** | Apache-2.0 | 검토 단계, 자동 실행 | 포함된 JS 라이브러리 버전 | 알려진 취약 라이브러리 목록을 증거로 첨부. 심각도 high 이상은 승인 전에 고치게 요구 |

규칙 출처
- 사용: Neo23x0/signature-base(DRL 1.1 — 출처 표기 필요, `THIRD_PARTY_NOTICES`에 기록), imp0rtp3/js-yara-rules, 직접 작성 규칙.
- 쓰지 않음: AGPL 도구, PolyForm-Noncommercial 규칙 세트.

운영
- 4개 도구는 기존 보안 컨테이너(`security-entrypoint.sh`)에 함께 설치하고, 버전을 고정한다.
- 검사 결과는 버전 문서에 `scan_report`(도구별 버전·규칙 버전·결과·시각)로 저장한다. 규칙이 갱신되면 이미 승인된 버전도 다시 검사할 수 있게 한다(재검사에서 걸리면 자동 회수 후보로 표시).
- 검사 도구가 하나라도 동작하지 않으면 **승인하지 않는다**(fail closed).
- 로컬·CI 테스트: EICAR 테스트 파일, 일부러 만든 의심 JS 표본, 깨끗한 게임 6개로 통과/거부를 확인한다.

---

## 4. 패키지·제품·버전 (단계 P)

- **제품(product)** 1개에 **버전(version)** 여러 개. 버전은 불변이며, 승인된 버전의 파일은 **공유 산출물 1벌**만 저장한다(교사별 복사본 없음).
- 교사 라이브러리(`teacherGameLibrary`)는 제품 id와 "최신 승인 버전 따라가기/버전 고정"만 기록한다.
- 버전 상태: `uploaded → scanning → in_review → approved → (revoked)`. 실행은 approved만.
- 패키지 형식: zip 안에 `manifest.json`(id, version, 진입 파일, 필요한 권한, SDK 버전, 저작자) + 정적 파일. 파일 수·크기 상한, 허용 확장자 목록.
- 기존 `gameSubmissions/gameShares/gameModules` 데이터는 이전 스크립트로 제품·버전으로 옮기고, 옛 경로는 읽기 전용으로 남겼다가 제거한다.

## 5. 공통 SDK 구조 (단계 R)

모든 게임은 같은 SDK(`thinkgrow-game-sdk`) 하나로만 앱과 대화한다. 게임은 네트워크·쿠키·앱 화면에 직접 닿지 않고, 실행 화면(셸)이 SDK 메시지를 받아 확인한 뒤 API를 부른다.

```
[게임 iframe (게임 출처, sandbox)]  --postMessage-->  [실행 화면 셸 (앱 출처)]  --세션 쿠키-->  [API]
        thinkgrow-game-sdk                              메시지 검증·권한 확인·토큰 확인
```

### 5-1. SDK 기능 목록 (v1)

| 기능 | 방향 | 설명 | 필요한 권한 |
|---|---|---|---|
| `ready()` → 시작 정보 | 게임→셸→게임 | 실행 id, 별칭, 언어, 게임 설정값, 모드. 실명·학번·이메일은 넘기지 않음 | 없음 |
| `reportProgress(p)` | 게임→셸 | 진행도(0~1), 단계 | `progress` |
| `submitResult(r)` | 게임→셸 | 점수, 최대 점수, 정답 수, 소요 시간. 한 실행에 최종 1회 | `result` |
| `saveState(obj)` / `loadState()` | 양방향 | 이어 하기 저장 (크기 상한, 예: 32KB) | `save` |
| `onPause` / `onResume` / `onEnd` | 셸→게임 | 교사가 멈춤·종료할 때 알림 | 없음 |
| `reportError(e)` | 게임→셸 | 게임 오류 기록 (개인정보 없이) | 없음 |
| `exit()` | 게임→셸 | 게임이 스스로 끝냄 | 없음 |

### 5-2. 메시지 형식과 버전 호환
- 모든 메시지는 `{ sdk: 'thinkgrow', v: <정수>, id: <요청 id>, type, payload }`. 응답은 같은 `id`로 돌아온다.
- 게임의 `manifest.json`에 `"sdk": "1"`처럼 SDK 주 버전을 적는다.
- 셸은 **현재 주 버전과 그 바로 앞 주 버전**을 받아 준다. 주 버전 안에서는 기능 추가만 하고, 바꾸거나 빼지 않는다.
- 셸은 `payload`를 스키마로 검사한다(타입·범위·크기). 틀리면 거부하고 `reportError`처럼 기록만 남긴다.

### 5-3. 권한 선언
- `manifest.json`의 `"permissions": ["result", "progress", "save"]`에 쓰는 기능을 선언한다.
- 선언하지 않은 기능을 부르면 셸이 거부한다. 검토 화면에 선언된 권한이 표시되고, 권한이 늘어난 새 버전은 검토자가 다시 확인한다.

### 5-4. 셸의 검증 규칙
- 메시지의 `event.origin`이 게임 출처이고, `event.source`가 자기가 띄운 iframe인지 확인한다.
- 실행 토큰(학급·학생·게임 버전·만료 시각)이 유효할 때만 API를 부른다. 만료되면 결과 저장을 막고 게임에 알린다.
- 요청 횟수 상한(예: 진행 보고 초당 1회, 결과 1회)을 둔다.
- 게임에서 온 값은 그대로 믿지 않는다. 점수는 최대 점수 이하인지 등 서버에서도 다시 확인한다.

### 5-5. SDK 배포 위치
- SDK 소스는 게임 저장소 `sdk/`에 두고, 버전 태그 `sdk@<version>`으로 릴리스한다.
- 게임은 SDK 파일을 **자기 패키지 안에 포함**한다(외부 CDN 금지, CSP `script-src 'self'`와 맞춤).
- 셸 쪽 검증 코드는 앱 저장소(`cloud/site/`)에 있고, SDK와 같은 메시지 스키마 파일을 공유한다(게임 저장소에서 스키마를 복사해 오는 스크립트 + 일치 확인 테스트).

### 5-6. 로컬 개발용 가짜 실행 화면
- 게임 저장소 `tools/dev-shell/`: 앱 없이 게임을 iframe으로 띄우고, 시작 정보를 가짜로 넣고, 받은 메시지를 화면에 보여 준다.
- 실제와 같은 CSP·sandbox 헤더로 띄워서, 로컬에서 되는 게임이 실제에서도 되게 한다.

### 5-7. SDK 테스트
- SDK 단위 테스트: 메시지 형식, 응답 대기 시간 초과, 버전 표기.
- 셸 테스트: 다른 출처에서 온 메시지, 형식이 틀린 메시지, 선언하지 않은 권한, 만료 토큰, 결과 2회 제출, 점수 범위 밖 → 모두 거부.
- 브라우저 확인: 실제 게임 1개(drawer-sort)로 시작→진행→결과 저장→교사 화면 반영.

### 5-8. 기존 게임 바꾸기
- fraction_blitz·word_match의 쿠키 기반 SDK 호출을 새 SDK로 바꾼다.
- drawer-sort·shape-clippers·edu-road·colorful-lab은 결과 저장 방식을 확인해 새 SDK `submitResult`로 맞춘다.

## 6. 게임 전용 저장소 (단계 G)

- 저장소 1개(이름 예: `thinkgrow-games`)에 `games/<id>/`, `sdk/`, `tools/`(패키징·로컬 검사 스크립트).
- 각 게임은 자기 `manifest.json`과 버전을 가진다. 태그 `<id>@<version>`으로 릴리스.
- 출시 흐름: 저장소에서 패키지 빌드 → 업로드 API → 4개 도구 검사 → 검토 → 승인. **앱 배포 없이** 게임만 갱신된다.
- 새 저장소 만들기는 사용자 승인 후에 한다.

## 7. 브라우저 게임 6개 이전 (단계 T)

1. **한 개 먼저**: drawer-sort(외부 의존 적고 결과 저장이 단순)로 전 과정을 끝까지 통과시킨다 — 패키징, 4개 검사, 검토, 게임 출처 배포, 셸 실행, 결과 저장, 회수.
2. 나머지 정적 게임: shape-clippers, edu-road, colorful-lab.
3. SDK를 쓰는 게임: fraction_blitz, word_match (같은 출처 쿠키 → postMessage 결과 통로로 교체).
4. 6개가 모두 새 경로로 돌면 앱의 `/play/**`, `/games/**` 복사본과 `BUILTIN_GAMES`의 해당 항목을 제품 참조로 바꾼다.
   - T4(코드): 플랫폼 게시자 계정의 승인된 제품이 있으면 기본 게임 6개가 제품 경로로 돌고, 없으면 복사본으로 돈다. 운영 절차는 `runbooks/builtin-products.md`. T5(복사본·옛 쿠키 SDK 삭제, S0의 T 알려진 구멍 닫기)는 운영에 제품 6개를 올린 뒤에 한다.
   - T5 완료: 클라우드 Hosting의 `/play/<4개>/**`·`/games/**`·`/game_sdk.js`와 옛 미니게임 SDK 서버 경로를 지웠다. 기본 게임 6개는 제품으로만 돌고(제품이 없으면 `BUILTIN_PRODUCT_UNAVAILABLE`), 게임 사이트에는 `404.html`만 있다. LAN(설치판) 원본은 그대로다.

---

## 8. 진행 순서와 완료 기준

| 순서 | 단계 | 완료 기준 |
|---|---|---|
| 1 | S0 샌드박스 점검 테스트 | 현재 구멍(인증 없음, 네트워크 무제한, `/games/**` 샌드박스 없음, 회수 미반영)이 테스트 실패로 드러남 |
| 2 | 보안 구멍 긴급 수정 (S4, S5) | 콘텐츠 URL 인증·학급 확인, 정적 게임 회수 즉시 반영 — 기존 구조에서 먼저 막음 |
| 3 | M 검사 파이프라인 | 4개 도구가 컨테이너에서 돌고, EICAR·의심 표본은 거부, 깨끗한 게임은 통과 |
| 4 | P 제품·버전 + 공유 산출물 | 업로드→검사→검토→승인→실행이 새 구조로 동작, 교사별 복사본 없음 |
| 5 | S1~S3 게임 출처 + 셸 + CSP, R 공통 SDK | S0 테스트 전부 통과, SDK·셸 거부 테스트 통과, 가짜 실행 화면에서 drawer-sort 동작 |
| 6 | G 게임 저장소 (승인 후 생성) | 저장소에서 빌드한 패키지가 업로드·승인됨 |
| 7 | T 게임 6개 이전 | drawer-sort 먼저, 이후 5개 |

각 단계는 별도 PR로, 두 CI 단계를 로컬에서 돌려 통과한 뒤 병합한다. 실제 배포(Cloud Run·Hosting·새 Hosting 사이트)는 사용자가 한다.

## 9. 사용자 결정이 필요한 것
- 게임 출처로 쓸 주소(Firebase 추가 Hosting 사이트 vs 별도 도메인).
- 게임 전용 저장소 생성(이름·공개 여부).
- 재검사에서 걸린 승인 버전을 자동 회수할지, 검토자 확인 후 회수할지.

## 10. 완료 기록(2026-12-02)

- 브라우저형 게임 6개(단계 T)는 이 문서 7장대로 플랫폼 제품이 됐다. T4·T5까지 끝났고, 기본 게임 6개는 제품으로만 돈다. 운영 절차는 [기본 게임 제품 실행 절차서](runbooks/builtin-products.md)에 있다.
- 서버형 게임 5종(골목·도넛·피코·에듀런 3D·EduWorld 3D)은 이 문서가 아니라 [서버형 게임 5종 분리 계획](server-games-separation-plan-2026-11-20.md)으로 옮겼다. 마켓의 서버형 제품으로 2026-12-01에 전환을 끝냈다.
- 근거: 분리 계획 8장 진행 기록, [서버형 게임 5종 전환 실행 설명서](runbooks/server-games-separation.md) 6-5절.
