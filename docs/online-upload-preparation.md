# 온라인 서버 업로드 준비

교사와 학생은 웹 브라우저로 접속한다. 운영자는 공개 화면을 Firebase Hosting에,
API·게임 서버를 Cloud Run에 배포한다. Firestore·Storage는 별도 자료 저장소다.
로컬 작업 폴더 전체를 올리지 않는다.

## 준비본 만들기

프로젝트 루트에서 실행한다. 클라우드 로그인이나 네트워크 접근 없이 동작한다.

```powershell
python -B scripts/prepare_online_release.py
```

매번 `dist/online-release/날짜-시간-식별자/` 아래에 새 준비본을 만든다.
기존 파일은 덮어쓰지 않으며, 소스·자료를 옮기거나 삭제하지 않는다.
현재 작업 파일의 변경분도 허용 목록에 속하면 포함하고, HEAD·브랜치·변경 경로와
선택한 원본의 SHA-256을 기록한다. Git 커밋·푸시·실제 배포는 실행하지 않는다.

| 준비본 위치 | 역할 | 업로드 대상 |
|---|---|---|
| `firebase/hosting/` | 웹 화면·스크립트·승인된 정적 게임 | Firebase Hosting |
| `firebase-hosting.zip` | 위 웹 파일과 준비본용 Hosting 설정 | 압축 해제 후 Hosting CLI로 배포 |
| `cloud-run/source/` | Python API·Node 게임 런타임·잠금 파일·Dockerfile | Cloud Run 이미지 빌드 컨텍스트 |
| `cloud-run-source.tar.gz` | 서버 소스 묶음 | 검증 후 Cloud Build 등의 입력 |
| `config/`, `firebase.data-rules.json` | 자료 규칙·인덱스·서버 환경 템플릿 | 운영자가 변경 필요성을 별도로 검토 |
| `operator/` | 로컬 분류표·출처·파일 해시·준비 검사 결과 | 운영자 보관, 웹에 공개하지 않음 |
| `UPLOAD-GUIDE.md` | 해당 준비본의 용량과 후속 순서 | 운영자 안내 |

`.git`, `node_modules`, Python 캐시, 에뮬레이터·시험 로그, 임시 파일은 업로드 묶음에서
제외한다. 실제 기록·SQLite·백업·개인 설정·키·인증서도 원래 위치에 보존한다.
분류표는 제외 파일의 내용에 접근하지 않고 이름과 길이만 조사한다. 보존 자료·로컬
상태·미검토 파일의 상세 이름은 CSV에서 숨긴다. 연결된 경로는 따라가지 않는다.

## 준비 과정의 점검

- 기존 Hosting 허용 목록 빌더로 웹 산출물을 새로 생성한다.
- 기존 Cloud Run 소스 선택 목록으로만 서버 파일을 복사한다.
- 서버 Python 문법·내부 모듈 누락, Cloud 모듈의 Docker 허용 목록을 검사한다.
- 생성된 HTML의 로컬 스크립트·스타일·미디어 경로를 검사한다.
- 준비된 서버 폴더에서 API 모듈을 가져오고, Node.js가 있으면 묶음의 JavaScript 문법을 검사한다.
- 선택한 배포 파일에 기존 비밀키 탐지 패턴을 적용한다.
- 준비 도중 선택된 원본 변경 여부와 ZIP·TAR 내용 무결성을 확인한다.

기존 `firebase/build-manifest.json`의 `production_ready: false`는 빌더가 항상 쓰는
과거 단계의 표시이며 자동 검사 판정이 아니다. 이를 성공 값으로 바꾸지 않는다.
이번 준비 결과는 `operator/preparation-report.json`에 별도로 기록한다.
배포 파일 준비 성공은 전체 기능의 온라인 동등성·컨테이너 실행·실서비스 검증 완료를
의미하지 않는다. 기존 PC판 데이터는 자동 이관되지 않는다.

분수·어휘 미니게임은 별도 온라인 SDK를 `/game_sdk.js`로 제공한다. LAN SDK는
로컬 원본에 보존하고 Hosting에 포함하지 않는다. 준비 검사는 새 점수 API·서버 모듈의
묶음 연결과 예전 점수 주소·localhost 의존의 부재를 확인한다. 이 정적 검사가 통과해도
실제 로그인·방 입장·중복 저장·교사별 격리 시험을 대신하지 않는다.
0·1단계 운영 기준과 보완 결과는 [결과 보고서](online-stage0-1-results-2026-10-20.md)에 기록한다.
온라인 투표는 전용 클라우드 화면을 사용하며 Express/Socket.IO 전용 화면은 제외한다.

## 로컬 회귀 검증

```powershell
python -B -m unittest discover -s tests -p test_prepare_online_release.py -v
python -B -m unittest discover -s tests -p test_firebase_build_source.py -v
python -B -m unittest discover -s tests -p test_firebase_foundation.py -v
node --test tests/test_firebase_cloud_ui.js tests/test_firebase_game_sharing_ui.js
```

자료 계층과 게임·백업의 넓은 회귀 범위는 기존 `cloud/README.md`와
`scripts/firebase_local.py test`를 따른다. 이 준비 도구는 해당 전체 시험이나 실제
Docker 빌드를 대신하지 않는다. 실제 업로드 전에 준비본의 변경 코드와 이들 결과를
검토하고, 서버 이미지 확인 → Cloud Run → Hosting → 실사이트 순서로 진행한다.

`.dockerignore`와 `scripts/firebase_deploy.py`의 서버 선택 목록을 함께 유지해야 한다.
새 API 모듈을 소스 목록에만 넣고 Docker 허용 규칙에서 빠뜨리면 컨테이너 안에
파일이 없어 실행에 실패하므로 준비 단계에서 이를 차단한다.
