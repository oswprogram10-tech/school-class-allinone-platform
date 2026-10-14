# 📱 학생용 탐구 배움터 (Student Client - Dimension Dusk-Lit Workspace)

> 2026-10-14 정리: 현재 웹 실행은 서버에서 `index.html`/`essay.html`을 사용합니다. 아래 Android 탑재 설명은 과거 설계 기록이며, 2개 Java 파일은 프로젝트 밖 복구 보관함으로 이동했습니다. `학생용_프로그램.html`은 최신 `index.html`로 연결하는 별칭입니다. [정리 내역](../서버/FILE_CLEANUP.md)

본 폴더(`학생용_프로그램`)에 포함된 파일만으로 학생용 프로그램을 단독 실행하고 운영할 수 있습니다.  
새롭게 적용된 **Dimension 디자인 시스템(어스름한 밤하늘 테마 & 프로스티드 글래스 패널)**을 통해 학생들의 눈 피로도를 낮추고 인공지능과의 몰입감 높은 상호작용을 제공합니다.

---

## 1. 폴더 내 파일 구성

| 파일명 | 역할 및 설명 |
| :--- | :--- |
| **`index.html`** / **`학생용_프로그램.html`** | **[실행 파일]** 더블 클릭 시 브라우저에서 즉시 실행되는 학생용 단독 웹앱 (Dimension 다크 테마 적용) |
| **`StudentWebViewBridge.java`** | Android 태블릿 탑재 시 WebView ↔ Java 메인 스레드 간 양방향 통신 브리지 |
| **`LessonRouterBridge.java`** | 비동기 백엔드 REST HTTP 통신 및 3축 평가 DTO 직렬화 모듈 |
| **`README.md`** | 학생용 프로그램 기능 및 Dimension 디자인 시스템 가이드 |

---

## 2. 디자인 시스템 (Dimension Design Tokens)

본 학생용 클라이언트는 고대비의 어두운 보이드 캔버스 위에 노을빛 그라디언트와 프로스티드 글래스 패널을 배치하여 미래지향적이면서도 차분한 학습 환경을 조성합니다.

### 🎨 핵심 디자인 토큰
- **Canvas / Background**: Void Canvas (`#0a0a0a`), Graphite Card Base (`#161616`)
- **Frosted Glass Panel**: 반투명 글래스 (`rgba(22, 22, 22, 0.65)`), 블러 효과 (`backdrop-filter: blur(14px)`), 극세사 헤어라인 테두리 (`1px solid rgba(229, 229, 229, 0.14)`)
- **Sunset Horizon Hero**: 상단 히어로 영역에 노을빛에서 어두운 심해로 이어지는 은은한 그라디언트 앰비언트 배치 (`linear-gradient(135deg, rgba(230, 115, 60, 0.28) 0%, rgba(107, 98, 242, 0.22) 50%, rgba(16, 19, 36, 0.5) 100%)`)
- **Dusk Accent**: 포인트 바이올렛 (`#6b62f2`), 소프트 앰버 (`#e6733c`), 에메랄드 성공 지표 (`#10b981`)
- **White Pill CTA**: 메인 전송 버튼에 고광택 흰색 필(Pill) 스타일 적용 (`#ffffff` 배경, `#000000` 볼드 타이포, `border-radius: 9999px`, 호버 시 부드러운 스케일 및 글래스 광선 효과)
- **Voice Mic Interface**: 둥근 프로스티드 마이크 토글 버튼 (`border-radius: 9999px`), 녹음 활성화 시 실시간 펄스 링 파동 애니메이션 작동
- **Typography**: Display & Body는 모던한 DM Sans 및 Pretendard 가변 폰트 적용

---

## 3. 단독 실행 방법 (웹 브라우저)

1. 본 폴더 내의 **`index.html`** (또는 **`학생용_프로그램.html`**)을 더블 클릭하여 Chrome 또는 Edge 브라우저에서 실행합니다.
2. 외부 파일 의존성 없이 브라우저 자체 기능만으로 **100% 완전 단독 동작**합니다.
3. 상단 헤더에서 학생 번호/이름(예: 1번 김민준)과 학습 교과(국어, 수학, 과학, 사회, 영어, 예체능)를 선택합니다.
4. **마이크 버튼**을 눌러 음성(Web Speech API, `ko-KR`)으로 풀이 과정을 말하거나 키보드로 직접 텍스트를 입력합니다.
5. **`[✨ 생각 전송하고 AI 피드백 받기]`** (White Pill CTA) 버튼을 클릭하면:
   - 학생 화면에 자기주도 사고를 유도하는 **3문장 스캐폴딩(힌트 발판) 질문 카드**가 프로스티드 글래스로 즉시 렌더링됩니다.
   - 교사용 프로그램(`교사용_프로그램/index.html`)이 실행 중인 경우, 브로드캐스트 채널(`antigravity_classroom_channel`)을 통해 교사 대시보드 레이더 차트로 실시간 전송됩니다.
6. 빠른 시연을 위해 **`[🚨 오개념 답변 예시]`** 및 **`[✨ 우수 답변 예시]`** 프리셋 칩도 상단에 제공됩니다.

---

## 4. 교사용 프로그램과의 실시간 상호연동

- 학생 화면에서 과제나 답변을 전송하면 **교사용 프로그램(`교사용_프로그램/index.html`)**에 즉시 실시간 통신이 이루어집니다.
- 별도의 웹 소켓 서버 없이 최신 브라우저의 `BroadcastChannel API` 및 `localStorage cross-storage event` 백업 파이프라인을 활용하여 창 간 통신을 지원합니다.
- 교사가 특정 학생의 오개념 지도를 완료(`지도 완료 처리`)하면 학생 화면의 상태 인디케이터도 자동으로 갱신됩니다.

---

## 5. Android 태블릿 앱 탑재 방법

1. Android Studio 프로젝트의 `app/src/main/assets/` 폴더에 본 폴더의 `index.html`을 복사합니다.
2. `StudentWebViewBridge.java`와 `LessonRouterBridge.java`를 프로젝트 Java 패키지 경로에 복사합니다.
3. Activity에서 WebView를 설정하고 자바스크립트 인터페이스를 연결합니다:
   ```java
   WebView webView = findViewById(R.id.studentWebView);
   webView.getSettings().setJavaScriptEnabled(true);
   StudentWebViewBridge bridge = new StudentWebViewBridge(webView, (subject, text) -> {
       // 비동기 AI 평가 엔진 호출 및 학생 피드백 콜백 반환
   });
   webView.loadUrl("file:///android_asset/index.html");
   ```
4. `AndroidManifest.xml`에 오디오 녹음 및 인터넷 권한을 선언합니다:
   ```xml
   <uses-permission android:name="android.permission.RECORD_AUDIO" />
   <uses-permission android:name="android.permission.INTERNET" />
   ```
