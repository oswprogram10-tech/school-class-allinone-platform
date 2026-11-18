# 카드 RETIRE-PATHS: 앱 화면 게시가 T5에서 지운 파일을 운영에서도 빼게 하기 (2026-11-18)

## 목표
T5(PR #78)는 기본 게임 복사본과 옛 SDK를 앱 사이트 빌드에서 뺐습니다. 그래서 지금 `scripts/publish_branch_web_ui.py`는 운영에는 있는데 빌드에는 없는 파일을 만나 항상 `Live files the branch no longer builds`로 멈춥니다. 또 `publish_assets()`는 운영 버전을 통째로 복제하므로, 그대로 두면 복사본이 운영에 계속 남습니다.

이 카드가 끝나면 다음과 같이 동작해야 합니다.
- 일부러 지운 경로 3종은 게시할 때 운영에서 빠집니다.
- 그 밖의 경로가 빠지면 지금처럼 멈춥니다.

## 일부러 지운 경로 (정확히 이 3개)
```
^/play/(drawer-sort|shape-clippers|edu-road|colorful-lab)/
^/games/
^/game_sdk\.js$
```
엔진 게임 경로(`/play/alley8/...`, `/play/donut/...` 등)는 Hosting 파일이 아니라 Cloud Run이 내보냅니다. `/play/` 전체를 빼면 안 되고, 위 4개 id로만 좁힙니다.

## 할 일 (구현 결정)
1. **`scripts/publish_branch_web_ui.py`**
   - 모듈 상수 `RETIRED_PATTERNS`: 위 3개 문자열의 튜플. `re.compile`한 목록과 `retired(path) -> bool` 도우미를 둡니다.
   - `select(branch, live_paths, read)`의 반환을 **`(assets, removed)`** 로 바꿉니다.
     - 운영에만 있는 경로(`RESERVED` 제외) 중 `retired()`에 맞는 것은 정렬해 `removed`로 돌려줍니다.
     - 맞지 않는 것이 하나라도 있으면 지금과 같은 메시지로 `RuntimeError`를 냅니다.
     - 빌드(branch)에 퇴역 경로가 들어 있으면 `RuntimeError('Retired path is back in the branch build: ...')`를 냅니다. exclude가 그 파일까지 지우는 사고를 막기 위해서입니다.
   - `main()`
     - 계획 JSON 출력에 `'removed': removed`를 추가합니다. 사용자가 `--publish` 전에 무엇이 지워지는지 볼 수 있어야 합니다.
     - `publish_assets(..., removed=removed)`로 넘깁니다.
2. **`scripts/publish_school_admin_pages.py`의 `publish_assets()`**
   - 키워드 인자 `removed=()`를 추가합니다.
   - **`removed`가 비어 있으면 동작·요청·보고서가 지금과 바이트 단위로 같아야 합니다.** 다른 게시 스크립트 4개가 이 함수를 씁니다.
   - `removed`가 있을 때만 아래처럼 동작합니다.
     - 미리 확인: `removed`의 모든 경로가 `source_files`에 있어야 합니다. 없으면 `RuntimeError`를 냅니다.
     - 보고서에 `'removed_paths': sorted(removed)`를 넣습니다. `--publish` 없는 계획 출력에도 보입니다.
     - clone 요청 본문: `{'sourceVersion':…, 'finalize':False, 'exclude':{'regexes':[...]}}`.
       - regexes는 **퇴역 경로를 정확히 하나씩** 맞추는 식입니다: `'^' + re.escape(path) + '$'`. 넓은 패턴을 쓰지 않습니다.
       - 경로가 아주 많아 요청이 지나치게 커지면 멈추고 보고합니다. 마음대로 넓은 패턴으로 바꾸지 않습니다.
     - 복제 뒤 확인을 `files(client,name) == {**{p:h for p,h in source_files.items() if p not in removed}, **hashes}`로 바꿉니다.
     - release 뒤에는 각 퇴역 경로를 `read_live`로 다시 읽어 **404**인지 확인합니다.
       - `urllib.error.HTTPError`의 `code == 404`이면 정상입니다.
       - 기존 확인과 같이 2초 간격으로 5번까지 다시 시도합니다.
       - 404가 아닌 경로는 보고서 `removed_still_served`에 넣습니다. `removed_verified`는 참·거짓으로 기록합니다.
       - 보고서를 쓴 뒤 하나라도 남아 있으면 `RuntimeError`를 냅니다.
3. **공식 문서 확인 (꼭)**
   - 이 저장소에서 clone의 exclude 필터는 처음 씁니다. 구현 전에 Firebase Hosting REST API 공식 문서에서 `sites.versions.clone`의 `exclude` 필드를 확인합니다. 확인할 것은 `PathFilter`, `regexes`의 이름·모양과 정규식이 무엇에 맞춰지는지(앞에 `/`가 붙은 파일 경로인지)입니다.
   - 문서가 위 형식과 다르면 문서를 따르고, 보고에 출처 URL과 차이를 적습니다.
   - 문서를 열 수 없으면 구현은 위 형식대로 하고, "문서 확인 못 함"을 보고에 분명히 적습니다.
4. **런북 한 줄**: `docs/game-modules/runbooks/game-origin-site.md`에 다음 내용을 한 줄로 덧붙입니다.
   - 앱 화면 게시 스크립트는 운영 Hosting 설정을 그대로 두므로, 설정의 `/play/**` 헤더 블록은 남습니다.
   - 파일이 없어서 해는 없습니다. 설정 정리는 별도 작업입니다.

## 테스트 (`tests/test_branch_web_ui_release.py`에 추가·수정)
실제 운영 호출은 하지 않습니다. 가짜 client를 쓰고, `scripts.publish_school_admin_pages`의 `files`·`active`·`wait`·`read_live`·`time.sleep`을 `unittest.mock.patch`로 바꿉니다. `Client.request(host, path, method='GET', body=None, raw=None, content_type=None)` 모양을 흉내 냅니다.
- 기존 select 시험 2개는 새 반환 `(assets, removed)`에 맞춰 고칩니다.
- 퇴역 경로만 빠진 경우: 통과합니다. `removed`가 정렬된 목록이고, clone 본문에 `exclude.regexes`가 들어가며, 보고서에 `removed_paths`가 있습니다.
- 목록에 없는 경로가 빠진 경우: 지금처럼 `no longer builds`로 멈춥니다.
- 엔진 경로 `/play/alley8/x`는 퇴역 목록에 맞지 않습니다. 이 경로가 빠지면 멈춥니다. `/play/drawer-sort/index.html`, `/games/fraction_blitz/index.html`, `/game_sdk.js`는 맞습니다. `/game_sdk.js.map`, `/play/drawer-sorted/x`는 맞지 않습니다.
- 빌드에 퇴역 경로가 있으면 멈춥니다.
- `removed`가 없는 경우: clone 본문이 정확히 `{'sourceVersion':…, 'finalize':False}`이고 보고서에 새 키가 없습니다.
- 게시 뒤 퇴역 경로가 404가 아니면(가짜 `read_live`가 바이트를 돌려줌) 보고서를 쓴 뒤 `RuntimeError`를 냅니다.

검사 명령:
```
python -B -m unittest discover -s tests -p test_branch_web_ui_release.py -v
python -B -m unittest discover -s tests -p "test_*publish*.py" -v
```
두 번째 명령은 해당 파일이 있으면 돌립니다.

## 건드리지 말 것
- 실제 Firebase·운영 사이트 호출 (스크립트를 `--publish`로 실행하지 않음, 계획 실행도 하지 않음)
- 게임 파일, `cloud/deployment-state.json`, 다른 게시 스크립트의 동작
- 푸시·병합·브랜치 전환

## 완료 조건
- 위 테스트 통과, 기존 `test_branch_web_ui_release` 통과
- 커밋 작성자 `252700324+oswprogram10-tech@users.noreply.github.com`, 메시지 끝에 `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`
