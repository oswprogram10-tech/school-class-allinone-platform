# 2026-11-25 통합 배포 순서표

11-18 배포(API `00081-9n5`, 앱 Hosting `a62833aef9e5037c`) 뒤 main에 쌓인 것을 모두 올린다.

- 교사 메뉴 정리 M1~M15
- 버튼 유리·로그인 잎 연출
- 랜딩
- 학부모 책
- 마켓 표지·인기
- 게임 관제실
- 게임 정리 T5
- 서버 게임 분리 준비(V1~V5, S1·S2, V3b~V3d)
- 게임 문항 세트

서버형 게임 스위치는 **켜지 않는다**. 5종 전환은 `docs/game-modules/runbooks/server-games-separation.md` 2절부터이며, 따로 한다.

- 기준 커밋: `main` (`bdf67549` 이후)
- 전체 로컬 CI(도커 제외)는 2026-11-25에 돌렸다. 결과는 맨 아래에 있다.

## 표시

- **[Claude]** 에이전트가 한다.
- **[사용자]** 사용자가 직접 PowerShell에서 실행한다. 실서버를 바꾸는 명령이다.
- PowerShell 5.1에는 `&&`가 없다. 한 줄씩 실행한다.
- 모든 명령은 `D:\ThinkGrow-Work\thinkgrow-school-apply`에서 실행한다.

## 0. 시작 전

1. **[사용자] 수업이 없는 시간에 한다.** T5로 기본 게임 복사본이 사라진다. 그래서 복사본으로 열려 있던 게임 방은 학생이 들어갈 수 없게 된다. 배포 뒤에는 교사가 방을 닫고 다시 열어야 한다.
2. **[Claude] 기본 게임 6개가 '제품 사용'인지 확인했다.** `builtin_products.py --status`를 2026-11-25에 실행했고, 엔진 5종은 '엔진으로 실행 중'이었다.
3. **[사용자] 관리자 콘솔에서 합성 검증 학교를 준비한다.** **API를 점검 상태로 올리기 전에** 끝낸다. 점검 중에는 학교 관리자를 만들 수 없다.
   - 학교 이름: `합성 운영검증 학교 20261125-통합배포`. 내일 하면 `20261126-`으로 시작하게 한다. 둘 다 허용해 두었다.
   - 이 학교에 **학교 관리자를 지정**한다.
   - 1자리 교사 초대를 만들고, 메모를 `합성 운영시험 전용 · 시험 후 철회`로 단다.
   - 학교 id(`sch_…`)와 초대 코드를 적어 둔다. 6번에서 쓴다.

## 1. 이미지 빌드

- **[Claude]** `python scripts/firebase_deploy.py build`를 실행한다. Cloud Build에서 새 API 이미지를 만든다.
- 실서버에는 영향이 없다.
- 이번 빌드부터 `cloud/marketplace_covers.py`와 `cloud/marketplace_popular.py`가 이미지에 들어간다. CI가 찾은 누락이다.
- 2026-11-25 결과: 성공. 이미지는 `api@sha256:33d25da1e10b58cb0bb59840e991a1e9f9e6b453387c92598efebc94a6f72bec`(소스 `00242d12fa5b2e49`).

## 2. Hosting 파일 만들기

- **[Claude]** `python -B scripts/firebase_prepare.py`를 실행한다.
  - 앱 사이트 파일은 `dist/firebase/hosting`에 생긴다.
  - 게임 사이트 파일은 `dist/firebase/games-hosting`에 생긴다. T5 뒤라 `404.html` 하나만 있다.
- 2026-11-25 결과: 앱 사이트 파일 414개, 게임 사이트 파일 1개.
- 실서버 파일 목록과 비교했다(읽기만 함).
  - 앱 사이트에서 사라지는 파일:
    - `/__/firebase/*`: Firebase가 자동으로 내보내는 파일이다.
    - T5 기본 게임 복사본 22개
    - `/교사용_프로그램/inquiry.css`: X5a에서 지웠고, 쓰는 곳이 없다.
  - 앱 사이트에 새로 생기는 파일: 39개
  - 게임 사이트에서 사라지는 파일: T5 복사본과 그 도우미 스크립트뿐이다.

## 3. Firestore 색인

**[사용자]**
```powershell
firebase.cmd deploy --only firestore:indexes --project schoolclassscorecheck --config cloud/firebase.json
```
- 게임 자료 나눔(S1)이 복합 색인 3개를 더했다(`gameContentShares`). 색인이 없으면 나눔 목록 조회가 실패한다.
- 색인은 만들어지는 데 몇 분 걸린다. Firebase 콘솔 → Firestore → 색인 화면에서 '사용 설정됨'이 되는지 본다.
- 규칙(`cloud/firestore.rules`)은 10-17 이후 바뀌지 않았으니 올리지 않는다.
- 되돌리기: 새 색인은 남겨 두어도 해가 없다.

## 4. API를 점검 상태로 올리기

**[사용자]**
```powershell
python scripts/firebase_deploy.py deploy
```
- 새 리비전이 점검(maintenance) 상태로 뜬다. 이전 리비전 `think-grow-api-00081-9n5`는 되돌릴 곳으로 기록된다.
- 토큰을 받다가 45초 시간 초과가 나면 한 번 더 실행한다. D: 드라이브가 느려서 처음 불러오기가 오래 걸리는 탓이다.

## 5. Hosting: 게임 사이트 먼저, 그다음 앱 사이트

**[사용자]**
```powershell
firebase.cmd deploy --only hosting:games-schoolclassscorecheck --config firebase.production.json --project schoolclassscorecheck
```
```powershell
firebase.cmd deploy --only hosting:schoolclassscorecheck --config firebase.production.json --project schoolclassscorecheck
```
- 반드시 사이트 이름을 붙인다. `--only hosting`만 쓰면 두 사이트가 함께 올라간다.
- 앱 사이트는 이번에 **전체**를 올린다. 11-18처럼 파일 몇 개만 고르는 방식이 아니다. 랜딩, 교사 화면, 학부모 화면, 마켓, 게임 관제실이 모두 바뀌기 때문이다.

## 6. 검증하고 켜기

**[사용자]** 0-3에서 적은 값을 넣는다.
```powershell
python scripts/live_school_signup_probe.py --base-url https://schoolclassscorecheck.web.app --school-id <sch_…> --invite-code <초대 코드> --verify-release --activate-after
```
- 합성 학교로 가입·승인·로그인 흐름을 확인한다. 통과하면 새 리비전을 켠다(active).
- 실패하면 스크립트가 이전 리비전으로 트래픽을 되돌린다.

## 7. 배포 뒤 확인

**[Claude]** 모두 읽기만 한다.
- 앱 사이트에서 다음 주소가 404인지 본다: `/play/drawer-sort/index.html`, `/games/fraction_blitz/index.html`, `/game_sdk.js` (T5).
- 게임 사이트의 헤더를 본다: CSP가 `sandbox allow-scripts allow-forms`로 시작하는지, `frame-ancestors https://schoolclassscorecheck.web.app`인지.
- `builtin_products.py --status`가 0-2와 같은지 본다.
- 서버형 게임 스위치 4개가 여전히 없거나 0인지 본다.
- 실서버 화면을 본다: 랜딩, 교사 로그인(잎 연출), 대시보드. 학생 화면은 맨 마지막에 별도 탭에서 본다. 교사로 로그인한 탭에서 학생 화면을 열면 교사가 로그아웃된다.

**[사용자]** 기본 게임 하나와 엔진 게임 하나(예: donut)로 방을 열고, 학생 한 명으로 들어가 본 뒤 닫는다.

## 2026-11-25 배포 결과

- **API**: `think-grow-api-00083-dvk`가 active이고 트래픽 100%다.
  - 이미지는 `sha256:33d25da1…`이고, 동시 요청은 80이다.
  - 서버형 게임 스위치는 없다.
  - 되돌릴 곳은 `00081-9n5`이다.
- **앱 Hosting**: `14ddb09c09f70cfb`. 실서버 파일이 빌드 묶음 414개와 같다.
- **게임 Hosting**: `3618c2a5c3cc4f5e`. `404.html`만 있고, CSP·헤더는 위에 적은 값이다.
- **Firestore 색인**: `gameContentShares` 3개를 올렸다. 확인할 때는 만드는 중이었다.
- **검증**: `docs/live-school-signup-release-2026-11-25.json`에 기록했다.
  - 63개 항목이 통과했고, 합성 자료 정리도 확인했다.
  - 합성 학교는 `sch_nX-ML9cdU-M_D3No`이다.
- **T5**: 앱 사이트의 `/play/…`, `/games/…`, `/game_sdk.js`가 모두 404다. `builtin_products.py --status`는 배포 전과 같다.
- **화면**: 첫 화면(새 랜딩)과 교사 로그인 화면이 열린다. 로그인 전에 나는 콘솔 오류는 세션 확인의 401뿐이다.
- **진행 중 있었던 일**:
  - 합성 학교에 학교 관리자를 지정하기 전에 점검 상태로 올렸다. 점검 중에는 지정이 거부되어 트래픽을 `00081`로 되돌렸다가 다시 올렸다.
  - 검증 명령에 학교 id를 잘못 넣어 한 번 실패했다. 실패하면 스크립트가 `00081`로 되돌리므로 다시 `deploy`를 했다.
  - 그 사이 몇 분 동안은 새 화면이 옛 API로 돌았다.
- **확인하지 못한 것**:
  - 교사로 로그인한 뒤의 실제 화면(잎 연출, 메뉴, 마켓, 게임 관제실)
  - 학생·학부모 화면
  - 게임 방 열기와 입장. 0절의 [사용자] 확인 항목이다.

## 되돌리기

- API:
  ```powershell
  gcloud run services update-traffic think-grow-api --to-revisions think-grow-api-00081-9n5=100 --region us-central1 --project schoolclassscorecheck
  ```
- 앱 사이트: Firebase 콘솔 → Hosting → `schoolclassscorecheck` → 출시 기록에서 `a62833aef9e5037c`(11-18)로 롤백한다.
- 게임 사이트: 같은 화면의 `games-schoolclassscorecheck` 출시 기록에서 이전 버전으로 롤백한다.

## 알아 둘 것

- 이미 승인된 업로드 게임 중 인라인 스크립트(`<script>코드</script>`, `onclick=`)가 있는 것은 강한 CSP 때문에 돌지 않을 수 있다. 자세한 내용은 `game-origin-site.md`의 GAME-TP 절에 있다.
- 첫 화면(랜딩)에서 운영자 로그인 링크가 빠졌다(LAND-2). 운영자 콘솔 주소는 따로 쓴다.

## 2026-11-25 전체 로컬 CI 결과 (도커 제외)

- **고친 실제 문제 (1건)**: 배포 이미지 목록에서 `marketplace_covers.py`와 `marketplace_popular.py`가 빠져 있었다. 그대로였다면 서버가 켜지지 않았다.
- **옛 화면을 기대하던 시험 (9곳)**: 지금 화면에 맞췄다.
  - 랜딩 운영자 링크
  - 학부모 책
  - 관제실 링크 이름
  - SDK 결과 줄과 `mistakes`
  - 교육과정 저장 문구
  - 짧은 화면의 설정 메뉴
  - 온라인 전용 스크립트 이름
  - 390px 넘침 검사 두 곳(창 크기를 바꾼 뒤 메뉴 막대가 맞춰질 때까지 기다리게 함)
- **이 PC 탓 (고치지 않음)**:
  - 첫 실행 때 시험 서버가 늦게 켜졌다. 다시 돌리면 통과한다.
  - TLS 시험의 5초 대기를 넘었다. 60초로 늘리면 통과한다.
  - 백업 에뮬레이터의 25초 마감을 넘었다. 늘리면 통과하고, 실서버에서는 이어서 하기가 된다.
  - `pdf.mjs` 줄바꿈 차이가 있다(Windows 체크아웃).
  - 리눅스 전용 게임 통합 시험 2개는 돌릴 수 없다.
  - 한글 글자 인식 시험은 tesseract가 없어서 건너뛰었다.
- **원래 있던 실패 (이번 작업과 관계없음)**:
  - `test_design_tokens::test_cloud_games_uses_essay_tokens_and_theme`
  - `test_utility_modules_x2::test_no_fixed_colors`
- **돌리지 않음**: 컨테이너 확인(Docker). 사용자가 이번에는 빼기로 했다.
