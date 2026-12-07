---
feature_id: packaging
reviewed_commit: 177c82a99e95bf41a1396ef5c2501c2d6796aeb4
environments: [local, cloud, offline-image]
entrypoints: [서버/essay_bundle_manifest.py, scripts/firebase_prepare.py, 서버/start_server.py, scripts/build_release.py, scripts/firebase_deploy.py, cloud/Dockerfile, .dockerignore]
public_contracts: [build_release.ROOT_DIRS, build_release.SHARED_FILES, firebase_deploy.SOURCE_FILES, firebase_deploy.build_source_files, firebase_prepare.web_files, essay_script_paths]
read_first:
  - scripts/build_release.py
  - scripts/firebase_deploy.py
  - .dockerignore
  - tests/test_release.py
  - tests/test_firebase_build_source.py
allowed_edits:
  - scripts/build_release.py
  - scripts/firebase_deploy.py
  - scripts/firebase_prepare.py
  - .dockerignore
  - cloud/Dockerfile
  - 서버/essay_bundle_manifest.py
  - tests/test_release.py
  - tests/test_firebase_build_source.py
  - tests/test_essay_assets.py
invariants:
  - DB, 학생 미디어, 백업, 키, 인증서, 캐시를 산출물에 넣지 않는다
  - 학교 zip은 커밋된 HEAD 파일만 담는다
  - cloud/ 공유 모듈은 표준 라이브러리와 다른 공유 모듈만 import한다
  - 기존 URL과 service worker 캐시 호환을 유지한다
deploy_paths:
  - "학교 zip: scripts/build_release.py → think-grow-<버전>.zip (Classroom CI artifact)"
  - "Cloud Run: scripts/firebase_deploy.py SOURCE_FILES → cloud/Dockerfile"
  - "Hosting: scripts/firebase_prepare.py"
  - "오프라인 이미지: cloud/*.py"
quick_checks:
  - python -B -m unittest discover -s tests -p test_release.py
  - python -B -m unittest discover -s tests -p test_essay_assets.py
  - python -B -m unittest discover -s tests -p test_firebase_build_source.py (3분 정도)
related_checks: [tests/test_essay_assets.py, tests/test_release.py, tests/test_firebase_build_source.py, tests/test_student_service_worker.js]
---

# 패키징·산출물

새 파일이나 import를 추가할 때 Firebase `SOURCE_FILES`, `.dockerignore`, Docker COPY, Hosting 산출, 로컬 release 포함 및 역할별 번들 목록을 함께 확인한다. 역할별 시작 스크립트 목록은 `서버/essay_bundle_manifest.py` 한 곳이며 로컬·온라인이 함께 쓴다. 출력 순서·기존 URL·service worker cache와 오래 열린 브라우저의 자산 호환을 보존한다. [감사 §4, §5.3, §8](../../architecture-stabilization-plan-2026-11-09.md).

소스 포함 시험은 wiring의 근거이지 실제 사용자 동작의 대체가 아니다. 허용 목록에 실제 import 가능한 산출물이 들어가고 민감 경로가 빠졌는지 별도 확인한다. 배포 ZIP에서 DB·학생 미디어·백업·키·인증서·캐시를 제외하는 기존 계약을 유지한다. 로컬 ZIP은 `cloud/`에서 `SHARED_FILES`의 네 파일(`__init__.py`, `question_types.py`, `learning_analysis.py`, `authoring_items.py`)만 담는다(W4, PR #22). 오프라인 이미지는 `cloud/*.py`만 묶으므로 공유 모듈은 `cloud/` 아래 표준 라이브러리 전용으로 둔다. 파일 삭제는 사용 경로·외부 호환·복구 근거·회귀 검사를 모두 확인한 뒤 별도 승인 범위에서 판단한다. [README](../../../README.md), [검증 안내](../validation.md), [병합과 릴리스](../merge-release.md).

| 작업 유형 | 편집 원본·심볼 | 함께 확인할 경계 / 검사 |
|---|---|---|
| Cloud Run 새 모듈 | [firebase_deploy.py](../../../scripts/firebase_deploy.py) `SOURCE_FILES`, `build_source_files` | [Dockerfile](../../../cloud/Dockerfile) COPY, [.dockerignore](../../../.dockerignore), [source 시험](../../../tests/test_firebase_build_source.py) |
| EduWorld 파일 | 같은 `build_source_files`의 명시 목록·asset 선택 | Dockerfile의 `experiments/eduworld-3d-prototype/` COPY 및 런타임 참조 |
| Hosting 자산 | [firebase_prepare.py](../../../scripts/firebase_prepare.py) `web_files`, `prepare` | symlink 거부·제외 조건·기존 URL 및 역할별 산출 |
| 평가 번들 | [essay_bundle_manifest.py](../../../서버/essay_bundle_manifest.py) `essay_script_paths` | 로컬·온라인 순서 일치·온라인 추가분 [시험](../../../tests/test_essay_assets.py); [화면 카드](shell-navigation.md) |
| 배포 ZIP | [build_release.py](../../../scripts/build_release.py) `ROOT_DIRS`, `SHARED_FILES`와 커밋된 HEAD 파일 선택 | 새 루트 모듈 포함·민감 경로 제외·버전·해시, [ZIP 격리 실행 시험](../../../tests/test_release.py). 미커밋 수정은 ZIP에 포함되지 않는다. W4(PR #22) 뒤로 `SHARED_FILES`는 `cloud/` 파일 4개이며, 목록은 [문항 규칙 카드](assessment-rules.md)에 있다. [병합·릴리스](../merge-release.md) |
| 새 `cloud/` 공유 모듈 | 위 Cloud Run 행과 같은 세 곳 | W3·W4에서 만든 7개 모듈(`learning_analysis`, `problem_packages`, `lesson_flows`, `help_requests`, `student_support`, `class_roster`, `authoring_items`)은 모두 `SOURCE_FILES`와 `.dockerignore`에 있다(2026-11-12 확인). 새 모듈도 같은 세 곳에 넣고, 모듈 시험에 허용 import 시험(`test_module_has_no_storage_*` 등)을 함께 둔다. 로컬 서버도 import하면 `SHARED_FILES`와 [ZIP 시험](../../../tests/test_release.py)의 허용 목록까지 고친다 |
| 함께 싣는 Node 라이브러리 | [build_release.py](../../../scripts/build_release.py) `VENDORED_APPS`(피코 파크 `ws`, 익명 투표·룰렛 `express`·`socket.io`·`qrcode`) | 학교망이 npm을 막아도 첫 실행에 내려받지 않도록 ZIP에 `node_modules`를 싣는다(2026-12-07, ZIP 약 7.4MB). 커밋된 `package-lock.json`으로 빌드 때 임시 폴더에서 `npm ci --omit=dev --ignore-scripts`를 돌려 담고, 설치된 판이 잠금 파일과 다르거나 허용 목록 밖 라이선스면 빌드를 멈춘다. 숨은 파일·`.bin`은 빼고 앱마다 `THIRD-PARTY-NOTICES.txt`(이름@판 라이선스)를 만든다. 에듀런 3D는 Prisma가 운영체제별 실행 파일을 받아야 해 싣지 않았다. 첫 실행 때 설치하되, 실패해도 `launch.py`는 멈추지 않고 안내만 하며, `서버/game_runtime.py` `RUNTIME_LIBRARIES`가 없는 라이브러리를 보고 그 게임을 `not_ready`(게임 관제실 ‘준비 안 됨’)로 두고 시작을 거절한다. 시험은 npm 없이 잠금 파일에 맞춘 가짜 `node_modules`로 돈다. [ZIP 시험](../../../tests/test_release.py) |
| CI 도구 | [apt_install.sh](../../../scripts/ci/apt_install.sh) | `scripts/`는 학교 zip·Cloud Run 이미지에 들어가지 않는다. 우분투 미러 DNS 오류에 대비해 OCR 설치를 최대 3번 다시 시도한다(PR #27) |

학교 zip의 `docs/`는 허용 목록으로만 들어간다(`build_release.py` `school_doc`): `docs/3.0/` 사용 안내, `docs/releases/RELEASE_NOTES_*.md`, README가 링크하는 문서 5개(`SCHOOL_DOC_FILES`). 화면 캡처(`docs/ui-screens/`), 배포·검증 결과 JSON, 조사·설계·유지보수 기록 등 나머지 430개는 저장소에만 있다(2026-11-12, zip 42.6MiB → 3.8MiB). 근거 조사는 학교 쪽 코드가 `docs/`를 읽거나 띄우지 않고 zip 안에서 `docs/`를 가리키는 곳은 `README.md`뿐이라는 것이다. 학교에 새 문서를 내보내려면 `SCHOOL_DOC_PREFIXES`나 `SCHOOL_DOC_FILES`에 넣고 [ZIP 시험](../../../tests/test_release.py)의 허용 목록도 고친다. 남겨 둔 개발 문서 중 4곳은 zip에 없는 문서로 링크하고, 릴리스 노트 3.0·3.1의 설치 안내 링크(`docs/3.0/installation.md`를 `docs/releases/` 기준으로 씀)는 원래부터 깨져 있다.
