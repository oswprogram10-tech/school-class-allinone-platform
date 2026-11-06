# TEST-PLT-01 작업 보고

- 브랜치: `task/TEST-PLT-01-opencode`
- 시작점: `codex/app-converter-release-20261104` (`84b6d9b2`)
- 작업 폴더: `D:/ThinkGrow-Work/thinkgrow-platform-TEST-PLT-01-opencode`
- 커밋: 이 보고서만 포함한 커밋 1개 (제품 코드·시험 코드 변경 없음)

## 결론

`tests/test_firebase_foundation.py`를 같은 명령으로 **20회 연속 실행했고 20회 모두 통과했다.** 실패는 한 번도 재현되지 않았으므로 카드 규칙에 따라 제품 코드와 시험 코드를 바꾸지 않았고, 이 보고서만 커밋한다.

## 실행 결과

명령(20회 반복):
`$env:PYTHONPATH='.'; python -m unittest discover -s tests -p "test_firebase_foundation.py"`

| 회차 | 종료 코드 | 소요(초) | 결과 |
|---|---|---|---|
| 1 | 0 | 144 | Ran 15 tests, OK |
| 2 | 0 | 35 | OK |
| 3 | 0 | 35 | OK |
| 4 | 0 | 21 | OK |
| 5 | 0 | 31 | OK |
| 6 | 0 | 27 | OK |
| 7 | 0 | 25 | OK |
| 8 | 0 | 20 | OK |
| 9 | 0 | 24 | OK |
| 10 | 0 | 23 | OK |
| 11 | 0 | 30 | OK |
| 12 | 0 | 27 | OK |
| 13 | 0 | 23 | OK |
| 14 | 0 | 39 | OK |
| 15 | 0 | 24 | OK |
| 16 | 0 | 27 | OK |
| 17 | 0 | 35 | OK |
| 18 | 0 | 28 | OK |
| 19 | 0 | 32 | OK |
| 20 | 0 | 33 | OK |

- 실패 횟수: **0/20**
- 실패한 시험 이름·오류: 없음
- 1회차만 144초였고 이후 20~39초였다. 첫 실행에서 `dist` 빌드·파일 캐시가 만들어졌기 때문으로 보인다.
- 추가 확인: `test_firebase_backup_modules.py` 24 tests OK (39.385s), `test_firebase_backup.py` 46 tests OK (32.071s).

## 원인 후보와 근거(확정 아님)

실패가 재현되지 않아 원인을 확정하지 못했다. 조사한 후보는 다음과 같다.

1. **루프백 소켓/방화벽의 일시적 차단**
   - 시험은 `tests/test_firebase_foundation.py:29`에서 `ThreadingHTTPServer(("127.0.0.1", 0), ...)`를 띄우고, `:41`에서 `HTTPConnection("127.0.0.1", ..., timeout=5)`로 요청한다.
   - 같은 저장소의 `.mece/SYNTHESIS.md` 25·79행에 이 시험이 샌드박스에서 `WinError 10013`(loopback socket permission)로 여러 번 실패한 뒤 loopback 권한을 주면 통과했다는 기록이 있다.
2. **`dist` 아래 임시 디렉터리·파일 I/O 경합**
   - `setUpClass`가 `TemporaryDirectory(dir=ROOT / "dist")`(`:25`)에서 번들을 만들고(`:27`), 시험 곳곳에서도 `dist` 아래 임시 디렉터리를 만든다(`:227`, `:235`, `:242`).
   - Windows 백신·인덱서·다른 빌드 프로세스가 같은 `dist`를 건드리면 파일 잠금/일시적 `PermissionError`가 날 수 있다. 이번 20회는 다른 빌드와 겹치지 않게 순차 실행했다.
3. **5초 HTTP 타임아웃**
   - `:41`의 `timeout=5`는 정상일 때 충분하지만, 다른 무거운 시험·빌드와 동시에 돌면 서버 응답이 5초를 넘겨 개별 시험이 실패할 수 있다.
4. **환경 변수 의존성은 낮음**
   - `Settings.load({})`가 빈 매핑을 쓰므로 `THINKGROW_ENV`·`GCLOUD_PROJECT`·에뮬레이터 변수의 외부 영향은 이 시험에 들어오지 않는다.

## 하지 않은 것

- 제품 코드(`cloud/*.py` 등)와 시험 코드(`tests/test_firebase_foundation.py`, 공유 도우미)를 고치지 않았다.
- 실패가 재현되지 않았으므로 시각 고정·무작위 씨앗·상태 초기화 같은 변경도 하지 않았다.

## 실행 환경 메모

- 이 작업 폴더는 sparse worktree라 `게임_서버/`가 체크아웃되지 않았다. `scripts/firebase_prepare.prepare()`가 `게임_서버/game_gateway.js`와 `게임_서버/games/`를 읽으므로, HEAD와 동일한 파일을 읽기 전용으로 복사해 빌드가 가능하게 했다. 제품 파일 변경은 아니며 `git status`에도 잡히지 않는다.

## 완료 확인

- [x] 실패 재현 결과(횟수, 시험 이름, 오류): 20회 중 0회 실패, 실패한 시험 없음
- [x] 원인과 근거(줄 번호): 확정 원인 없음. 후보 4가지를 줄 번호와 함께 기록
- [x] 고쳤다면 20회 연속 통과: 코드를 고치지 않았고, 20회 연속 통과를 확인
- [x] `.mece/cells/TEST-PLT-01/REPORT.md`, 커밋 1개
