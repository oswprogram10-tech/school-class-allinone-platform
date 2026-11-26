# MEMBERLINK — 기존 교사 계정을 학교에 연결하면 교사 앱까지 반영 (2026-11-26)

## 배경
- 관리실(thinkgrow-admin)에는 이미 '기존 교사 계정 소속 연결'(미리보기 → 확정)이 있다.
  `api/repositories/memberships.py`의 `preview_membership_link` / `commit_membership_link`.
- 그런데 이 기능은 관리실 데이터베이스(`thinkgrow-school-registry`)의 `schoolMemberships/{teacher_id}`만 쓴다.
- 교사 서비스(이 저장소)는 기본 데이터베이스의 `schoolMemberships/{teacher_id}`와 `schools/{school_id}`를 읽어 소속을 판단한다.
  `cloud/identity.py` `_teacher_profile` 201~227줄. 학교 관리자 화면의 교사 수(`cloud/school_admin.py` `_teacher_count`)도 마찬가지다.
- 그래서 지금 관리실에서 연결해도 교사 앱에는 `legacy_unassigned`로 남는다.
- 교사 가입 완료 흐름은 관리실 거래가 끝난 뒤 교사 서비스 쪽 사본(projection)을 쓴다.
  `cloud/school_enrollment.py` 908~978줄의 `save_local_projection`. 이번 작업은 같은 생각을 '기존 교사 연결'에 적용한다.

## 정한 것 (사용자 결정 2026-11-26)
- 관리실 기능을 고친다(일회용 스크립트 아님).
- **교사의 기존 학급은 옮기지 않는다.** `classes` 문서는 건드리지 않는다.
  연결 뒤 새로 만드는 학급은 `classroom_data.create_class`가 자동으로 `school_id`를 붙인다(111~124줄).

## 두 서비스 사이의 약속 (두 카드가 똑같이 따른다)

```
POST {TEACHER_DIRECTORY_URL}/api/internal/admin/teachers/{teacher_id}/membership
Authorization: Bearer <Google ID 토큰, audience = TEACHER_DIRECTORY_URL>   # GET 조회와 같은 방식
Content-Type: application/json
본문: {"school_id": str, "school_name": str, "joined_at": str(ISO 8601), "revision": int}
```
- 본문 키는 정확히 이 네 개. 다른 키가 있거나 빠지면 400 `INVALID_REQUEST`.
  - `school_id`: `^[A-Za-z0-9_-]{1,128}$`
  - `school_name`: 앞뒤 공백 제거 후 1~120자
  - `joined_at`: 비어 있지 않은 문자열, 200자 이하
  - `revision`: 1 이상의 정수(bool 제외)
- 성공 200: `{"teacher_id", "school_id", "school_name", "state": "active", "updated": bool}`
  - `updated`는 이미 같은 학교·같은 내용이면 false.
- 오류(모두 `{"error": 한국어 문구, "code": ...}`):

| 상황 | 상태 | code |
|---|---|---|
| 인증 실패 | 401/403 | 기존 `require_admin_directory_service`가 내는 것 그대로 |
| teacher_id 형식 오류·교사 없음 | 404 | `TEACHER_NOT_FOUND` |
| 교사 비활성·Firebase 계정 없음/정지/이메일 불일치 | 409 | `TEACHER_INACTIVE` |
| 교사 서비스 쪽에 **다른 학교 active** 소속이 이미 있음 | 409 | `TEACHER_ALREADY_AFFILIATED` |
| `schools/{school_id}` 사본의 school_id가 다름 | 409 | `SCHOOL_DATA_CONFLICT` |
| 점검 모드 | 503 | `MAINTENANCE_READ_ONLY` (전역 쓰기 차단이 이미 처리. `/api/` 아래 POST이므로 따로 열지 말 것) |
| 그 밖의 예외 | 503 | `TEACHER_DIRECTORY_UNAVAILABLE` |

---

## 카드 A — 교사 서비스 (thinkgrow-school-apply)

### 할 일
1. `cloud/admin_directory_routes.py`에 POST `.../teachers/{teacher_id}/membership`을 추가한다.
   - 기존 GET `.../teachers/{teacher_id}`는 그대로 둔다. 같은 접두사에서 `/membership` 꼬리를 먼저 가른다.
   - **새 파이썬 모듈을 만들지 않는다.** 새 파일을 만들면 `scripts/firebase_deploy.py`의 `SOURCE_FILES`와 `.dockerignore`의 `!cloud/<file>`에도 넣어야 하므로 기존 파일 안에 둔다.
   - 본문은 `handler.read_json(4096)` 같은 작은 한도로 읽는다. 기존 handler 메서드를 확인해서 쓴다.
2. 인증은 기존 `require_admin_directory_service(handler.headers.get("Authorization",""), settings)`를 그대로 쓴다.
3. 교사 확인은 GET과 같은 순서로 한다.
   - `teachers/{teacher_id}`가 있고 `active is True`, `uid`가 문자열이어야 한다.
   - Firebase 계정이 있고 정지되지 않았으며, 이메일이 일치해야 한다.
4. Firestore 거래 하나(`identity._transactional` 또는 `school_enrollment`과 같은 방식)에서 처리한다.
   - **읽기**: `teachers/{tid}`, `schoolMemberships/{tid}`, `schools/{sid}`.
   - **기존 소속 판단**:
     - `schoolMemberships`가 있고 `state == "active"`인데 `school_id != sid`이면 409 `TEACHER_ALREADY_AFFILIATED`.
     - active가 아닌 상태(정지 등)는 관리실이 권위이므로 덮어쓴다.
   - **쓰기 1 — 학교**: `schools/{sid}`에 `{"school_id": sid, "name": school_name, "status": "active", "updated_at": now}`.
     - 기존 문서의 `school_id`가 다르면 409 `SCHOOL_DATA_CONFLICT`.
     - `school_enrollment._school_projection`을 가져다 써도 된다. 단 그 함수가 내는 코드는 `ENROLLMENT_DATA_CONFLICT`이므로, 이 경로에서는 `SCHOOL_DATA_CONFLICT`로 바꿔 낸다.
   - **쓰기 2 — 소속**: `schoolMemberships/{tid}`에 아래를 set한다.
     ```
     {"schema_version": 1, "teacher_id": tid, "uid": uid, "school_id": sid, "state": "active",
      "joined_at": 본문 joined_at, "display_name": teachers.name, "revision": 본문 revision,
      "updated_at": now, "source": "admin_membership_link"}
     ```
   - **쓰기 3 — 교사**: `teachers/{tid}`에 `school_id`, `school_name` 두 필드만 merge한다. 다른 필드는 그대로 둔다.
   - **감사 기록**: `auditLogs/{uuid4 hex}`에 아래를 남긴다. 이름·이메일은 넣지 않는다.
     ```
     {"action": "school_membership_link", "teacher_id": tid, "school_id": sid,
      "source": "admin_service", "at": now}
     ```
   - **같은 학교 active이고 위 값이 모두 같으면** 쓰지 않고 `updated: false`로 응답한다(재시도 안전).
5. `classes`, `classMemberships`, 학생·과제 자료는 **읽지도 쓰지도 않는다.**

### 테스트 (새 파일 `tests/test_admin_membership_projection.py`)
- `tests/`에서 `admin_directory_routes`나 `/api/internal/admin/teachers/`를 쓰는 기존 테스트를 찾아, 그 가짜 Firestore·가짜 auth·인증 흉내를 그대로 따른다.
- 확인할 것:
  - 인증 없으면 거절된다.
  - 본문 키가 틀리거나 값이 범위 밖이면 400이다.
  - 교사가 없으면 404, 비활성·정지면 409이다.
  - 다른 학교 active면 409 `TEACHER_ALREADY_AFFILIATED`이다.
  - 학교 사본 충돌이면 409 `SCHOOL_DATA_CONFLICT`이다.
  - 성공하면 세 문서와 감사 기록이 생긴다.
  - 같은 요청을 다시 보내면 `updated: false`이고 감사 기록이 늘지 않는다.
  - 정지된 소속은 active로 바뀐다.
  - **연결 뒤 `identity._teacher_profile(uid)`가 `membership_status == "active"`, 올바른 `school_id`·`school_name`을 낸다.**
  - **교사의 기존 학급(`school_id` 없음) 문서가 바뀌지 않는다.** 기존 학급 목록 조회 함수가 연결 뒤에도 그 학급을 그대로 돌려준다(`classroom_data.list_classes` 등. 실제 함수 이름은 확인할 것).
  - 점검 모드에서는 503 `MAINTENANCE_READ_ONLY`이다. `api_server`의 `maintenance_write_blocked`로 확인한다.
- 같이 돌릴 기존 시험:
  - `tests/test_stage04_membership_compatibility.py`
  - `admin_directory` 관련 테스트
  - `tests/test_school_admin*.py`
  - `tests/test_prepare_online_release.py`(SOURCE_FILES 검사)
- 실행은 `python -B -m unittest discover -s tests -p <file>` 형식(저장소 루트에서)으로 한다.

### 건드리지 말 것
- 가입 흐름(`school_enrollment.py`의 기존 함수 동작), `MAINTENANCE_POST_ALLOWLIST`, 기존 GET 응답 모양.
- 학급·학생 자료.

---

## 카드 B — 관리실 (thinkgrow-admin)

### 할 일
1. **`api/integrations/teacher_directory.py`**: `project_teacher_membership(teacher_id, *, school_id, school_name, joined_at, revision) -> dict`를 추가한다.
   - 인증·URL·타임아웃 처리는 `get_teacher_record`와 같게 한다. ID 토큰을 `settings.teacher_directory_url`로 받는다. 타임아웃은 10초.
   - URL이 설정되지 않았을 때는 `get_teacher_record`의 미설정 분기와 똑같이 처리한다(먼저 그 분기를 읽을 것).
   - 실패 처리:
     - 교사 서비스가 409 `TEACHER_ALREADY_AFFILIATED`·`TEACHER_INACTIVE`·`SCHOOL_DATA_CONFLICT`를 주면, 그 code와 한국어 문구를 그대로 담은 `AdminAppException`(409, retryable=False)을 낸다.
     - 그 밖의 실패(네트워크, 5xx, 503 점검 포함)는 `AdminAppException(code="TEACHER_APP_SYNC_FAILED", status_code=502, retryable=True, message="학교 명부에는 연결했지만 교사 앱에 반영하지 못했습니다. '교사 앱에 다시 반영'을 눌러 주세요.")`로 낸다.
2. **`api/repositories/memberships.py`**:
   - `commit_membership_link`: 거래가 성공한 뒤(거래 밖에서) `project_teacher_membership`을 부른다.
     - 넘기는 값: 레지스트리 값 그대로. `school_name`은 거래 안에서 읽은 `school_data["name"]`, `joined_at`·`revision`은 새 소속 문서의 값.
     - 멱등 재생 경로(`existing_result_id`)에서도 똑같이 부른다.
     - 반영이 실패해도 **예외를 올리지 않는다.** 이미 레지스트리는 확정됐으므로, 반환 dict에 아래 두 키를 붙여 돌려준다.
       ```
       "teacher_app_synced": False, "teacher_app_error": <문구>, "teacher_app_error_code": <code>
       ```
       성공이면 `teacher_app_synced: True`.
     - 감사 기록 `record_audit_event(action="membership.teacher_app_sync", result="success"|"failure", ...)`을 거래 밖에서 남긴다. 실패 문구에 개인정보를 넣지 않는다.
   - 새 함수 `sync_membership_projection(request_id, teacher_id, school_id, admin_uid, db=None)`:
     - 레지스트리 `schoolMemberships/{teacher_id}`가 있고 `state == "active"`이며 `school_id`가 같아야 한다. 아니면 `AdminAppException(code="MEMBERSHIP_NOT_ACTIVE", status_code=409)`.
     - 학교 이름은 레지스트리 `schools/{school_id}`에서 읽는다.
     - 그다음 `project_teacher_membership`을 부르고 감사 기록을 남긴다. 실패하면 위 예외를 그대로 올린다.
3. **`api/routes/memberships_routes.py`** + **`api/models/memberships.py`**:
   - `MembershipLinkCommitResponse`에 선택 필드 `teacher_app_synced: bool = True`, `teacher_app_error: Optional[str] = None`, `teacher_app_error_code: Optional[str] = None`을 더한다.
   - 새 `POST /api/admin/membership-links/sync`를 만든다.
     - 본문 `{request_id, teacher_id, school_id}`. 검증은 기존 요청 모델과 같은 규칙.
     - 권한은 commit과 같은 `require_permission("schools.write")` + `require_recent_auth`, 헤더는 `Cache-Control: no-store`.
     - 응답 `{success: true, teacher_app_synced: true, membership: SchoolMemberResponse}`.
4. **웹 (`web/src/main.ts`, `web/src/api.ts`)**:
   - 소속 연결 확정 뒤:
     - `teacher_app_synced`가 true면 성공 문구를 보인다. "소속을 연결했습니다. 교사가 다시 로그인하면 학교가 보입니다."
     - false면 `teacher_app_error`를 오류 알림으로 보이고, 그 아래 **'교사 앱에 다시 반영'** 버튼을 둔다. 버튼은 `/sync`를 부른다.
   - 소속 교사 목록에서 `state == "active"`인 줄의 '더보기' 메뉴(`row-menu.ts`)에 **'교사 앱에 다시 반영'**을 추가한다.
   - 네이티브 `confirm/alert/prompt` 금지(`web/test-no-native-dialogs.mjs`). 화면 안 확인창(`confirm-dialog.ts`)이 필요하면 그것을 쓴다(이 동작은 되돌릴 필요가 없는 재전송이라 확인창 없이 바로 해도 된다).
   - 모든 사용자 문자열은 기존처럼 `escapeHtml`을 거친다.
5. **`README.md`**: '기존 교사 계정 소속 연결' 설명에 아래 두 가지를 짧게 적는다.
   - 확정하면 교사 서비스에도 반영된다.
   - 실패하면 '교사 앱에 다시 반영'을 누른다.

### 테스트
- **pytest 새 파일 `tests/test_membership_link_teacher_app_sync.py`**: 기존 membership 테스트(가짜 Firestore)를 따르고, `project_teacher_membership`은 monkeypatch한다.
  - 확정에 성공하면 투영이 정확한 인자로 한 번 불린다.
  - 투영이 실패해도 레지스트리 소속은 active로 남고, 응답 `teacher_app_synced` false·문구·code가 온다.
  - 감사 기록이 성공·실패로 남는다.
  - 멱등 재생에서도 투영이 불린다.
  - `/sync`:
    - active·같은 학교면 성공한다.
    - 소속이 없거나 다른 학교·비활성이면 409 `MEMBERSHIP_NOT_ACTIVE`이다.
    - 권한·최근 로그인이 필요하다.
  - `project_teacher_membership` 자체:
    - HTTP 409 code가 그대로 전달된다.
    - 5xx·네트워크 오류는 `TEACHER_APP_SYNC_FAILED`가 된다.
    - urlopen은 monkeypatch한다.
- **웹**: `cd web && npm test` 통과, `npm run build` 통과(tsc 포함).
- **브라우저 시험**: `tests/test_school_admin_ui.js`가 소속 연결 모달을 합성 응답으로 다룬다면, 투영 실패 → '교사 앱에 다시 반영' → 성공 경로를 한 가지 더한다.
  - 다루지 않는다면 새로 크게 만들지 말고 보고에 적는다.
  - 브라우저 시험은 `web/dist`가 필요하니 빌드 뒤 `node tests/test_school_admin_ui.js`로 돌린다.
- **전체 pytest**: `python -B -m pytest -q -p no:cacheprovider`를 저장소 루트에서 돌린다. 파이썬은 `D:\ThinkGrow-Work\thinkgrow-admin\.venv\Scripts\python.exe`.

### 건드리지 말 것
- 미리보기·확정의 기존 검사(학교 active, 교사 active, revision, 다른 학교 active 거절)와 감사 기록 `membership.link`.
- 교사 가입 승인 흐름, 학교 관리자 지정, 게임 검토.

---

## 배포 순서 (사용자가 실행, 구현 범위 밖)
1. **교사 API 먼저**: 카드 A가 들어간 `firebase_deploy.py build` → `deploy`(점검) → 가입 검증(probe).
   이 순서를 지켜야 관리실이 새 경로를 불렀을 때 404가 나지 않는다.
2. **관리실 API**: 관리자 저장소의 API 배포 절차를 따른다(Cloud Build, `--no-traffic` 뒤 트래픽 전환).
3. **관리실 웹**: `hosting:admin`.
4. 관리실에서 시범 학교에 교사 `8661312e01054378acc224faade3fd44`를 연결한다. 교사가 다시 로그인하면 학교가 보이는지 확인한다.
