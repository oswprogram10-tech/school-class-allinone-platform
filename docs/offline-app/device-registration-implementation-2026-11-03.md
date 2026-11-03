# 설치판 기기 등록 API 구현 — 2026-11-03

> 첫 API 배치의 역사적 기록이다. 이후 전용 서비스에 실제 연결했다. 최신 상태는 [등록·수업 진행 기록](registration-and-lessons-2026-11-03.md)을 따른다. 아래 미배포/빈 공개키 표기는 첫 배치 당시 상태다.

사용자는 Windows의 Setup.exe 기본·무설치 ZIP 보조 배포를 확정했고 남은 설치판 구현과 필요한 자동 검사를 요청했다. 앱 파일은 정식판 완성 후 공개한다. 이번 서버 변경은 소스와 합성 검사만 수행하며 운영 배포·실제 계정/학생 자료 변경을 하지 않았다.

## 연결한 경로

| 요청 | 인증·입력 | 동작 |
|---|---|---|
| POST /api/offline/v1/devices/code | 동일 Origin, 기존 교사/학생 또는 학부모 로그인 쿠키. app_id, assignment_ids | 서버 역할에 맞는 앱만 허용. 현재 활성 계정·학교 접근·학생 과제 배정 재확인 후 256비트 무작위 등록 코드 발급. 10분 유효, 발급 간 30초 제한 |
| POST /api/offline/v1/devices/redeem | native 일회용 코드, protocol=1, app_id, request_id UUID, device_id UUID, device_public_key Base64 | 자격 발급자 서명을 포함한 credential 반환. Origin이 있으면 공개 사이트와 일치해야 하며, 쿠키나 앱이 보낸 subject/role을 신뢰하지 않음 |

코드 원문은 Firestore에 저장하지 않고 SHA-256 식별자만 저장한다. offlineDeviceCodes, offlineDeviceIssuance, offlineDevices는 기존 server-only Firestore 규칙 아래에 있다. 코드 사용과 기기 장부·서명 자격 기록을 하나의 트랜잭션으로 저장한다. 응답 유실 뒤 같은 요청·기기·키는 동일 credential을 재수신하며 다른 바인딩 재사용·철회·구 epoch 재생·만료는 거부한다. 재시도 때 계정과 과제 배정도 다시 확인한다.

서명 payload는 설치판 contracts/offline-v1.schema.json의 Grant 필드 순서와 UTF-8 compact JSON 규칙을 따른다. 서명 도메인은 thinkgrow.credential.v1 + NUL이며 Ed25519다. 자격 기간은 7일이다. 학생 scope에는 서버가 확인한 school_id/class_id/assignment_id만 들어간다. 정답·교사 메모·다른 학생 기록·기기 개인키·로컬 숫자코드는 전달하지 않는다. 학교가 연결되지 않은 과제 준비는 OFFLINE_CLASS_NOT_READY로 명시적으로 거부한다.

교사·학부모는 우선 비어 있는 학생 과제 scope로 자신의 기기만 등록한다. 이 자격만으로 채점·학부모 자료 API나 제출 수신 권한을 새로 만들지는 않는다. 그 기능들은 각 도메인의 서버 권한 검사를 별도로 연결해야 한다. 오프라인 자격이 만료되어도 앱에 보관한 자료는 삭제하지 않는다.

## 운영 활성화 전 필요한 설정

- 서버의 THINKGROW_OFFLINE_CREDENTIAL_KEY_ID와 THINKGROW_OFFLINE_CREDENTIAL_KEY(32바이트 Ed25519 seed의 Base64)를 별도 비밀 저장소로 제공해야 한다. 이번 구현은 키를 자동 생성하거나 기존 게임/릴리스 키를 재사용하지 않는다.
- 같은 공개키를 설치판 release/native-policy.json의 credential_keys에 고정해야 한다. 예제·합성 검사 키를 제품에 넣지 않는다.
- 서버 운영 배포·실제 등록 코드 발급 화면과 수업 준비 흐름을 연결해야 한다. 유지보수 모드에서는 기존 쓰기 차단을 따른다.
- 기기/계정 철회 관리, 키 회전, PIN 분실 복구, 실제 Firebase 트랜잭션 동시성 검증은 후속 단계다. 오프라인 단절 상태에서 즉시 철회되었다고 주장하지 않는다.

설정이 없으면 OFFLINE_NOT_CONFIGURED로 차단한다. 현재 설치판 공개키 목록도 비어 있으므로 새 등록 버튼은 비활성이다. 운영 서버에 연결되었다거나 전체 설치판이 완성되었다고 판정하지 않는다.

## 검사

합성 Firestore 대역의 트랜잭션·임시 키·임시 HTTP 서버로 11개 통과. 로그인 없는 코드 발급 거부, 실 HTTP 라우터 연결, 서명·7일 기간·scope, 코드 원문 비저장, 같은 요청 재생, 다른 기기/키 재사용 거부, 동시 사용 한 건만 승인, 비활성 계정·철회·만료·구 epoch 차단을 확인했다. 기존 Firebase 기반 회귀 15개도 통과했다. 운영 Firebase나 실제 학생 자료를 사용하지 않았다.

검사 명령: python -m unittest discover -s tests -p test_offline_devices.py -v .

Windows 등록·잠금 UI와 설치 프로그램의 상세 구현/현재 남은 순서는 설치판 저장소 docs/windows-packaging-and-registration-2026-11-03.md를 기준으로 한다.

Graphify AST 갱신 완료: 34,369 nodes, 75,168 edges, 1,685 communities. 기존 SQL 추출기 부재 경고는 남지만 이번 Python API 소스 갱신은 완료했다.

배포 소스 선정 검사 4개 통과. 신규 두 모듈을 Docker 허용 목록에도 추가하고 누락 방지 assertion을 보완한 뒤 해당 검사를 다시 통과했다. 소스 작업용 목록 추가만으로 Docker COPY 대상에 포함된 것으로 판단하지 않는다.
