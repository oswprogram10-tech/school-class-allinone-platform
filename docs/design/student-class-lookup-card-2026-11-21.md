# 작업 카드 STUCLASS — 학생 화면 5개가 학급을 못 찾는 버그

근거: `docs/design/ui-issues-2026-11-21.md` 1번.

## 목표
학급에 속한 학생이 아래 5개 화면을 열면 자기 학급의 내용이 나오게 한다. 지금은 "학급 정보가 없습니다"(마음 체크인은 "아직 참여 중인 학급이 없습니다.")가 나온다.
- 마음 체크인 — `cloud/site/cloud-wellbeing-ui.js`
- 내 포인트 — `cloud/site/cloud-class-points-ui.js`
- 내 자리 — `cloud/site/cloud-seating-ui.js`
- 개인 배움 단계 — `cloud/site/cloud-adaptive-diagnostics-ui.js`
- AI 튜터와 생각 나누기 — `cloud/site/cloud-ai-tutoring-ui.js`

## 원인
- 이 5개 모듈은 학생 화면에서도 전역 `classes`로 학급을 찾는다.
- 온라인판에서 학생이 로그인하면 전역 `classes`는 `[]`이다.
- `api('classes')`(`/api/essay/classes`)는 학생에게 403을 준다. 마음 체크인의 대체 호출도 실패한다.
- 이미 잘 되는 화면(작품 전시실 `cloud-class-showcase-ui.js` 1362행, 수업 집중 `cloud-class-focus-ui.js` 213행, 외부 링크, 학습 화면)은 학생용 `api('memberships')`를 쓴다.
  - 서버: `cloud/learning_extensions.py` `get_memberships`
  - 응답: `[{id, name}]`, 활성 학급만, 이름순

## 구현 결정
1. 5개 모듈의 **학생 경로(renderStudent)만** 학급 목록을 `api('memberships')`로 바꾼다.
   - 교사 경로, `activeClasses()` 정의, 교사 화면에서 쓰는 다른 `activeClasses()` 호출은 그대로 둔다.
   - 예: 포인트 362행, 좌석 640행은 교사 경로인지 확인하고, 교사 경로면 건드리지 않는다.
2. 모듈마다 학생용 도우미를 하나 둔다. 이름은 `studentRooms`로 통일한다.
   ```js
   const studentRooms = async () => {
     const rows = await api('memberships');
     return Array.isArray(rows) ? rows.filter(row => row && row.id) : [];
   };
   ```
   - 모듈들은 서로 독립된 IIFE이므로 공통 파일은 새로 만들지 않는다.
   - `memberships` 호출이 실패하면 오류를 삼키지 않는다. 기존 `showError` 흐름을 따른다(전시실과 같음).
3. 학급 고르기 규칙은 지금과 같게 둔다: `rooms.some(r => r.id === classId) ? classId : rooms[0]?.id`. 전역 `classId`(위쪽에서 고른 학급)가 목록에 있으면 그것을 쓴다.
4. 마음 체크인 `renderStudent`:
   - `classesOf()`와 `api('classes')` 대체 호출을 지우고 `studentRooms()` 결과를 `{class_id: row.id, name: row.name || '학급'}`로 바꿔 쓴다.
   - `initialClassId(rows)`와 학급 선택 칸은 그대로 둔다.
   - 학급 바꾸기로 다시 그릴 때 `memberships`를 매번 다시 부르지 않게 한다. 첫 호출 결과를 `state.rows`로 넘겨도 된다.
5. 학급이 정말 없을 때(빈 목록)의 안내 문구와 '과제 목록' 버튼은 지금 그대로 둔다.
6. 전역 `classes`를 학생에게 채워 넣는 식의 전역 변경은 하지 않는다. 다른 교사용 코드가 `classes`를 교사 목록으로 가정한다.

## 테스트
- `tests/test_firebase_cloud_ui.js`:
  - 기존 학생 테스트(포인트 781행 부근, 좌석 884행 부근, 마음 체크인 테스트)가 전역 `classes`에 기대고 있으면 `student.run('classes=[]')`와 `student.set('memberships',[{id:'c1',name:'학급'}])`로 바꿔 실제 온라인판 조건과 맞춘다.
  - 새 테스트 하나를 추가한다. 제목 예: `STUCLASS: student with empty classes finds class via memberships in 5 screens`
    - 학생 harness, `classes=[]`, `classId=""`, `memberships=[{id:'c1',name:'4학년 1반'}]`
    - 5개 화면을 각각 연다: 마음 체크인, 내 포인트, 내 자리, 개인 배움 단계, AI 튜터. 각 화면의 상태 API를 합성 응답으로 둔다.
    - 화면마다 확인할 것:
      - "학급 정보가 없습니다", "참여 중인 학급이 없습니다"가 없다.
      - 해당 상태 API가 `class_id:'c1'`로 불렸다(개인 배움 단계는 `adaptive-paths` 호출이 일어났다).
      - `classes` 호출이 없다.
    - `memberships=[]`이면 기존 빈 학급 안내가 나온다.
- 개인 배움 단계·AI 튜터가 `test_firebase_cloud_ui.js` harness에 안 올라가 있으면, 이미 그 모듈을 싣는 테스트(`tests/test_adaptive_path_editor.js`, `tests/test_prod_bugfix_ui.js` 등)에 같은 확인을 넣는다.
- 돌릴 검사:
  - `node tests/test_firebase_cloud_ui.js`
  - `node tests/test_adaptive_path_editor.js`
  - `node tests/test_prod_bugfix_ui.js`
  - `node tests/test_app_dialog.js`
  - `python -m pytest tests/test_utility_modules_x2.py tests/test_teacher_copy_x4.py -q`
- 전체 CI는 돌리지 않는다(사용자 지시: 배포 직전에 한 번).

## 건드리지 말 것
- 서버 코드(`cloud/*.py`), 교사 화면 경로, 다른 모듈.
- `dist/`, `graphify-out/`, `tmp/`.

## 완료 조건
- 위 검사 통과.
- 5개 모듈의 학생 경로에서 `classes`, `classesOf()`, `api('classes')` 사용이 사라진다.
