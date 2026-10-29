# 650개 세부 후보 × 구조 바리에이션 2개

사용자 승인: 상업·생활/문화·여가/교통 조사 650개를 각각 2개씩 총 1300개 제작.

입력은 `assets/library/buildings/research/commercial-culture-transport-2026-10-26/catalog.json`의 650개 고유 ID다. 모든 ID에 A/B 2개씩 대응하고 구조·지붕·입구·서비스 공간이 달라지도록 제작한다. 공통 건물 원형은 재사용하되 색 변경만으로 두 모델을 구분하지 않는다. 독립 완성 건물/부속동/구조물 단위를 지키고 전체 단지·시장·공항 세트를 무단 제작하지 않는다.

저장: `assets/library/buildings/commercial-culture-transport-650x2/**`. 카탈로그 재생성, 현행 수량 문서 동기화, 단순 승하차 구조물의 허위 실내 자동연결 방지를 위한 명시적 `interiorType: none` 지원 범위까지 허용한다. 기존 게임 데이터·에셋을 보존하고 운영 배포하지 않는다.

구체적 코드 범위: `src/spaces.js`의 실내 제외 처리, `tests/bulk_building_entry.test.cjs`의 해당 회귀 및 대형 모델 축척 적응, prototype README·integration/ASSET_LIBRARY_REPORT.md·tests/README.md 수량/사용법 동기화.

산출물: GLB1300, 메타데이터1300, 앞/뒤 미리보기, 전체 명세/대조표, 분류·유형·변형 검색 갤러리와 실제 GLB 보기, 분류별 모아보기. 모든 GLB를 실제 게임 로더로 확인하고, 입력 ID 완전성/색 제외 형상 고유성/재질/치수/출입구·등록을 검증한다. 폐쇄 실내가 없는 승하차 구조물과 특수환경 기능의 상태를 기록한다. 후속 구매·진료·탑승 등 업무 기능은 외관 제작과 분리한다.

확인에는 합성 자료만 사용한다. 기존 관련 검증 및 실제 GLB 검증을 실행하며, 외부 설치·운영 배포·실제 사용자 데이터 접근 없음.
