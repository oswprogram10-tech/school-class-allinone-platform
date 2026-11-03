# 설치판 등록·학생 수업 준비 후속 구현 — 2026-11-03

사용자는 남은 순서를 차례대로 구현하도록 요청했고 필요한 자동 검사도 승인했다. 설치 파일은 정식판 완성 후 공개한다는 결정을 유지한다.

## 실제 서비스

- 등록 페이지: https://schoolclassscorecheck.web.app/offline-register.html
- 새 전용 Cloud Run: thinkgrow-offline-api, min0/max1, non-root Python 컨테이너.
- 최신 전용 리비전: thinkgrow-offline-api-00003-j8r.
- Hosting: sites/schoolclassscorecheck/versions/c7c4af54bb08592c.
- 기존 운영 think-grow-api-00058-976의 리비전·template·traffic 보존 fingerprint를 배포 전후 비교했다. 기존 첫 화면과 다운로드 파일도 보존했다.
- 다운로드 catalog는 publication_approved=false, releases=[]다. EXE/APK/ZIP을 공개하지 않았다.

scripts/offline_device_rollout.py는 기본 읽기 전용 계획이며 --apply는 최초 연결, --update --apply는 자신이 만든 전용 서비스와 등록 화면만 갱신한다. 소스 positive archive·고정 issuer pin·Secret Manager 참조·immutable image digest·기존 운영 서비스 fingerprint·Hosting 파일/설정 비교를 거친다. 기존 main API의 광범위 배포를 호출하지 않는다. cloud/offline-deployment-state.json은 기존 cloud/deployment-state.json과 별도이며 이전 전용 릴리스를 보존한다.

발급키는 Windows 현재 사용자 DPAPI로 저장소 밖에 보관하고 전용 Secret Manager에만 전달했다. 게임/앱 업데이트 서명키와 분리했으며 앱에는 공개키만 넣었다. ID offline-credential-20261103, 공개키 fingerprint ee1f8243e341ae5ef183dd4ca82664dba5c848c7d9ada5bced8bf5fe08f1e97c. 비밀키를 문서·소스·명령 인수·로그로 출력하지 않는다.

## 경로와 보호 경계

| 경로 | 보호·기능 |
|---|---|
| GET /api/offline/v1/devices/capabilities | 공개 protocol·등록 준비 상태·공개키. 비밀 값 없음 |
| GET /api/offline/v1/devices/assignments | 학생 온라인 로그인·현재 활성/배정 확인 후 열린 수업의 id/title/class 이름만 반환 |
| POST /api/offline/v1/devices/code | 기존 역할별 로그인·같은 Origin, 학생 선택 수업 scope를 결속한 10분 코드 |
| POST /api/offline/v1/devices/redeem | 고정 HTTPS의 native 일회 코드·기기키 proof 준비. 원자적 동일 요청 재시도, 7일 자격 |
| POST /api/offline/v1/lessons/prepare | 발급자 서명 자격 + 기기서명(payload/action/시각/UUID/수업목록), 현재 epoch/철회/계정/학교·반 배정/과제 상태 확인 |

코드·redeem의 기존 역할 분리/원문 비저장/트랜잭션 불변조건을 유지한다. 전용 HTTP 서버는 /api/offline/ 외의 수업·게임·관리 API를 노출하지 않는다. 원래 /api/essay/** cookie/Origin 정책도 바꾸지 않는다.

수업 서명 도메인은 thinkgrow.lesson.v1 + NUL이고 요청 proof 도메인은 thinkgrow.lesson-request.v1 + NUL이다. 원문 UTF-8 payload를 검증한다. 서버는 snapshot 전체를 보내지 않고 본문·공개 힌트·학생 기준·승인된 학습 도움·7문항 유형 허용 필드만 내보낸다. 비공개 정답/해설/교사 메모/다른 학생 자료를 제외한다. 연결/순서형의 canonical ID를 정답 추론에 쓰지 못하도록 키 기반 opaque ID로 내보낸다. revision hash도 공개 내용만 대상으로 한다. 공식 글자 수 제한을 유지한다.

설치판 저장소에 계정별 암호화 lessons.sqlite3·서명/수신자/권한/기간 검사·작성 판본 고정·7유형 학생 편집·자동저장·재시작 복원·제출 대기열 UI를 연결했다. Windows DPAPI와 AndroidKeyStore 플러그인을 연결했고 학생·학부모 Android arm64 Debug 타깃을 빌드했다. Apple Keychain/CryptoKit 소스는 Mac/Xcode 빌드가 남아 있다.

현재 준비 범위는 텍스트 수업이다. 필수 첨부·게임·미디어가 있으면 OFFLINE_REQUIRED_CONTENT_UNSUPPORTED로 거부한다. 필요한 파일을 빼고 준비 완료라고 표시하지 않는다. 실제 제출 수신 API가 없어 제출 완료 대신 대기열 보관이라고 표시한다.

## 검수와 현재 한계

합성 자동 검사: 온라인 31개, Rust 코어 43개, 학생 브라우저 15개, 계정 화면 6개, 온라인 등록 화면 9개. Python 발급 수업을 Rust가 실제 검증하는 계약 fixture도 포함한다. Android JVM 암호화 3개와 APK에 담긴 정확한 역할별 .so hash도 확인했다. 공개 서버에서는 비로그인 401, 외부 Origin 403, 잘못된 코드 403, 잘못된 준비 증명 400, 공개키 일치, 기존 운영 API/다운로드 정책 보존을 확인했다.

실제 사용자 등록·실제 학생 수업 조회/저장이나 운영 학생 데이터 변경은 수행하지 않았다. 합성 DB 검사를 실제 Firestore 동시성 검수라고 표현하지 않는다. 사용자 결정으로 학교 LAN/실기기 검수를 다시 요구하지 않으며, 실행하지 않은 플랫폼 증거는 사실대로 구분한다.

## 이어갈 순서

1. 자격/키 회전·재부팅 신뢰 시간·PIN 분실/보호 백업 복구 보완.
2. 수업 필수 첨부/미디어·게임 의존성 준비와 native 표시.
3. 실제 온라인/교실 수신 장부·receipt·relay·취소·충돌·지연 검토.
4. 교사 채점·학부모 전기능·마켓 게임 실행.
5. 실제 앱 서명·HTTPS 업데이트 적용/복구·설치판 GitHub 원격 자동화·정식 배포. Apple 타깃은 Mac/Xcode 환경에서 빌드.

전체 설치판이나 정식 릴리스 완료가 아니다. 설치판 저장소 docs/registration-and-lessons-2026-11-03.md와 각 build-evidence가 최신 구현·검사·타깃별 근거다.

최종 Graphify AST 갱신 완료: 34,475 nodes / 75,488 edges / 1,744 communities. 신규 수업 API 노드도 포함됐음을 확인했다. 기존 SQL 추출기 부재 경고는 이번 Python API/검사 갱신을 막지 않았다.
