# B21 나이스 공개자료 연결

## 목적과 범위

B21의 `나이스 공개자료` 화면은 학교 관리자가 연결한 학교의 공개 정보를 조회하는 읽기 전용 화면입니다.

- 학교 기본정보 (`schoolInfo`)
- 초·중·고·특수학교 학급 시간표 (`elsTimetable`, `misTimetable`, `hisTimetable`, `spsTimetable`)
- 월별 학사일정 (`SchoolSchedule`)
- 날짜별 급식 메뉴 (`mealServiceDietInfo`)

나이스 원본과 B21의 수기 일정·급식 레코드는 변경하지 않으며 서로 자동 합치지 않습니다. B21은 연결한 교육청·학교 코드와 시간표 API 선택에 필요한 학교 유형만 저장합니다. 공개 응답은 브라우저가 화면에 표시한 뒤 버리며 영구 보관하지 않습니다.

학생 명부·학생별 성적·출결·나이스 로그인·SSO·기관용 비공개 API는 이 연동 범위에 포함하지 않습니다.

## 사용자 흐름과 권한

1. 사용자는 ThinkGrow 연동을 통해 B21에 로그인하고 활성 학교를 선택합니다.
2. 학교 관리자는 `나이스 공개자료 → 학교정보`에서 학교 이름을 검색합니다.
3. 검색 결과의 학교명·학교 종류·주소·교육청을 확인하고 명시적으로 연결합니다. 이름만으로 자동 연결하지 않습니다.
4. 연결된 학교의 학교 기본정보, 날짜·학년·반별 시간표, 월별 학사일정, 날짜별 급식 메뉴를 조회합니다.
5. 연결 변경은 학교 관리자만 할 수 있습니다. 교직원은 B21의 기존 학교 읽기 권한이 있을 때만 조회할 수 있습니다.

나이스 시간표는 공개된 학급 시간표입니다. 학교에서 해당 일자·학년·반 자료를 공개하지 않았거나 시간표 편성이 다른 경우에는 결과가 없을 수 있습니다. 응답이 없다는 것을 휴업·결석·수업 취소로 해석하지 않습니다.

급식 메뉴에 포함될 수 있는 알레르기 숫자 표시는 해석하거나 학생의 건강·알레르기 상태와 대조하지 않습니다. 메뉴 표시는 학생별 안전 확인을 대신하지 않는다는 안내를 화면에 둡니다.

## 서버 설정

나이스 교육정보 개방 포털에서 사용자가 발급받은 인증키를 Cloud Run Secret Manager에 저장하고, B21 서비스에 `NEIS_OPENAPI_KEY`라는 환경변수로 주입해야 실제 자료를 조회할 수 있습니다. 키는 소스 코드, `.env` 커밋 파일, HTML, `/api/config` 응답, 브라우저 저장소에 넣지 않습니다. 이 저장소에서는 실제 키 발급이나 운영 Secret Manager 변경을 하지 않았습니다.

키가 빠져 있으면 `/api/neis/*`는 `503 NEIS_NOT_CONFIGURED`를 반환하고, 잘못된 키는 `503 NEIS_KEY_INVALID`를 반환합니다. 포털의 일일 호출 한도 응답은 `429 NEIS_DAILY_LIMIT`으로 사용자에게 알립니다.

운영 배포 전에는 서비스 계정이 Secret Manager의 해당 키 하나만 읽을 수 있도록 최소 권한으로 연결하고, 키 교체 후 Cloud Run 새 리비전에서 반영해야 합니다. 실제 Cloud Run 설정·배포는 이 변경에 포함하지 않았습니다.

## 요청 API와 변환

모든 외부 호출은 B21 서버에서 고정된 `https://open.neis.go.kr/hub/` 아래 네 개 데이터셋 계열로 전송합니다. `KEY`, `Type=json`, `pIndex`, `pSize`와 해당 데이터셋의 정해진 조회 필드만 사용합니다. 사용자 입력을 업스트림 호스트나 경로로 연결하지 않습니다.

| B21 경로 | 나이스 데이터셋 | 주요 조건 |
|---|---|---|
| `GET /api/neis/schools?query=...` | `schoolInfo` | 학교명 검색, 최대 20개 후보 |
| `GET /api/neis/school-info` | `schoolInfo` | 연결된 교육청 코드·표준학교 코드 |
| `GET /api/neis/timetable?date=...&grade=...&class=...` | 학교 종류에 따라 초·중·고·특수 시간표 서비스 | 한 날짜·학년·반 |
| `GET /api/neis/calendar?month=YYYY-MM` | `SchoolSchedule` | 해당 월의 시작일·종료일 |
| `GET /api/neis/meals?date=YYYY-MM-DD` | `mealServiceDietInfo` | 한 날짜 |

서버는 나이스 응답을 필요한 공개 필드만 포함한 B21 응답으로 변환하고 5분 동안 인스턴스 메모리에 캐시합니다. API 인증키는 캐시 키와 사용자 응답에서 제외합니다. 외부 응답은 8초 타임아웃 및 2MiB 최대 크기를 적용합니다.

## 나이스 포털 확인 자료

- [개발자 가이드](https://open.neis.go.kr/portal/guide/apiGuidePage.do): 사용할 데이터셋과 OpenAPI 명세를 확인한 뒤 인증키를 발급하고 API를 호출하는 절차를 안내합니다.
- [학교 기본정보](https://open.neis.go.kr/portal/data/service/selectServicePage.do?infId=OPEN17020190531110010104913&infSeq=2): 학교명, 소재지, 주소, 전화번호, 홈페이지, 공학 여부, 개교기념일 등의 공개 항목을 설명합니다.
- [초등학교 시간표](https://open.neis.go.kr/portal/data/service/selectServicePage.do?infId=OPEN15020190408160341416743&infSeq=2): 학년도·학교·학기·학년·학급·교시별 수업내용을 제공합니다. 해당 페이지는 2023년 8월~2024학년도 일부 시간표 API 조회 제한도 안내합니다.
- [학사일정](https://open.neis.go.kr/portal/data/service/selectServicePage.do?infId=OPEN17220190722175038389180&infSeq=2): 학교별 학사일자, 행사명·내용, 학년별 행사 여부를 제공합니다.
- [급식식단정보](https://open.neis.go.kr/portal/data/service/selectServicePage.do?infId=OPEN17320190722180924242823&infSeq=2): 일자별 요리명과 원산지·칼로리·영양 정보를 포함할 수 있으며 요리명에 알레르기 유발 식재료 번호가 표시될 수 있습니다. B21 화면은 요청 범위에 맞춰 급식 메뉴만 표시하고 알레르기 해석을 하지 않습니다.

포털은 API 인증키가 필요하며, 키 없는 샘플 호출은 실제 전체 데이터를 대신하지 않습니다. B21은 샘플 키에 기대지 않고 실제 키가 서버 설정에 없을 때 명시적으로 비활성 상태를 보여줍니다.

## 클라이언트·라이선스 조사 메모

2026-10-31 확인:

- [`techkwon/neis-school-cli`](https://github.com/techkwon/neis-school-cli)는 최근 갱신된 도구로 확인했으며 학교정보·급식·초등 시간표와 응답 형태를 참고했습니다. 별도 패키지나 코드는 가져오지 않았습니다.
- [`my-school-info/neis-api`](https://github.com/my-school-info/neis-api)는 편리한 Node 래퍼지만 저장소가 2023-01-12에 보관(archived)된 상태여서 새 런타임 의존성으로 선택하지 않았습니다.
- [`injoon5/school-api`](https://github.com/injoon5/school-api)는 Comcigan 시간표 통합까지 포함한 더 넓은 서비스입니다. 사용자가 선택한 NEIS 공개 데이터 네 종류에 필요한 범위를 넘고 추가 서비스를 전제로 하므로 채택하지 않았습니다.

세 저장소의 구현 코드는 복사하지 않았습니다. B21의 기존 Node.js 22 런타임과 보안 정책에 맞춰 내장 `fetch`로 공식 HTTPS API를 호출합니다. 외부 래퍼 패키지를 추가하지 않아 라이선스·공급망 의존성을 새로 들이지 않습니다.

## 확인하지 않은 항목

- 실제 NEIS 키 발급·운영 계정·호출은 하지 않았습니다.
- 학교 코드의 운영 매핑, Cloud Run Secret Manager 권한, 배포 리비전은 구성하지 않았습니다.
- 실제 학교별 자료의 정확성·갱신 지연·모든 시간표 데이터 가용성은 운영 키와 실제 학교 선택 후 확인해야 합니다.
