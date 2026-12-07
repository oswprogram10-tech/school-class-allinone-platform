# 생각쑥쑥 4.1 — 정식 버전 2.1 — 학급 진단·서술형 평가·학습 게임 플랫폼

교사 PC에서 학교 내부망으로 운영하는 웹 앱입니다. 교사가 문항과 쉬운 평가 기준을 만들고, 학생이 답안을 작성·제출하며, 교사가 평가·피드백·고쳐쓰기를 운영합니다. 기존 학급 진단과 학습 게임을 함께 제공합니다.

별도로 [온라인 시범 운영판](https://schoolclassscorecheck.web.app)을 배포했습니다. 온라인판은 핵심 평가 기능과 일부 학습 도구를 제공하지만 로컬판 전체 기능의 완전 이전은 아닙니다. 신규 교사는 운영자 초대 코드로 가입한 뒤 학교 확인·개인정보·개인 AI 설정을 진행합니다. [온라인 제공 기능·제한 안내](https://schoolclassscorecheck.web.app/online-scope.html)와 [온라인 배포 보고서](cloud/DEPLOYMENT_REPORT.md)를 확인하세요. 기존 로컬 데이터는 자동 이관하지 않았습니다.

**2026-10-30 온라인 반영:** [자료 이관 v3](docs/local-online-direct-migration-v3.md), 푸시·이메일 알림 화면/API, 게임 실행·EduWorld 변경을 운영 Cloud Run과 Firebase Hosting에 배포했습니다. 이관 기능은 실제 교사 자료를 옮기지 않은 상태이며, 교사가 온라인 계정을 연결하고 검토·확정해야 합니다. 알림 발송은 운영 키 설정 전까지 비활성이고, 업로드 게임의 격리 실행은 검증 전까지 비활성입니다. 세부 범위와 증거는 [온라인 배포 보고서](cloud/DEPLOYMENT_REPORT.md)를 확인하세요.

## 사용 안내

- [프로젝트 구조와 데이터 경계](docs/architecture.md)
- [B21·B22 앱 진입·연동 계약](docs/app-integration-contract.md)
- [온라인 서버 업로드 파일 분류·준비](docs/online-upload-preparation.md)
- [온라인 통합 반영 2단계 검증 결과](docs/online-stage2-results-2026-10-20.md)
- [학생용 안내](docs/3.0/student.md)
- [교사용 빠른 시작](docs/3.0/teacher.md)
- [운영자 점검표](docs/3.0/operations.md)
- [설치·업그레이드·복구](docs/3.0/installation.md)
- [4.1 정식 버전 2.1 변경 사항과 검증 범위](docs/releases/RELEASE_NOTES_4.1.md)
- [이전 4.0 정식 버전 2.0 변경 사항](docs/releases/RELEASE_NOTES_4.0.md)
- [이전 3.1 Stable 1.0 변경 사항](docs/releases/RELEASE_NOTES_3.1.md)
- [3.0 기반 기능과 검증 범위](docs/releases/RELEASE_NOTES_3.0.md)

## 주요 기능

- 교사 신규 가입·개인 운영 설정·교사별 API 키 보호 저장, 학급·학생 관리, 공동 교사 교과별 권한과 즉시 철회
- 문제은행·첨부 자료·검수한 교육과정 자료 연결, 교사용/학생용 이중 기준과 배포 전 점검
- 학생별 QR 수업 입장, 개인 코드 로그인, 전체·개별·복수 문항 배포와 마감 연장
- 자동 저장·제출 확인·재인증·충돌 비교, HTTPS에서 암호화된 기기 보관본 복구
- 직접 채점·비공개 초안·별도 결과 공개·재제출·답안 버전 비교·자기 성찰
- 그림·사진·음성 첨부, 설치된 Tesseract 한국어 OCR, 지원 프로필·비계·교사 관찰·승인된 동료 피드백
- 성장 포트폴리오, 교사 검토용 생활기록부 문장 초안, 범용 CSV 내보내기
- 학급별 게임 제어·게이트웨이·활동 기록, 교사용 게임 관제실과 독립형 게임 모듈(정리 퍼즐·도형 공작소·에듀-로드·컬러풀 랩·에듀런 3D)
- 학교 처리 정책·2인 승인 보존기간 삭제·삭제 직전 백업·운영자 복구 도구
- 기본 차단된 외부 AI와 교사별 선택 설정. 가상 협의·묶음 분석 등 일부 3.0 AI 기능은 로컬 모의 결과이며 실제 AI 평가를 대신하지 않습니다.

## 실행

Firebase 온라인 시범판은 교사 PC판과 별도로 배포·운영하며, Hosting·Cloud Run·Firestore를 사용합니다. 기존 로컬 SQLite 평가 자료와 게임 자료는 온라인으로 자동 이관되지 않습니다. 로그인 후 [앱 목록](https://schoolclassscorecheck.web.app/apps.html)에서 역할에 맞는 독립 앱을 열 수 있습니다. ThinkGrow SSO가 연결되어 있으며, B22는 교사와 학생, B21은 학교 관리자에게 표시됩니다. [B21 학교 운영](https://b21-school-operations-hsadavgjkq-uc.a.run.app)은 일정·급식 관리 앱이고, [B22 중학교 전환 지원](https://b22-transition-support-hsadavgjkq-uc.a.run.app)은 초6 2학기~중1 1학기 전환 준비 앱입니다. 합성 교사 계정으로 B22 SSO와 B21 역할 차단을 검증했으며, 학교 관리자·학생 계정의 실제 로그인은 별도로 검증하지 않았습니다. 온라인판은 로컬판 전체 기능의 완전 이전이 아닙니다. 기능 범위와 제한은 [온라인 안내](https://schoolclassscorecheck.web.app/online-scope.html)와 [배포 보고서](cloud/DEPLOYMENT_REPORT.md), 운영 설정은 [클라우드 안내](cloud/README.md)를 참고하세요.

온라인 시범판의 서버형 게임 5종(골목, 도넛, 피코, 에듀런 3D, EduWorld 3D)은 교사가 마켓에서 설치하고, 방을 열 때만 그 게임 서버가 켜집니다. 교사 PC판은 지금처럼 내장 사본을 씁니다. 계획과 전환 기록은 [서버형 게임 5종 분리 계획](docs/game-modules/server-games-separation-plan-2026-11-20.md)과 [전환 실행 설명서](docs/game-modules/runbooks/server-games-separation.md)에 있습니다.

Python 3.10 이상, `requirements.txt`의 암호화 의존성, Node.js 22.5 이상이 필요합니다. 배포 ZIP에는 피코 파크와 익명 투표·룰렛의 Node 라이브러리가 들어 있어 따로 내려받지 않습니다. 에듀런 3D 라이브러리는 아직 들어 있지 않아 첫 일반 실행 때 `npm`으로 잠금 파일 기준 의존성을 설치합니다. 인터넷이 막혀 설치하지 못해도 앱은 그대로 켜지고, 게임 관제실에서 에듀런 3D만 ‘준비 안 됨’으로 표시되어 시작할 수 없습니다. 인터넷이 되는 상태에서 START.bat을 다시 실행하면 설치합니다. `--check`는 설치를 변경하지 않고 필요한 의존성만 점검합니다.

~~~powershell
python -m pip install -r requirements.txt
python -B launch.py --check
python -B launch.py
~~~

기본 HTTP 실행은 합성 자료 확인용입니다. 실제 학생 기기에서 카메라·마이크·암호화 보관 기능을 사용하려면 신뢰되는 HTTPS 구성이 필요합니다. `서버/classroom.env.example`을 저장소 밖의 보호된 설정 파일로 복사하고 실제 주소·인증서·DB 경로를 설정합니다.

~~~powershell
python -B launch.py --config "C:\학교운영\classroom.env" --check
python -B launch.py --config "C:\학교운영\classroom.env"
~~~

- 교사용 평가 앱: `https://localhost:8000/교사용_프로그램/essay.html`
- 학생용 평가 앱: `https://교사PC의LAN주소:8000/학생용_프로그램/essay.html`
- 교사 게임 관제실: `https://localhost:8000/교사용_프로그램/game-hub.html`
- 실제 초기 계정은 교사가 새로 만듭니다. 기본 관리자 비밀번호를 배포하지 않습니다.
- TLS는 기본 포트 8000을 유지합니다. 골목·도넛·피코 내부 엔진 포트는 8080·3000·5000이며 학생은 8000의 인증 게이트웨이를 통해 접속합니다.
- 에듀런 3D도 게임 관제실에서 시작하며, 관제실 교사 계정과 별도로 게임 안에서 교사 계정을 만듭니다. 에듀런 자료는 `서버/data/modules/edu-runner-3d/`에 별도 저장되고 기존 평가 DB와 분리됩니다.

## 데이터와 업그레이드

기본 평가 DB는 `서버/data/essay_assessment.sqlite3`이며 `ESSAY_DB_PATH`가 설정돼 있으면 그 경로를 사용합니다. 4.1(정식 버전 2.1)의 DB 구조 번호는 9이며 제품 버전·표시명과 별개입니다. 이번 버전명 변경은 DB 마이그레이션이나 데이터 변경을 요구하지 않습니다. 기존 DB는 먼저 백업하고 새 코드 폴더에서 업그레이드하세요. 암호화 보호 파일과 실행 OS 계정도 함께 보존해야 합니다.

배포 ZIP은 커밋된 실행 파일·문서로만 만들며 DB·학생 미디어·백업·API 키·인증서·캐시를 제외합니다. 서명 검증에는 `cryptography` 라이브러리를 사용합니다. 유출된 과거 신뢰키는 폐기했고, 새 프로젝트 자체 키의 공개키만 앱에 등록했습니다. 개인키는 저장소·앱·배포물에 포함하지 않으며 이 키는 교육청 등 외부 기관의 인증을 뜻하지 않습니다. 4.1 커밋의 성공한 GitHub Actions 실행에서 `think-grow-4.1-package` 산출물을 받아야 합니다. 기존 v2.0 Release와 3.0 DB 호환성은 별도로 보존됩니다.

## 이번 완료 기준과 남은 현장 확인

3초 로그인 목표는 사용자의 요청으로 이번 교사 PC판 완료 판정에서 제외했습니다. 기존 측정값은 삭제하지 않고 기록합니다. 실제 35대 기기·학교 Wi-Fi 시험과 교사별 유료 OpenAI 품질 평가는 현장 확인으로 남아 있습니다. 학교 처리 정책·설치 환경은 교사가 설정하고 운영 담당자가 확인해야 합니다. Firebase 온라인판은 별도 서비스이며 교사 PC판에 연결되거나 로컬 DB를 자동 이관하지 않습니다.

한국어 OCR은 합성 인쇄체 이미지로 실행을 확인하는 수준이며 손글씨 정확도를 보장하지 않습니다. 브라우저 음성 인식은 기기·브라우저 지원과 서비스 제공자의 처리 방식에 따라 다릅니다. 교육과정 전 교과 공식 원문을 검수 완료한 상태로 제공하지 않으며, 생활기록부 초안은 교사가 원문·현행 지침과 대조해야 합니다.

## 개발 검증

~~~powershell
python -B -m unittest discover -s tests -p "test_*.py"
node --test tests/test_game_security.js tests/test_essay_browser.js tests/test_essay_offline.js tests/test_student_service_worker.js tests/test_picture_password_ui.js tests/test_firebase_cloud_ui.js tests/test_app_launcher.js tests/test_game_hub.js tests/test_game_gateway.js tests/test_browser_fixture_server.js
node tests/run_browser_35.js
node tests/run_edge_offline_service_worker.js
~~~

Foundation·교육과정 브라우저 검사는 OS 임시 폴더에 고유한 합성 DB와 프로필을 만듭니다. 결과는 기본 `tests/device-results/`에 저장하며, 이전 결과를 보존하려면 `TEST_RESULT_DIRECTORY`로 별도 경로를 지정합니다.

Python 시험에는 Pillow가 필요하며 실제 OCR 시험에는 Tesseract와 `kor` 언어팩이 필요합니다(시험용 한글 글꼴은 `tests/fixtures/fonts/`에 들어 있습니다). 브라우저 시험에는 Playwright가 필요합니다. `run_edge_offline_service_worker.js`는 Microsoft Edge가 설치된 Windows에서 실행하며, 루프백 서버·임시 프로필·합성 수업만 사용해 오프라인 새로고침을 확인합니다. 자동 시험은 합성 자료와 격리된 DB를 사용합니다. TLS·게임 통합 시험의 실행 조건은 GitHub Actions 설정을 참고하세요.

## 새 화면 파일을 더할 때

교사·학생 화면(`essay.html`)은 여러 스크립트를 정해진 순서로 한 묶음(`essay-app.js`)에 담아 실행합니다. 각 파일은 따로 실행되는 클래식 스크립트이고 전역 이름을 함께 씁니다. 새 화면 파일은 아래 규칙으로 만듭니다. 기존 파일은 이 규칙에 맞춰 한꺼번에 고치지 않습니다.

**쓰는 규칙**

- 파일 전체를 자기 범위로 감쌉니다: `'use strict'; (() => { … })();`. 전역에 새 이름을 만들지 않습니다. `cloud/site/guardian.js`가 이 모양입니다.
- `essay.js`의 도구는 `window.ThinkGrowUI` 묶음으로만 꺼내 씁니다(`el`, `button`, `card`, `api`, `notice`, `render` 등 42개. 목록은 `essay.js` 맨 끝). 묶음에 없는 `essay.js` 전역은 쓰지 않습니다. 필요하면 먼저 묶음에 더할지 정합니다.
- 묶음의 값은 **쓸 때마다** 읽습니다: `const UI = window.ThinkGrowUI;`로 받아 두고 `UI.el(...)`, `UI.classId`처럼 씁니다. 파일 맨 위에서 `const { teacherNavGroups } = UI;`처럼 미리 꺼내 두면, 뒤에 실리는 파일이 바꿔 끼운 것을 보지 못합니다.
- 메뉴에 항목을 더하거나 화면을 떠날 때 할 일을 등록하는 것은 묶음의 여덟 이름에 대입해서 합니다: `cleanup`, `beforeNavigate`, `openUtilityPanel`, `teacherNavGroups`, `studentNavGroups`, `classView`, `assignmentView`, `studentHome`. 예: `const before = UI.teacherNavGroups; UI.teacherNavGroups = function () { const groups = before(); …; return groups; };`. 그 밖의 이름은 묶음을 통해 바꿀 수 없습니다.

**등록 점검표**

| 무엇을 더했나 | 등록할 곳 |
| --- | --- |
| 교실 PC판·온라인판이 함께 쓰는 화면 스크립트(`학생용_프로그램/`, `교사용_프로그램/`) | `서버/essay_bundle_manifest.py`의 순서 목록. `ThinkGrowUI`는 `essay.js`가 끝날 때 만들어지므로 `essay.js` 뒤에 둡니다. 교사만 쓰면 `TEACHER_ONLY`, 학생 화면도 그 이름을 읽으면 `COMMON` |
| 위와 같음 | `tests/test_essay_assets.py`의 기대 순서 목록 |
| 온라인판 전용 화면 스크립트(`cloud/site/*.js`) | `scripts/firebase_prepare.py`의 `essay_bundle`에 `modules.append(...)` 한 줄(공통 순서 뒤에 붙습니다) |
| 어느 쪽이든 | `essay.js` 전체를 훑어 "이 글자가 없어야 한다"를 확인하는 테스트가 새 파일도 훑게 합니다. 파일 목록을 가진 테스트: `tests/test_teacher_copy_x4.py`(`TEACHER_FILES`), `tests/test_app_dialog.js`(`CONVERTED`) |
| 어느 쪽이든 | `docs/maintenance/modules/shell-navigation.md`의 "현재 공통 순서" 줄 |
| 온라인 서버가 쓰는 새 파이썬 파일(`cloud/*.py`) | `.dockerignore`의 허용 목록과 `scripts/firebase_deploy.py`의 `SOURCE_FILES`. 빠지면 서버 이미지에 실리지 않아 서버가 뜨지 않습니다 |
| 교실 PC판 서버(`서버/`)도 가져다 쓰는 새 `cloud/*.py` | 위에 더해 `scripts/build_release.py`의 `SHARED_FILES`. 빠지면 학교 배포 묶음에 실리지 않습니다. 확인: `tests/test_release.py` |

서비스 워커(`학생용_프로그램/sw.js`)와 HTML의 script 태그는 묶음 파일 하나만 가리키므로 고칠 필요가 없습니다.
