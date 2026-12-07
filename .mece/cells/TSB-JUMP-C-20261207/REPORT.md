# TSB-JUMP-C-20261207 — 숨겨진 카드로 데려가는 동작 조사

## 1. 요약

| 조사 파일 | 다른 카드로 데려가거나 결과를 표시하는 경우 | 해당 없음 | 확인 필요 |
| --- | ---: | ---: | ---: |
| `교사용_프로그램/inquiry.js` | 0 | 19 | 0 |
| `cloud/site/cloud-learning-ui.js` | 4 | 33 | 1 |
| `cloud/site/cloud-class-showcase-ui.js` | 0 | 16 | 0 |
| **합계** | **4** | **68** | **1** |

집계 단위는 아래 표의 경로 행이다. 같은 카드 경계와 처리 목적을 공유하는 버튼 변형·키보드·자동 갱신은 한 행에 묶고 해당 함수와 줄을 함께 적었다. 검색 일치 줄 수나 개별 버튼 개수와는 다르다. 서로 다른 출발 카드에서 결과가 생기는 네 경로는 각각 집계했다.

확정한 네 경로는 모두 **같은 화면의 다른 목록 카드에 처리 결과가 생기는 경우**다. 공유 문제 복사 → 문제은행, 게임 성찰 과제 배포 → 과제·제출 현황, 보충 과제 배정 → 과제·제출 현황, 수업 만들기 → 내 수업이다. 이들 경로의 `render('problems'/'assignments'/'courses')`는 현재 화면을 다시 그리는 호출이다. 다른 화면으로 이동하는 호출로 일괄 제외하지 않았다. 목적지의 맨 바깥 카드 제목은 이미 존재하므로, 새 목록 항목이 생기는 것을 새 맨 바깥 카드가 생기는 것과 구별해야 한다.

판정에 사용한 카드 경계는 다음과 같다.

- `card()`는 `section.card`와 `h2`를 만들고, `foldCard()`는 그 안의 `details > summary > h2`를 만든다(`학생용_프로그램/essay.js:1413–1431`). 접힌 카드도 맨 바깥 경계는 `details`의 부모 `section`이다.
- 수업 설계의 탭 패널은 별도의 `.workspace-content`다(`essay.js:2889`). `courses`의 ‘내 수업’ 탭은 이 패널의 직계 자식인 **새 수업 만들기 / 내 수업**으로 나뉜다(`cloud-learning-ui.js:929,955`). ‘내 수업’ 안의 개별 수업·설계기·단원·차시는 별도 메뉴 카드가 아니다.
- 평가 과제 탭 안의 **과제·제출 현황**, **게임 연계 성찰 과제 배포 — "생각 한 스푼"**, **맞춤 보충 과제 배정**은 같은 탭 패널의 서로 다른 직계 자식이다(`essay.js:2963–2968`, `cloud-learning-ui.js:835–878`).
- 문제 화면의 **문제은행**과 **공유·내보내기**는 같은 부모에 만들어진다(`학생용_프로그램/essay-problem.js:8,439`, `cloud-learning-ui.js:689–690`). ‘파일로 내보내기·가져오기’, ‘교사 자료실 공유’, ‘공유 중인 교사 문제’는 모두 ‘공유·내보내기’ 안의 중첩 영역이다.
- 탐구실은 일반 관제실에서 `.utility-view`의 직계 자식 `#inq-workspaceSection` 하나가 활동 제목 `h2`를 포함한다(`inquiry.js:84–259`). 모둠 구성·실시간 현황·성찰·직소 제어의 제목은 `h3`이며 각각 독립된 메뉴 카드가 아니다. 다른 `h2`인 슬라이드 제목은 자료 보기 대화상자 안에 있다(`inquiry.js:405–449`).
- 교사 전시실의 실제 콘텐츠는 **학급 전시실**이라는 단일 바깥 카드 안에 모두 들어간다(`cloud-class-showcase-ui.js:1924–1926`). 전시회 선택·작품 벽·작품 상세·댓글은 그 내부를 교체한다. 학생 전용 화면의 두 카드 구조와 혼동하지 않았다.
- 설정의 온라인 도구는 `recordsView()`가 넘기는 `data/ai/records` 카드 안에 그려진다(`essay.js:3264–3267,3321`, `cloud/site/cloud-ui-scope.js:7–8`). 따라서 이 파일의 ‘학생 연결’, ‘이관 전 확인’ 등 중첩 `h2`를 각각 맨 바깥 카드로 세지 않았다.

이 보고서는 지정된 세 파일 전체를 읽은 정적 조사다. 테스트·서버·패키지 설치·네트워크 호출·커밋·푸시는 실행하지 않았다. 실제 학생 자료나 비밀 설정 파일은 열지 않았다. 소스 수정 없이 이 보고서만 직접 작성했다. 현재 작업트리의 사이드바에는 `focus()`·`scrollIntoView()`·해시 대상의 카드를 여는 보정도 존재한다(`학생용_프로그램/teacher-sidebar.js:110–130`). 따라서 위 숫자는 코드에서 확인한 경로 수이며 실행으로 재현한 결함 수는 아니다. 목록 결과만 갱신하는 네 경로에는 해당 이동 API 호출이 없다.

## 2. 표 — 다른 카드로 데려가는 경우

| 파일:줄 | 화면(view 또는 utility 이름) | 출발(버튼 글자·함수) | 도착 요소·하는 일 | 출발 카드 h2 | 도착 카드 h2 | 근거(코드 한 줄 인용) |
| --- | --- | --- | --- | --- | --- | --- |
| `cloud/site/cloud-learning-ui.js:815–819` (C01) | `problems` / `problemView()` | **검토한 문제를 내 문제은행에 복사** | `package-import` 성공 후 문제 배열을 다시 읽고 문제 화면을 다시 그린다. 복사된 문항·묶음은 `problemView()`의 `.problem-results`에 나타난다. 출발 카드 안의 검토 패널과 목적지 목록은 다른 맨 바깥 카드다. | 공유·내보내기 | 문제은행 | `await refresh(); await render('problems');` (819행) |
| `cloud/site/cloud-learning-ui.js:843–852` (C02) | `assignments` → 평가 과제 탭 | **학급에 "생각 한 스푼" 과제 배포** / `assignmentExtrasPanels()` | `game-reflection-assign` 성공 후 같은 과제 화면을 다시 그린다. 새 과제는 `assignments` 배열에서 **과제·제출 현황** 목록으로 들어간다(`essay.js:2968–2998`). 공통 완료 알림은 표시하지만 목록 카드를 선택하는 처리는 없다. | 게임 연계 성찰 과제 배포 — "생각 한 스푼" | 과제·제출 현황 | `await refresh(); await render('assignments');` (852행) |
| `cloud/site/cloud-learning-ui.js:868–878` (C03) | `assignments` → 평가 과제 탭 | **선택한 학생에게 보충 과제 배정** / `assignmentExtrasPanels()` | `remedial-assign` 성공 후 같은 과제 화면을 다시 그린다. 생성된 개별 과제의 행은 **과제·제출 현황**에 생긴다. 대상 학생 선택 상자는 출발 카드의 중첩 영역이며 목적지 목록과 별개다. | 맞춤 보충 과제 배정 | 과제·제출 현황 | `await refresh(); await render('assignments');` (878행) |
| `cloud/site/cloud-learning-ui.js:940–955` (C04) | `courses` → 내 수업 탭 | **수업 만들기** / `drawMyCourses()` | `course-plan-create` 성공 후 같은 `courses` 화면의 기본 ‘내 수업’ 탭을 다시 그린다. `lesson-templates` 조회 결과를 표시하는 `listBox`에 새 수업 행과 **수업 설계 열기** 버튼이 생긴다. 기존 **내 수업** 바깥 카드를 선택하거나 새 수업 편집기로 보내는 호출은 없다. | 새 수업 만들기 | 내 수업 | `await render('courses');` (949행); 목적지 생성: `const listBox=card(panel,'내 수업');` (955행) |

C01의 목적지 목록 생성·갱신 근거는 `essay-problem.js:29–39`, 공유 도구와 같은 부모에 붙는 근거는 439행이다. C02·C03의 원본 `refresh()`는 배열을 갱신하며(`essay.js:1921–1925`), 이어지는 `render()`가 목록 DOM을 다시 만든다. C04는 생성 전부터 ‘내 수업’ 카드 자체가 존재한다. 네 경로 모두 결과 행의 추가만으로 목적지 바깥 카드의 이름이 새로 생기는 것은 아니다.

## 3. 표 — 확인 필요

| 번호 | 파일:줄 | 화면 | 출발 → 도착 카드 | 확인이 필요한 이유와 정적 근거 |
| --- | --- | --- | --- | --- |
| U01 | `cloud/site/cloud-learning-ui.js:732–736` | `problems`, URL의 `marketplace-share=problem` 자동 처리 | 출발 카드 없음(화면 진입 자동 처리; 최초 일반 카드인 ‘문제은행’과 구별) → **공유·내보내기** 안의 **교사 자료실 공유** | `fold.open=true;`(735행)와 `shareBox.scrollIntoView(...)`(736행)로 특정 카드 내부를 연다. 다만 이 세 파일에는 같은 화면의 다른 카드에서 이 자동 처리를 시작하는 버튼이 없다. 앱 시작은 해당 URL일 때 `currentView='problems'`로 정한다(`essay.js:1959–1963`). 또한 대상 바깥 카드가 이번 렌더에서 처음 나타나는 경우의 자동 선택과 현재 사이드바의 스크롤 보정(`teacher-sidebar.js:112–126`)이 관여한다. 따라서 **같은 화면의 기존 숨은 카드로 이동하는 확정 사례**에 넣지 않았다. 출발 화면·기존 카드 선택·초기 렌더 시점을 포함한 실제 조건은 미확인이다. |

## 4. 표 — 해당 없음(같은 카드·대화상자·다른 화면)

파일 이름은 다음과 같이 줄였다. `inquiry.js` = `교사용_프로그램/inquiry.js`, `cloud-learning-ui.js` = `cloud/site/cloud-learning-ui.js`, `cloud-class-showcase-ui.js` = `cloud/site/cloud-class-showcase-ui.js`.

### 4-1. inquiry.js — 19개 경로

| 번호 | 파일:줄 | 출발·함수 | 해당 없음의 이유(도착 경계 포함) |
| --- | --- | --- | --- |
| N-I01 | `inquiry.js:479–484,747–754,766–771` | URL로 지정한 활동 자동 열기 / **관제실 열기** / `openWorkspace()` | 활동 목록을 숨기고 관제실 내부 화면을 연다. 목록은 `h3` 항목이며, 관제실 전체는 활동 제목 `h2`를 가진 한 직계 자식이다. 기존 두 메뉴 카드 사이의 이동이 아니다. |
| N-I02 | `inquiry.js:534–540` | **활동 목록으로 돌아가기** | 관제실을 숨기고 활동 목록 내부 화면을 다시 표시한다. 별도의 숨은 `h2` 메뉴 카드로 보내는 코드가 아니다. |
| N-I03 | `inquiry.js:528–530,710–760` | **모든 학급의 활동 보기** | 같은 활동 목록 `#inq-activityCardsList`의 필터 결과만 다시 만든다. 개별 활동 제목은 `h3`이다. |
| N-I04 | `inquiry.js:488–493,544–545,755,1526–1576` | 직소 메뉴 진입 자동 `focus()` / **새 탐구 활동 만들기** / **수정** / `openModal()` | 값 설정과 `$('formTitle')?.focus()`의 목적지는 `role="dialog"`인 활동 편집 창이다(261–332행). |
| N-I05 | `inquiry.js:553–556,607–608` | 편집 창의 미션 유형·협력 탐구 모드 변경 | 퀴즈·게임·직소 소주제 입력 영역의 `hidden`을 같은 활동 편집 대화상자 안에서 바꾼다. |
| N-I06 | `inquiry.js:566–577,627–633` | **코드 복사 / 학생 링크 복사** | 현재 관제실의 코드를 읽어 클립보드로 복사한다. 다른 카드의 값을 넣거나 화면을 여는 동작이 없다. |
| N-I07 | `inquiry.js:582–588,1117–1143` | **시작 / 일시 정지 / 활동 종료 / 이전 단계 / 다음 단계** | `refreshWorkspaceSummary()`로 활동 제목·상태·단계 등을 갱신한다. QR·모둠 현황도 같은 `#inq-workspaceSection` 안이며 하위 `h3` 상자를 별도 바깥 카드로 세지 않는다. |
| N-I08 | `inquiry.js:591,597,1149–1198` | **무작위 모둠 자동 배정 / 모둠별 역할 순환** | 모둠 구성 미리보기와 실시간 모둠 현황이 함께 바뀌지만 모두 같은 활동 관제실 직계 자식 안에 있다. |
| N-I09 | `inquiry.js:602–604,774–792,802–1085,2039–2165` | **지금 새로고침** / 5초 폴링 / `renderWorkspace()` | 미션 `hidden=false`(844행), 직소 제어 `hidden=false`(2046행), 성찰·출구 티켓·게이트 결과도 한 관제실 안의 중첩 영역이다. |
| N-I10 | `inquiry.js:977–1011,1204–1237` | **관찰 기록 저장 / 평가 저장 / 파일 삭제** | 입력을 찾는 `gCard.querySelector()`는 해당 모둠 영역 안을 찾는다. 평가·파일 목록 재조회도 같은 관제실 내부이며 관찰 기록 저장은 알림만 표시한다. |
| N-I11 | `inquiry.js:592–595,1289–1340` | **수동 모둠 편성 / 모둠 선택지 갱신 / 자리 배치 모둠 가져오기** | `manualGroupCount.value`와 배정 표·안내를 바꾸는 목적지는 수동 모둠 편성 대화상자다(334–370행). 자리 배치 화면으로 이동하지 않는다. |
| N-I12 | `inquiry.js:1397–1428` | **모둠 배정 저장** | 수동 편성 창을 닫고 원래 관제실을 갱신한다. 다른 맨 바깥 카드에 결과를 따로 만드는 흐름이 아니다. |
| N-I13 | `inquiry.js:598,1437–1510` | **편성 이력·복원 / 이 구성으로 복원** | 이력 목록은 대화상자 안에 그리며 복원 뒤에는 같은 관제실을 갱신한다(372–383행). |
| N-I14 | `inquiry.js:1580–1664` | **활동 저장 / 복사본 만들기 / 삭제** | 활동 저장은 편집 대화상자에서 원래 목록으로 돌아오는 처리이고, 복제·삭제는 같은 활동 목록을 갱신한다. 목록에는 별도의 `h2` 바깥 카드가 없다. |
| N-I15 | `inquiry.js:991–995,1758–1827` | **발표** / `openViewerModal()` | `overlay.hidden=false`, 로딩·오류 표시, PPTX 슬라이드는 자료 보기 대화상자 안이다(405–449행). |
| N-I16 | `inquiry.js:1679–1709,1718–1754,1832–1858,1930–1976` | 자료 보기의 이전·다음·슬라이드 선택·확대·전체 화면·재시도 | 같은 자료 보기 대화상자를 조작한다. 1839행의 `#toolbar=...&page=...&zoom=...`은 PDF `iframe.src`의 옵션이며 부모 화면의 카드 앵커가 아니다. |
| N-I17 | `inquiry.js:425–426,934,1777–1780` | 자료 **새 창 / 다운로드** | `target="_blank"` 또는 파일 다운로드 URL이다. 같은 화면의 숨은 카드로 이동하지 않는다. |
| N-I18 | `inquiry.js:612–615,1984–2001,2119–2129` | 직소 4단계 전환 / 학생 설명 **승인 완료·미확인** | 단계 배지·학생 표·게이트 결과를 같은 관제실 내부에서 갱신한다. ‘직소 단계 전환 및 참여·게이트 관리’는 `h3`이다. |
| N-I19 | `inquiry.js:2006–2033,2135–2136` | **면제 / 면제됨 / 면제 승인 저장** | 면제 사유·학생 ID를 넣는 목적지는 결석·면제 승인 대화상자이며 저장 후 같은 관제실을 갱신한다(385–403행). |

### 4-2. cloud-learning-ui.js — 33개 경로

| 번호 | 파일:줄 | 출발·함수 | 해당 없음의 이유(도착 경계 포함) |
| --- | --- | --- | --- |
| N-L01 | `cloud-learning-ui.js:117–156,165–168` | 이관 파일 선택 / **이관 내용 검증·미리보기** | ‘학생 연결’, ‘이관 전 확인’의 `hidden=false`와 결과 표시는 **자료 내보내기** 바깥 카드 안의 ‘로컬 학급 자료 이관’ 중첩 영역에서 일어난다. |
| N-L02 | `cloud-learning-ui.js:157–163` | **확인한 자료를 온라인 학급에 초안으로 가져오기** | 완료 문구는 같은 이관 카드의 `status`에 표시한다. `refresh()`는 배열 갱신이며 이 경로에는 다른 카드 DOM을 다시 그리는 `render()`가 없다(`essay.js:1921–1925`). |
| N-L03 | `cloud-learning-ui.js:171–193` | AI 제공자 변경 / **선택한 제공자 연결 시험** | `model.value`·키 입력 안내를 같은 **AI·개인정보** 카드 안에서 바꾸며 시험 결과는 공통 알림이다. |
| N-L04 | `cloud-learning-ui.js:186–199` | **AI 제공자 설정 저장 / 선택한 제공자 키 제거** | `render('records')` 뒤 설정·상태가 다시 나타나는 위치는 출발점과 같은 **AI·개인정보** 바깥 카드다. |
| N-L05 | `cloud-learning-ui.js:116,205,219–222,235` | **내 학교 확인·개인정보·AI·기기 설정 / 학교 정책 확인·수정 / 마켓플레이스 / 수업 설계 / 과제·제출·채점 / 학생·학급 학습 분석 / 학급 관리 열기** | `setup`, `courses`, `assignments`, `statistics`, `classes` 또는 `/marketplace.html`이라는 다른 화면을 연다. |
| N-L06 | `cloud-learning-ui.js:92–109,223` | **요청 처리 기록** | 개인정보 요청 행의 상태·응답을 저장하고 같은 **AI·개인정보** 카드 안의 처리 목록을 다시 그린다. |
| N-L07 | `cloud-learning-ui.js:207–214` | 저장한 문구·평가 기준의 **자료 보관** | 다시 그리는 자료 목록은 같은 **자료 내보내기** 바깥 카드 안이다. |
| N-L08 | `cloud-learning-ui.js:271,324–328,330–429` | **칠판에 띄우기** / 헤더 학생 QR 버튼 / QR 자동 초기화·포커스 순환·닫기 | `getElementById('student-qr')`는 헤더의 열기 버튼이고, `closeButton.focus()`·Tab 포커스·닫을 때 `target.focus()`는 전체 화면 QR 대화상자의 열기·닫기 관리다. `stage`는 `document.body`에 붙는다(426행). |
| N-L09 | `cloud-learning-ui.js:290–314` | **반 로그인 링크 만들기 / 새 링크로 바꾸기 / 링크 멈추기** | `drawLink()`가 다시 그리는 `linkBox`는 같은 **학생 로그인 · QR과 반 로그인 링크** 바깥 카드 안이다. |
| N-L10 | `cloud-learning-ui.js:280–285,299–303,357–366,389–393` | 학생·반 로그인 링크 / QR **인쇄 / 주소 복사** | 학생용 로그인 페이지·인쇄·클립보드다. `url.hash='class=...'`는 새로 만든 학생 로그인 URL의 전달 값이며 현재 페이지의 카드 앵커가 아니다. |
| N-L11 | `cloud-learning-ui.js:369–372` | QR 대화상자의 **학생 명단·로그인으로** | QR 대화상자를 닫고 `classes` 화면을 연다. 같은 화면의 다른 카드 요소를 지정하는 코드가 아니다. |
| N-L12 | `cloud-learning-ui.js:459–476` | 처리 목적·학생 선택 / **학생 처리 기록 저장** | 필드와 유효 상태는 같은 **학생별 처리 근거와 허용 기록** 접는 카드 안이다. 저장 후 `openClassManage('processing')`도 이 카드 자체를 다시 연다(`essay.js:2848–2851`). |
| N-L13 | `cloud-learning-ui.js:479–522` | **수업 운영 기록 시작 / 수업 종료 / 종료 백업 다시 확인·진행 / 학생 명단·로그인 열기** | `lessonRunSection(host)`는 지시에서 제외한 **오늘** 화면의 ‘수업 열고 마치기’ 내부를 갱신한다. 명단 버튼은 별도 `classes` 화면 이동이다. |
| N-L14 | `cloud-learning-ui.js:525–650,964` | **수업 흐름 저장·재실행 (이전 방식)** / 단계 추가·삭제·저장·실행·재시도 | `lessonFlowEditor(row,plan)`의 패널, `stepsBox`, `resultBox`, 650행 `scrollIntoView()`는 모두 **내 수업** 바깥 카드의 해당 수업 행 안이다. 중첩 ‘저장된 단계’, ‘단계 추가’, ‘다른 학급에 재실행’은 독립 메뉴 카드가 아니다. |
| N-L15 | `cloud-learning-ui.js:653–666` | **상세 보기 (차시별 계획·AI 약속) / 상세 닫기** | `card(row,detail.title)`로 만드는 상세·차시 계획은 **템플릿에서 시작** 카드 내부다. |
| N-L16 | `cloud-learning-ui.js:667–670,898,923–926` | **템플릿 복제하여 사용** | `openCourseTab('mine')`로 템플릿 탭 내용을 없애고 ‘내 수업’ 탭을 새로 그린다. 같은 탭에 함께 존재하던 숨은 카드로 이동하는 경우가 아니다. |
| N-L17 | `cloud-learning-ui.js:673–685` | **AI 약속·학생 AI 튜터 열기** | **학급 AI 사용 약속** 카드에서 `openUtilityPanel('ai-tutoring',...)`로 다른 utility를 연다. |
| N-L18 | `cloud-learning-ui.js:693–709` | **선택한 문제 패키지 다운로드 / 선택한 문제 QTI 3.0 ZIP 다운로드** | 두 `.click()`은 `document.body`에 임시로 붙인 다운로드 링크를 누른다. QTI 경고를 넣는 `qtiInfo`는 같은 **공유·내보내기** 카드 내부다. |
| N-L19 | `cloud-learning-ui.js:713–731` | 패키지 파일 선택 / **패키지 무결성 검증 및 미리보기** | `input.value=await file.text()`의 입력은 같은 **공유·내보내기** 카드의 중첩 `details` 안이며, `preview` 역시 그 카드 안이다. |
| N-L20 | `cloud-learning-ui.js:721–724` | 파일·붙여넣기 패키지의 **검토 확인 및 내 문제은행으로 가져오기** | 미리보기를 지우고 데이터만 `refresh()`한다. **문제은행** DOM을 다시 그리는 호출이 없어 C01과 구별했다. 같은 카드의 미리보기·공통 알림만 즉시 바뀐다. |
| N-L21 | `cloud-learning-ui.js:762–788,822–824` | **선택한 문제를 교사 자료실에 게시 / 내 공유 자료 게시 철회** | 게시·철회 결과 목록은 **공유·내보내기** 안의 ‘공유 중인 교사 문제’다. 원본 문제은행을 결과 대상으로 지정하지 않는다. |
| N-L22 | `cloud-learning-ui.js:790–814,827–829` | **내용 검토 후 가져오기**(검토 열기 단계) / 공유 검색 | 검토 내용을 `card(catalog,...)`의 `panel`에 넣고 검색은 해당 중첩 행의 `hidden`만 바꾼다. 모두 **공유·내보내기** 안이다. 검토 후 실제 복사 버튼은 별도 C01로 집계했다. |
| N-L23 | `cloud-learning-ui.js:913–926` | 수업 설계의 **내 수업 / 템플릿에서 시작 / 학급 공개 현황** 탭 선택 | `render('courses')`로 탭 패널의 콘텐츠를 교체한 뒤 `focusSelected()`로 탭 버튼에 초점을 준다. 탭 버튼은 카드 내부 도착 요소가 아니며 기존 숨은 카드 간 이동이 아니다. |
| N-L24 | `cloud-learning-ui.js:962,1037–1212` | **수업 설계 열기 / 이 자료 연결 / 위로 / 아래로 / 단원·차시 추가·삭제 / 수업 설계 저장** | `courseEditor(row,plan)`의 입력·단원 목록·`stateLine`·1212행 스크롤은 모두 **내 수업** 바깥 카드의 해당 행 안이다. |
| N-L25 | `cloud-learning-ui.js:963,1007–1031,1033–1034` | **학급에 공개 / 이 수업을 학급에 공개** | 공개 입력 패널과 `resultBox`의 상태·오류는 해당 수업 행 아래, 같은 **내 수업** 카드 안이다. 다른 탭을 여는 후속 버튼은 N-L27이다. |
| N-L26 | `cloud-learning-ui.js:968–1003` | **구조·자료 확인 / 닫기 / 다시 공개 / 공개 취소** | 구조 상세는 공개 현황 행 안에 만들고 상태 변경 뒤에도 같은 ‘학급 공개 현황’ 탭을 그린다. 출발·도착 바깥 제목 모두 **학급 공개 현황**이다. |
| N-L27 | `cloud-learning-ui.js:1032,898,923–926` | **학급 공개 현황 보기** | ‘내 수업’에서 ‘학급 공개 현황’이라는 다른 탭 내용으로 교체한다. 같은 탭 안에 이미 있던 숨은 바깥 카드를 선택하는 동작이 아니다. |
| N-L28 | `cloud-learning-ui.js:1216–1287` | 음성 파일 선택·녹음 종료 / **현재 피드백 불러오기 / 피드백 저장** | `text.value`와 `audioPlayer.hidden=false`의 목적지는 모두 채점 카드 안의 **맞춤 피드백·지원** 중첩 영역이다(`학생용_프로그램/essay-extra.js:402–415`). |
| N-L29 | `cloud-learning-ui.js:1288–1309` | **현재 지원 프로필 불러오기 / 지원 프로필 저장 / 이 과제의 마감 연장 저장** | 선호 응답·TTS·사전·마감 입력은 같은 채점 카드의 **맞춤 피드백·지원** 내부다. 별도 목록 카드를 갱신하지 않는다. |
| N-L30 | `cloud-learning-ui.js:1336–1355` | **동료 피드백 짝 자동 배정하기 / 승인 / 반려 / 모범 지정·해제** | `draw()`가 다시 그리는 `rows`는 같은 **동료 피드백 관리·검토** 카드 내부다. 반려 메모 입력은 대화상자다. |
| N-L31 | `cloud-learning-ui.js:238–255,1311–1334,1357–1408` | 학생 개인정보 요청·동료 피드백·성장 기록·AI 약속·읽어주기·음성 피드백 표시 | 모두 학생용 진입점이다. 특히 성장 기록의 선택 카드 → 출력 형식은 교사 카드 메뉴 조사에 포함하지 않았다. |
| N-L32 | `cloud-learning-ui.js:1410–1439` | OCR **사진 글자 읽기 / 확인한 초안을 답안 상자에 넣기** | `querySelector('textarea.answer')`, `.value=`, `dispatchEvent`가 있으나 호출자는 학생 답안 화면이다(`학생용_프로그램/essay-student-answer.js:133–145`). 교사 화면의 다른 카드 이동이 아니다. |
| N-L33 | `cloud-learning-ui.js:1446–1475` | `correctStage4Text()` 자동 문구·보존 일수 보정 | 화면 또는 보존정책 카드 생성 시 그 호출 범위 안의 글·`ret_days` 값을 보정한다. 다른 카드의 버튼이 목적지로 삼는 흐름이 없으며 단계4 내부를 새로 탐색하는 동작도 아니다. |

### 4-3. cloud-class-showcase-ui.js — 16개 경로

| 번호 | 파일:줄 | 출발·함수 | 해당 없음의 이유(도착 경계 포함) |
| --- | --- | --- | --- |
| N-S01 | `cloud-class-showcase-ui.js:436–450` | 전시실 utility 진입 / 학급 변경 자동 재열기 | `leaveCurrentView()` 후 `mountUtilityShell()`로 utility 화면을 다시 연다. 기존 화면의 다른 카드 요소에 결과를 넣는 동작이 아니다. |
| N-S02 | `cloud-class-showcase-ui.js:1297–1330,1336–1419` | 경로의 **전시회** / Esc / 전시회·보관함 탭 / `wheel.focus()` | ‘학급 전시실’ 바깥 카드 안의 `stageHost`를 교체하거나 그 안의 전시회 선택기에 초점을 되돌린다. |
| N-S03 | `cloud-class-showcase-ui.js:1103–1105,1164–1166,1233–1239,1425–1509` | **들어가기** / 선택기의 `onEnter` / 인트로 종료 자동 포커스 | `.showcase-wall-title`의 `focus()`와 확대 연출의 제목·표지 조회는 같은 **학급 전시실** 안이다. 연출 오버레이는 `document.body`에 붙으며 다른 메뉴 카드가 아니다. |
| N-S04 | `cloud-class-showcase-ui.js:1511–1518,1544–1546,1581,1611–1614` | **전시 중 / 보관함**, 작품 그림 클릭, **상세 및 댓글 검토** | 전시 벽·단일 작품 화면은 같은 **학급 전시실** 내부 단계다. `enterStage()`는 바깥 카드 대신 내부 `stageHost`를 비운다(1285–1295행). |
| N-S05 | `cloud-class-showcase-ui.js:1673–1674,1735–1740,1741–1755,1758–1768,1780–1844` | **이전 작품 / 다음 작품**, 작품 행 클릭·호버·방향키·스와이프, 자동 상세 응답 | `rows[to].row.focus()`, `rows[index].row.scrollIntoView()`, 프레임·상세·추천 말씀·댓글 결과는 모두 **학급 전시실** 안이다. `comments`도 `h3` 영역이며 새 맨 바깥 카드가 아니다. |
| N-S06 | `cloud-class-showcase-ui.js:319–337` | 첨부 그림 클릭 / **목록으로 돌아가기** | `list.hidden=false`, `zoom.hidden=false`는 같은 미디어 갤러리 안의 목록·확대보기만 바꾼다. |
| N-S07 | `cloud-class-showcase-ui.js:285–316,347–370` | 문서 **보기**, PPTX **이전 / 다음** | 같은 작품 갤러리의 `viewHost`에 문서 iframe·슬라이드를 표시한다. 메뉴 카드 사이의 이동이 아니다. |
| N-S08 | `cloud-class-showcase-ui.js:372` | 첨부 **내려받기** | `/api/essay/showcase-media?...` 파일 다운로드다. 현재 화면의 카드 앵커가 아니다. |
| N-S09 | `cloud-class-showcase-ui.js:459–726,1497,1527` | **작품 걸기**, 학생·작품 선택, **학생 작품 불러오기**, 첨부 추가·빼기·저장 | 입력·미리보기·첨부 목록과 `mediaBox.hidden=false`는 `createModal()`의 대화상자 안이다. `modal.open()`은 `document.body`에 붙인다(264–275행). 저장 후 콜백은 원래 **학급 전시실**의 `toWall()`이다. |
| N-S10 | `cloud-class-showcase-ui.js:792–852,1360,1368,1415,1498–1501` | **새 전시회 / 첫 전시회 만들기 / 편집 / 전시회 편집 / 보관 / 삭제 / 저장** | 전시회 편집은 대화상자다. 완료 뒤 `toWall()` 또는 `toWheel()`도 같은 **학급 전시실** 카드 내부 단계 갱신이다. |
| N-S11 | `cloud-class-showcase-ui.js:856–915,1502–1505` | **표지 정하기 / 표지로 저장 / 표지 지우기**, 그림 선택 | `preview.hidden=false`는 표지 대화상자 안이다. 저장 후의 표지 조회와 벽 갱신도 같은 바깥 카드다. |
| N-S12 | `cloud-class-showcase-ui.js:918–940,1594` | **다른 전시회로 옮기기 / 옮기기** | 옮길 전시회를 고르는 곳은 대화상자다. 데이터를 다른 전시회로 옮긴 후 현재 전시실 벽을 다시 그리며, 다른 숨은 카드나 대상 전시회 화면으로 교사를 보내지 않는다. |
| N-S13 | `cloud-class-showcase-ui.js:1372–1389` | 전시회 보관함의 **복원 / 삭제** | `toWheel()`이 같은 **학급 전시실** 안의 전시회 목록을 갱신한다. |
| N-S14 | `cloud-class-showcase-ui.js:1570–1592` | 작품 **복원 / 전시 숨김 / 학급에 공개 / 보관** | 상태 변경 후 `toWall()`이 같은 **학급 전시실** 내부 작품 목록을 다시 그린다. |
| N-S15 | `cloud-class-showcase-ui.js:944–989,1844` | 교사 댓글 **승인 (공개) / 반려 (비공개) / 숨기기 / 삭제** | `renderComments()`가 다시 그리는 `commentsDiv`는 현재 작품의 **학급 전시실** 카드 내부다. 다른 목록 카드에 결과를 표시하지 않는다. |
| N-S16 | `cloud-class-showcase-ui.js:992–1038,1847–1897,1931–1955` | 학생 댓글 입력·등록 / 학생 작품 화면 / 학생 학급 선택 | `teacher:false`로 만드는 학생 전용 화면이다. 학생의 별도 학급 선택 카드·전시회 카드 구조는 교사 구조(`renderTeacher()`)에 적용되지 않는다. |

## 5. 살펴본 검색어와 각 검색 결과 수

### 5-1. 전수 읽기와 집계 기준

| 파일 | 읽은 범위 | 전체 줄 수 |
| --- | --- | ---: |
| `교사용_프로그램/inquiry.js` | 1행부터 마지막 2180행까지 | 2180 |
| `cloud/site/cloud-learning-ui.js` | 1행부터 마지막 1479행까지 | 1479 |
| `cloud/site/cloud-class-showcase-ui.js` | 1행부터 마지막 1957행까지 | 1957 |
| 합계 | 세 파일 전체 | **5616** |

아래는 정확히 이 세 파일을 대상으로 `rg -c -- <정규식> <파일>`로 집계한 **일치 줄 수**다. 같은 줄에 같은 표현이 두 번 있어도 1이며, 항목 사이 중복은 있다. 0건도 기록했다. 버튼·이벤트의 넓은 검색은 도구 화면에서 일부만 표시되어도, 위 전체 원문 읽기와 아래 전체 줄 수 집계로 보완했다.

| 번호 | 검색어·검색 범주 | inquiry.js | cloud-learning-ui.js | cloud-class-showcase-ui.js | 합계 |
| --- | --- | ---: | ---: | ---: | ---: |
| P01 | `scrollIntoView` | 0 | 3 | 1 | 4 |
| P02 | `.focus(` 및 `.focus?.(` | 1 | 3 | 3 | 7 |
| P03 | `scrollTo` | 0 | 0 | 0 | 0 |
| P04 | `location.hash` | 0 | 0 | 0 | 0 |
| P05 | `href` 대입·속성이 `#`로 시작 | 0 | 0 | 0 | 0 |
| P06 | `.open = true` | 0 | 1 | 0 | 1 |
| P07 | `setAttribute('open'` / 큰따옴표 변형 | 0 | 0 | 0 | 0 |
| P08 | `.hidden = false` | 14 | 5 | 6 | 25 |
| P09 | `classList.remove('hidden'` / 큰따옴표 변형 | 0 | 0 | 0 | 0 |
| P10 | `querySelector` / `querySelectorAll` 호출 | 17 | 4 | 4 | 25 |
| P11 | `getElementById` 호출 | 0 | 4 | 0 | 4 |
| P12 | `$(` 선택 도우미 호출 | 196 | 0 | 0 | 196 |
| P13 | `.click(` | 0 | 2 | 0 | 2 |
| P14 | `.value =` 대입(등가 비교 제외) | 37 | 21 | 4 | 62 |
| P15 | `dispatchEvent` | 0 | 1 | 0 | 1 |
| P16 | `replaceChildren` | 1 | 23 | 32 | 56 |
| P17 | `.innerHTML =` | 38 | 0 | 0 | 38 |
| P18 | `.textContent =` | 28 | 16 | 21 | 65 |
| P19 | `.style.display =` / `.style.visibility =` | 16 | 0 | 2 | 18 |
| P20 | `classList.remove` / `classList.toggle` | 4 | 3 | 5 | 12 |
| P21 | `render(` 호출 | 0 | 22 | 0 | 22 |
| P22 | `openUtilityPanel(` 호출 | 0 | 1 | 1 | 2 |
| P23 | `openCourseTab(` 호출 | 0 | 3 | 0 | 3 |
| P24 | `refresh(` 호출 | 0 | 5 | 0 | 5 |
| P25 | 버튼·이벤트・갱신・render/open 함수 후보 합집합 | 80 | 141 | 108 | 329 |
| P26 | 마크업 `<h2` / `el('h2'` | 2 | 3 | 7 | 12 |
| P27 | `card(` / `foldCard(` / `section(` | 0 | 70 | 4 | 74 |
| P28 | `.hash =` / `href`(URL·다운로드까지 확대) | 3 | 13 | 1 | 17 |
| P29 | 이동·노출·조회·값 대입·렌더 후보 통합 검색 | 74 | 91 | 58 | 223 |

재현용 정규식은 다음과 같다. 큰따옴표·작은따옴표 모두 검색했다. P12는 탐구실의 `#inq-` 선택 도우미를 누락하지 않기 위한 추가 검색이고, P19·P20·P25는 단순 이동 API가 없는 결과 갱신까지 찾기 위한 검색이다.

```text
P01 scrollIntoView
P02 \.focus(\?\.)?\s*\(
P03 scrollTo
P04 location\.hash
P05 href\s*[:=]\s*["']#
P06 \.open\s*=\s*true
P07 setAttribute\s*\(\s*["']open
P08 \.hidden\s*=\s*false
P09 classList\.remove\s*\(\s*["']hidden
P10 querySelector(All)?\s*\(
P11 getElementById\s*\(
P12 \$\(
P13 \.click\s*\(
P14 \.value\s*=[^=]
P15 dispatchEvent
P16 replaceChildren
P17 \.innerHTML\s*=
P18 \.textContent\s*=
P19 \.style\.(display|visibility)\s*=
P20 classList\.(remove|toggle)
P21 \brender\s*\(
P22 openUtilityPanel\s*\(
P23 openCourseTab\s*\(
P24 \brefresh\s*\(
P25 button\(|\.on(click|change|input)|addEventListener|refresh\(|render[A-Z]|open[A-Z]|requestCourseTab
P26 <h2\b|\bel\(\s*["']h2
P27 \b(card|foldCard|section)\(
P28 \.hash\s*=|href
P29 scrollIntoView|\.focus\s*\(|scrollTo|location\.hash|href\s*[:=]\s*["']#|\.open\s*=|setAttribute\s*\(\s*["']open|hidden\s*=\s*false|classList\.(remove|toggle)|querySelector|getElementById|\.click\s*\(|\.value\s*=[^=]|dispatchEvent|replaceChildren|openUtilityPanel|render\s*\(
```

### 5-2. 호출자·경계 확인에 읽은 참고 위치

지정된 세 파일 밖에서는 카드 생성과 실제 호출자 확인에 필요한 소스만 참고했다. 참고 파일에서 발견한 별도 기능은 새 조사 대상으로 확장하지 않았다.

| 참고 위치 | 확인한 내용 |
| --- | --- |
| `학생용_프로그램/teacher-sidebar.js:56–85,110–130,143–181` | `h2`를 가진 직계 자식·가장 안쪽 컨테이너 판정, 현재 이동 보정, 새 제목 카드 자동 선택 |
| `학생용_프로그램/essay.js:1195–1222,1843–1860` | 탐구실이 `.utility-view`에 직접 마운트됨 |
| `학생용_프로그램/essay.js:1402–1431` | 입력·일반 카드·접는 카드 생성 경계 |
| `학생용_프로그램/essay.js:1577–1590,2847–2851` | 처리 기록 저장 후 같은 접는 카드 재열기 |
| `학생용_프로그램/essay.js:1911–1925,1959–1963` | `refresh()`는 배열 갱신, 공유 URL의 문제 화면 진입 |
| `학생용_프로그램/essay.js:2881–2968,2969–3029` | 탭 패널의 `.workspace-content`, 과제 목록의 바깥 제목과 결과 행 위치 |
| `학생용_프로그램/essay.js:3253–3267,3321` | 설정 도구의 `data/ai/records` 호스트 |
| `학생용_프로그램/essay-problem.js:4–68,439` | 문제은행 목록과 공유 카드가 같은 부모에 붙음 |
| `학생용_프로그램/essay-extra.js:390–420` | 동료 피드백 관리의 호출자와 맞춤 지원 도구가 채점 카드 안에 중첩됨 |
| `학생용_프로그램/essay-student-answer.js:133–145` | OCR 도우미의 학생 전용 호출자 |
| `학생용_프로그램/essay-stage2.js:602–679,752–755` | 클라우드가 대체하는 이전 템플릿·과제 래퍼와 현재 호출 경로 구별 |
| `학생용_프로그램/essay-stage4.js:9–95` | 자동 문구 보정이 대상 화면 생성 뒤에 적용됨 |
| `scripts/firebase_prepare.py:79–85,88–178` | 교사 탐구실 PDF의 온라인 빌드 변환, 클라우드 모듈 로드 순서 |
| `cloud/site/cloud-ui-scope.js:1–17` | 온라인 `operationsView()`의 실제 연결 |

프로젝트 지침에 따라 원문 탐색 전에 기존 그래프를 `graphify query`로 조회했다. 조회어는 세 조사 경로와 `teacher view card scrollIntoView focus render lessonView showcaseView`, `cloud-learning-ui.js`, `cloud-class-showcase-ui.js teacher-sidebar.js inquiry.js`의 세 묶음이다. 반환 후보 노드는 각각 1009 / 107 / 576개였고 일부 출력은 예산 때문에 잘렸다. 그래프는 파일 위치를 찾는 용도로 사용했으며, 위 판정과 줄 번호는 현재 원문을 읽어 확인했다. 그래프 재생성·업데이트는 실행하지 않았다.
