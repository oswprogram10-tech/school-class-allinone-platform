# TSB-TESTENV-20261207 Python 시험 2개 실패 원인 교차 확인 (읽기 전용 진단)

## 배경
이 컨테이너에서 Python 시험을 돌렸을 때 두 시험이 실패했다.
1. `tests/test_vote_service.py` — 투표 서버를 띄울 때 `Cannot find module 'express'`.
2. `tests/test_essay_stage4.py`의 OCR 시험 — 한국어 글자를 읽지 못함(한국어 OCR 자료·글꼴이 없어 보임).

진행자(Claude)는 CI와 같은 준비 단계(`npm ci --prefix 교사용_프로그램/vote --omit=dev --no-audit --no-fund`,
`apt-get install -y tesseract-ocr tesseract-ocr-kor fonts-nanum`)를 컨테이너에 실행해 두 시험을 통과시켰다.
저장소 파일은 바꾸지 않았다. 이 셀은 그 판단이 맞는지 **코드와 CI 설정만 읽어서** 따로 확인한다.

## 할 일
- `.github/workflows/` 의 CI 설정, `tests/test_vote_service.py`, `tests/test_essay_stage4.py`, `교사용_프로그램/vote/package.json`,
  OCR을 부르는 서버 코드(필요한 곳만)를 읽는다.
- 두 실패가 (가) 실행 환경 준비가 빠진 탓인지, (나) 코드·시험 자체의 결함인지 판단하고 근거(파일:줄)를 적는다.
- (가)라면 CI가 그 준비를 하는 줄을 인용한다. 개발자가 로컬에서 같은 실패를 겪지 않도록 README·문서에 준비 단계가 적혀 있는지도 확인한다.
- (나)라면 고칠 곳과 고칠 방법을 **제안만** 한다.

## 건드리지 말 것
- 어떤 파일도 고치지 않는다. 쓰는 파일은 `.mece/cells/TSB-TESTENV-20261207/REPORT.md` 하나뿐이다.
- 시험 실행, 패키지 설치, 네트워크 호출, 커밋·푸시를 하지 않는다. 비밀 값·학생 자료를 열지 않는다. 질문하지 않는다.

## 보고서 형식 (`REPORT.md`)
1. 결론 한 줄씩(시험별): 환경 / 코드 결함 / 확인 필요
2. 근거 표: | 시험 | 실패 지점(파일:줄) | 필요한 것 | CI에서 준비하는 줄 | 문서에 적혀 있나 |
3. 제안(있다면): 문서 보완 또는 시험이 준비 부족을 더 분명히 알리게 하는 방법
