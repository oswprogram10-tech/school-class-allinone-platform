# TSB-TESTENV-20261207 Python 시험 실패 원인 교차 확인

## 1. 결론

- `tests/test_vote_service.py`: **환경 준비 누락**으로 판단한다. 시험은 Node 투표 서버를 바로 시작하고, 서버가 `express`를 불러오므로 투표 패키지 의존성 설치가 선행돼야 한다. CI가 같은 패키지를 설치한다. 코드·시험 결함을 뒷받침하는 근거는 찾지 못했다.
- `tests/test_essay_stage4.py` OCR: **환경 준비 누락**으로 판단한다. 합성 한글 이미지용 글꼴, Pillow, Tesseract 실행 파일 및 `kor` 언어 데이터가 필요하고 CI가 이를 준비한다. 코드·시험 결함을 뒷받침하는 근거는 찾지 못했다. 이 셀은 읽기 전용 진단이므로 실패 환경을 재실행해 확인하지는 않았다.

## 2. 근거

| 시험 | 실패 지점(파일:줄) | 필요한 것 | CI에서 준비하는 줄 | 문서에 적혀 있나 |
| --- | --- | --- | --- | --- |
| `tests/test_vote_service.py` | `tests/test_vote_service.py:47-54`가 `VoteRuntime.start()`를 호출하고, `서버/vote_runtime.py:137,143-147`은 의존성 설치 없이 `server.js`를 실행한다. `교사용_프로그램/vote/server.js:3`에서 `express`를 불러온다. 패키지 선언은 `교사용_프로그램/vote/package.json:9-12`에 있다. | `교사용_프로그램/vote`의 잠금 파일 기준 `node_modules` (`express`, `qrcode`, `socket.io`) | `.github/workflows/essay-regression.yml:30-33`에서 `npm ci --prefix 교사용_프로그램/vote --omit=dev --no-audit --no-fund` 실행. 이어서 `:43-44`에서 전체 Python 시험을 실행한다. | **일부.** `docs/maintenance/report-template.md:64`가 `express` 누락을 알려진 로컬 환경 실패로 설명하고 CI의 `npm ci`를 언급한다. `README.md:43`도 일반 앱 실행 시 서버 라이브러리를 설치한다고 안내한다. 다만 Python 시험을 직접 실행할 때 필요한 정확한 사전 명령은 README에 없다. `tests/test_vote_service.py`는 `launch.py`를 거치지 않으므로 일반 실행의 자동 설치에 의존할 수 없다 (`launch.py:87-104`). |
| `tests/test_essay_stage4.py`의 W14 OCR | `tests/test_essay_stage4.py:132-142`는 맑은 고딕 또는 Nanum 글꼴로 합성 이미지를 만들며, 없으면 명시적으로 실패한다. 실제 인식과 한국어 결과 확인은 `:151-187`이다. 서버는 Tesseract의 `kor` 설치 여부를 `서버/essay_stage4.py:289-313`에서 확인하고, 없으면 `:355-356`에서 준비되지 않았다고 오류를 낸다. | Python 시험 의존성 Pillow, 합성 이미지 렌더링용 한글 글꼴(Malgun Gothic 또는 NanumGothic), Tesseract 및 `kor` 언어 데이터 | `.github/workflows/essay-regression.yml:37-40`에서 Pillow를 설치하고 `tesseract-ocr`, `tesseract-ocr-kor`, `fonts-nanum`을 설치한다. `.github/workflows/firebase-foundation.yml:16-19`도 OCR 회귀용 동일 OS 패키지와 언어 목록 확인을 준비한다. 설치 래퍼는 `scripts/ci/apt_install.sh:22-25`에서 `apt-get update`와 패키지 설치를 수행한다. | **요구 조건은 적혀 있고, 설치 방법은 일부.** `README.md:88`과 `docs/maintenance/validation.md:9`가 Pillow·Tesseract `kor`·한글 글꼴 필요성을 적었다. `docs/3.0/installation.md:98-104`는 앱의 Tesseract 및 `kor.traineddata` 준비와 `tesseract --list-langs` 확인법을 안내한다. 다만 시험용 Nanum 글꼴과 Linux 패키지 설치 명령을 한곳에서 안내하지는 않는다. |

## 3. 제안

- README의 개발 검증 절차에 Python 시험 실행 전 준비 명령을 명시한다. 예: 투표 의존성은 CI와 같은 `npm ci --prefix 교사용_프로그램/vote --omit=dev --no-audit --no-fund`; OCR 시험은 Pillow와 Tesseract·`kor` 언어 데이터·Nanum 글꼴을 준비한다. 이는 직접 unittest를 실행하면 `launch.py`의 투표 의존성 자동 설치가 수행되지 않는 점을 보완한다.
- OCR 준비 안내에는 `tesseract --list-langs`에서 `kor`를 확인하고, 시험에서 사용할 수 있는 글꼴 경로(Windows Malgun Gothic 또는 Linux NanumGothic)를 확인하는 짧은 사전 점검을 함께 둔다. 현재 글꼴 누락은 테스트의 명시적 단언으로, 언어 데이터 누락은 서버의 준비 오류로 나타난다. 실제 인식 단언 실패 때도 인식된 원문을 오류 메시지에 포함하면 환경 준비 문제와 인식 결과를 더 쉽게 구별할 수 있다.

읽기 전용으로 파일과 설정만 대조했으며 시험 실행·패키지 설치·저장소 파일 수정은 하지 않았다. 이 보고서만 작성했다.
