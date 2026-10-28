# 프로젝트 구조와 데이터 경계

생각쑥쑥에는 교사 PC에서 실행하는 로컬판과 Firebase/Cloud Run 온라인판이 함께 있지만, 두 판은 별도 서비스이며 데이터 저장소를 공유하거나 자동 이관하지 않는다. 기능을 함께 보이게 한다고 해서 인증·저장 계층을 합치지 않는다.

## 주요 경로

| 경로 | 책임 |
|---|---|
| `START.bat`, `launch.py` | 교사 PC판의 실행 진입점과 실행 환경 확인 |
| `서버/` | 로컬 HTTP 서버, SQLite 기반 평가 데이터, 교실·게임 런타임 |
| `교사용_프로그램/`, `학생용_프로그램/` | 로컬판 교사·학생 화면 및 내장 게임 UI |
| `게임_서버/source_games/` | 게임 모듈의 편집 가능한 원본 프로젝트 |
| `서버/installed_modules/` | 교사 PC판에서 설치·실행되는 모듈 배포본 |
| `cloud/site/` | 온라인판의 정적 화면 원본 |
| `cloud/` | 온라인 API, Firestore/Storage 서비스, Firebase 설정·규칙 |
| `cloud/*_routes.py` | 온라인 API의 도메인별 HTTP 경로·요청 계약 처리 |
| `cloud/game_package.py` | 게임 ZIP 패키지의 순수 형식·경로·위험 파일 검사 |
| `cloud/backup_schedule.py` | 백업 일정 입력 검증·시간대 해석·실행 주기 계산 |
| `cloud/learning_peer_review.py` | 동료 피드백 배정·제출·교사 검토·신고 흐름을 `LearningExtensionsService`와 동일한 권한·트랜잭션 객체로 구성 |
| `cloud/learning_common.py` | 학습 도메인 공통 텍스트·ID·시간 직렬화 보조 함수 |
| `cloud/service_container.py` | Cloud Run 서비스의 프로세스 단위 지연 생성·의존성 구성 |
| `cloud/inquiry_file_validation.py` | PDF/PPTX 업로드의 파일 형식·압축·매크로·XML 안전성 검증 |
| `cloud/inquiry_pptx.py` | 접근 검증 후 전달된 PPTX 바이트에서 슬라이드·서식·발표자 노트·이미지를 추출 |
| `cloud/evaluation_exports.py` | 교사 권한 확인을 유지하는 평가 CSV·교육행정 CSV 미리보기/내보내기 |
| `cloud/evaluation_ocr.py` | 한국어 Tesseract 탐지·OCR 실행·전사 초안 저장/조회 |
| `cloud/evaluation_ai.py` | 교사별 AI 키 암호화·계정 설정·제공자 연결·응답 검증 |
| `cloud/evaluation_ai_workflow.py` | 학생별 처리 동의·개인정보 미리보기·AI 제안·검토·비용 한도 |
| `cloud/evaluation_media.py` | 문제 첨부와 학생 답안 미디어 검증·저장·권한·무결성 확인 |
| `cloud/evaluation_growth.py` | 관찰 기록·성장 포트폴리오·학교생활기록 초안과 문구 지침 검사 |
| `cloud/evaluation_common.py` | 평가 도메인의 공유 텍스트 검증·날짜 직렬화 보조 함수 |
| `scripts/firebase_prepare.py` | 허용 목록 기준 온라인 Hosting 파일 산출 |
| `scripts/firebase_deploy.py` | 명시적 Cloud Run 배포 소스 선택 및 배포 보조 |
| `cloud/site/apps-catalog.js` | B21·B22 앱 ID·대상·상태·진입 주소의 유일한 원본 |
| `cloud/site/apps.js`, `cloud/site/apps.html` | 로그인 세션을 확인해 이용 가능한 앱과 준비 상태를 보여주는 `/apps.html` 진입 화면 |
| `docs/app-integration-contract.md` | 앱 진입·세션·SSO 미충족 조건·독립 배포 계약 |
| `tests/` | 로컬·온라인·게임·패키지 경계 회귀 검사 |
| `docs/releases/` | 버전별 변경 기록 |

## 보존해야 할 경계

- 로컬 SQLite(`ESSAY_DB_PATH` 또는 `서버/data/`)와 온라인 Firestore/Storage는 별도다. 폴더 정리나 서비스 분리 과정에서 스키마 변경·데이터 이관을 동반하지 않는다.
- 로컬 `서버/essay_api.py`, `서버/inquiry_api.py`, `서버/game_api.py`는 HTTP 진입 파일에서 도메인 API를 분리하는 경계다. 신규 기능도 인증과 도메인 서비스 계층을 우회하지 않는다.
- 온라인 `cloud/api_server.py`는 공통 HTTP/보안 경계와 도메인 라우트 디스패치를 소유한다. 개별 도메인의 경로·요청 처리는 `cloud/*_routes.py`, 서비스 인스턴스 생성은 `CloudServices`로 분리했으며, 저장·인가 로직은 각 도메인 서비스에 둔다.
- 온라인 배포는 자동 전체 폴더 복사가 아니다. 새 Python 모듈은 `scripts/firebase_deploy.py`의 `SOURCE_FILES` 허용 목록 및 `tests/test_firebase_build_source.py` 검증에도 등록해야 한다.
- Hosting 파일은 `firebase_prepare.py`의 허용 목록으로만 공개한다. `cloud/`나 로컬 앱 폴더 전체를 공개 경로로 바꾸지 않는다.
- `/apps.html`의 앱 카드 표시 여부는 사용 편의를 위한 필터일 뿐 인가가 아니다. B21·B22는 자체 출처·저장소·배포를 가지며, 실제 접근 권한은 각 앱 서버가 다시 확인한다. 세션 쿠키 `__session`은 호스트 전용·`SameSite=Strict`이므로 다른 도메인 앱으로 자동 전달하지 않는다.
- 게임 소스, 설치본, 온라인 내장 엔진/정적 게임은 서로 다른 생명주기를 가진다. 경로를 옮길 때 manifest, 서명·해시, 백업 범위, 실행 URL을 함께 검증한다.

## 현재 모듈화 수준과 추가 필요성

현재 구조는 **기능 경계에서는 상당히 모듈화되어 있지만, 일부 서비스 파일 내부는 아직 큰 단일 책임 묶음**이다. 따라서 전체를 다시 쪼개기보다는 함께 바뀌고 독립 검증되는 책임만 점진적으로 분리하는 편이 적절하다.

| 영역 | 확인된 모듈 경계 | 판단 |
|---|---|---|
| 교사 PC 서술형 평가 | `서버/essay_service.py`가 저장소·기초 기능·교육과정·단계별 평가 mixin과 문항 형식 모듈을 조합 | 이미 잘 분리된 편. 새 문제 유형은 기존 검증·채점 경계를 재사용 |
| 교사 PC API·기능 | `essay_api.py`, `inquiry_api.py`, `game_api.py`, 투표 gateway/runtime/operations가 별도 파일 | 도메인별 분리는 되어 있음. 진입점 `start_server.py`와 인증 흐름은 유지 |
| 게임 | 게임별 `게임_서버/source_games/<id>/` 소스, `manifest.json`, 공통 registry/installer/runtime/gateway 및 `서버/installed_modules/<id>/` 배포본. 온라인판 ZIP 검사는 `cloud/game_package.py`로 분리하고 설치·권한·Storage 생명주기는 `GameService`에 유지 | 모듈식 추가를 지원함. 원본과 설치본을 수동 동기화하지 말고 검증된 패키징 흐름을 사용 |
| 온라인 Firebase API | 도메인별 `cloud/*_routes.py`와 Cloud 서비스 컨테이너, 평가·수업·게임·백업 서비스가 분리됨. PDF/PPTX 검증과 PPTX 해석, 게임 ZIP 검사, 백업 예약 계산, 동료 피드백 흐름도 각각의 모듈로 분리 | 라우트 분리는 완료됨. `cloud/api_server.py`에는 공통 HTTP 처리와 디스패치가 남고 일부 도메인 서비스가 큼 |
| 데이터·인증 | 로컬 SQLite와 온라인 Firestore/Storage, 로컬·Firebase 인증 경로가 분리됨 | 의도된 분리이므로 통합하지 않음. 파일 이동만으로도 경로·배포 동작이 바뀌지 않는지 검사 |
| 테스트·운영 문서 | 테스트는 도메인별 파일이지만 다수가 `tests/` 평면 구조와 명시 경로에 의존 | 논리적 분류는 있으나 폴더 이동은 우선순위가 낮음. 러너와 CI 경로를 함께 바꿀 때만 진행 |

### 우선 권고

1. **서비스 내부 분할 현황:** CSV 내보내기, OCR/전사, AI 계정·제공자, AI 동의·제안 흐름, 미디어 저장·검증, 관찰·성장 기록은 각각 `cloud/evaluation_exports.py`, `cloud/evaluation_ocr.py`, `cloud/evaluation_ai.py`, `cloud/evaluation_ai_workflow.py`, `cloud/evaluation_media.py`, `cloud/evaluation_growth.py`로 분리했다. 온라인 탐구실 파일 형식 검증도 `cloud/inquiry_file_validation.py`에 있다. 나머지 서비스 코드는 아래 권한·트랜잭션 검토 원칙을 적용한다.
2. **보존 삭제 안전 분리(보조 로직 완료):** 삭제는 교사 학급 소유권·2인 승인자 재인증·미리보기 해시 일치 확인을 거친다. 보호 백업의 잠금 정책과 업로드 후 크기·세대·체크섬을 확인한 다음, 영속 작업 저널 준비 → Firestore 삭제와 Storage 정리 대기 상태 및 감사 기록을 단일 batch로 커밋 → generation 조건부 Storage 정리/재시도 순서로 동작한다. 이 경계는 `cloud/evaluation_materials.py`에 그대로 둔다. 미리보기와 실행이 공유하는 결정적 삭제 대상 지문을 `cloud/evaluation_retention_logic.py`로 분리했으며, `tests/test_evaluation_retention_logic.py`에서 기존 해시 호환·순서 독립성·자료 유형 구분을 검증한다. 실제 삭제 흐름의 이동·재설계는 별도 안전성 검토를 거친다.
3. **도메인 라우트 분리 완료:** `/api/games/**` 및 기존 `/api/game-modules/**` 별칭 라우팅은 `cloud/game_routes.py`, 교육과정 검색·미리보기·가져오기·보관 라우팅은 `cloud/curriculum_routes.py`, 교사 초안·라이브러리·보관 문제 라우팅은 `cloud/teacher_tools_routes.py`, 최초 교사 설정·개인정보 정책 라우팅은 `cloud/account_setup_routes.py`, 수업·학생 CRUD 라우팅은 `cloud/classroom_routes.py`, 문제·과제·제출·채점 라우팅은 `cloud/assessment_routes.py`, 백업 정책·생성·복구 미리보기/리허설 라우팅은 `cloud/backup_routes.py`, 학습 확장 라우팅은 `cloud/learning_routes.py`, 투표·룰렛 라우팅은 `cloud/vote_routes.py`, 탐구실의 공개 입장·협업·파일 HTTP 라우팅은 `cloud/inquiry_routes.py`, 로그인·로그아웃·세션·계정 라우팅은 `cloud/identity_routes.py`, 평가 자료·미디어·OCR·AI·보존 API 라우팅은 `cloud/evaluation_materials_routes.py`로 분리했다. `cloud/api_server.py`는 서비스 공급자와 공통 HTTP 핸들러를 전달한다. 각 도메인의 Origin 거부, 인증 오류, 응답 헤더, 별칭(게임·투표)과 미지원 경로 계약을 관련 회귀 테스트로 고정했다. 공개 경로·요청 형식·상태 코드 변경은 하지 않았다.
4. **지금 나누지 않을 것:** 단지 줄 수를 줄이기 위한 얇은 래퍼, 로컬·온라인 DB 공통화, 테스트 폴더 전체 이동, 게임별 서버 재분리. 이들은 이득보다 계약·운영 위험이 크다.

모듈 분리 완료 기준은 공개 API·인증·권한·데이터 형식 유지, 관련 회귀 통과, Firebase 배포 허용 목록 갱신, 루트 실행 진입점 유지다.

## 리팩토링 진행 기준

1. 기존 공개 함수·API 계약을 유지하는 순수 구성/라우팅 분리부터 한다.
2. `cloud/inquiry_service.py`의 파일 업로드 검증은 별도 모듈로 분리했다. `cloud/assessment_data.py`, `cloud/evaluation_materials.py`, `cloud/inquiry_service.py`, `cloud/game_service.py`의 나머지 메서드는 소유권 검사·원자 트랜잭션과 강하게 결합되어 있어 이번 검토에서는 추가 추출하지 않았다. 새로 분리 가능한 계약과 해당 회귀 테스트가 확인될 때만 별도 작업으로 진행하며, 파일 줄 수만 보고 자르지 않는다.
3. 교사 PC판의 `EssayService`는 이미 stage별 mixin 모듈로 나뉘어 있으므로 동일한 코드를 다시 쪼개지 않는다.
4. 테스트 파일은 현재 CI·에뮬레이터 스크립트가 개별 경로를 직접 참조한다. 폴더 이동은 실행 명령과 import를 동시에 바꾸고, 호환 경로를 검증하는 별도 작업으로 진행한다.
5. 각 단계에서 합성 데이터 회귀를 통과한 뒤 다음 도메인을 분리한다. 코드 구조 변경만으로 실서비스 배포를 수행하지 않는다.
