# Android·iPad·iPhone·Mac 검수 대체 조사

2026-11-01 공식 문서 조사. 에뮬레이터/SDK 설치·기동·빌드·서명·클라우드 Mac 구매/생성은 하지 않았다. 아래는 사용 가능성과 한계이며 실제 시험 결과가 아니다.

| 대상 | Windows에서 할 수 있는 것 | 별도 필요한 환경 | 대체하지 못하는 최종 검수 |
|---|---|---|---|
| 학생/학부모 Android | Android Studio Emulator(AVD)로 OS/화면별 설치·UI·SQLite·앱종료/재실행·API/가상서버·단절/재전송 시나리오 | 가상화/하드웨어 가속이 되는 Windows PC, RAM/저장 공간·SDK/시스템 이미지. 현재 PC 충족 여부 미점검 | 실제 제조사 절전/백그라운드·하드웨어키·터치·사진/녹음·GPU/WebView·실제Wi-Fi/업데이트/기기재부팅 |
| 학생 iPad·학부모 iPhone | 공통 JS/규칙/가상서버 시험·브라우저 크기 변경 가능. 이것은 iOS 앱 검수가 아님 | macOS의 Xcode와 Simulator에 각각 iPad/iPhone runtime. 직접 소유 Mac 또는 적법한 원격 Mac 사용 가능성. Windows용 브라우저 미리보기로 대체 불가 | 실제 서명·스토어 설치/업데이트·OS keychain·LAN 권한/실제망·녹음/입력·GPU/메모리·잠금/재부팅/백그라운드 |
| Mac | Windows에서 Mac 전용 결과를 검증했다고 주장할 수 없음 | Mac은 현재 앱 지원 대상이 아니라 Apple 앱 빌드·Simulator 실행 호스트. Apple의 macOS VM 경로도 Apple silicon Mac 기반 | VM/시뮬레이터가 Apple 하드웨어 접근 필요를 없애지 않음. Mac 앱 지원은 새 범위 결정 전 제외 |

## 공식 근거

- [Android Emulator](https://developer.android.com/studio/run/emulator): Windows에서 여러 Android API/화면을 시험하고 AVD별 전용 사용자 저장소를 사용한다. 조사 시 안내된 하드웨어 권장값은 RAM16GB·디스크16GB·64bit Windows10+이며 실제 최신 SDK/호스트 요구와 가속을 설치 전 재확인한다.
- [Android emulator networking](https://developer.android.com/studio/run/emulator-networking): 가상 네트워크 기능은 시험에 도움을 주지만 실제 학교 AP·기기 간 무선 통신/동시 부하와 같은 증거가 아니다. host 접근/주소는 설치한 emulator 버전에 맞춰 확인한다. TLS 검증을 끄거나 운영 주소를 변경해 시험하지 않는다.
- [Apple simulated/physical destinations](https://developer.apple.com/documentation/xcode/running-your-app-on-simulated-or-physical-devices), [Xcode system requirements](https://developer.apple.com/xcode/system-requirements): Apple 앱 Simulator와 빌드는 macOS/Xcode 환경을 필요로 한다. 지원 macOS/Xcode 조합은 준비 시 다시 고정하며 이 조사에서 새 버전을 설치하지 않았다.
- [Apple release-build testing](https://developer.apple.com/documentation/xcode/testing-a-release-build): Simulator는 사용자가 쓰는 실제 기기와 별도 환경으로 취급한다. 시뮬레이터 성공만으로 실제 배포본 성공을 판정하지 않는다.
- [macOS VM on Apple silicon](https://developer.apple.com/documentation/virtualization/running-macos-in-a-virtual-machine-on-apple-silicon): Apple이 문서화한 macOS 가상화 경로는 Apple silicon Mac 기반이다. Windows PC만으로 공식 Apple 빌드 환경을 완전히 대체할 수 있다는 결론은 아니다.

## 권고 검수 순서

1. Windows·Android emulator로 공통 기능과 오류/복구 시험부터 진행. 약30명 가상 학생도 시험하되 30대 물리 검수로 표시하지 않음.
2. Mac 접근 환경이 확보되면 iPad/iPhone Simulator로 각각 native bridge·UI·저장·네트워크 시험. 원격 Mac도 해당 서비스가 실제 Xcode 실행·디버깅·필요 Simulator를 제공하는지 확인 후 선택. CI빌드만 제공하는 서비스가 실시간/기기간 LAN 검수까지 제공한다고 가정하지 않음. 비용은 별도 승인 전 집행하지 않음.
3. 공개 배포 전에 사용 가능한 실제 Windows/Android, 실제 iPad와 학부모 iPhone에서 핵심 경로를 확인. iPhone은 새 학부모 플랫폼이므로 실기기 확보/접근은 추가 준비 조건이다. Apple 배포 계정/서명과 실제기기 사용은 각각 별도 준비 항목.
4. 학교/동등 교실망에서 교사1대+학생약30명의 연결·게임 이벤트·수합·PC재시작을 실측. 사용자는 망 사용이 가능한 것으로 계획하라고 했으므로 설계 전제로 채택하되 승인확인/실측은 미실행으로 남김.

시험 결과 표는 `자동 합성`, `Android emulator`, `Apple Simulator`, `실기기`, `실제 교실망`, `스토어 배포본`을 구분한다. 브라우저 viewport screenshot을 iPad 설치 검수로 기록하지 않는다.
