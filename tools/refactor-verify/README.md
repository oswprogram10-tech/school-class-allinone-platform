# 구조 개선 작업용 검증 도구

구현 계획의 PR을 검증할 때 쓰는 스크립트와 공통 규칙 파일이다. 이 브랜치는 `main`에 병합하지 않는다.
스크립트 안의 절대 경로(`/tmp/claude-0/...scratchpad`)는 만든 당시의 임시 폴더라서, 쓸 때 고쳐야 한다.

| 파일 | 용도 |
| --- | --- |
| `RULES.md` | 모든 하위 에이전트가 읽는 공통 규칙 |
| `class_equiv.py` | 클래스의 메서드가 이름으로 찾았을 때 원본과 같은 본문으로 연결되는지 비교(믹스인 분할 검증) |
| `linediff.py` | 두 리비전 사이에서 공백을 무시한 줄 단위 차이(옮기기만 했는지 확인) |
| `strcheck.py` | 두 리비전의 문자열·숫자 리터럴, 호출 이름, raise 위치 비교 |
| `helper_returns.py` | 새로 뽑은 비공개 함수 안의 return/yield 목록(조기 반환이 옮겨졌는지 눈으로 확인) |
| `analyze.py`, `dups.py`, `scan.py` | 안 쓰는 정의, 본문이 같은 함수, 긴 함수 찾기 |
| `js_analyze.py`, `metrics.py` | 화면 스크립트 전역 이름 사용처, 함수 길이 집계 |
| `flakes.sh` | 두 리비전의 pyflakes 메시지 비교 |
| `run_js.sh`, `run_browser.sh` | JS 테스트를 파일별로, 브라우저 테스트 3종을 실행 |
| `har/` | 브라우저 기록(HAR)에서 주소·시간·크기만 읽어 호출 순서를 표로 만듦 |
| `examples/fuzz_a1.py` | 차등 테스트 예: 같은 입력을 두 체크아웃에 넣어 결과 비교 |
| `examples/b1_equiv.py` | 서비스 여러 개에 복사된 메서드의 본문 동등성 확인 예 |
| `examples/repro_meadow.js` | `teacher-meadow.js` 645행 오류 재현(계획 1-4) |
