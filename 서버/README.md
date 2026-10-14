# [최종 통합 명세서 구현체] 초등 맞춤형 다교과 AI 피드백 & 실시간 학급 진단 시스템

> 이 문서는 초기 AI/Android/시뮬레이터 설계 기록입니다. 현재 실행 구조는 루트 README와 ESSAY_OPERATIONS.md를 기준으로 합니다. 2026-10-14에 웹 실행에 연결되지 않은 Java/Godot 초안과 옛 시뮬레이터를 프로젝트 밖 복구 보관함으로 이동했고, 내용은 영구 삭제하지 않았습니다. 아래 과거 파일 경로는 현재 파일 목록을 뜻하지 않습니다. [정리 내역](FILE_CLEANUP.md)
### Antigravity Multi-Subject Adaptive Assessment & Classroom Dashboard System

2022 개정 교육과정에 기반한 초등 맞춤형 개별화 교육(Individualized Education)을 지원하는 **다교과 3축 루브릭 평가, 실시간 음성(STT) 입력, 교사용 Split-View 120° 레이더 차트 대시보드 및 Google Sheets 자동 누적 파이프라인** 통합 프로젝트입니다.

---

## 1. 전체 디렉토리 및 파일 아키텍처

학생용 프로그램과 교사용 프로그램이 각각 **완전 독립된 2개의 전용 폴더**로 분류되었습니다. 각 폴더 안의 파일만으로 프로그램이 100% 완전 단독 실행됩니다.

```
졸업 작품 임시.01/
│
├── 📁 학생용_프로그램/                      # [학생 전용 패키지 - 단독 실행 가능]
│   ├── index.html                           # [실행 파일] 학생용 단독 실행 웹앱
│   ├── 학생용_프로그램.html                 # [실행 파일] 학생용 실행 파일 복사본
│   ├── StudentWebViewBridge.java            # 학생용 Android WebView 브리지 어댑터
│   ├── LessonRouterBridge.java              # 백엔드 비동기 REST 라우터
│   └── README.md                            # 학생용 단독 실행 가이드
│
├── 📁 교사용_프로그램/                      # [교사 전용 패키지 - 단독 실행 가능]
│   ├── index.html                           # [실행 파일] 교사용 Split-View 대시보드
│   ├── 교사용_프로그램.html                 # [실행 파일] 교사용 실행 파일 복사본
│   ├── TeacherWebViewBridge.java            # 교사용 Android WebView 브리지 어댑터
│   ├── MainDashboard.java                   # 학급 출결 및 1인 1역 관리 엔진
│   ├── ModuleLifecycleManager.java          # 다교과 모듈 생명주기 관리자
│   ├── LessonRouterBridge.java              # 백엔드 비동기 REST 라우터
│   ├── Code.gs                              # Google Apps Script 백엔드 엔진
│   └── README.md                            # 교사용 단독 실행 가이드
│
├── 🖥️ index.html                            # [통합 허브] 단독 프로그램 개별 런처 및 듀얼 시뮬레이터
└── 📄 README.md                             # 프로젝트 마스터 가이드 문서
```

---

## 2. 6대 교과 3축 루브릭(Rubric) 레지스트리 규격

모든 교과는 성취기준에 맞춰 3개 핵심 축에 대해 **1~5점 정수 척도**로 다차원 진단되며, 즉각적인 교사 개입 여부(`need_teacher_intervention`)가 판별됩니다.

| 교과 코드 (`subject`) | 축 1 (`axis_1`) | 축 2 (`axis_2`) | 축 3 (`axis_3`) | 평가 중점 및 개입 기준 |
| :--- | :--- | :--- | :--- | :--- |
| **`korean` (국어)** | **내용** (Content) | **구조** (Structure) | **표현** (Expression) | 주제 타당성, 문단 논리성, 설득력 있는 어휘 및 퇴고 능력 |
| **`math` (수학)** | **개념 이해** (Concept) | **풀이 과정** (Process) | **수학적 표현** (Expression) | 연산 원리 이해도, 전략적 논리성, 기호/단위/수식의 정확성 |
| **`science` (과학)** | **가설** (Hypothesis) | **관찰** (Observation) | **결론** (Conclusion) | 탐구 설계 부합도, 데이터의 객관적 기록, 과학적 오개념 유무 |
| **`social` (사회)** | **개념** (Concept) | **관점** (Perspective) | **해결** (Problem_Solving) | 사회 현상 이해, 다각적 시각(제도/환경), 실현 가능한 대안 |
| **`english` (영어)** | **소통** (Communication) | **어휘** (Vocabulary) | **정확성** (Accuracy) | 핵심 의미 전달력, 상황별 어휘 선택, 철자/대문자/기본 문법 |
| **`arts` (예체능)** | **의도** (Intention) | **창의** (Creativity) | **성찰** (Reflection) | 표현 주제 명확성, 독창적 발상, 활동 과정에 대한 자기 성찰 |

---

## 3. 핵심 모듈별 역할 및 구현 내용

### 3.1. 백엔드 엔진 (`backend-service/Code.gs`)
- **단일 `doPost` 엔드포인트 라우팅:** 평가 요청(`action: "evaluate"`)과 1:1 개별지도 누적(`action: "log_intervention"`)을 유기적으로 분기 처리.
- **동적 프롬프트 조립:** 6대 교과 레지스트리에서 축 라벨과 평가 기준(`DYNAMIC_RUBRIC_SPEC`)을 주입하여 Gemini 1.5 Flash에 정형 JSON 요청.
- **LockService 동시성 제어:** 여러 학생/교사가 동시에 제출하거나 원격 저장할 때 발생할 수 있는 레이스 컨디션을 방지하고 `1대1_개별지도_누적기록` 시트에 시계열로 영구 저장.

### 3.2. Android 네이티브 브리지 레이어 (Java)
- **`LessonRouterBridge.java`:**
  - `CompletableFuture` 기반 4개 작업 스레드 풀에서 비동기 HTTP 연결을 처리하여 UI 끊김 방지.
  - 교과 코드 Enum(`KOREAN`, `MATH`, `SCIENCE`, `SOCIAL`, `ENGLISH`, `ARTS`) 및 DTO 직렬화/역직렬화.
  - 오프라인/통신 실패 시 예외 처리 및 `EvaluationResult` 반환.
- **`DashboardWebViewBridge.java`:**
  - `@JavascriptInterface`를 통해 웹뷰의 JavaScript 호출(`submitForEvaluation`, `resolveIntervention`)을 감지.
  - UI 메인 스레드(`Handler(Looper.getMainLooper())`)를 통해 웹뷰로 안전하게 `window.updateDashboardView(payload)` 및 `window.setStudentFeedback(feedback)` 푸시.

### 3.3. 코어 쉘 환경 (Java)
- **`MainDashboard.java`:**
  - 학생 명부 출결 관리(`PRESENT`, `ABSENT`, `TARDY`, `EARLY_LEAVE`).
  - 학생 자율성 함양을 위한 **1인 1역**(스마트기기 충전 관리자, 칠판 도우미, 온습도 관리자 등) 배정 및 갱신.
  - 당일 교과, 성취기준, 학습 조건을 활성화하는 수업 차시 세션 관리.
- **`ModuleLifecycleManager.java`:**
  - 평가 플러그인의 생명주기(`REGISTERED` → `INITIALIZED` → `ACTIVE` → `PAUSED` → `UNLOADED`)를 관리하여 시스템 결합도를 낮추고 확장성을 보장.

### 3.4. 클라이언트 인터페이스 (Frontend HTML/JS)
- **`student_view.html`:**
  - **Web Speech API (`ko-KR`):** 마이크 버튼 터치 시 음성을 실시간 한국어 텍스트로 자동 전사(Pulse 애니메이션 적용).
  - **3문장 스캐폴딩 뷰어:** 정답을 직접 주지 않고 스스로 생각할 수 있도록 유도하는 AI 힌트 발문을 카드 형태로 부드럽게 노출.
- **`teacher_split_dashboard.html`:**
  - **좌측 리스트:** 필터링 바(전체, 🚨 개입 필요, 지도 완료)와 학생별 개입 필요 뱃지 실시간 노출.
  - **우측 상단 120° 3축 레이더 차트:** 순수 HTML5 Canvas로 3개 축(-90°, 30°, 150°)에 1~5점 정수 다각형 렌더링. 긴급 개입 필요 시 적색 강조.
  - **1:1 개별 지도 기록 및 Google Sheets 원격 저장:** 원클릭으로 교사 소견 메모를 입력받아 백엔드 시트에 동기화.

---

## 4. 실행 및 배포 가이드

### 4.1. 독립 프로그램 개별 실행 및 실시간 연동 시연
본 시스템은 학생용과 교사용이 **완전히 독립된 별도 파일**로 분리되어 있어 각각 단독 창이나 별도의 기기(태블릿/PC)에서 열어 실시간 상호작용할 수 있습니다.

1. **학생용 프로그램 단독 실행:**
   - [`학생용_프로그램/index.html`](file:///c:/Users/oswtv/Desktop/졸업%20작품%20임시.01/학생용_프로그램/index.html)을 더블 클릭하여 엽니다.
   - 학생 이름/번호를 선택하고, 6대 교과 중 원하는 교과를 선택합니다.
   - 마이크를 눌러 음성(STT)으로 말하거나 텍스트를 입력한 뒤 `[생각 전송하고 AI 피드백 받기]`를 누르면 **3문장 스캐폴딩 피드백**이 즉시 노출됩니다.
2. **교사용 프로그램 단독 실행:**
   - [`교사용_프로그램/index.html`](file:///c:/Users/oswtv/Desktop/졸업%20작품%20임시.01/교사용_프로그램/index.html)을 더블 클릭하여 엽니다.
   - 학생이 제출한 생각이 브로드캐스트 채널을 통해 **실시간으로 대시보드에 도착**하며, 120° 3축 레이더 차트가 즉각 렌더링됩니다.
   - 교사가 상단에서 교과를 변경하면 학생 프로그램 화면도 자동으로 해당 교과 과제로 변경됩니다.
   - 교사가 `[✓ 1:1 개별 지도 완료 및 Google Sheets 원격 저장]`을 누르면 학생 화면에 지도 완료 축하 알림이 전송됩니다.
3. **통합 허브 실행 (`index.html`):**
   - 두 프로그램을 분리된 팝업 창으로 열거나, 한 화면에서 듀얼 태블릿으로 나란히 시뮬레이션할 수 있습니다.

### 4.2. Google Apps Script 백엔드 배포
1. [Google Drive](https://drive.google.com)에서 새로운 **Google 스프레드시트**를 생성합니다.
2. 상단 메뉴 `확장 프로그램` → `Apps Script`를 클릭합니다.
3. `Code.gs`의 내용을 복사하여 붙여넣습니다.
4. 상단 설정 변수를 본인의 정보로 수정합니다:
   ```javascript
   const GEMINI_API_KEY = "본인의_구글_제미나이_API키";
   const SPREADSHEET_ID = "스프레드시트_URL의_ID값"; // 비워둘 경우 활성 시트에 자동 바인딩
   ```
5. 우측 상단 `배포` → `새 배포` 클릭:
   - 유형: **웹 앱**
   - 다음 사용자 권한으로 실행: **나 (내 계정)**
   - 액세스 권한이 있는 사용자: **모든 사용자 (Anyone)**
6. 생성된 **웹 앱 URL**을 복사하여 `teacher_split_dashboard.html` 및 `LessonRouterBridge.java`의 `BACKEND_URL`에 지정합니다.

### 4.3. Android Studio 프로젝트 탑재 방법
1. Android 프로젝트의 `assets/` 폴더에 `student_view.html`과 `teacher_split_dashboard.html`을 복사합니다.
2. `com.antigravity.classroom.modules.evaluation` 패키지를 생성하고 `LessonRouterBridge.java`, `DashboardWebViewBridge.java`를 배치합니다.
3. `com.antigravity.classroom.core` 패키지에 `MainDashboard.java`, `ModuleLifecycleManager.java`를 배치합니다.
4. WebView 설정에 JavaScript 및 인터페이스를 활성화합니다:
   ```java
   WebView webView = findViewById(R.id.webView);
   webView.getSettings().setJavaScriptEnabled(true);
   DashboardWebViewBridge bridge = new DashboardWebViewBridge(webView, (subject, text) -> {
       // 비동기 평가 호출 후 pushReportToWeb()
   });
   webView.loadUrl("file:///android_asset/teacher_split_dashboard.html");
   ```
5. `AndroidManifest.xml`에 `android.permission.INTERNET` 및 `android.permission.RECORD_AUDIO`를 선언합니다.

---

## 5. 기대 효과 및 학술적 의의
- **1인 다교과 지도 부담 경감:** 학령인구 감소 및 다인수/소인수 학급 환경에서 교사가 놓치기 쉬운 학생의 오개념을 3축 레이더 차트로 즉각 가시화.
- **과정 중심 맞춤형 피드백:** 단순 OX 평가가 아닌 정답을 유추할 수 있는 힌트형 발판(Scaffolding)을 제공하여 자기주도적 성장을 촉진.
- **생활기록부 연계 데이터 자산화:** 1:1 지도 기록이 Google Sheets에 시계열로 영구 저장되어 학기말 학교생활기록부 교과학습발달상황(세특) 기록의 객관적이고 구체적인 증빙으로 활용 가능.
