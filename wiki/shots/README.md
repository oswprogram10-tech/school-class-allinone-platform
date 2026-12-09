# 위키 사진 찍기 (WIKI-4)

위키 글의 사진 자리(`{/* 사진: id | 기기 | 설명 */}`)를 **로컬 데모 에뮬레이터 + 합성 데이터**로 찍는다.
운영 사이트·실데이터에는 접속하지 않는다(스크립트에 운영 주소를 넣지 않고, 브라우저는 127.0.0.1 밖 요청을 막는다).

## 순서

1. 위키를 한 번 빌드한다(에뮬레이터가 `/wiki/`를 함께 올리려면 최신 빌드가 필요).
   `python scripts/wiki_build.py`
2. 에뮬레이터를 켠다(표준 입력을 닫을 것). 학교 관리자 화면용 가짜 등록 서버 주소를 함께 준다.
   ```
   THINKGROW_ADMIN_API_URL=http://127.0.0.1:5290 python -B scripts/firebase_local.py start < /dev/null
   ```
3. 가짜 등록 서버를 켠다(학교 관리자 '교사 가입 신청', 교사 가입 상태 확인용). `node wiki/shots/fake_registry.mjs`
4. (점검 안내 사진만) 점검 상태 API를 5201 포트에 하나 더 띄운다.
   ```
   PORT=5201 THINKGROW_PUBLIC_ORIGIN=http://127.0.0.1:5201 THINKGROW_SERVICE_STATE=maintenance \
   FIREBASE_AUTH_EMULATOR_HOST=127.0.0.1:9099 FIRESTORE_EMULATOR_HOST=127.0.0.1:8085 FIREBASE_STORAGE_EMULATOR_HOST=127.0.0.1:9199 \
   THINKGROW_ENV=emulator GCLOUD_PROJECT=demo-think-grow THINKGROW_ADMIN_API_URL=http://127.0.0.1:5290 \
   python -B -m cloud.api_server --static-root dist/firebase/hosting
   ```
5. 합성 데이터를 넣는다(에뮬레이터를 비우고 새로 넣음): `python -B wiki/shots/seed.py`
   - 일부만: `python -B wiki/shots/seed.py class guardian` 처럼 이름을 준다(`reset core assess class guardian`).
   - 만든 로그인 정보는 `tmp/wiki-shots/fixture.json`(git 무시)에 들어간다.
6. 사진을 찍는다: `node wiki/shots/capture.mjs`
   - 역할별: `ONLY=teacher|student|guardian|school-admin|public`
   - 개별: `IDS=teacher-today-01,student-home-01`
   - 실패한 항목은 멈추지 않고 모아 끝에 출력한다. `DEBUG_SHOTS=1`이면 실패 화면을 `tmp/wiki-shots/fail-<id>.png`에 남긴다.
   - 저장: `wiki/src/assets/shots/<id>.webp`(휴대폰은 `<id>--phone.webp`). 노트북 1280×800, 휴대폰 390×844(2배). 한 장 300KB 이하.
7. 글에 넣는다: `python wiki/shots/apply_to_wiki.py` (찍힌 사진의 주석만 그림으로 바꿈, 못 찍은 것은 주석을 둠)
8. 위키를 다시 빌드해 확인한다. 검수용 목록: `python wiki/shots/contact_sheet.py` → `wiki/shots/contact-sheet.html`(git 무시)
9. 끝나면 에뮬레이터·가짜 등록 서버·점검 API를 끈다(포트 5200, 5201, 5290, 8085, 9099, 9199, 9150, 4401 확인).

## 가리기 규칙(공개 페이지)

찍기 직전에 `capture.mjs`가 화면(글자·입력값·속성)에서 아래를 가짜 모양(`예시-1111`처럼)으로 바꾼다.
- `fixture.json`의 `secrets`에 있는 값(학생 접속 코드·보호자 초대 코드 등)과 `SGI1.…`, `sch_…`, `#token=…` 모양
- QR 그림(canvas/svg/img)은 회색 상자에 'QR' 글자
- 바꾼 뒤에도 같은 값이 화면에 남으면 그 사진은 실패로 처리한다.
- 이메일은 모두 `@example.invalid`, 이름은 지어낸 이름이다.

## 파일

- `shots.mjs` 사진 목록(한 줄에 `id: '…'`; 시험이 글의 사진 id와 1:1인지 읽는다). `skip:` 항목은 못 찍은 것.
- `flows.mjs` 로그인·메뉴 열기·스크롤 등 흐름. `seed*.py` 합성 데이터. `fake_registry.mjs` 가짜 등록 서버.
- `skipped.json` 못 찍은 사진과 이유(시험이 남은 사진 자리와 맞는지 본다).
