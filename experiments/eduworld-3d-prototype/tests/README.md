# 독립 학급 개발본 검증

실제 계정·학생 기록·DB·배포 설정을 열지 않고 합성 자료와 새 임시 폴더만 사용합니다.

```powershell
node --test --test-concurrency=1 tests/core.test.cjs tests/map.test.cjs tests/classroom.test.cjs tests/frontend.test.cjs tests/http.test.cjs tests/load.test.cjs tests/gateway.test.cjs
python tests/local_gateway.test.py --node "Node 실행 파일의 전체 경로"
```

Node 검증은 기본 월드·이동·수업, 소유권·충돌·판본·비공개 목표, 두 역할·중복 제출, 정지·복구·실패 저장, 등록/편집/학생 입장 이벤트 함수, HTTP/SSE·합성 30명·온라인 게이트웨이 복사본을 확인합니다.

Python 검증은 기존 로컬 게이트웨이를 메모리에서 복사·수정한 검증본으로 교사 1명·학생 2명의 개인 인증·학급 범위·학생의 교사 명령 거부·공개 판본·역할 진행을 확인합니다. 실제 인증 저장소는 사용하지 않습니다. 두 게이트웨이 검증은 원래 Thinkgrow 저장소 안에서 실행해야 해당 원본을 찾을 수 있습니다.

기본 부하 검증은 이동 360건입니다. `EDUWORLD_LOAD_TICKS=300`으로 설정하면 약 30초 동안 합성 30명과 이동자 15명이 4,500건을 전송합니다. `EDUWORLD_LOAD_REPORT`에 보고서 경로를 지정하면 JSON으로 저장합니다. 종료된 검증 프로세스가 만든 임시 폴더만 확인 후 정리합니다.

브라우저 검증 순서는 `integration/RELEASE_CHECKLIST.md`에 있습니다. 이번 브라우저 도구에서는 클릭 이벤트 전달이 되지 않았습니다. 합성 미리보기의 화면·비공개 역할·390px 반응형과 PC 기기 점검의 자동 측정을 확인했고, 전체 실제 조작은 미완료로 남겼습니다. DOM 이벤트 함수 단위 검증은 실제 포인터·키보드·터치 검증을 대체하지 않습니다.

```powershell
python tools/integration_patch.py
python tools/local_integration_patch.py
python tools/package.py --output "검토 산출물 폴더"
python tools/check_release.py --output "검토 산출물 폴더" --node "Node 실행 파일 전체 경로"
```

패치 생성은 기존 파일을 읽어 별도 수정안을 만들며 원본을 수정하지 않습니다. 패치 적용 가능성 확인은 저장소 루트에서 `git apply --check`로 수행합니다. 설치 준비 ZIP의 내용·매니페스트·변환된 서버 기동은 별도 검사하며, 미서명 설치 차단도 기대 결과로 확인합니다. 서명키나 실제 설치·배포 상태는 변경하지 않습니다.

## 0.4.0 지형 확장 검증

20×20칸·400칸 한도, 실제 외곽·도로 연결의 시드 변화, 높이 삼각형 보간, 땅/높이 편집의 저장·복원, 경사·광장·도달 가능성 거부, 회전·크기가 있는 임시 프롭, 이전 평면 수업 호환과 서버 높이 판정을 확인합니다. 지형 실험실에서 설정·붓·취소·JSON 저장/가져오기를 확인하고, 기존 두 게이트웨이·30명 검증도 재실행합니다. 실제 학교망·실물 기기 검증과 구분합니다.

최대 지형 부하 검증은 `EDUWORLD_LOAD_TERRAIN=max`로 지정합니다. 20×20 직사각형·산등성이·고저차 강도 24를 사용하며, `EDUWORLD_LOAD_TICKS=300`과 함께 약 30초간 4,500건을 측정합니다.
