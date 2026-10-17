# thinkgrowing Firebase 프로젝트 읽기 전용 점검

> 아래는 2026-10-16 읽기 전용 점검 당시 기록이다. 2026-10-17 사용자의 결제 연결 및 배포 승인 후 Auth·Firestore·Storage·Cloud Run·Hosting을 실제 구성했다. 현재 상태는 [배포 결과](DEPLOYMENT_REPORT.md)를 우선한다. 과거의 API 비활성/앱 0개를 현재 상태로 해석하지 않는다.

점검일: 2026-10-16  
프로젝트 표시 이름: `thinkgrowing`  
Firebase 프로젝트 ID: `schoolclassscorecheck`

## 확인 결과

| 항목 | 읽기 전용 확인 결과 | 의미 |
|---|---|---|
| 프로젝트 | 활성 상태 | 이 Google 계정에서 프로젝트를 조회할 수 있음 |
| Firebase Hosting | 기본 사이트 `schoolclassscorecheck.web.app` 존재 | 현재 서비스 중인 사이트일 수 있으므로 내용을 확인하기 전에는 덮어 배포하지 않음 |
| Firebase 앱 | 등록된 앱 0개 | 교사용 웹 앱의 Firebase 앱 설정이 아직 없음 |
| Cloud Firestore | API가 비활성화되어 데이터베이스 목록을 조회할 수 없음 | 기존 Firestore DB나 실제 DB 위치가 없다고 단정할 수는 없음. 현재 점검에서 새로 켜지 않음 |
| Cloud Storage | 프로젝트 버킷 목록이 비어 있음 | Firebase Storage 버킷이 확인되지 않음 |
| Realtime Database | 인스턴스가 반환되지 않음 | 기존 RTDB 인스턴스가 확인되지 않음 |
| Firebase Authentication | 프로젝트 로그인 구성 조회 결과 `CONFIGURATION_NOT_FOUND` | 로그인 제공자 설정이 아직 마련되지 않은 것으로 보임. 사용자 계정 목록은 조회하지 않음 |
| Cloud Run | Admin API 비활성화 | 서비스 목록을 조회할 수 없음. 기존 서비스가 없다고 단정할 수는 없음 |
| 결제 | 프로젝트 결제 사용 안 함, 연결된 결제 계정 없음 | Cloud Run 배포와 Firebase Storage 버킷 생성 전 결제 계정 연결이 필요함 |

이 점검은 프로젝트·리소스의 메타데이터만 조회했다. 학생·교사 계정, 문서 내용, 파일 내용은 열지 않았고, Firebase 설정·API·결제·데이터·배포를 변경하지 않았다.

## 사용자가 직접 설정할 시점

로컬 에뮬레이터 개발에는 지금 추가로 설정할 것이 없다. 실제 온라인 서비스를 만들기 직전에 다음을 진행한다.

1. **결제 계정 연결:** Firebase Console에서 프로젝트를 Blaze 요금제로 연결한다. 프로젝트에는 현재 연결된 결제 계정이 없다. Cloud Run을 실제로 배포하려면 결제가 활성화되어야 하고, 2026-02-03부터 Cloud Storage for Firebase의 버킷 생성·접근에도 Blaze가 필요하다. 무료 사용량이 있어도 사용량이 한도를 넘으면 비용이 생길 수 있다.
2. **예산 알림 설정:** Blaze 연결 과정에서 예산 알림을 설정한다. 알림은 지출 상한이 아니라 사용량 통지이므로, 무과금을 보장하지 않는다.
3. **기존 Hosting 주소 확인:** 기본 사이트가 이미 있으므로, 현재 그 주소를 사용 중인지 확인하고 새 시범용 사이트와 기존 사이트 중 어느 쪽에 배포할지 정한다.
4. **로그인 앱 설정:** 교사 웹 앱을 Firebase에 등록하고 필요한 로그인 방식(우선 이메일/비밀번호)을 활성화한다. 기존 인증 설정은 아직 확인되지 않았다.
5. **Firestore 위치 확인:** 앞서 선택한 `us-central1`을 사용할 계획이다. Firestore 기본 DB 위치는 생성 후 변경할 수 없으므로, 생성 화면에서 최종 위치를 확인하고 나서 만든다. 이번 API 점검으로는 Firestore 위치를 읽을 수 없었다.

결제 연결은 소유자 권한과 사용자의 결제수단이 필요하므로 사용자 본인이 완료해야 한다. 완료 전까지 Firebase 에뮬레이터의 `demo-think-grow`에서 개발할 수 있다. 실제 프로젝트의 Cloud Run·Firestore·Storage를 만들거나 배포하지 않았다.
