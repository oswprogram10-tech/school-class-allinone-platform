# 학교 관리자 화면 개편 결과 (2026-12-07)

계획: [`school-admin-redesign-plan-2026-12-07.md`](school-admin-redesign-plan-2026-12-07.md) · 개편 전 점검: [`school-admin-screen-audit-2026-12-07.md`](school-admin-screen-audit-2026-12-07.md)

- 개편 전 화면: [`school-admin-screens-2026-12-07/`](school-admin-screens-2026-12-07/)
- 개편 후 화면: [`school-admin-screens-2026-12-07-after/`](school-admin-screens-2026-12-07-after/) (휴대폰 390 · 태블릿 768 · 노트북 1280 · 데스크톱 1920, 휴대폰 44장, 나머지 크기는 휴대폰 메뉴 화면을 빼고 43장. `00a`~`00d`는 첫 화면과 확대 전환)
- 모든 화면은 로컬 에뮬레이터와 합성 자료(가상 학교·교사·학생)로 찍었습니다. 실제 운영 사이트와 실제 자료에는 접속하지 않았습니다.
- 교사 가입 신청 승인·반려는 로컬 가짜 등록 서버로만 확인했습니다. 비활성화·사용 중지·승인 취소는 확인 대화상자까지만 찍고 「취소」했습니다.

## 1. 한눈에 보기

| 항목 | 개편 전 | 개편 후 |
|---|---|---|
| 이동 방식 | 위에서 아래로 긴 한 페이지, 상단 버튼 4개 | 첫 화면은 「식물 도판」(줄기·잎 그림)만. 가지를 누르면 그 잎·열매가 화면 가득 커지며 그 항목 화면으로 바뀜(주소 `#todo` 등 유지). 「전체 식물 보기」로 돌아감 (9절) |
| 첫 화면 | 학교 현황 숫자 | 식물 도판만. 승인 대기가 있으면 할 일 가지가 붉은 봉오리로 펼쳐진 채 보임 |
| 휴대폰·태블릿 | 상단바 깨짐, 가로 스크롤 90px | 휴대폰은 「메뉴」 버튼 하나 + 세로 줄기 목록, 태블릿은 큰 식물 도판(10절). 가로 스크롤 0px |
| 승인·반려 | 확인 없이 바로 처리, 결과 안내가 곧 사라짐 | 누구를 승인하는지 이름·이메일을 보여 주는 확인 대화상자, 결과는 화면 아래 알림 띠로 남음 |
| 점검 모드 | 안내 없음, 눌러야 거절됨 | 황토색 점검 띠 + 막힌 버튼은 회색과 이유 표시 |
| 학교 등록 신청 | 빈칸 오류는 브라우저 말풍선, 성공 뒤에도 양식이 그대로 | 「씨앗 심기」 3단계 그림, 칸마다 오류 문구, 성공하면 완료 화면 |

## 2. 측정 비교

같은 측정 스크립트로 잰 값입니다. 개편 전은 크기마다 12개 화면, 개편 후는 크기마다 대화상자·알림을 뺀 24개 화면을 쟀습니다(화면이 늘었는데도 문제 수는 줄었습니다).

| 크기 | 가로 넘침 (전 → 후) | 누를 영역 44px 미만 | 24px 미만 | 13px 미만 글자 | 대비 4.5:1 미만 |
|---|---|---|---|---|---|
| 휴대폰 390 | 90px → **0px** | 32 → **18**¹ | 0 → **0** | 304 → **0** | 2 → **0** |
| 태블릿 768 | 0 → **0px** | 41 → **0** | 3 → **0** | 304 → **0** | 2 → **0** |
| 노트북 1280 | 0 → **0px** | 41 → **0** | 3 → **0** | 304 → **0** | 2 → **0** |
| 데스크톱 1920 | 0 → **0px** | 41 → **0** | 3 → **0** | 304 → **0** | 2 → **0** |

- ¹ 휴대폰의 18건은 모두 같은 한 곳, 로그인 뒤 상단의 「생각쑥쑥」 글자 링크(높이 30px)가 18개 화면에서 한 번씩 세어진 것입니다. 학교 이름과 메뉴 버튼에 자리를 주려고 일부러 줄였고, 최소 기준 24px은 넘습니다.
- 화면 겹침은 확인 대화상자와 아래 알림 띠가 내용 위에 뜨는 경우뿐입니다(의도한 겹침).
- 브라우저 콘솔에 남은 것은 로그인 전 세션 확인의 401 응답과 점검 서버의 503 응답뿐입니다. 화면 스크립트 오류는 없습니다.

## 3. 문제별 결과

개편 전 점검 문서의 문제 번호를 따릅니다. 화면 링크는 개편 후 캡처입니다.

### 심각 (S)

| 번호 | 문제 | 결과 | 화면 |
|---|---|---|---|
| S1 | 휴대폰 상단바 깨짐 | **해결.** 상단을 「생각쑥쑥 · 학교 이름 · 메뉴」 한 줄로 줄이고, 어두운 화면·앱 목록·로그아웃은 메뉴 안으로 | [phone/04](school-admin-screens-2026-12-07-after/phone/04-todo-first-screen.webp), [phone/29](school-admin-screens-2026-12-07-after/phone/29-phone-menu-open.webp) |
| S2 | 휴대폰 가로 스크롤·오른쪽 잘림 | **해결.** 4개 크기 모두 가로 넘침 0px. 교사 표는 휴대폰에서 카드로 바뀜 | [phone/05](school-admin-screens-2026-12-07-after/phone/05-todo-full.webp), [phone/17](school-admin-screens-2026-12-07-after/phone/17-teachers.webp) |
| S3 | 처리 결과 안내가 바로 사라짐 | **해결.** 화면 아래 알림 띠. 성공은 6초 뒤 사라지고 오류는 닫을 때까지 남음. 화면 읽기 프로그램이 읽어 줌 | [laptop/07](school-admin-screens-2026-12-07-after/laptop/07-approved-notice.webp), [laptop/09](school-admin-screens-2026-12-07-after/laptop/09-rejected-notice.webp) |
| S4 | 승인·반려가 확인 없이 처리, 버튼이 붙어 있음 | **해결.** 승인은 이름·이메일을 보여 주는 확인 대화상자. 반려는 카드 안에 사유 칸이 펼쳐지고 「반려 확정」 | [laptop/06](school-admin-screens-2026-12-07-after/laptop/06-dialog-approve.webp), [laptop/08](school-admin-screens-2026-12-07-after/laptop/08-reject-reason-open.webp) |
| S5 | 점검 모드 안내 없음 | **해결.** 점검 띠 + 교사 비활성화·사이트 승인 버튼을 막고 이유 표시. 교사 가입 승인은 그대로 가능 | [laptop/35](school-admin-screens-2026-12-07-after/laptop/35-maintenance-todo.webp), [laptop/36](school-admin-screens-2026-12-07-after/laptop/36-maintenance-teachers.webp) |
| S6 | 급한 일이 첫 화면에 안 보임 | **해결.** 첫 화면(식물 도판)에서 할 일 가지가 붉은 봉오리와 대기 건수로 펼쳐져 보임. 처음에는 대기가 있으면 「할 일」 화면부터 열었지만, 사용자 요청으로 첫 화면은 식물만 두도록 바꿈(9절) | [laptop/00a](school-admin-screens-2026-12-07-after/laptop/00a-plant-first-screen.webp) |

### 보통 (M)

| 번호 | 문제 | 결과 | 화면 |
|---|---|---|---|
| M1 | 지표 설명에 개발용 용어 | **해결.** 서버 문구(`cloud/school_admin.py`)를 쉬운 말로. 카드에는 한 줄, 「자세히」에 정확한 기준 | [laptop/24](school-admin-screens-2026-12-07-after/laptop/24-stats.webp) |
| M2 | 학급 이름 중복 「3학년 1반 (3 1)」 | **해결.** 이름만 표시, 학년별로 묶음 | [laptop/20](school-admin-screens-2026-12-07-after/laptop/20-classes.webp) |
| M3 | 버튼 색의 뜻이 섞임 | **해결.** 세 종류만: 승인·저장 초록 채움 / 일반 테두리 / 되돌리기 어려운 동작 붉은 테두리 + 확인 | [laptop/15](school-admin-screens-2026-12-07-after/laptop/15-sites.webp), [laptop/17](school-admin-screens-2026-12-07-after/laptop/17-teachers.webp) |
| M4 | 누를 영역이 작음 | **해결.** 버튼·링크 44px 이상(휴대폰 상단 글자 링크 한 곳만 30px, 위 2절) | — |
| M5 | 글자가 작음 | **해결.** 13px 미만 글자 0개. 본문 15px, 보조 14px | — |
| M6 | 대화상자 빨간 버튼 대비 부족 | **해결.** 공용 `app-dialog.css`는 그대로 두고 `school-admin.css` 안에서만 덮어씀 | [laptop/18](school-admin-screens-2026-12-07-after/laptop/18-dialog-deactivate-teacher.webp) |
| M7 | 교사·신청 줄 정보 배치 | **해결.** 이름(굵게) 아래 이메일, 긴 주소는 칸 안에서 줄바꿈 | [phone/17](school-admin-screens-2026-12-07-after/phone/17-teachers.webp) |
| M8 | 「불러왔습니다」 안내가 늘 떠 있음 | **해결.** 평상시 안내는 없애고 처리 결과만 알림 띠로 | — |
| M9 | 학급 명단·좌석 패널 | **해결.** 「좌석」·「명단」 탭, 좌석표 위 「교탁」 띠, 경로 「학급 / 3학년 1반」과 돌아가기 | [phone/21](school-admin-screens-2026-12-07-after/phone/21-class-seats.webp), [laptop/22](school-admin-screens-2026-12-07-after/laptop/22-class-roster.webp) |
| M10 | 태블릿 숫자 카드 3+2 빈칸 | **해결.** 태블릿·노트북은 위 3장, 아래 2장을 넓게 채워 빈칸 없음. 휴대폰은 2열에 마지막 카드를 한 줄 전체로. 데스크톱은 5장 한 줄 | [tablet/24](school-admin-screens-2026-12-07-after/tablet/24-stats.webp) |
| M11 | 학교 등록 신청 화면 | **해결.** 「씨앗 심기」 3단계, 필수·선택 표시, 칸마다 오류 문구, 성공 시 완료 화면 | [laptop/37](school-admin-screens-2026-12-07-after/laptop/37-apply-form.webp), [laptop/38](school-admin-screens-2026-12-07-after/laptop/38-apply-empty-submit.webp), [laptop/40](school-admin-screens-2026-12-07-after/laptop/40-apply-success.webp) |

### 낮음 (L)

| 번호 | 문제 | 결과 | 화면 |
|---|---|---|---|
| L1 | 빈 상태가 밋밋함 | **해결.** 빈 표 머리글·빈 그래프를 그리지 않고, 한 줄 안내와 다음 할 일 | [laptop/32](school-admin-screens-2026-12-07-after/laptop/32-empty-stats.webp), [laptop/33](school-admin-screens-2026-12-07-after/laptop/33-empty-todo.webp) |
| L2 | 큰 화면 좌우 빈 공간 | **해결.** 도판(왼쪽 40%)과 내용 칸이 화면 폭을 나눠 씀 | [desktop/04](school-admin-screens-2026-12-07-after/desktop/04-todo-first-screen.webp) |
| L3 | 시각을 초까지 표시 | **해결.** 「오늘 오후 2:35」, 「12월 5일 오전 9:10」 | — |
| L4 | 상단 「앱 목록」 링크 | **해결.** 상단에서 빼고 도판 아래와 휴대폰 메뉴 안으로 | — |
| L5 | 어두운 화면 | **해결.** 「밤의 도판」 색. 어두운 화면 버튼도 다른 버튼과 같은 모양 | [laptop/27](school-admin-screens-2026-12-07-after/laptop/27-dark-todo.webp), [phone/28](school-admin-screens-2026-12-07-after/phone/28-dark-class-seats.webp) |
| L6 | 로그인 만료 안내가 작음 | **해결.** 입력칸 위 눈에 띄는 띠. 만료 시 오류 없이 로그인 화면으로 돌아감 | [laptop/30](school-admin-screens-2026-12-07-after/laptop/30-session-expired.webp) |

## 4. 키보드와 화면 읽기 프로그램

- 도판의 실제 구조는 목록(`role="tree"`)이고 줄기·잎 그림은 그 뒤에 그리는 장식입니다. 그림이 없어도 모든 기능을 쓸 수 있습니다.
- 위·아래·Home·End로 가지를 옮기고, 오른쪽·왼쪽으로 가지를 펼치고 접고, Enter·Space로 엽니다. Tab 순서에는 가지 하나만 들어갑니다([laptop/26](school-admin-screens-2026-12-07-after/laptop/26-keyboard-tree-focus.webp)).
- 가지를 열면 내용 칸 제목으로 초점이 옮겨지고, 다시 그리기 뒤에도 초점이 같은 자리에 남습니다.
- 「동작 줄이기」 설정이면 줄기 자라기와 부드러운 스크롤을 끕니다.

## 5. 실행한 테스트

- Node: `test_app_dialog`, `test_public_korean_labels`, `test_z1_screen_cleanup`, `test_app_launcher` — 30개 통과
- Python: `test_design_tokens`, `test_school_applications_public`, `test_school_admin_dashboard`, `test_school_admin_teachers`, `test_branch_web_ui_release`, `test_external_links`, `test_school_admin_firestore_emulator` — 122개 통과. `test_school_admin_firestore_emulator`는 에뮬레이터 연결 환경 변수가 있을 때만 도는 시험이라 2개 모두 건너뜀

## 6. 계획과 달라진 점

계획 문서 11절에 적었습니다. 요약: 도판 코드는 새 파일 대신 `school-admin.js` 안에 둠(배포 스크립트가 세 파일만 올림), 신청 화면은 `school-admin.css`를 함께 씀, 태블릿은 처음에 세로 줄기 목록이었다가 큰 도판으로 바꿈(10절), 외부 사이트 가지 위치 이동, 교사 잎 4명까지, 노트북 숫자 카드 3+2열(아래 2장을 넓혀 빈칸 없음), 로그인 뒤 전환은 줄기 자라기 0.6초.

## 7. 남은 일과 주의할 점

- **배포할 때 함께 올려야 하는 파일**: `school-apply.html`·`school-apply.js`가 이제 `school-admin.css`를 씁니다. 학교 관리자 전용 배포 스크립트(`scripts/publish_school_admin_pages.py`)는 `school-admin.html/.css/.js`만 올리므로, 그 스크립트만 쓰면 신청 화면이 옛 HTML에 새 CSS가 붙어 모양이 깨집니다. 신청 화면 두 파일도 같이 올려야 합니다. (예전 `school-apply.css`는 지웠습니다.)
- **교사 가입 신청은 가짜 등록 서버로만 확인**: 실제 등록 서버(thinkgrow-admin)와의 연결은 바꾸지 않았지만, 배포 전 실제 흐름 확인은 별도 승인을 받아 진행해야 합니다.
- **`graphify update .` 미실행**: 이 작업 환경에 graphify가 설치돼 있지 않습니다. 출처를 확인하지 않은 패키지를 새로 설치하지 않았습니다. 다음에 graphify가 있는 곳에서 한 번 실행해 주세요.
- **명조체**: 글꼴 파일을 추가하지 않았으므로 그림 번호의 기울인 명조체는 기기에 명조체가 있을 때만 보입니다.
- main 반영과 배포는 하지 않았습니다.

## 8. 추가: 잎 그림을 자세히 (2026-12-07)

사용자 요청으로 도판 기호를 식물 도감 그림처럼 자세히 다시 그렸습니다. 크기는 그대로라 가지 이름 자리와 측정값은 바뀌지 않습니다. 개편 후 화면 캡처는 새 그림으로 다시 찍었습니다.

| 기호 | 쓰는 곳 | 더한 것 |
|---|---|---|
| 잎 | 교사 가지, 교사별 잎(비활성은 회색 잎) | 잎자루, 아랫면 그늘, 주맥과 곁맥 3쌍, 윗면 빛 |
| 둥근 잎 | 학년 잎 | 손바닥 모양 잎맥, 그늘, 빛 |
| 봉오리 | 할 일, 학급 | 꽃받침 두 장, 꽃잎 이음선. 대기 건이 있으면 붉은 봉오리 끝이 살짝 열림 |
| 열매 | 학교 현황 | 꽃받침 자국, 꼭지와 작은 잎, 윤기 |
| 덩굴손 | 외부 사이트 | 끝으로 갈수록 가늘어지는 감김, 작은 잎 |

- 그림 자료는 `school-admin.js`의 `ICON_PARTS` 한 곳에 있습니다. 로그인 새싹과 학교 등록 신청 그림(HTML 안 그림)도 같은 모양을 크기만 바꿔 넣었습니다. 이 두 곳은 줄기에 바로 붙으므로 잎자루를 뺐습니다.
- 어두운 화면에서는 잎맥이 밝은 선으로 바뀌어 잘 보입니다.
- 새 글꼴·그림 파일·라이브러리는 추가하지 않았습니다(모두 SVG 선과 면).

## 9. 추가: 첫 화면은 식물만, 누르면 잎이 화면 가득 (2026-12-07)

사용자 요청: 「맨 처음 메인 화면은 식물 도판만 있게 하고, 항목을 누르면 그 항목의 잎이나 열매가 화면 가득 확대되면서 그 항목의 내용을 보여 줘.」

| 화면 | 바뀐 것 | 캡처 |
|---|---|---|
| 첫 화면 | 로그인하면 식물 도판만 가운데에 보입니다(주소 끝에 `#` 없음). 대기 건이 있으면 할 일 가지가 펼쳐진 채로 보입니다. 휴대폰은 세로 줄기 목록, 태블릿 이상은 큰 도판 그림입니다(10절). | [laptop/00a](school-admin-screens-2026-12-07-after/laptop/00a-plant-first-screen.webp), [tablet/00a](school-admin-screens-2026-12-07-after/tablet/00a-plant-first-screen.webp), [phone/00a](school-admin-screens-2026-12-07-after/phone/00a-plant-first-screen.webp) |
| 확대 전환 | 가지(잎·봉오리·열매·덩굴손, 교사별 잎, 학년 잎, 할 일의 작은 봉오리)를 누르거나 Enter를 누르면, 그 그림이 제자리에서 커지며 화면 가운데로 오고 마지막에 그 색이 화면을 채웁니다(약 0.6초). 이어서 내용이 떠오릅니다. | [laptop/00b](school-admin-screens-2026-12-07-after/laptop/00b-zoom-growing.webp), [laptop/00c](school-admin-screens-2026-12-07-after/laptop/00c-zoom-filled.webp) |
| 항목 화면 | 커진 그림이 화면 뒤에 깔리고, 내용은 그 위 종이 카드에 나옵니다. 카드 맨 위에 「전체 식물 보기」 버튼과 「그림 n · 이름」. 머리줄의 학교 이름을 눌러도 식물로 돌아갑니다. | [laptop/00d](school-admin-screens-2026-12-07-after/laptop/00d-teachers-after-zoom.webp), [laptop/32](school-admin-screens-2026-12-07-after/laptop/32-empty-stats.webp), [laptop/27](school-admin-screens-2026-12-07-after/laptop/27-dark-todo.webp) |
| 돌아오기 | 「전체 식물 보기」나 브라우저 뒤로 가기로 식물로 돌아오면 방금 연 가지에 키보드 초점이 놓입니다. | [laptop/26](school-admin-screens-2026-12-07-after/laptop/26-keyboard-tree-focus.webp) |

- **머리줄과 경계 없음**: 첫 화면에서는 맨 위 머리줄(생각쑥쑥·학교 이름·버튼)의 배경과 아래 경계선을 없애, 머리줄까지 도판 한 장 안에 들어가 보입니다. 아래 숫자 줄(교사 n명 · 학급 n개 …)도 배경과 경계선을 없앴고, 창이 화면 높이를 채워 숫자 줄이 맨 아래에 붙습니다. 식물 크기는 화면 높이에 맞춰 한 화면에 모두 들어오게 했습니다. 항목 화면도 같은 방식입니다. 머리줄과 숫자 줄의 배경과 경계선을 없앴고, 커진 잎은 창 전체 뒤에 깔리되 위아래 끝에서 종이색으로 서서히 사라집니다. 그래서 머리줄과 숫자 줄의 글자는 종이 위에 놓여 대비가 그대로입니다.
- **동작 줄이기**: 기기에서 「동작 줄이기」를 켜면 확대 없이 바로 바뀝니다.
- **바로 가는 주소**: `#teachers`, `#classes/학급ID` 같은 주소로 열면 확대 없이 그 항목 화면이 바로 열립니다.
- **글자 대비**: 내용 카드는 불투명 종이라서 뒤의 그림 때문에 글자가 흐려지지 않습니다. 다시 잰 측정값은 2절과 같습니다(가로 넘침 0, 13px 미만 글자 0, 대비 미달 0).
- **바꾼 것**: 첫 화면에서 할 일로 바로 가던 동작(S6 처음 해결안)을 없앴습니다. 항목 사이를 옮기려면 식물로 한 번 돌아와야 합니다.

## 10. 추가: 태블릿 첫 화면도 큰 식물 그림 (2026-12-07)

사용자 요청: 「태블릿 첫 화면도 큰 식물 그림으로 바꿔 줘.」

| 화면 | 바뀐 것 | 캡처 |
|---|---|---|
| 태블릿 첫 화면 | 폭 768px 이상이면 노트북과 같은 큰 식물 도판을 그립니다(전에는 1024px 이상만). 세로 태블릿(768×1024)에서는 도판이 화면 높이를 거의 채웁니다(약 620×740px). 세로 줄기 목록은 이제 휴대폰(768px 미만)에서만 씁니다. | [tablet/00a](school-admin-screens-2026-12-07-after/tablet/00a-plant-first-screen.webp) |
| 태블릿 확대 전환·항목 화면 | 노트북과 같습니다. 가지를 누르면 잎이 화면 가득 커진 뒤 항목 카드가 뜹니다. | [tablet/00b](school-admin-screens-2026-12-07-after/tablet/00b-zoom-growing.webp), [tablet/00d](school-admin-screens-2026-12-07-after/tablet/00d-teachers-after-zoom.webp) |

- **함께 고친 것: 펼친 가지의 이름표 겹침.** 식물을 화면 높이에 맞춰 줄이면서(9절), 낮은 화면(노트북 1280×800, 1024×768, 가로로 든 태블릿·휴대폰)에서 가지를 펼치면 작은 잎·봉오리의 이름표(높이 44px)가 서로 겹쳤습니다. 이제 가지를 펼치면 그 가지의 이름표가 겹치지 않을 크기(할 일 약 550px, 학급 약 590px, 교사 약 640px 폭)까지만 식물을 키웁니다. 아무 가지도 펼치지 않았을 때는 전처럼 한 화면에 들어갑니다. 대기 건이 있어 할 일이 펼쳐진 첫 화면은 낮은 노트북에서 아래로 조금 스크롤됩니다.
- **확인한 크기**: 768×1024, 820×1180, 1023×768, 1024×768, 1280×800, 1440×900, 1600×1000, 가로 휴대폰 844×390에서 할 일·교사·학급 가지를 하나씩 펼쳐 이름표 겹침 0, 가로 넘침 0, Enter로 확대 전환 동작, 화면 오류 0. 어두운 화면(768)도 같습니다. 4개 크기 전체 다시 찍기 측정값은 2절과 같습니다.
