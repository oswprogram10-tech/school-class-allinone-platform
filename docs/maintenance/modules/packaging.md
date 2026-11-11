---
feature_id: packaging
reviewed_commit: f5c414f2a0243e0932d38145f09b287614163974
environments: [local, cloud, offline-image]
entrypoints: [서버/essay_bundle_manifest.py, scripts/firebase_prepare.py, 서버/start_server.py, scripts/build_release.py, cloud/Dockerfile, .dockerignore]
related_checks: [tests/test_essay_assets.py, tests/test_release.py, tests/test_firebase_build_source.py, tests/test_student_service_worker.js]
---

# 패키징·산출물

새 파일이나 import를 추가할 때 Firebase `SOURCE_FILES`, `.dockerignore`, Docker COPY, Hosting 산출, 로컬 release 포함 및 역할별 번들 목록을 함께 확인한다. 역할별 시작 스크립트 목록은 `서버/essay_bundle_manifest.py` 한 곳이며 로컬·온라인이 함께 쓴다. 출력 순서·기존 URL·service worker cache와 오래 열린 브라우저의 자산 호환을 보존한다. [감사 §4, §5.3, §8](../../architecture-stabilization-plan-2026-11-09.md).

소스 포함 시험은 wiring의 근거이지 실제 사용자 동작의 대체가 아니다. 허용 목록에 실제 import 가능한 산출물이 들어가고 민감 경로가 빠졌는지 별도 확인한다. 배포 ZIP에서 DB·학생 미디어·백업·키·인증서·캐시를 제외하는 기존 계약을 유지한다. 로컬 ZIP은 `cloud/`에서 문항 규칙 두 파일(`cloud/__init__.py`, `cloud/question_types.py`)만 담는다. 오프라인 이미지는 `cloud/*.py`만 묶으므로 공유 모듈은 `cloud/` 아래 표준 라이브러리 전용으로 둔다. 파일 삭제는 사용 경로·외부 호환·복구 근거·회귀 검사를 모두 확인한 뒤 별도 승인 범위에서 판단한다. [README](../../../README.md), [검증 안내](../validation.md), [병합과 릴리스](../merge-release.md).

| 작업 유형 | 편집 원본·심볼 | 함께 확인할 경계 / 검사 |
|---|---|---|
| Cloud Run 새 모듈 | [firebase_deploy.py](../../../scripts/firebase_deploy.py) `SOURCE_FILES`, `build_source_files` | [Dockerfile](../../../cloud/Dockerfile) COPY, [.dockerignore](../../../.dockerignore), [source 시험](../../../tests/test_firebase_build_source.py) |
| EduWorld 파일 | 같은 `build_source_files`의 명시 목록·asset 선택 | Dockerfile의 `experiments/eduworld-3d-prototype/` COPY 및 런타임 참조 |
| Hosting 자산 | [firebase_prepare.py](../../../scripts/firebase_prepare.py) `web_files`, `prepare` | symlink 거부·제외 조건·기존 URL 및 역할별 산출 |
| 평가 번들 | [essay_bundle_manifest.py](../../../서버/essay_bundle_manifest.py) `essay_script_paths` | 로컬·온라인 순서 일치·온라인 추가분 [시험](../../../tests/test_essay_assets.py); [화면 카드](shell-navigation.md) |
| 배포 ZIP | [build_release.py](../../../scripts/build_release.py) `ROOT_DIRS`, `SHARED_FILES`와 커밋된 HEAD 파일 선택 | 새 루트 모듈 포함·민감 경로 제외·버전·해시, [ZIP 격리 실행 시험](../../../tests/test_release.py). 미커밋 수정은 ZIP에 포함되지 않는다. W4(PR #22) 뒤로 `SHARED_FILES`는 `cloud/` 파일 4개이며, 목록은 [문항 규칙 카드](assessment-rules.md)에 있다. [병합·릴리스](../merge-release.md) |
