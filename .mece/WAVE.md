# MECE 웨이브: OpenCode 연결 테스트

## 목표

Windows 경로에 설치된 OpenCode CLI를 Codex에서 실행하고, 인증된 모델 응답을 받은 뒤 서로 독립된 두 셀을 차례로 실행해 각 결과 보고서를 수집할 수 있는지 확인합니다.

## 프로젝트와 모델

- 프로젝트 루트: 한글·공백·마침표가 포함된 이 저장소의 루트 폴더입니다.
- CLI: 실행 시 버전을 확인하는 사용자의 OpenCode v2 설치본입니다.
- 모델: `opencode/deepseek-v4.1-flash-free`. 사용자가 연결한 OpenCode Console 계정으로 이용하는 무료 모델입니다. 이 모델에 실제로 접근할 수 있는지는 최초 모델 요청으로 확인합니다.
- 실행 방식: 셀마다 `opencode run --standalone`을 별도 실행하며, 한 번에 하나의 셀만 실행합니다.

## 공통 작업 경계

- 합성 자료만 쓰는 읽기 전용 계산 연습입니다. 어느 작업도 프로젝트의 제품 코드 실행이나 편집을 요구하지 않습니다.
- OpenCode 권한은 기본 차단 상태입니다. 읽기 권한은 지침 및 웨이브 문서와 두 셀의 지정 입력·작업 지시로 한정합니다. 파일 쓰기는 각 셀의 보고서 한 개로 한정합니다. 셸 접근과 그 밖의 도구 작업은 전부 차단합니다.
- OpenCode가 더 넓은 권한을 요청하면 테스트를 중단하세요.
- 이미 존재하는 보고서는 덮어쓰지 마세요. 실행 스크립트는 허용 경로를 확인하고, OpenCode가 성공적으로 응답했으며 보고서 내용도 검증된 경우에만 종합 문서를 작성합니다.
- 셀 둘은 차례로 실행되며 각자의 입력과 보고서만 소유합니다. 두 셀 모두 독립적으로 `2 + 3`을 계산합니다.

## 셀 목록

| 셀 | 소유 입력 | 소유 출력 | 완료 기준 |
| --- | --- | --- | --- |
| SMOKE-A | `.mece/cells/SMOKE-A/INPUT.txt` | `.mece/cells/SMOKE-A/REPORT.md` | `RESULT=5`, `SMOKE-A/INPUT.txt`, `CELL=SMOKE-A`를 포함합니다. |
| SMOKE-B | `.mece/cells/SMOKE-B/INPUT.txt` | `.mece/cells/SMOKE-B/REPORT.md` | `RESULT=5`, `SMOKE-B/INPUT.txt`, `CELL=SMOKE-B`를 포함합니다. |

## 실행

프로젝트 루트에서 다음 명령을 실행하세요.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .mece/Test-Mece.ps1
```

실행 정책 설정은 이 PowerShell 실행 한 번에만 적용됩니다. Windows의 전역 실행 정책은 바뀌지 않습니다.

## 완료 조건

두 프로세스의 종료 코드와 보고서가 모두 정상인지 Codex가 확인한 뒤 `.mece/SYNTHESIS.md`에 모델 응답, 셀별 증거, 문제점을 기록합니다. OpenCode 로그인이 저장돼 있더라도 해당 모델에 접근하거나 Codex 앱이 OpenCode를 자동으로 실행할 수 있다는 뜻은 아닙니다. 테스트가 성공하면 이 스크립트를 통한 연결이 확인됩니다.


