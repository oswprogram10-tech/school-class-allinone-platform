# NONEIS — 나이스 연결이 필요한 기능 삭제 (2026-11-27)

## 목표
사용자 지시: "나이스 연결을 해야 하는 기능들은 모두 삭제". 나이스(NEIS)에 접속해야만 동작하는 기능을 코드·화면·문서에서 없앤다.

대상은 하나다: **B21 학교 운영 앱(`apps/b21-school-operations`)의 '나이스 공개자료' 기능** (나이스 교육정보 개방 포털 Open API로 학교 검색·학교 연결·학교정보·시간표·학사일정·급식 조회). 이 기능은 운영에 배포된 적이 없다(`docs/implemented-feature-inventory-2026-11-01.md` 165·194줄).

## 할 일
1. 파일 삭제
   - `apps/b21-school-operations/src/domain/neis-openapi.js`
   - `apps/b21-school-operations/tests/neis-openapi.test.js`
   - `apps/b21-school-operations/docs/neis-public-data.md`
2. 서버 (`apps/b21-school-operations/src`)
   - `app.js`: `createNeisOpenApi` import, `neisFetchImpl` 옵션, `neis` 객체, `handleNeis` 함수 전체, `parts[1] === 'neis'` 분기를 지운다. `/api/neis/*`는 다른 없는 경로처럼 기본 404가 된다. `handleNeis`만 쓰던 헬퍼(예: `parseMonthQuery`, `kstMonth`)가 있으면 다른 곳에서 안 쓰는지 확인하고 안 쓰면 지운다.
   - `config.js`: `neis` 설정(`NEIS_OPENAPI_KEY` 읽기)을 지운다.
   - `storage/state-store.js`: `neisSchools` 컬렉션과 그 함수(학교 연결 읽기·쓰기)를 지운다. 기존 개발용 상태 파일에 `neisSchools` 키가 남아 있어도 오류 없이 읽혀야 한다(무시).
   - `storage/firestore-store.js`: `COLLECTIONS`의 `'neisSchools'`와 관련 함수를 지운다. Firestore의 실제 문서는 건드리지 않는다(마이그레이션·삭제 스크립트 만들지 말 것).
3. 화면 (`apps/b21-school-operations/public`)
   - `index.html`: '나이스 공개자료' 탭 버튼(`#tab-neis`)과 `#neis-view` 섹션 전체를 지운다. `<meta name="description">`에서 나이스 문구를 빼서 "B21 학교 운영 앱 — 학교 일정·급식을 관리합니다."처럼 고친다. 남은 탭의 키보드 이동(좌우 화살표 등)이 탭 수가 줄어도 맞게 동작해야 한다.
   - `app.js`: 나이스 탭·하위 탭·검색·연결·조회 코드와 상태를 모두 지운다. 탭 전환 코드가 탭 목록을 하드코딩했으면 거기서도 뺀다.
   - `styles.css`: `.neis-*` 등 나이스 전용 규칙을 지운다. 다른 곳에서도 쓰는 공용 규칙(`.subtabs` 등)은 남은 사용처를 확인하고 쓰이면 남긴다.
4. 테스트·문서
   - `tests/support.js`: 나이스 관련 헬퍼·가짜 fetch를 지운다. 다른 테스트가 나이스를 언급하면 그 부분만 지운다.
   - 새 테스트 1개 추가(기존 B21 앱 테스트 파일 중 맞는 곳): 로그인한 사용자가 `GET /api/neis/school-info`를 부르면 404가 되고, `GET /` 화면 HTML에 `tab-neis`·`나이스`가 없다.
   - `README.md`, `docs/architecture.md`: 나이스 공개자료 설명·환경변수 `NEIS_OPENAPI_KEY` 안내를 지운다.
   - `docs/implemented-feature-inventory-2026-11-01.md` 165줄과 194줄 표 행: "2026-11-27 삭제(사용자 지시: 나이스 연결 기능 제거)"로 고친다. 166·196줄(명부·성적 자동 연계 없음)은 그대로.
5. 교사 앱 문구 한 줄
   - `학생용_프로그램/essay-stage4.js` 560줄: "엑셀에서 열 수 있는 CSV 파일로 내보냅니다. 공식 나이스 직접 연동은 교육청 표준 확정 후 제공됩니다." → 앞으로 나이스 연동을 제공한다는 약속을 빼고 "엑셀에서 열 수 있는 CSV 파일로 내보냅니다."만 남긴다. 이 문구를 확인하는 테스트가 있으면 같이 고친다.

## 건드리지 말 것
- CSV 평가 내보내기 기능 자체(`cloud/evaluation_exports.py`, `서버/essay_stage4.py`)와 그 안의 "공식 나이스/하이러닝 직접 연동을 보장하지 않습니다" 안내 — 나이스에 접속하지 않는 파일 내보내기이고, 안내는 면책 문구다.
- `docs/3.0/teacher.md`의 CSV 면책 문구, 출석 장부의 "공식 나이스 출결과 분리" 문구.
- `docs/research/*` 조사 문서(기록으로 남김), `RELEASE_NOTES`, 과거 날짜 설계 문서.
- B21의 일정·급식(수기) 기능, 인증, 권한, 학교 선택.
- `graphify-out/` (훅이 바꾸는 것은 커밋하지 말 것).
- 배포 설정·Secret Manager·Cloud Run.

## 완료 조건
- `apps/b21-school-operations`에서 `git grep -n -i -E "neis|나이스"` 결과가 0줄.
- 저장소 전체 `git grep -n "NEIS_OPENAPI_KEY"` 0줄.
- B21 테스트 `npm test`(apps/b21-school-operations에서) 모두 통과.
- 교사 앱 쪽 고친 문구와 관련된 테스트 통과(`essay-stage4` 관련 테스트가 있으면 그것).
- 커밋 하나 또는 몇 개, 이메일 `252700324+oswprogram10-tech@users.noreply.github.com`.
