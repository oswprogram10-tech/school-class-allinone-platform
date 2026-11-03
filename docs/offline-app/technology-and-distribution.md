# 기술·배포 선택

> 현행 기준(2026-11-01): [사용자 답변](decisions-2026-11-01.md)이 이전 권고에 우선한다. 두 GitHub 저장소·역할별 독립앱·학부모 Android/iPhone 전기능·게임 기본0/무료 마켓·자격만료 읽기/복구만·약30명/공개배포를 적용한다.

조사일2026-10-30. 권고는 설계 판단이며 설치·빌드·서명·스토어 제출을 수행하지 않았다.

## 권고와 대안

1순위는 **Tauri2 공통 셸 + 기존 HTML/JS 렌더러 + 제한된 Rust 명령 + native SQLite·파일·보안저장소**다. 교사 Windows에 기존 Python/Node 평가·게임 런타임만 고정 동봉한다. 학생 Windows/Android/iPad는 자체 DB·로컬 UI로 단독 실행하며 Python/Node 서버를 요구하지 않는다. 핵심 교육규칙을 Rust로 다시 작성하지 않는다.

이유: 웹 자산 재사용과 세 OS 저장/전송 코어 공유, 교사 sidecar 재사용. 위험: 새 Rust/모바일 브리지, WebView 차이, 녹음·TLS·WS·게임 호환성. **DB강제종료복구·OS키·한글입력·media·LAN TLS/WS·게임격리·업데이트**를 세 플랫폼에서 검증해야 확정한다. iPad 실검증 전 전체 지원확정 금지.

| 대안 | 장점 | 비용·전환조건 |
|---|---|---|
| Windows Tauri + 모바일 Capacitor8 | 기존 웹·모바일 native 생태계 | 저장브리지2종. Tauri 모바일 필수게이트 실패 시 선택 |
| Windows Electron + 모바일 Capacitor | Windows Chromium/Node 통합 | 설치크기·CVE/업데이트·모바일 별도. WebView2 호환 문제가 치명적이면 검토 |
| Flutter/MAUI/개별native UI | native control | 문항·게임·UI 재작성량/규칙드리프트 커서 1차 비권고. 직접 검증 안 함 |
| PWA/교사서버+학생웹 | B09 활용 | 확정한 학생 설치형·native 영속 저장을 충족하지 않아 제품 대안 제외 |

공식: [Tauri prerequisites](https://v2.tauri.app/start/prerequisites/), [SQL](https://v2.tauri.app/plugin/sql/), [capabilities](https://v2.tauri.app/security/capabilities/), [sidecar](https://v2.tauri.app/develop/sidecar/). 조사시 SQL 문서는 Windows/Android/iOS와 Rust최소1.90을 기재한다. 안정 core/plugin 조합을 lockfile로 고정하고 실제 빌드 확인한다. SQL plugin이 DB암호화·키복구·제품트랜잭션을 자동 제공하지 않는다. 학생 WebView에 임의 SQL·shell·전체 파일 권한 금지.

[Capacitor 설치](https://capacitorjs.com/docs/getting-started), [iOS](https://capacitorjs.com/docs/ios)는 조사시 iOS15+·Xcode26+를 안내한다. 안정8계열과 SQLite plugin major를 함께 검증하며 9beta는 안정출시 의존성으로 선택하지 않는다. [community SQLite](https://github.com/capacitor-community/sqlite)의 SQLCipher/모바일/Electron 지원은 별도 plugin·의존성 검증 대상이다.

## 유사 OSS 활동·라이선스·호환성

GitHub connector로 원본 metadata·releases·issues를 읽었다. 날짜UTC, pushed_at은 지원품질 보증이 아니다.

| 원본 | 최근 활동/릴리스 | 라이선스·참고·위험 |
|---|---|---|
| [Tauri](https://github.com/tauri-apps/tauri) | push10-29, 안정[2.12.5](https://github.com/tauri-apps/tauri/releases/tag/tauri-v2.12.5)10-21 | metadata Apache-2.0, 개별crate 고지 확인. Rust/JS·system WebView. [WKWebView emoji stall16428](https://github.com/tauri-apps/tauri/issues/16428) 입력검수 참고, iPad 재현확인 아님 |
| [plugins-workspace](https://github.com/tauri-apps/plugins-workspace) | push10-29, updater2.14.1 10-28 | Apache-2.0 metadata, plugin별플랫폼/MSRV. [shell stdin3748](https://github.com/tauri-apps/plugins-workspace/issues/3748) sidecar비동기검수 |
| [Capacitor](https://github.com/ionic-team/capacitor) | push10-29, 안정[8.6.0](https://github.com/ionic-team/capacitor/releases/tag/8.6.0)10-28, 9beta별도 | MIT. JS/Swift/Kotlin. [Android activity8690](https://github.com/ionic-team/capacitor/issues/8690), [iOS prompt8664](https://github.com/ionic-team/capacitor/issues/8664) 재실행·브리지검수 |
| [community/sqlite](https://github.com/capacitor-community/sqlite) | push08-06, archived=false·open39관측 | MIT, core major/SQLCipher호환 별도확인. 대안 plugin이지 기본확정 아님 |
| [Electron](https://github.com/electron/electron) | push10-30·archived=false | MIT·Chromium/Node. Windows 대안, 안정릴리스번호는 이번 미조사 |
| [Kolibri](https://github.com/learningequality/kolibri) | push10-28, 안정[0.19.5](https://github.com/learningequality/kolibri/releases/tag/v0.19.5)07-13·0.20alpha별도 | MIT metadata·Python/Vue. 오프라인교육 배포/동기화 패턴 참고, 생각쑥쑥ID/평가/iPad앱 대체 아님. [Windows service15705](https://github.com/learningequality/kolibri/issues/15705) 운영검수 참고 |

코드는 복사하지 않았다. 채택 시 core/plugin/전이의존성·Python/Node·폰트·게임자산의 원본 LICENSE/NOTICE·SBOM을 확인한다. metadata만으로 라이선스 적합성 완료 판정 금지.

## 설치·서명·업데이트·조건

| 대상 | 개발자 준비 | 사용자/학교 조건·비용 | 현 판정 |
|---|---|---|---|
| 교사 Windows | NSIS/MSI·별도 appID/DB경로, 고정Python/Node/게임의존성·WebView2 offline installer | 설치실행정책·방화벽/포트·공간. Authenticode발급 명의·인증서/서명서비스 비용미정 | 실제 깨끗한PC 설치·재부팅·업데이트 미검수 |
| 학생 Windows | 서버없는 설치본·WebView2 offline옵션·OS사용자별데이터 | 설치권한·공용/개인계정·공간 | 단독/계정전환/업데이트 미검수 |
| 학생 Android | signedAPK·Play용AAB·동일packageID/서명키 업데이트 | 학교MDM/ManagedPlay 또는 개인Play/허용직접설치. Play일회US$25·본인확인/시험조건 | 모델/OS미확인·실기기 미검수 |
| 학생 iPad | Mac/Xcode·서명계정·bundleID/provisioning·Swift bridge | Developer Program 연US$99(환율/세금별도), 면제/조직조건확인. 개인AppStore/unlisted, 학교CustomApps+SchoolManager/MDM | Mac/계정미확인·iPad당장사용불가·서명/설치미검증 |

공식: [Windows/WebView2](https://v2.tauri.app/distribute/windows-installer/), [Windows signing](https://v2.tauri.app/distribute/sign/windows/), [Android signing](https://v2.tauri.app/distribute/sign/android/), [Play 계정](https://support.google.com/googleplay/android-developer/answer/6112435), [Apple membership](https://developer.apple.com/programs/), [Unlisted](https://developer.apple.com/support/unlisted-app-distribution/), [Custom Apps](https://support.apple.com/guide/deployment/distribute-custom-apps-dep0113f6e18/web).

[TestFlight 최대90일](https://developer.apple.com/help/app-store-connect/test-a-beta-version/testflight-overview/)은 지속 정식배포 대체가 아니다. 무료Xcode설치도 대규모 지속배포로 가정하지 않는다. Enterprise 직원배포를 일반학생/개인기기에 쓸 수 있다고 가정하지 않는다. unlisted링크는 인증이 아니다. 스토어 심사를 우회하는 실행코드 OTA 대신 승인된 앱업데이트와 수업자산을 구분한다.

Android APK도 장기 무조건무계정/무료로 확정하지 않는다. [개발자확인](https://developer.android.com/developer-verification)은 2026-09-30 일부국가부터·2027이후확대 안내다. 한국 출시시 정책 재확인. 이번에 계정/외부자원을 생성하지 않았다.

[Tauri updater](https://v2.tauri.app/plugin/updater/)의 업데이트서명과 OS Authenticode는 별개다. 모바일은 스토어/MDM/native설치 절차다. 수업중 업데이트 연기·오프라인 사용유지·사전DBsnapshot·schema호환·미전송보존·서명/해시실패거부·수동서명설치파일 경로가 필요하다.

## 도메인 없는 교실 연결·보안 저장

온라인 등록에서 서명된 교실 CA/공개키·serverID를 확인하고 native TLS에서 chain·hostname/IP SAN·유효기간·용도·등록키를 검증하는 방식이 우선 후보다. QR은 URL/교실ID만 담으며 신뢰키/로그인자격을 담지 않는다. 앱이 native로 받아 로컬 안전URL로 렌더하고 게임 WS/SSE도 같은 경계를 통과해야 한다. OS별 검증 전 가능성 설계다. allow-invalid-cert·무조건trust handler·전역ATS예외 금지. 학교MDM CA배포는 별도대안이다.

공식: [Android network security](https://developer.android.com/privacy-and-security/security-config), [iOS LAN privacy](https://developer.apple.com/documentation/technotes/tn3179-understanding-local-network-privacy), [Android Keystore](https://developer.android.com/privacy-and-security/keystore). iPad LAN/Bonjour권한, Windows방화벽, 카메라/마이크를 최소범위로 요청한다. OS키후보는 Windows DPAPI/Credential Manager·Android Keystore·iOS Keychain. 하드웨어보호는 기기별기록이다. random data key로 레코드/첨부를 AEAD봉인하고 OS키로 감싼다. 자체암호알고리즘 금지. SQLCipher는 별도라이선스/빌드검증 후 대안이다.

용량관리 방식은 **설치형 기준 재산정으로 확정**했다. 기존3수업·수업50MiB·전체150MiB는 역사적 참고값이며 고정정책으로 채택하지 않는다. 수업별 실제자산총량·별도교사한도·기기여유공간을 확인한다. 무제한/수GB자동다운로드를 확정하지 않는다. EduWorld 전체가 아닌 선택수업 dependency closure를 검증한다. 필수누락/공간부족은 준비완료가 아니다. 미전송자료는 cache회수 대상에서 제외한다. 최종예산은 실측·사용자확인 필요다.

## 역할별 패키징 결정 (2026-11-01)

설치 산출물은 `ThinkGrow Teacher`, `ThinkGrow Student`, `ThinkGrow Parent` 세 앱으로 나누며 app/bundle/package ID·스토어 목록·권한·인증 시작 화면·업데이트 채널을 분리한다. 교사 Windows 앱, 학생 Windows/Android/iPad 지원 범위는 유지한다. 학부모 앱은 Android/iPhone 독립 앱으로 확정됐다. 개인 명의 공개 배포의 계정·서명·스토어 준비는 아직 미완료다. 하나의 실행파일에 역할 선택기를 제공하지 않는다.

공통 런타임/규칙 패키지를 앱별 빌드에 포함할 수 있지만, 교사 로컬 DB·학생 보관함·학부모 자격과 저장소는 공유하지 않는다. 학교의 앱 설치 권한·MDM 설정도 역할별 패키지로 배포한다. 관리자 앱·관리자 로그인은 설치판에 만들지 않는다. 관리자 작업은 온라인 전용이다.

## 현행 배포·검수 조건

개인 명의 공개 배포, 계정·서명 수단 없음. 학부모 Android/iPhone 추가. 현재 권고 기술의 iOS 범위는 학생 iPad·학부모 iPhone 각각 검증한다. Android emulator는 Windows에서 사용 가능, Apple Simulator는 Mac/Xcode 환경 필요, 실제기기검수를 대체하지 않음. [공식 문서 조사](research-emulator-validation-2026-11-01.md) 참조. 마켓게임 iOS 구현은 Apple 2.5.2/4.7 조건과 제한된 브리지를 검토한다. 기존3수업/150MB 정책은 고정안으로 채택하지 않고 기기 실측 예산으로 재산정한다.
