# TEST-PLT-01 가끔 실패하는 test_firebase_foundation.py 원인 찾기

## 목표
`tests/test_firebase_foundation.py`는 같은 코드에서 한 번 실패하고 다음 두 번은 통과한 적이 있다(2026-11-06). 배포 전 검사를 믿을 수 있게 원인을 찾고, 원인이 시험 쪽이면 고친다.

**`codex/app-converter-release-20261104`에서 갈라진다.** 다른 카드와 파일이 겹치지 않는다.

## 할 일
1. 실행: `$env:PYTHONPATH='.'; python -m unittest discover -s tests -p "test_firebase_foundation.py"`를 20번 돌려 실패 횟수와 실패한 시험 이름·오류를 모은다. 시간이 오래 걸리면 10번으로 줄이고 REPORT에 적는다.
2. 실패한 시험을 읽고 흔한 원인을 확인한다: 시각(`time.time`, 날짜 경계, 만료 시간), 무작위 값, 시험 사이 공유 상태(클래스 변수, 모듈 전역, 환경 변수), 실행 순서, 임시 파일·포트, 네트워크 접근.
3. 원인이 **시험 코드**(시험 파일·시험 도우미)에 있으면 고친다. 예: 시각 고정, 상태 초기화, 무작위 씨앗 고정. 시험이 확인하는 내용(무엇을 검사하는지)은 약하게 만들지 않는다.
4. 원인이 **제품 코드**(`cloud/*.py` 등)에 있으면 고치지 말고 멈춘다. 재현 방법, 원인 줄, 고치는 방향을 REPORT에 적는다.
5. 실패가 한 번도 재현되지 않으면 코드를 바꾸지 않는다. 의심 가는 곳과 이유를 REPORT에 적고 커밋은 REPORT만 한다.

## 건드리지 말 것
- 제품 코드, 다른 시험 파일(공유 도우미를 고쳐야 하면 멈추고 보고), 배포·푸시, 실제 Firebase·네트워크 접근, `graphify-out/`, `.superdesign/`.

## 테스트
- 고친 뒤 같은 명령을 20번 돌려 모두 통과(횟수를 REPORT에).
- `test_firebase_backup_modules.py`, `test_firebase_backup.py`도 한 번씩 통과.

## 완료 확인
- [ ] 실패 재현 결과(횟수, 시험 이름, 오류)
- [ ] 원인과 근거(줄 번호)
- [ ] 고쳤다면 20회 연속 통과
- [ ] `.mece/cells/TEST-PLT-01/REPORT.md`, 커밋 1개
