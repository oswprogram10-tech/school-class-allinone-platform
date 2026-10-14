# 생각쑥쑥 실행·검증·복구 안내 — v2 후속 검토본

교사 PC·학교 내부망 운영용 검토본이다. 코드 구현과 학교 운영 승인은 별개다. 학교 개인정보 정책은 미정이고 실제 Sheets 이관 기록은 없다고 사용자가 확인했다. 실제 기기·학교 Wi-Fi·인증서 신뢰·AI 품질/비용·main 병합·배포는 완료로 처리하지 않는다.

## 실행 환경과 HTTPS

Python 3.9+, Node.js 18+, 기존 Pico ws가 필요하다. 실행기는 START.bat/launch.py다. 기본 HTTP는 합성 자료 시험 전용이다.
서버/classroom.env.example을 저장소 밖의 보호된 파일로 복사해 실제 주소·DB·인증서/키/CA를 설정한다. 키를 채팅·Git·학생 화면에 넣지 않는다. 파일은 교사/운영자만 읽도록 제한한다. 예제 주소는 학교 주소가 아니다.

~~~powershell
python -B launch.py --config "C:\학교운영\classroom.env" --check
python -B launch.py --config "C:\학교운영\classroom.env"
~~~

CLASSROOM_TLS_CERT와 CLASSROOM_TLS_KEY를 함께 설정하면 8000/8080/3000/5000 모두 직접 HTTPS로 실행된다. TLS 1.2 이상·Secure 쿠키·https Origin·WSS/SSE를 사용한다. CLASSROOM_TLS_CA는 Python 내부 HTTPS 인증서 검증에 사용한다. 검증을 끄지 않는다. 기존 환경변수가 설정 파일보다 우선한다.
인증서는 localhost, 127.0.0.1, 실제 LAN 주소를 SAN에 포함해야 한다. 학교가 승인한 CA/인증서의 신뢰를 각 기기에 정상 설치하고 경고 없이 접속하는지 운영자가 확인한다. 인증서 오류 무시·방화벽 자동 변경·인터넷 노출은 하지 않는다. CI 임시 인증서는 운영용이 아니다.

- 교사: https://localhost:8000/교사용_프로그램/essay.html
- 학생: https://교사PC의LAN주소:8000/학생용_프로그램/essay.html
- 게임: 기존 포트 유지. 실제 학교에서 전체 플레이를 별도 확인한다.
- HTTPS에서는 암호화되지 않은 옛 8001 미니게임 폴백을 사용하지 않고 통합 8000 경로를 사용한다.

## 교사·학생 사용 순서

1. 교사 PC localhost에서 계정을 만들고 학급·학생을 등록한다. 학생 ID/접속 코드는 개별 전달한다.
2. 문제은행에서 제목·학년·교과·단원·질문, 교사용 모범 답안/메모, 선택 공개 힌트, 점수/수준/피드백형과 루브릭을 작성한다. 템플릿을 저장/적용할 수 있다.
3. 문제 저장 후 PNG/JPEG/PDF/UTF-8 TXT를 첨부한다. 파일당 2MB, 문제당 5개다. 학생은 배정 스냅샷의 파일만 열 수 있다. PDF/TXT는 다운로드한다. 완전한 악성 파일 탐지 기능이 아니므로 업로드 전 운영자 검사가 필요하다.
4. 전체/개별 학생 배포와 시작·마감·늦은 제출을 설정한다. 복수 문항 순서/이동을 지원한다.
5. 학생은 입력 중단 후 5초, 연속 입력 시 30초 간격 저장한다. 실패 입력을 보존·재시도하며 서버 확인 전 제출 성공을 표시하지 않는다.
6. 제출 목록 필터/정렬 후 직접 채점한다. 개인 문구와 학급 공통 피드백을 사용한다. 공통 적용은 비공개 초안이며 자동 확정/공개하지 않는다.
7. **채점 완료 저장 → 결과 공개**를 별도로 수행한다. 수정 평가·AI 수락·재채점 안 함 선택 모두 자동 공개하지 않는다.
8. 과제 전체/학생별 재제출 허용·종료, 마감 연장, 재채점 여부를 설정한다. 최초/수정 원문과 과거 공개 피드백을 비교한다. 허용 취소 후 작성 중 입력도 삭제하지 않는다.
9. 학습 분석은 같은 문제 버전·루브릭·평가 방식만 묶는다. 기간 내 학생별 최신 확정 평가로 평균을 계산하고 모든 버전은 성장 이력으로 보존한다. 수준/피드백형을 숫자 평균에 섞지 않는다. 서로 다른 문제의 동등 난이도를 보장하지 않는다.
10. 문제/학급 보관은 비파괴적이며 복원 가능하다. 학급 보관 시 학생 세션을 폐기한다. 보관과 영구 삭제는 다르다.

학생 코드 재발급/정지, 교사 비밀번호 변경/복구 코드/세션 폐기, CSV는 유지한다. 복구 코드 분실 시 타 교사에게 자동 권한을 부여하지 않는다.

## 개인정보 정책과 OpenAI

자료·운영 설정에서 학교가 확정한 목적·항목·보유 기간·연락처·삭제 절차·백업 기간·동의 절차·AI 검토 기록을 입력한다. 학생은 본인 학급 안내와 열람/정정/삭제 요청 상태를 확인한다. 교사는 담당 범위의 요청/감사 이력을 검토한다. **영구 삭제는 구현/실행하지 않았고 삭제 요청을 실제 삭제 완료로 표시할 수 없다.** 정책 확정 후 원본/백업/증빙을 포함한 삭제 범위를 별도 승인해야 한다. 이 화면이 학교의 법적 적합성 확인을 대신하지 않는다.

외부 AI에는 서버 API 키/모델, ESSAY_AI_ENABLED=1, 학교 정책·외부 AI 승인, 매 요청 전송 미리보기 확인/해시 일치, 교사별 UTC 날짜 요청 한도(기본 20회)가 모두 필요하다. 요청 한도는 금액 제한과 다르다.
기본 AI 꺼짐. API 키/모델/예산이 확정되지 않아 실제 API 호출·품질/비용 시험은 하지 않았다. 키는 브라우저/게임 자식 프로세스에 전달하지 않는다. 알려진 학생 이름·로그인 ID·전화·이메일 패턴을 가리고 내부 ID를 별칭으로 대체하지만 완전한 익명화는 아니다. 자유 서술의 잔여 개인정보를 교사가 확인해야 한다. 첨부 원문은 전송하지 않는다.

FR26: 기준별 점수·근거·피드백 초안 → 교사 수락/수정/거부 → 직접 확정 → 별도 공개.
FR27: 공통 오개념/근거 별칭 → 교사 검토.
FR28: 본인 문제은행 후보/추천 이유 → 교사 선택·명시적 배포 승인 후 개별 과제 생성.
타임아웃·스키마 위반·오래된 답안 버전은 기존 평가를 바꾸지 않는다.

Responses의 strict JSON schema와 store:false를 사용한다. 이는 공급자 로그 보관이 0일이라는 뜻이 아니다. API 데이터는 기본 학습에 사용하지 않지만 기본 남용 감시 로그는 최대 30일 보관될 수 있고 별도 데이터 통제가 필요할 수 있다. 학교 절차로 계약·국외 전송·미성년자 처리·예산을 확인한다.
근거: [Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs), [OpenAI 데이터 통제](https://developers.openai.com/api/docs/guides/your-data). 실제 계정의 모델 접근/보관 조건은 별도 확인 대상이다.

## 비파괴 백업·복구와 롤백

기본 DB 서버/data/essay_assessment.sqlite3, ESSAY_DB_PATH로 변경 가능하다. 답안·평가·첨부 BLOB을 SQLite backup API로 일관되게 복사한다. 일일 첫 요청 백업과 구조 변경 직전 별도 백업은 자동 삭제하지 않는다. 별도 외부 보관·보유 기간·용량 관리가 필요하다. DB/백업/키/학생 접속 정보는 Git/공개 경로에서 제외한다.

수업 밖에서 실제 환경에 맞는 경로와 매번 새로운 출력 파일을 지정한다.

~~~powershell
python -B 서버/essay_ops.py check --db "C:\학교자료\essay.sqlite3"
python -B 서버/essay_ops.py backup --db "C:\학교자료\essay.sqlite3" --output "C:\학교백업\새백업.sqlite3"
python -B 서버/essay_ops.py restore --backup "C:\학교백업\새백업.sqlite3" --output "C:\복구시험\새복구후보.sqlite3"
python -B 서버/essay_ops.py drill --db "C:\학교자료\essay.sqlite3" --directory "C:\복구시험\이번리허설"
~~~

check는 읽기 전용 무결성/FK/건수/원문·평가·첨부 해시/잔여 용량 검사다. backup/restore는 기존 출력/운영 DB를 덮어쓰지 않는다. restore는 새 후보만 구조 4로 보완하고 모든 로그인 세션/진행 중 AI 요청을 폐기한다. 운영 DB 자동 교체는 없다.
복구 승인 → 서버 종료 → 현재 DB/백업 보존 → 후보 대조 → 신규 ESSAY_DB_PATH 선택 → 재시작 → 재로그인/기능 확인 순서다.
새 구조 4를 옛 구조 3 코드로 직접 열지 않는다. 코드 롤백은 업그레이드 전 백업과 이후 답안 처리 결정을 별도 확인한다. 자료 유실 가능 복구를 임의 실행하지 않는다.
실제 Sheets 기록 없음으로 이관은 실행하지 않았다. 기존 Code.gs/시트/게임 퀴즈 데이터는 보존한다.

## 가상 PC·스마트폰 시험

~~~powershell
python -B tests/device_server.py --host 0.0.0.0 --port 8766
~~~

교사 test-teacher / synthetic-teacher-password, 학생 phone-test / synthetic-phone-password. PC localhost:8766, 스마트폰 같은 Wi-Fi의 교사 PC LAN 주소:8766에서 essay.html 접속. 실제 정보 입력 금지. 시험 서버는 외부 AI를 강제로 끈다.
입력 보존: 실행 중 다른 터미널에서 python -B tests/device_server.py --checkpoint → 표시된 tests/tmp/device-test/preserved-…sqlite3와 fixture.json 보관 → 해당 시험 서버만 Ctrl+C → --resume-db "표시된 파일 전체 경로"를 추가해 재실행한다.
일반 종료는 실행별 임시 DB를 제거하지만 보존 사본은 자동 삭제하지 않는다. 가상 시험 전용이며 운영 DB 복구에 사용하지 않는다.

## 검증·승인 관문

~~~powershell
python -B -m unittest discover -s tests -p "test_*.py" -v
node --test tests/test_game_security.js tests/test_essay_browser.js
~~~

로컬 Codex는 loopback 연결을 WinError 10013/EACCES로 차단하여 실제 HTTP/WS 각각 1건을 완료할 수 없다. 권한 검사를 완화하지 않고 CI에서 수행한다. TLS 통합은 격리 CI에서 CA/호스트 검증을 켜고 HTTPS 쿠키/Origin·WSS/SSE를 검사한다. Chromium 35세션은 저장·재로그인·오프라인·충돌·동시 제출과 P1 교사 채점·첨부·통계·재제출 UI를 시험한다. 화면/터치 재현은 실물 시험이 아니다.
최신 결과는 ESSAY_V2_STATUS.md와 PR #1 CI. 옛 ESSAY_P0_TEST_RESULTS.md는 이전 P0 증거이며 후속 코드의 통과 증거가 아니다.
학교에 남은 확인: 실기기 긴 답안/키보드/터치·CSV 한글/수준 결과·Wi-Fi 단절/재시작/응답 유실·35대/게임 병행/CPU/메모리/3초 성능·인증서 신뢰/전체 게임·별도 백업 복구 리허설·실제 AI 품질/비용/전송 승인.
GitHub는 기존 초안 PR #1/feature/essay-assessment-p0에 반영한다. main 병합·배포·시범 수업·영구 삭제는 별도 승인 후 진행한다.
