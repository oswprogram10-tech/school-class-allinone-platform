# 도시 주거 40유형 · 134종

사용자가 Urban housing discussion의 원래 계획 실행을 요청한 범위입니다. `input-specification.json`은 원래40행과 수량을 고정한 입력 명세이고, `original-plan-mapping.csv`는 각 입력에 대응하는 실제 GLB를 연결합니다.

| 구분 | 유형 | 모델 |
|---|---:|---:|
| 독립·소규모 | 7 | 22 |
| 연결·다세대 | 5 | 18 |
| 저층~고층 공동주택 | 10 | 39 |
| 상업·작업·전환 | 5 | 16 |
| 생활 목적별 독립 주거 | 10 | 30 |
| 소형·모듈·이동식 | 3 | 9 |
| 합계 | 40 | 134 |

각 모델은 다른 평면·날개·층수/층군·지붕·전면·중정·공동 공간 구성으로 구별합니다. 색상 복제로 수량을 채우지 않았으며 기숙사·고령자·공동생활 주거도 독립 외관입니다. 한 모델은 건축적으로 연결된 완성 건물입니다. 떨어진 건물을 공통 바닥판에 모은 배치 세트는 포함하지 않습니다. 향후 세트는 별도 계획과 사용자 승인이 필요합니다.

`gallery.html`에서 134종을 검색하고 실제 GLB를 회전·확대할 수 있습니다. 로컬파일 보기용 메시 데이터가 내장되어 파일이 큽니다. 기존 프로젝트의 `vendor/three.min.js`와 `src/glb-loader.js`를 상대 경로로 사용하므로 이 폴더를 기존 게임 폴더 안에 유지하세요. 각 GLB 자체는 외부 이미지나 메시를 참조하지 않는 독립 파일입니다.

모든 모델에 정면·측면·사선 PNG3장과 `.asset.json`이 있습니다. `scale-index.html`은 40유형 대표 모델을 같은16px/게임단위와 같은 지면 기준으로 보여줍니다. 일반 미리보기는 화면 맞춤 확대이므로 실제 크기 비교에는 동일 축척판을 사용하세요. 기준 상자는 기존 정원 단독주택 치수4.9×4.7×4.4단위입니다.

## 크기·재질·방향

좌표값은 EduWorld 게임 단위 원값이며 `metersPerGameUnit=null`입니다. 미터로 환산한 설계가 아닙니다. +Y위/+Z앞, 바닥중앙 원점, 기본 표시축척1을 사용합니다. 낮은 주택부터 고층 타워까지 동일한 게임단위로 제작했습니다. 3개 PBR재질 슬롯과 선형 정점색만 사용하며 모든 재질은 불투명입니다. 밝은 창·프레임은 벽 앞쪽으로 분리해 같은 평면의 색 겹침을 줄였습니다. 다운로드 모델·이미지·로고·새 의존성은 사용하지 않았습니다.

## 게임 지원 범위

`entrance`는 지상 접근 포털이고 `interiorType`은 기존 `home` 또는 `courtyard` 템플릿을 지정합니다. 게임의 공유 단층 실내로 들어가는 기능과 외관의 실제 층별 내부를 복원하는 기능은 다릅니다.

| 항목 | 범위 |
|---|---|
| 선택 목록 등록·육상 배치·회전·축척·저장 | 기존 게임 카탈로그/편집기 사용 |
| 공통 단층 실내 출입·복원 | 기존 공유 home/courtyard 공간 사용 |
| 건물 전용 실내·다층 공간·층간 이동 | 포함하지 않음 |
| 외관 계단·마루·갤러리·발코니 보행 | 시각 메시이며 walkSurface를 부여하지 않음 |
| 수면·급경사·지하·공중 맞춤 배치 | 별도 게임 기능 필요 |
| 중정의 야외 보행 | 보수적 상자형 충돌 범위 사용. 공통 중정 실내 포털로 확인 |
| 이동식 주택의 운송·견인 | 정적 외관이며 물리 동작 없음 |

`entry-preview.html`은 실제 게임 편집기·출입 코드를 내장한 합성 육상 전시 지도입니다. 전시 혼잡을 줄이기 위해 배치 축척0.4를 사용하며 GLB 원본 크기는 바꾸지 않았습니다. 운영 계정·학생 기록·DB를 사용하지 않습니다. 제작 폴더 추가나 카탈로그 갱신은 운영 배포가 아닙니다.

## 재생성·검증

기존 `regional-housing-62/source`의 자체 메시·GLB·깊이 래스터와 `rural-climate-terrain-60/source`의 자체 로컬3D갤러리 코드를 재사용합니다. 지역양식62·농촌60 GLB를 복제하지 않았으며 기존 ID와 파일은 보존합니다.

게임 루트에서 다음 절차를 사용합니다. 공용 카탈로그를 동시에 쓰는 작업과 갱신 순서를 조정해야 합니다.

```text
python -X utf8 assets/library/buildings/urban-housing-134/source/build_urban.py
python -X utf8 tools/build_asset_catalog.py
node assets/library/buildings/urban-housing-134/source/validate_urban.cjs
python -X utf8 assets/library/buildings/urban-housing-134/source/build_game_preview.py
node assets/library/buildings/urban-housing-134/source/review_browser.cjs
```

검증은 GLB실제파서·노멀·면·원점·치수·불투명 깊이·134개 고유형상·원안 수량·기존 파일/ID보존·합성 배치/저장복원·메모리서버의 실제 출입명령·로컬3D뷰를 대상으로 합니다. 증거와 제한은 프로젝트 `.mece/cells/EW-URBAN-HOUSING-134-20261027/REPORT.md` 및 전용 RUN에 기록합니다. 임시 합성 자료 외의 기록이나 운영 환경을 열지 않습니다.

형태 참고는 [영국 주거 설계 지침](https://www.gov.uk/government/publications/national-model-design-code/national-model-design-code-part-2-guidance-notes-html-accessible-version), [NSW주택패턴북](https://www.planning.nsw.gov.au/government-architect-nsw/housing-design/nsw-housing-pattern-book/pattern-designs), [NSW아파트설계자료](https://planning.nsw.gov.au/the-planning-system/housing/apartment-design-guide), [LSE기숙사구성](https://www.lse.ac.uk/student-life/accommodation/apply/types-of-contracts-halls-and-rooms), [LGA고령자주거안내](https://www.local.gov.uk/publications/housing-ageing-population)를 교육용으로 단순화했습니다. 특정 건축물의 실측복원이나 규정준수 건축설계가 아닙니다.
