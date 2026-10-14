# 💻 교사용 실시간 학급 운영 Split-View 대시보드 (Teacher Dashboard)

> 2026-10-14 정리: 현재 웹 실행은 `START.bat`과 `index.html`/`essay.html`을 사용합니다. 아래 Java 설명은 Android 확장 설계의 과거 기록이며, 4개 Java 파일은 프로젝트 밖 복구 보관함으로 이동했습니다. `교사용_프로그램.html`은 최신 `index.html`로 연결하는 별칭입니다. 원본은 보존했습니다. [정리 내역](../서버/FILE_CLEANUP.md)

본 폴더(`교사용_프로그램`)에 포함된 파일만으로 교사용 대시보드를 단독 실행하고 운영할 수 있습니다.

---

## 1. 폴더 내 파일 구성

| 파일명 | 역할 및 설명 |
| :--- | :--- |
| **`index.html`** / **`교사용_프로그램.html`** | **[실행 파일]** 더블 클릭 시 브라우저에서 즉시 실행되는 교사용 Split-View 대시보드 |
| **`TeacherWebViewBridge.java`** | Android 태블릿 탑재 시 WebView ↔ Java 메인 스레드 간 대시보드 통신 어댑터 |
| **`MainDashboard.java`** | 기본 학급 명부, 출결 상태(`PRESENT`, `ABSENT` 등) 및 1인 1역 자율 역할 관리 엔진 |
| **`ModuleLifecycleManager.java`** | 교과별 평가 플러그인 로드/언로드 및 수업 차시 생명주기 관리자 |
| **`LessonRouterBridge.java`** | 백엔드 비동기 REST HTTP 통신 및 3축 평가/지도 완료 DTO 직렬화 모듈 |
| **`Code.gs`** | Google Apps Script 엔진 (Gemini 1.5 Flash 평가 + Google Sheets 동시성 누적 DB) |
| **`README.md`** | 교사용 프로그램 단독 사용 및 배포 매뉴얼 |

---

## 2. 단독 실행 방법 (웹 브라우저)

1. 본 폴더 내의 **`index.html`** (또는 **`교사용_프로그램.html`**)을 더블 클릭하여 Chrome 또는 Edge 브라우저에서 엽니다.
2. 외부 라이브러리(Chart.js 등)나 외부 서버 없이 브라우저의 순수 HTML5 Canvas로 **100% 완전 단독 동작**합니다.
3. 디자인 및 주요 기능:
   - **Steep 에디토리얼 디자인:** 따뜻한 페이퍼 화이트 캔버스, Signifier 세리프 타이포그래피, Blush Peach와 Sienna Brown 액센트 적용.
   - **Split-View 모니터링:** 좌측 학생 리스트(전체, 개입 필요, 지도 완료 Pill 필터) + 우측 정밀 진단 뷰.
   - **순수 Canvas 120° 3축 레이더 차트:** 헤어라인 그리드와 시에나/피치 다각형으로 학생의 역량 수준을 시각화.
   - **오개념 심층 진단 (Accent Peach Card):** 에디토리얼 피치 카드에 교사용 진단 요약 및 지도 포인트를 강조 표기.
   - **학생 안내 발문 (Neutral Mist Card):** 미스트 그레이 카드에 학생에게 제공된 3문장 발판 질문을 한눈에 파악.
   - **원클릭 Google Sheets 누적 저장:** Filled Pill 버튼 클릭 시 교사 소견 메모를 입력받아 원격 시트에 동기화하고 지도 완료 처리.
   - **교과 원격 전파:** 상단에서 교과를 변경하면 실행 중인 학생 단말기로 새 성취과제가 실시간 브로드캐스트 전파.
   - **시연용 샘플 생성:** 상단의 **`[시연 샘플 주입]`** 버튼을 누르면 즉시 가상 학생 진단 데이터가 주입되어 레이더 차트와 오개념 진단을 바로 확인할 수 있습니다.

---

## 3. Google Apps Script 백엔드 연동 (`Code.gs`)

1. [Google Drive](https://drive.google.com)에서 새로운 스프레드시트를 생성합니다.
2. `확장 프로그램` -> `Apps Script` 메뉴를 엽니다.
3. 본 폴더의 `Code.gs` 소스코드를 복사하여 붙여넣습니다.
4. 상단의 `GEMINI_API_KEY`와 `SPREADSHEET_ID`를 설정합니다.
5. `배포` -> `새 배포` -> `웹 앱` (액세스 권한: 모든 사용자)으로 배포합니다.
6. 발급된 웹 앱 URL을 `index.html` 내의 `BACKEND_URL`에 적용하면 Google Sheets 영구 누적이 활성화됩니다.
