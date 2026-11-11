# STAB-W0B-GRAPH-20261109 보고서

## 결론과 근거
- 이전 `graphify update .`가 어느 단계에서 멈췄는지는 아직 특정되지 않았다. 입력의 마지막 출력은 설치된 `graphify/cli.py:2890-2894`에서 `_rebuild_code` 호출 *전* 출력된다. 이후 잠금, 큐 처리, 스캔/추출, 병합, 클러스터링 등 모두 가능하다. 샌드박스나 stale PID가 원인이라고 단정할 수 없다.
- 설치된 `watch.py:191-...`와 `:1958-...` 확인: Windows는 파일 오프셋 4096에 `LK_NBLCK`를 반복한다. blocking 루프는 모든 `OSError`를 50ms마다 무기한 재시도하여 충돌과 다른 오류를 구분하지 않는다. 파일의 존재 자체는 잠금 소유를 뜻하지 않는다.
- 13:11:58에 기존 `.rebuild.lock`의 길이 6, 내용 `5880`을 관찰했다. `Get-Process -Id 5880`은 현재 결과가 없었다. 작성 시점 및 원래 정체는 미확인이다. CIM 프로세스 조회는 접근 거부됐다. 상태는 관찰 사이에 바뀔 수 있다.
- 현재 파일을 기존 a+ 모드로 열고 해당 오프셋에 직접 `msvcrt.LK_NBLCK`를 한 번 호출한 결과 즉시 획득했고 바로 해제했다. errno 없음. 파일 내용 쓰기, truncate, 삭제는 하지 않았다. 이는 **검사 순간** 충돌이 없다는 근거이며 선행 실행의 상태 또는 다른 종류 오류 여부를 증명하지 않는다.

## 총괄 권장 후속 진단
다른 갱신이 없는 상태에서 총괄이 승인된 갱신을 단독 실행할 때, 동일 설치 인터프리터로 아래처럼 30초 간격 Python 스택 덤프를 stderr에 출력하면 실행 중 위치를 구분하는 단서를 얻을 수 있다. 이것은 실제 graphify update이므로 그래프 파일이 변경될 수 있으며 이 셀에서는 실행하지 않았다. 외부 시간 제한 및 로그 수집은 총괄이 제어한다.

```powershell
& 'C:/Users/oswtv/AppData/Roaming/uv/tools/graphifyy/Scripts/python.exe' -u -c "import faulthandler,sys; faulthandler.dump_traceback_later(30,repeat=True); sys.argv=['graphify','update','.']; from graphify.__main__ import main; main()"
```

반복 스택이 잠금의 `msvcrt.locking`/sleep을 가리키면 위 비차단 검사에 오류 상세를 출력하여 errno를 확인하고, 실제 충돌이면 소유자를 별도로 확인해 정상 종료를 기다린다. 스택이 스캔/추출/클러스터를 가리키면 해당 함수와 경과 시간/CPU를 확인한다. 네이티브 코드 내부의 세부 진행은 Python 스택만으로 구별되지 않을 수 있다. PID 기록이나 lock 파일을 지우거나 불명 프로세스를 강제 종료하지 않는다. 오류를 삼키는 패키지 수정은 별도 승인 없이 하지 않는다.

## 실행 및 변경
- 사용자 지침, 루트 README, 웨이브, 셀 지시/입력과 설치된 graphify 코드의 해당 부분 읽음. 오래된/정체 그래프 도구 진단은 graphify query 선행 규칙 예외다.
- `Get-Item`, `Get-Content` 잠금 메타데이터/PID, `Get-Process`, `Get-CimInstance`(접근 거부); 셀의 `probe_lock.py`로 비차단 잠금 검사. 첫 번째 인라인 probe는 PowerShell 인용 오류로 Python SyntaxError였고 이후 스크립트로 재실행해 성공했다.
- 실제 산출물: 이 보고서와 `probe_lock.py`만 셀 범위에 작성. 기존 graph, lock 내용, 설정, 설치 패키지 수정/삭제 없음. 전체 update, 클러스터, 설치, 테스트, 배포, 실제 데이터 접근 없음.

## 미검증
이전 정체 당시의 스택, 실제 errno, 프로세스 소유자, 갱신 완료 여부 및 그래프 무결성은 미확인이다. 시간상 앞선 입력의 빈 lock과 이번 PID 텍스트의 차이는 관찰되었으나 원인은 확인되지 않았다.

## 후속: 총괄 실행 스택 확인
총괄의 초기 faulthandler 스택은 해시 시드 재실행의 부모가 자식 종료를 기다리는 위치여서 실제 갱신 위치를 뜻하지 않았다. 총괄이 `PYTHONHASHSEED=0`으로 재실행한 실제 갱신의 20초 스택(`.mece/runs/STAB-W0B-GRAPH-20261109/update-pinned-stacks.log`)은 `watch.py:2040` → `detect.py:2330 detect` → `classify_file:565` → `_looks_like_paper:328` → `Path.read_text/open`이다. 이 시점 잠금 이후 파일 탐지/분류 중이다. 특정 파일, 과거 실행과 동일 원인, 영구 정체는 증명하지 않는다. 해당 함수는 주석의 첫 3000자만 읽기와 달리 `read_text()`로 전체를 읽고 슬라이스하므로 큰/느린 문서가 지연 가능성은 있으나 실제 원인은 미확인이다. `detect.py:2300–2330`의 파일 필터가 모든 개인정보를 배제한다는 보장도 없다. 추가 갱신·kill·잠금 변경을 하지 않았다.
두 번째 20초 덤프는 같은 detect/classify의 `_shebang_interpreter:511`에서 open 중이다. 서로 다른 분류 경로가 관찰되어 단일 파일에서 멈췄다고 볼 근거가 없고 진행 중이라는 단서다. 어느 파일인지는 미확인이다.

## 후속: 생성 산출물 스캔과 제외 방법
- 설치 `detect.py:2203–2269`는 숨김 디렉터리 자체를 제외하지 않고 ignore/noise 판정 후 하위로 내려간다. `detect.py:545–565`에서 확장자 없는 파일도 shebang 분류를 위해 열린다. `watch.py:2038–2043`은 저장된 exclude와 gitignore 설정을 적용한다.
- 실제 `.mece/runs` 메타데이터: 2,615개 파일, 총 323,785,042바이트. 실제 브라우저 프로필 예는 `.mece/runs/STAB-W0-CI-20261109/foundation-diagnostic/profile-0/Default/Preferences` (7,902바이트); 문서 예는 `.mece/runs/EW-BULK-ENTRY-20261026/package/EduWorld_3D_Map_Lab_0.4.0.html` (6,122,635바이트). 내용은 읽지 않았다. 이는 스캔 부담 가능성이지 특정 파일이 실제 지연시켰다는 증거는 아니다.
- graphify의 읽기 전용 `ignored_predicate`를 실제 설정(`_read_build_excludes=[]`, `_read_build_gitignore=True`)과 함께 두 예제에 적용하면 둘 다 `False`(제외 안 됨), 가상 `extra_excludes=['/.mece/runs/']` 추가 시 둘 다 `True`다. 이는 해당 경로가 규칙상 스캔 대상으로 허용된다는 증거이지 실행 당시 실제 처리한 파일의 증거는 아니다. 도구의 민감명 필터는 별도로 적용된다.
- 생성 산출물만 제외하는 경계로 루트 `.graphifyignore`에 `/.mece/runs/` 한 줄을 제안한다. `.mece/cells/` 등 다른 작업 지시는 보존한다. 특히 profile만 제외하면 다른 generated HTML 등은 여전히 분류 대상이므로 전체 runs 경계가 산출물 전체를 포괄하는 가장 좁은 공통 디렉터리다. 파일은 이 셀이 생성/변경하지 않았다. `detect.py:1627–1645,2153–2160`은 `.graphifyignore`와 persisted exclude를 지원한다. 기존 graph에서 이미 색인된 runs 출처 노드가 후속 갱신 시 제외·정리될 수 있으므로 그 범위/변화를 root가 검토해야 한다(`watch.py:2092–2105`). `graphify update`에 즉석 `--exclude`를 적용할 수 있다고 가정해서는 안 된다: 확인한 update CLI는 persisted 값을 읽고 직접 플래그를 전달하지 않는다.
- 실제 규칙 변경 및 재갱신은 root의 범위 판단 후 수행한다. 설정/설치 파일 수정, 전체 scan/rebuild, 프로세스 종료를 이 셀에서 실행하지 않았다.

## 승인된 설정 변경 및 검증
총괄이 범위를 확장해 `/.mece/runs/`만 제외하도록 승인했다. 기존 루트 `.graphifyignore`는 없었으므로 새 파일에 설명 주석 한 줄과 해당 규칙 한 줄을 추가했다. 위 조사 시점의 '파일을 생성/변경하지 않았다'는 기록은 당시 사실이며 이번 변경으로 대체된다. 다른 생성 경로, 런타임, 설치 패키지, 기존 graph/lock은 변경하지 않았다. 셀 PROMPT/INPUT에 승인된 범위와 이유를 추가했다.

설치 도구의 `ignored_predicate`를 실제 persisted exclude 및 gitignore 설정으로 호출한 결과 프로필 예와 생성 HTML 예는 모두 `True`(제외), 자기 셀 PROMPT는 `False`(제외 안 됨)이다. `git diff --no-index -- /dev/null .graphifyignore` 검수는 주석과 `/.mece/runs/` 규칙만 보였으며 `git diff --check --no-index`는 공백 오류 없이 완료됐다(LF→CRLF 알림만). 파일과 셀 문서는 새 추적 전 파일이므로 일반 `git diff`에는 나타나지 않는다. 전체 갱신·클러스터·DB 접근은 수행하지 않았고, 갱신 후 기존 graph 노드 정리 범위와 갱신 완료 여부는 미검증이다.

## 후속: 특정 변경 파일만 반영하는 공개 갱신 경로 조사
설치된 `cli.py:2859–2894`에서 `graphify update`는 스캔 루트 경로 최대 하나와 `--force`, `--no-cluster`만 받고 `_rebuild_code`에 변경 파일 목록을 넘기지 않는다. `watch.py:1926–1952`의 내부 `changed_paths` 및 큐 처리는 존재하지만 확인한 CLI에서 변경 파일을 직접 지정하는 공개 옵션은 없다. 일반 watch 이벤트 처리(`watch.py:3215–3218`) 역시 `_rebuild_code(watch_path)`를 호출한다. 파일 하나를 경로 인수로 넣어 기존 루트 graph에 반영한다고 가정하면 안 된다.

설치된 skill `references/update.md`의 `/graphify --update`는 `detect_incremental` 후 변경분 추출, sidecar 및 merge, clustering 등 별도 다단계 파이프라인을 설명하며 단일 파일 목록 지정 CLI가 아니다. 현재 실행이 완료되고 잠금이 해제된 뒤 총괄의 순차 `graphify update .`가 확인된 일반 CLI 경로다. 캐시 활용 가능성 및 후속 갱신 성공은 미검증이다. 내부 queue/cache/graph 수정, 추가 업데이트, 설치, 소스/테스트 변경은 하지 않았다.
총괄 최종 확인: 생성산출물 제외 후1차갱신exit0. 마지막코드반영실행이Windows -1073741819로종료되어 진단추적없는기본명령을허용된일반환경에서재실행, exit0과staleHTML복구확인. recovery-result.json:42373nodes/90947edges/1809communities,새HTTP검사13nodes/waitForAsync노드존재,ID중복과끊어진참조0. graphify query waitForAsync 성공. SQL parser부재2파일 및0심볼35파일은미사용코드증거가아님. 설치·잠금삭제·설치도구수정없음.
