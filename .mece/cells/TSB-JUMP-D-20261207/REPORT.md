# TSB-JUMP-D-20261207 숨겨진 카드 이동·결과 갱신 조사

## 1. 요약

| 구분 | 건수 | 집계 기준 |
| --- | ---: | --- |
| 같은 화면의 다른 맨 바깥 카드로 이어지는 경로 | **24건** | D01–D24. 출발 이벤트/핸들러와 도착 카드 집합을 한 건으로 셈. 반복되는 학생 행과 동적 버튼 문구의 같은 핸들러는 합침. |
| 해당 없음 | **58건** | N01–N58. 같은 바깥 카드·대화상자·다른 화면·학생/로그인 전용·새 카드 생성 경로를 묶어 셈. |
| 확인 필요 | **0건** | 카드 경계와 콜백 목적지를 소스와 필요한 호출부에서 확인함. |

지정된 **25개 파일, 8,258행**을 끝까지 읽고 이동·열기·필드 대입·목록/상태 갱신·이벤트·타이머 흐름을 대조했다. 이는 정적 조사 결과이며 표에 적은 조건에서의 경로 판정이다. 시험·서버 실행·패키지 설치·네트워크 호출·커밋·푸시는 수행하지 않았고 비밀 값이나 실제 학생 자료를 열지 않았다. 직접 쓰는 파일은 이 보고서 하나다.

판정은 TASK.md의 카드 메뉴 동작을 전제로 했다. 카드가 처음 생기는 흐름과 **이미 있던 바깥 카드의 내부만 바꾸는 흐름**을 구분했다. 최초 화면 구성 자체는 출발 카드가 없는 초기 렌더링으로 보았으며, 화면이 열린 뒤의 선택 변경·버튼·자동 폴링은 별도로 추적했다. 대화상자 열기 자체는 제외하지만 대화상자를 닫은 뒤 다른 기존 카드에 결과가 생기는 후속 동작은 포함했다(D16).

카드 경계를 확인한 공통 근거는 `학생용_프로그램/essay.js:1413–1421`의 `card()`, `:1843–1860`의 `.utility-view` 생성, `:1873–1876`의 `section()`, `학생용_프로그램/teacher-sidebar.js:61–77`의 직계 자식 수집이다. `h2`가 중첩된 자식 안에 있어도 메뉴 대상은 그 `h2`를 포함하는 **컨테이너의 직계 자식**이다. 따라서 튜터 단계·상점·자리 배치의 내부 섹션을 별도 바깥 카드로 세지 않았다.

참고로 조사 시점의 `teacher-sidebar.js:110–130,202–207`에는 focus·scrollIntoView·hash·details 열기 전에 카드를 드러내는 `reveal()` 처리가 이미 있다. 이 보고서의 건수는 TASK.md가 요청한 **카드 사이 경로의 수**이며 현재 브라우저에서 모두 재현되는 결함 수를 뜻하지 않는다. 아래 교차 결과들은 주로 직접 필드 대입·목록 재그리기·자동 조회이므로 그 이동 훅과 별도로 검토할 대상이다.

## 2. 표 — 다른 카드로 데려가거나 결과를 갱신하는 경우

| 파일:줄 | 화면(view 또는 utility 이름) | 출발(버튼 글자·함수) | 도착 요소·하는 일 | 출발 카드 h2 | 도착 카드 h2 | 근거(코드 한 줄 인용) |
| --- | --- | --- | --- | --- | --- | --- |
| D01 · `cloud/site/cloud-adaptive-diagnostics-ui.js:632` (도착 458, 486–490) | utility `adaptive-diagnostics` | 진단 경로 선택 변경 | `loadState()`가 기존 `tableWrap`의 학생 진단·추천 표 또는 오류/빈 상태를 갱신한다. | 진단 경로 선택 | 진단 현황 및 추천 검토 | `pathSelect.addEventListener('change', loadState);` |
| D02 · `cloud/site/cloud-adaptive-diagnostics-ui.js:438–439` (도착 197–214, 428–447) | utility `adaptive-diagnostics` | `진단 경로 만들기` → `openCreate()` | **이미 만들기 편집기를 열었다가 메뉴로 선택 카드로 돌아온 경우**, 기존 직계 자식 `editorHost` 내부를 다시 만든다. 같은 제목의 숨은 바깥 카드를 다시 쓰며 최초 생성과 다르다. | 진단 경로 선택 | 진단 경로 만들기 (`editorHost` 안의 첫 h2) | `const openCreate = async () => { await openPathEditor(editorHost, null, savedAndReload, () => editorOpened(false)); editorOpened(true); };` |
| D03 · `cloud/site/cloud-adaptive-diagnostics-ui.js:441–444` (도착 197–214, 428–447) | utility `adaptive-diagnostics` | `선택한 경로 수정` | **수정 편집기가 이미 있는 상태**에서 선택 경로의 상세를 기존 `editorHost`에 채운다. 다른 경로를 골라도 수정 카드의 h2는 같아 신규 카드 제목으로 전환되지 않는다. | 진단 경로 선택 | 진단 경로 수정 (`editorHost`) | `await openPathEditor(editorHost, detail, savedAndReload, () => editorOpened(false));` |
| D04 · `cloud/site/cloud-attendance-teacher-ui.js:87` (도착 88, 194–218) | utility `attendance` | `출결 불러오기` | 선택 날짜의 출결을 `list`에 그리며 학생별 출결 카드의 저장 버튼도 활성화한다. | 날짜 | 학생별 출결 | `const loadButton=button('출결 불러오기',()=>load().catch(showError),true);row.append(loadButton);` |
| D05 · `cloud/site/cloud-attendance-teacher-ui.js:246–250` (도착 102–105) | utility `attendance` | 날짜 입력 변경 → `onSelectionChange()` | 다른 카드의 목록을 “학급과 날짜를 선택한 뒤 출결을 불러와 주세요.”로 바꾸고 저장을 막는다. | 날짜 | 학생별 출결 | `list.replaceChildren(el('p',message\|\|'학급과 날짜를 선택한 뒤 출결을 불러와 주세요.',{className:'utility-help'}));` |
| D06 · `cloud/site/cloud-attendance-teacher-ui.js:143, 161–169` (도착 114–119, 148–159) | utility `attendance` | 보호자 알림의 `확인` → `loadNotices()` | 알림 목록을 갱신한 뒤 `paintBadges()`가 **이미 불러온 학생별 출결 행**의 보호자 알림 배지를 바꾼다. | 보호자 알림 | 학생별 출결 | `paintBadges();` |
| D07 · `cloud/site/cloud-attendance-teacher-ui.js:144, 171–191` | utility `attendance` | `출결에 반영` → `applyNotice()` | 확인 대화상자 뒤 알림 날짜를 다른 카드의 `dateInput`에 넣고, 출결 목록을 무효화한 뒤 `load()`로 결과를 표시한다. 배지 갱신도 이 한 경로에 포함했다. | 보호자 알림 | 날짜; 학생별 출결 | `dateInput.value=item.date;` |
| D08 · `cloud/site/cloud-class-focus-ui.js:141–155` (도착 99–101, 174–205) | utility `class-focus` | `수업 집중 모드 시작` | `loadStatus()`가 별도 상태 카드에 활동명·안내·종료 예정 시각을 그린다. | 집중 활동 설정 및 시작 | 현재 집중 상태 | `await loadStatus();` |
| D09 · `cloud/site/cloud-class-focus-ui.js:159–164` (도착 99–101, 174–205) | utility `class-focus` | `수업 집중 모드 종료` | `loadStatus()`가 상태 카드를 “현재 진행 중인 집중 세션이 없습니다.”로 갱신한다. | 집중 활동 설정 및 시작 | 현재 집중 상태 | `await loadStatus();` |
| D10 · `cloud/site/cloud-classroom-diagnostics-ui.js:90–102` (도착 65–73) | view `diagnostics` | 3초 `poll()`의 `STUDENT_SUBMIT` 처리 | 기존 학생 응답 목록을 다시 읽고 새 응답 상태 문구를 쓴다. 문서가 보이면 선택 카드와 무관하게 계속 실행한다. | 자동 동작: 특정 출발 카드 없음; 생각 모으기 표시 중에도 실행 | 학생 응답 | `if(result.events.some(event=>event.type==='STUDENT_SUBMIT')){await loadRows();statusLine.textContent='새 학생 응답을 확인했습니다.';}` |
| D11 · `cloud/site/cloud-guardian-teacher-ui.js:117–120` (도착 130–177, 190–208, 370–389) | utility `guardian-sharing` | 보호자 연결 요청의 `승인` | 같은 화면을 다시 구성하여 승인된 보호자를 주간 요약 대상·메시지 상대·가정통신문 대상으로 추가한다. 이 카드들은 승인 전에도 같은 h2로 존재한다. | 보호자 연결 요청 | 주간 요약 공유; 보호자 메시지; 가정통신문·구조화 회신 | `notice('보호자 연결을 승인했습니다.');await renderGuardianSharing(root);` |
| D12 · `cloud/site/cloud-guardian-teacher-ui.js:125` (도착 130–177, 190–208, 370–389) | utility `guardian-sharing` | `연결 해제` | 재구성된 다른 카드의 공유 대상·대화 상대·가정통신문 대상에서 연결이 빠지고, 마지막 연결이면 빈 상태 안내가 나온다. | 보호자 연결 요청 | 주간 요약 공유; 보호자 메시지; 가정통신문·구조화 회신 | `actions.append(gButton('연결 해제',async()=>{if(!await appConfirm('이 보호자의 자녀 기록 접근을 해제할까요?',{okLabel:'해제하기',danger:true}))return;await api('guardian/link-decision',{link_id:item.id,action:'revoke'});await renderGuardianSharing(root);},true));` |
| D13 · `cloud/site/cloud-guardian-teacher-ui.js:168–176` (도착 180–187) | utility `guardian-sharing` | `확인 후 주간 요약 공유` | 발행 뒤 전체 화면을 다시 그리지만 새 공유 결과 목록은 기존의 다른 제목 카드에 나타난다. | 주간 요약 공유 | 현재 공유 중인 요약 | `notice('보호자에게 주간 요약을 공유했습니다.');await renderGuardianSharing(root);` |
| D14 · `cloud/site/cloud-interactive-materials-ui.js:687–694` (도착 564–572, 701–734) | utility `interactive-materials`; view `assignments`의 퀘스트 탭 | `자료실 공유` / `공유 취소` (같은 핸들러) | 내 목록을 갱신한 뒤 공유 자료실의 기존 `sharedListDiv`도 갱신한다. | 내 퀘스트 | 교사 자료실 (무료 사본 복제) | `await loadShared();` |
| D15 · `cloud/site/cloud-interactive-materials-ui.js:724–729` (도착 556–558, 663–697) | utility `interactive-materials`; view `assignments`의 퀘스트 탭 | `내 자료로 사본 복제` | 복제 결과가 `myListDiv`에 생기며 새 바깥 카드는 만들지 않는다. | 교사 자료실 (무료 사본 복제) | 내 퀘스트 | `await loadMyMaterials();` |
| D16 · `cloud/site/cloud-interactive-materials-ui.js:686, 776–781` (도착 552–554, 574–634) | utility `interactive-materials`; view `assignments`의 퀘스트 탭 | 내 퀘스트의 `학급에 내기` → 배정 창의 `학급에 내기` 완료 | 배정 창을 닫은 뒤 `loadRuns()`만 실행하여 기존 학급 퀘스트 목록에 결과를 표시한다. 결과 도착은 대화상자 밖의 다른 카드다. | 내 퀘스트 (중간에 배정 대화상자) | 이 학급에 낸 퀘스트 | `await loadRuns();` |
| D17 · `cloud/site/cloud-vote-ui.js:138–150` (도착 154–156, 163–170, 217–226, 299–309) | utility `vote` | **기존 투표가 있는 상태**의 `새 투표 열기` | `refresh()`가 기존 `pollBox`/`wheelBox` 내부에 새 투표·룰렛을 그린다. 특히 같은 제목의 새 투표는 신규 제목 감지에도 기대지 못한다. 첫 카드 생성과 구분한다. | 투표 만들기 | 투표 제목 (`pollBox`); 룰렛 (`wheelBox`) | `await refresh();` |
| D18 · `cloud/site/cloud-vote-ui.js:299–318` | utility `vote` | 10초 자동 `refresh()` | 문서가 보이고 룰렛 회전 중이 아닐 때, 선택 카드와 무관하게 기존 투표의 인원·표수·상태·코드를 갱신한다. 투표/선택지 키가 바뀌면 기존 룰렛 상자의 내부도 다시 그린다. | 자동 동작: 투표 만들기/룰렛 표시 중에도 실행 | 투표 제목 (`pollBox`); 키가 바뀌면 룰렛 (`wheelBox`) | `try { await refresh(); } catch (error) { notice(error.message, true); } finally { busy = false; }` |
| D19 · `cloud/site/cloud-wellbeing-ui.js:247–255` (도착 256–303) | utility `wellbeing` | **지원 권한 학급이 있어 화면 내부 학급 선택을 쓰는 경우**의 학급 변경 | `renderTeacher(root, options, …)`가 같은 utility의 형제 카드들을 선택 학급의 통계·보관 설정·학생 목록·공유 내용으로 재구성한다. `render(view)`/`openUtilityPanel` 전환이 아니다. | 학급 선택 | 학급명 (`renderTeacher`의 `head`); 보관·삭제; 학생별 최근 기록; 소유자이면 지원 담당자 허용·보호자 마음 지원 요약 | `await renderTeacher(root, options, {classId:value});` |
| D20 · `cloud/site/cloud-wellbeing-ui.js:332–336` (도착 255–303) | utility `wellbeing` | `학급 기록 즉시 삭제` | `refresh()`가 같은 화면의 통계·최근 기록·공유 요약을 다시 읽어 삭제 결과를 표시한다. | 보관·삭제 | 학급명 (`head`); 학생별 최근 기록; 보호자 마음 지원 요약 | `await refresh();` |
| D21 · `cloud/site/cloud-wellbeing-ui.js:359–364` (호출 연결 292–294; 도착 255–298) | utility `wellbeing` | 학생 지원 상세의 `표시 저장` | 상세가 사라지고 기본 화면을 재구성하여 확인 필요 인원 및 학생의 확인 필요 배지를 갱신한다. | 학생명 + 지원 기록 | 학급명 (`head`의 확인 필요 수); 학생별 최근 기록 | `await refresh();` |
| D22 · `cloud/site/cloud-wellbeing-ui.js:394–402` (호출 연결 292–294; 도착 255–298) | utility `wellbeing` | `지원 기록 저장` | 지원 상세를 유지하지 않고 기본 화면의 진행 중 지원 수·학생 지원 상태·다음 확인일을 갱신한다. | 학생명 + 지원 기록 | 학급명 (`head`); 학생별 최근 기록 | `await refresh();` |
| D23 · `cloud/site/cloud-wellbeing-ui.js:405–410` (호출 연결 292–294; 도착 255–303) | utility `wellbeing` | `이 학생 마음 기록 즉시 삭제` | 기본 화면으로 다시 그리며 해당 학생의 체크인/지원 상태·통계·보호자 요약에 삭제 결과를 반영한다. | 학생명 + 지원 기록 | 학급명 (`head`); 학생별 최근 기록; 보호자 마음 지원 요약 | `await refresh();` |
| D24 · `cloud/site/cloud-adaptive-diagnostics-ui.js:379–385,429–432` (도착 414–421,458–487) | utility `adaptive-diagnostics` | `진단 경로 저장` / `수정 내용 저장` (같은 저장 핸들러) | 저장 후 같은 utility를 재구성하고 기존 선택 카드의 경로 목록·선택 값을 저장된 경로로 바꾼다. 경로가 이미 있었다면 기존 현황 카드의 표도 갱신된다. | 진단 경로 만들기 / 진단 경로 수정 (`editorHost`) | 진단 경로 선택; 기존 경로가 있으면 진단 현황 및 추천 검토 | `await renderTeacher(root, saved?.id);` |

경계 판정에서 중요한 보충 근거:

- D02–D03은 `openPathEditor()`가 `host.replaceChildren()` 후 `card(host, …)`를 만드는 구조다(197–214행). 숨겨지는 직계 자식은 `editorHost`이며 그 안의 편집기만 바꾼다. 최초 편집기 생성은 N05로 제외했다.
- D06의 배지는 `studentWho`에 저장한 다른 카드의 `who` 요소에 붙는다(114–119행). `확인`과 `출결에 반영`은 다른 핸들러이며, 후자의 날짜/출결 재조회는 D07 한 건으로 묶었다.
- D11–D13의 전체 재그리기는 `renderGuardianSharing(root)` 내부 `root.replaceChildren()`(80행)이며 같은 utility를 유지한다. 주간 공유·메시지·가정통신문·공유 목록은 모두 재그리기 전에도 h2를 가진 형제 카드로 존재한다.
- D14–D16의 퀘스트 탭 호출은 `학생용_프로그램/essay.js:2962`의 `questTeacherView(tabs.panel)`이며, `tabs.panel`은 `:2889`의 **중첩 `.workspace-content`**다. utility와 과제 탭 모두 세 카드가 각각 바깥 카드가 된다.
- D20–D23의 `refresh`는 271행/294행에서 전달하는 `renderTeacher(root, options, {classId:selected})`다. 상세 저장도 같은 상세 카드를 다시 그리는 방식이 아니다. 재구성 후 제목 선택에 따라 일부 결과가 보일 수 있으나 결과를 여러 형제 카드에 쓰는 경로 자체는 존재한다.
- D24도 편집기에서 다른 기존 선택 카드로 저장 결과를 전달한다. `render(view)`로 나가는 동작이 아니며 `pathSelect.value = selectPathId`(421행)로 결과 선택까지 명시한다.

## 3. 표 — 확인 필요

| 파일:줄 | 확인 필요 사항 | 조사 결과 |
| --- | --- | --- |
| 없음 | 0건 | 조건부 경로는 제2절에 조건을 명시했다. 네트워크 결과 콜백·가입 마운트·전시회 진입·표지 저장 콜백은 필요한 범위 밖 호출부를 참고하여 판정을 마쳤다. |

## 4. 표 — 해당 없음

각 행은 같은 판정 근거를 공유하는 후보 흐름 묶음이다. 다른 카드 사례가 있는 파일의 같은 카드 동작도 함께 적었다. 새 카드 생성과 기존 카드 내부 교체가 모두 있는 기능은 해당 단계를 구분했다.

| 번호 | 파일:줄 | 후보(화면·버튼·함수) | 판정과 한 줄 이유 |
| --- | --- | --- | --- |
| N01 | `cloud/site/apps-catalog.js:16–51` | 앱 카탈로그 | 정적 주소·역할 메타데이터이며 DOM 이동·열기·결과 쓰기가 없다. |
| N02 | `cloud/site/apps.js:61–115` | 앱 열기 | 앱 카드 제목은 h3이고 유효한 외부 앱 주소를 `_blank`로 연다. |
| N03 | `cloud/site/apps.js:138–174, 224–270, 287–288` | 로그인/돌아가기/다시 확인 | 별도 `apps.html`의 목록·페이지 상태 갱신 또는 로그인 화면 이동이며 교사 workspace 카드 횡단이 아니다. |
| N04 | `cloud/site/cloud-account-setup.js:2–18` | 학교 확인 필드 초기화/반환 | `온라인 사용에 필요한 학교 확인` 한 카드에 필드를 만들고 값을 반환한다. |
| N05 | `cloud/site/cloud-adaptive-diagnostics-ui.js:213, 428–455` | 편집기 최초 열기 | 처음 `editorHost`에 h2가 생기면 새 바깥 카드로 수집된다. 이미 있는 동일 편집기 재열기는 D02–D03이다. |
| N06 | `cloud/site/cloud-adaptive-diagnostics-ui.js:217–389` | 성취기준 연결·해제, 문항/노드 변경, `details.open`, 부족 항목 | 모두 `진단 경로 만들기/수정` 한 바깥 카드 안의 h3 하위 영역과 입력/문구 갱신이다. |
| N07 | `cloud/site/cloud-adaptive-diagnostics-ui.js:462–481,586–615` | 동기화·배포·승인·해제 | 현황 카드의 버튼들은 자기 `진단 현황 및 추천 검토` 카드의 표를 갱신한다. 편집 저장의 다른 카드 결과는 D24다. |
| N08 | `cloud/site/cloud-adaptive-diagnostics-ui.js:266,397,642,652,682,684` | 교육과정/학급 관리/학생 과제 링크 | `render('curriculum'/'classes'/'student-home')`로 다른 view를 연다. |
| N09 | `cloud/site/cloud-ai-tutoring-ui.js:134–153,171–179,213–230` | 잠긴 활동 만들기 → `rulesBox.focus()`(223행) | 1·2·3단계는 utility 직계 자식 `stepsHost` 하나에 들어 있어 메뉴가 사용하는 대표 h2는 `학급 AI 약속 정하기`다. |
| N10 | `cloud/site/cloud-ai-tutoring-ui.js:181–186,238–353` | 약속 저장·일시 중지/다시 시작·학생 대화 현황·삭제 | `draw()`/`loadSessions()`가 같은 `stepsHost` 바깥 카드의 내용만 바꾼다. |
| N11 | `cloud/site/cloud-ai-tutoring-ui.js:118,356–389,396–507` | 활동 만들기·대화 원문 확인; 학생 튜터 | 작성/검토는 `appPrompt` 대화상자, 나머지는 다른 view 또는 학생 전용 대화/성찰 표시다. |
| N12 | `cloud/site/cloud-app-launcher-ui.js:8–25` | 앱 목록 항목 | 학생 메뉴에 `/apps.html` 링크를 추가하며 별도 페이지로 이동한다. |
| N13 | `cloud/site/cloud-attendance-teacher-ui.js:93,194–243` | 출결 참고 기록 저장·충돌 재조회 | 저장 버튼과 재조회하는 목록이 모두 `학생별 출결` 카드 안에 있다. |
| N14 | `cloud/site/cloud-attendance-teacher-ui.js:129–130` | 보호자 연결 안내 | `guardianLinkPointer`는 `guardian-sharing` 메뉴 화면을 여는 별도 이동이다(참고 `학생용_프로그램/essay.js:1594–1597`). |
| N15 | `cloud/site/cloud-backup-ui.js:34–145` | 정책 저장·백업 생성/진행·실행 기록·만료 삭제·복구 | `보유 기간 만료 백업 검토`와 실행별 h2는 모두 `내 온라인 백업 설정` 안에 중첩되어 같은 바깥 카드다. |
| N16 | `cloud/site/cloud-backup-ui.js:149–154` | 계정·데이터·백업 열기 | `render('records')`로 다른 view를 연다. |
| N17 | `cloud/site/cloud-class-academic-ui.js:13–27` | 학교급 변경에 따른 학년/학기 입력 | `학교급·학년·학기` 카드 내부 필드 값과 max만 바꾼다. |
| N18 | `cloud/site/cloud-class-academic-ui.js:28–39` | 학년 정보 저장; 시간표·달력 열기 | 저장은 classes 전체 view 재렌더링, 달력 버튼은 `render('calendar')`이며 다른 기존 카드의 요소를 지정하지 않는다. |
| N19 | `cloud/site/cloud-class-points-ui.js:121–144,147–441` | 설정·행동·적립·보상·교환·학생별 원장·정리 | utility 직계 자식은 `points-body` 하나다. 여러 h2 섹션과 원장 교체도 그 한 요소 아래여서 바깥 카드 2개 조건을 충족하지 않는다. |
| N20 | `cloud/site/cloud-class-points-ui.js:114,444–534` | 학급 관리/학생 포인트 | 학급 버튼은 다른 view, 학생 상점·기록 갱신은 학생 화면 전용이다. |
| N21 | `cloud/site/cloud-classroom-diagnostics-ui.js:25–39,75–85` | 교과 기본값; 학생에게 확인 알림 보내기 | 필드 기본값은 `생각 모으기` 내부, 알림 뒤 응답 재조회는 `학생 응답` 내부의 중첩 학생 행이다. |
| N22 | `cloud/site/cloud-classroom-diagnostics-ui.js:45–60,108–177` | 진단 시작/종료·질문 반영; 학생 제출 | 시작/종료는 `render('diagnostics')`로 view를 다시 구성하고 질문/알림 목적지는 학생 화면이며, 학생 제출은 교사 메뉴 범위 밖이다. |
| N23 | `cloud/site/cloud-email-verification-ui.js:3–19` | 이메일 인증 링크·인증 패널 | `/email-verification.html`을 `_blank`로 열며 auth에 넣는 링크도 같은 목적지다. |
| N24 | `cloud/site/cloud-exhibition-wheel.js:473–480,504–509,718–722` | 포커스 복원·공개 `focus()` | `enterButton`/`stage`는 모두 같은 mount 위젯 안의 요소이며 다른 workspace 직계 카드를 찾지 않는다. |
| N25 | `cloud/site/cloud-exhibition-wheel.js:237–283,349–390,662–695` | 차례/이전·다음·목록/바퀴·`stage.hidden=false` | 하나의 위젯 안에서 h3 제목·목록·stage만 교체/표시한다. |
| N26 | `cloud/site/cloud-exhibition-wheel.js:590–600` | 들어가기 → `opts.onEnter` | 참고 호출부 `cloud/site/cloud-class-showcase-ui.js:1285–1289,1413–1416,1425–1429`에서 같은 전시 앱 stage를 교체하며 편집은 대화상자다. |
| N27 | `cloud/site/cloud-external-links-ui.js:149–154,207–210,242–299` | 수정 → 필드 채움·`scrollIntoView()` | 목록과 수정 폼 모두 `학급 외부 수업 링크` 한 바깥 카드 안에 있다. |
| N28 | `cloud/site/cloud-external-links-ui.js:212–217,259–319` | 사용 중지·링크 저장·사이트 승인 요청 | `drawTeacher(root, …)`의 root는 같은 링크 카드 안의 body이며 앱 카드는 건드리지 않는다. |
| N29 | `cloud/site/cloud-external-links-ui.js:77–120,156–171,405–422` | 앱 목록/앱 열기·외부 사이트 열기 | `/apps.html` 이동 또는 새 탭/예약 새 창의 문서에 링크를 만들고 클릭한다. |
| N30 | `cloud/site/cloud-guardian-teacher-ui.js:99–105` | 7일 초대 코드 만들기 | 생성 결과는 `credentialModal`에 표시되며 초대 입력 초기화는 출발 카드 안이다. |
| N31 | `cloud/site/cloud-guardian-teacher-ui.js:123,180–187` | 연결 요청 거절; 주간 요약 공유 취소 | 처리 결과의 연결 상태/요약 제거는 각각 출발한 요청 카드/공유 중 요약 카드에 표시된다. 승인·연결 해제·발행의 교차 결과는 D11–D13이다. |
| N32 | `cloud/site/cloud-guardian-teacher-ui.js:195–367` | 번역 초안 열기·메시지 보내기·`sendButton.click()` | composeBox/flow/번역문/전송 버튼/thread 모두 `보호자 메시지` 한 바깥 카드다. |
| N33 | `cloud/site/cloud-guardian-teacher-ui.js:370–442` | 수정 발행 준비·`title.scrollIntoView()`·발행/취소 | 입력 폼과 h3 공지 목록은 모두 `가정통신문·구조화 회신` 한 바깥 카드 안이다. |
| N34 | `cloud/site/cloud-interactive-materials-ui.js:214–543` | 편집 오류 스크롤(276), 제목 focus(491), 문제 카드 편집 열기(497) | `document.body`에 붙인 `.quest-modal` 대화상자 안에서만 이동·검증·표시한다. |
| N35 | `cloud/site/cloud-interactive-materials-ui.js:534–535,561,685,738` | 새 퀘스트/편집 저장 → `onSaved()` | 편집 창을 닫고 다시 그리는 대상은 처음 편집을 연 `내 퀘스트` 카드다. |
| N36 | `cloud/site/cloud-interactive-materials-ui.js:607–660` | 학생 진행 보기·다시 내기·배정 취소 | `progress.hidden=false`와 진행 표/실행 목록 갱신 모두 `이 학급에 낸 퀘스트` 카드 안이다. |
| N37 | `cloud/site/cloud-interactive-materials-ui.js:741–775,786` | 학급에 내기 대화상자 열기·학급 선택 안내 | 열기/이미 배정됨 안내는 대화상자 자체이며, 완료 후 다른 카드 갱신은 D16으로 따로 셌다. |
| N38 | `cloud/site/cloud-interactive-materials-ui.js:798–806,815–944` | 학생 퀘스트 열기·목록으로·분기 재생 | 학생 전용 utility 진입/플레이어 교체이며 교사 카드 메뉴 횡단이 아니다. |
| N39 | `cloud/site/cloud-network-diagnostics-ui.js:3–19,44–107` | 시험 만들기/복구·3초 상태 갱신·종료·결과 콜백 | 참고 `학생용_프로그램/essay-setup.js:7–36`에서 패널·network 필드 모두 같은 운영 설정 카드 안에 있다. `점검 상태`/QR도 그 아래 중첩 카드다. |
| N40 | `cloud/site/cloud-network-diagnostics-ui.js:21–27` | 기기 참여 링크의 `url.hash`/href | 해시는 새 `/network-diagnostic.html` 주소에 붙이며 현재 화면 `location.hash` 이동이 아니다. |
| N41 | `cloud/site/cloud-seating-ui.js:163–188,352–373,375–658` | 좌석/모둠 재그리기·focus·명단 details 열기·복원 | utility 직계 자식은 `seating-body` 하나다. 좌석·대기·명단·모둠·저장·이력·정리 전부 같은 바깥 요소 아래다. |
| N42 | `cloud/site/cloud-seating-ui.js:156,281–288,593,662–689` | 학급 관리/학생 과제·끌기 자동 스크롤·인쇄 | 다른 view/학생 화면, 끌기 시 현재 화면의 scrollBy, 브라우저 인쇄이며 숨은 다른 바깥 카드를 열지 않는다. |
| N43 | `cloud/site/cloud-signup-ui.js:3–30,50–84,96–159` | 가입 신청/완료 폼 표시·상태 확인 | auth 가입 영역의 카드들이며 workspace의 교사 메뉴 화면이 아니다. |
| N44 | `cloud/site/cloud-signup-ui.js:86–93` | 신청 정보 복사 → 다른 가입 카드 상태 문구 | 실제로 `school-application-status`에 쓰지만 로그인 영역의 두 가입 카드 사이여서 조사 대상 교사 메뉴 횡단은 아니다. |
| N45 | `cloud/site/cloud-signup-ui.js:161–176` | `#signup` → `details.open=true`/스크롤 | 참고 `scripts/firebase_prepare.py:49–50`의 로그인용 SIGNUP_MOUNT를 펼치고 스크롤한다. |
| N46 | `cloud/site/cloud-signup-ui.js:153–155` | 가입 완료 `dispatchEvent` | 참고 `scripts/firebase_prepare.py:41–48`에서 로그인 후 setup 화면으로 시작하는 이벤트다. |
| N47 | `cloud/site/cloud-ui-scope.js:4–16` | 그림 로그인 hidden 해제·fallback·CloudLearningUI 위임 | hidden 해제는 학생 auth용, fallback은 다른 view이며 위임 자체는 다른 카드의 요소를 지정하지 않는다. |
| N48 | `cloud/site/cloud-vote-ui.js:154–170,217–226` | 투표/룰렛 카드 첫 생성 | 처음 h2가 생기는 바깥 카드는 신규 카드 처리 대상이다. 이미 있는 pollBox/wheelBox의 결과 교체는 D17–D18이다. |
| N49 | `cloud/site/cloud-vote-ui.js:158–160,210–214` | 결과 공개 전환·투표 종료·다시 열기·참여 코드 변경 | 모두 출발한 투표 카드의 메타/목록을 바꾸며 선택지 키가 같으면 drawWheel은 바로 반환한다(220–221행). |
| N50 | `cloud/site/cloud-vote-ui.js:226–296` | 룰렛 돌리기·지연 결과 | spin 버튼·회전판·결과 문구가 모두 `룰렛` 한 바깥 카드 안이다. |
| N51 | `cloud/site/cloud-vote-ui.js:180–192` | 학생 참여 링크·QR | `/vote.html`의 새 탭 주소와 QR이며 현재 화면의 앵커 이동이 아니다. |
| N52 | `cloud/site/cloud-wellbeing-ui.js:292–295,341–344` | 학생 자세히 | 매번 새 `학생명 지원 기록` 섹션을 root에 append한다. 기존 숨은 상세를 열거나 채우는 흐름과 구분한다. |
| N53 | `cloud/site/cloud-wellbeing-ui.js:325–331,428–445,489–514` | 보관 기간 저장·담당자 허용/취소·보호자 요약 공유/취소 | 해당 변경의 표시 대상은 각각 출발한 `보관·삭제`, `지원 담당자 허용`, `보호자 마음 지원 요약` 카드다. |
| N54 | `cloud/site/cloud-wellbeing-ui.js:147–225,464–468` | 학생 마음 체크인·개인정보 링크; 보호자 연결 안내 | 학생 전용 동작 또는 `guardian-sharing`이라는 다른 utility를 여는 안내다. |
| N55 | `cloud/site/marketplace-cover.js:178–244,317–385` | 표지 그림 고르기·`fileInput.focus()` | `<dialog>`를 body에 붙여 showModal하며 포커스·미리보기·파일 변경도 그 안에서 처리한다. |
| N56 | `cloud/site/marketplace-cover.js:352–386,403–446` | 표지 저장/선택 콜백·고른 표지 빼기 | `onPicked`는 출발한 표지 필드만 갱신한다. `onSaved`의 실제 호출부는 별도 마켓 페이지의 내 자료 대화상자다(참고 `cloud/site/marketplace.js:1623–1656`). |
| N57 | `cloud/site/marketplace-poster.js:17–369` | 포스터/썸네일·테마 토큰 | canvas·blob·폰트/색상 계산이며 다른 카드의 DOM을 찾아 이동/열기/입력하지 않는다. |
| N58 | `cloud/site/cloud-adaptive-diagnostics-ui.js:108`; `cloud-ai-tutoring-ui.js:103`; `cloud-attendance-teacher-ui.js:40`; `cloud-class-focus-ui.js:73`; `cloud-class-points-ui.js:99`; `cloud-guardian-teacher-ui.js:49`; `cloud-interactive-materials-ui.js:109`; `cloud-seating-ui.js:141`; `cloud-vote-ui.js:108`; `cloud-wellbeing-ui.js:139` | 위쪽 공통 학급 선택 → `openUtilityPanel(kind, group, label)` | 출발 카드가 없는 공통 툴바의 학급 전환이며 utility 셸을 새로 여는 흐름이다. 내부 카드의 경로 선택 D01/로컬 학급 선택 D19와 구분한다. |

## 5. 살펴본 검색어와 각 검색 결과 수

집계 범위는 TASK.md의 **정확한 25개 파일**이다. `rg --json -n`으로 해당 파일들에서 검색 결과를 모아 각 정규식의 발생 횟수와 일치 행 수를 재집계했다. 주석·선언·비교식도 패턴에 맞으면 포함되므로 수치는 동작 건수가 아니다. 예를 들어 `scrollIntoView`는 4행/5회다(276행의 존재 확인과 호출이 각각 일치). 복수 정규식에 걸리는 같은 코드는 중복 집계되므로 아래 행들을 합산하지 않는다.

| 검색어/정규식 | 발생 횟수 | 일치 행 수 |
| --- | ---: | ---: |
| `scrollIntoView` | 5 | 4 |
| `\.focus\s*\(` | 7 | 7 |
| `\bscrollTo\s*\(` | 0 | 0 |
| `\bscrollBy\s*\(` | 2 | 2 |
| `\.scrollTop\s*=` | 1 | 1 |
| `location\.hash` | 1 | 1 |
| `href\s*[:=]` | 6 | 6 |
| `setAttribute\s*\(\s*['"]href` | 5 | 5 |
| `href` 대입/속성 설정 값이 `#`로 시작하는 표현 (`href\s*[:=]\s*['"]#` 또는 `setAttribute('href', '#…')`) | 0 | 0 |
| `\.open\s*=\s*true` | 1 | 1 |
| `\.open\s*=[^=]` (조건식으로 open을 설정하는 경우 포함) | 3 | 3 |
| `setAttribute\s*\(\s*['"]open` | 0 | 0 |
| `hidden\s*=\s*false` | 11 | 11 |
| `\.hidden\s*=[^=]` | 53 | 52 |
| `classList\.remove\s*\(\s*['"]hidden` | 0 | 0 |
| `querySelector` (querySelectorAll/함수 존재 확인 포함) | 11 | 10 |
| `getElementById` | 12 | 11 |
| `\.click\s*\(` | 2 | 2 |
| `dispatchEvent` | 1 | 1 |
| `\.value\s*=` (`===` 비교 후보도 포함) | 77 | 69 |
| `\.replaceChildren\s*\(` | 82 | 82 |
| `\.textContent\s*=` | 70 | 70 |
| `\.innerHTML\s*=` | 3 | 3 |
| `render\s*\(` 또는 `openUtilityPanel\s*\(` | 44 | 44 |
| `render[A-Z]`, `draw[A-Z]`, `load[A-Z]`, `refresh[A-Z]` | 319 | 299 |
| `button\(`, `gButton\(`, `addEventListener`, `\.on[a-z]+\s*=` | 253 | 250 |
| `setInterval\s*\(` 또는 `setTimeout\s*\(` | 11 | 11 |
| `\.style\.display\s*=` | 6 | 6 |
| `\bh2\b`, `<h2`, `\bcard\s*\(`, `\bsection\s*\(`, `\bgCard\s*\(` | 119 | 117 |

보조 검색도 다음과 같이 확인했다.

| 검색 범위·검색어 | 결과 수·확인 내용 |
| --- | --- |
| 최초 범위 검색: h2/card 생성 표식 | 48행. section/gCard를 포함한 최종 구조 검색은 위의 117행으로 보완했다. |
| 25개 파일: 이동 표식 묶음(scrollIntoView/focus/scrollTo/scrollBy/location.hash/href 대입) | 21회. 개별 수치는 위 표에 분리했다. |
| 25개 파일: `location.hash/href/assign/replace`, `window.open`, `navigateTo`, href setAttribute 묶음 | 10회. 새 페이지/창인지 코드로 확인했다. |
| 25개 파일: selector 두 종류; click/dispatch; 값/내용 변경 네 종류 | 각각 23회; 3회; 232회. 내용 변경은 직접 DOM 조회 없이 클로저에 잡힌 다른 카드 변수를 갱신하는 경우까지 추적했다. |
| `cloudNetworkDiagnosticsPanel` | 지정 파일에서 정의 1행. 저장소 JS 보조 검색은 6행(정의 1, 제품 호출 1, 시험/캡처 코드 4)이었고 제품 호출 `학생용_프로그램/essay-setup.js:33–36`만 참고로 읽었다. |
| `function guardianLinkPointer`/대입 정의 | 1행: `학생용_프로그램/essay.js:1594`. 다른 utility 이동임을 확인했다. |
| `cloud-class-showcase-ui.js`의 TGExhibitionWheel/onEnter/onChange/renderExtras | 3행. 실제 mount 콜백과 단계 교체를 확인했다. |
| `MarketCover.open`/`MarketCover.field` 호출 | `cloud/site` 4행, `학생용_프로그램` 0행. 사용자 필드 콜백과 별도 마켓 대화상자 호출을 구분했다. |
| `classroomDiagnosisView`/teacherTabs 정의 보조 검색 | `학생용_프로그램` JS 4행. diagnostics view와 중첩 workspace-content 호출을 확인했다. |
| `cloud-signup-ui`/signup-details 빌드 마운트 검색 | `scripts/firebase_prepare.py` 3행. 로그인 영역 삽입과 등록 완료 이벤트 리스너를 참고했다. |
| Graphify 사전 질의 | 2회: 교사 UI 카드 간 핸들러/결과 경로 질의 1,175노드(표시 58); 공통 셸·card/section·사이드바 질의 948노드(표시 141). 출력 예산으로 일부 노드가 생략되어 실제 코드 검색·전문 읽기로 보완했다. |

파일별 검토 범위와 최종 표 대응은 다음과 같다. 각 파일은 아래 마지막 행까지 읽었다. J는 scrollIntoView/focus/scrollTo/scrollBy/location.hash 발생 수, S는 selector 두 종류, W는 value/replaceChildren/textContent/innerHTML, H는 버튼·이벤트 바인딩 검색 수다.

| 파일 (`cloud/site/` 기준) | 읽은 행 | J | S | W | H | 다른 카드 경로 |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| `apps-catalog.js` | 1–51 | 0 | 0 | 0 | 0 | 없음 |
| `apps.js` | 1–289 | 0 | 5 | 15 | 1 | 없음 |
| `cloud-account-setup.js` | 1–19 | 0 | 0 | 1 | 0 | 없음 |
| `cloud-adaptive-diagnostics-ui.js` | 1–704 | 0 | 0 | 18 | 32 | D01–D03, D24 |
| `cloud-ai-tutoring-ui.js` | 1–509 | 1 | 0 | 9 | 12 | 없음 |
| `cloud-app-launcher-ui.js` | 1–26 | 0 | 0 | 0 | 0 | 없음 |
| `cloud-attendance-teacher-ui.js` | 1–254 | 0 | 2 | 8 | 5 | D04–D07 |
| `cloud-backup-ui.js` | 1–154 | 0 | 0 | 11 | 12 | 없음 |
| `cloud-class-academic-ui.js` | 1–41 | 0 | 0 | 4 | 3 | 없음 |
| `cloud-class-focus-ui.js` | 1–269 | 0 | 0 | 7 | 6 | D08–D09 |
| `cloud-class-points-ui.js` | 1–535 | 0 | 0 | 9 | 19 | 없음 |
| `cloud-classroom-diagnostics-ui.js` | 1–177 | 0 | 1 | 19 | 7 | D10 |
| `cloud-email-verification-ui.js` | 1–20 | 0 | 3 | 0 | 0 | 없음 |
| `cloud-exhibition-wheel.js` | 1–730 | 3 | 1 | 11 | 17 | 없음 |
| `cloud-external-links-ui.js` | 1–430 | 1 | 2 | 21 | 8 | 없음 |
| `cloud-guardian-teacher-ui.js` | 1–444 | 1 | 3 | 37 | 28 | D11–D13 |
| `cloud-interactive-materials-ui.js` | 1–946 | 3 | 0 | 19 | 27 | D14–D16 |
| `cloud-network-diagnostics-ui.js` | 1–108 | 0 | 0 | 2 | 2 | 없음 |
| `cloud-seating-ui.js` | 1–691 | 3 | 2 | 7 | 28 | 없음 |
| `cloud-signup-ui.js` | 1–177 | 2 | 2 | 3 | 8 | 없음 |
| `cloud-ui-scope.js` | 1–17 | 0 | 1 | 0 | 1 | 없음 |
| `cloud-vote-ui.js` | 1–320 | 0 | 0 | 9 | 6 | D17–D18 |
| `cloud-wellbeing-ui.js` | 1–519 | 0 | 0 | 15 | 15 | D19–D23 |
| `marketplace-cover.js` | 1–458 | 1 | 1 | 7 | 16 | 없음 |
| `marketplace-poster.js` | 1–370 | 0 | 0 | 0 | 0 | 없음 |

보고서 작성 점검: D01–D24 **24행**, N01–N58 **58행**, 파일별 검토 범위 **25행/8,258행**을 대조했고 표의 열 수도 확인했다. 파일별 검색 합계는 J **15회**, S **23회**, W **232회**, H **253회**로 개별 집계와 일치한다. 이 점검은 보고서 집계 대조이며 제품 시험이나 서버 실행은 하지 않았다.
