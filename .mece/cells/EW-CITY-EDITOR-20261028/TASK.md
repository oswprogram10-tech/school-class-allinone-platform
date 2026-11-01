# 도시 건설식 지도 편집

사용자 승인: 교사가 격자 도로와 곡선 도로를 자유롭게 배치하고, 건물을 도로 옆에 원하는 위치와 방향으로 놓을 수 있도록 게임 편집기를 개선한다 (2026-10-28).

## 범위

- `experiments/eduworld-3d-prototype/src/map-editor.js`와 배치 회전·충돌 검증을 일치시키는 데 필요한 `lessons.js` 및 `view.js`만 변경한다.
- 기존 직선·곡선 도로 도구, 도로 그래프와 저장 형식, 자동 생성 모드를 보존한다. 자동 도로를 수동 편집으로 전환할 때는 기존 그래프 상한에 맞는 연결 구간만 가져온다.
- 포인터 드래그로 그리는 매끄러운 자유 곡선 도로, 시작·끝의 기존 교차점 연결, 도로 폭 선택, 취소 동작을 제공한다.
- 건물 배치에서 격자 스냅을 선택사항으로 두고, 가까운 도로를 기준으로 건물 방향과 도로 이격을 맞추는 선택형 배치 보조 및 위치 미리보기를 제공한다. 일반 배치는 계속 자유 좌표를 허용한다.
- 도로망 유효성(육지, 수면, 경사, 시작점·목적지 연결) 및 에셋 충돌 검증은 기존 검증기에 맡긴다. 잘못된 편집은 기존 초안을 바꾸지 않는다.
- 3D 모델의 Y축 회전과 동일한 좌표 규칙으로 출입구, 미리보기, 충돌 범위를 계산한다.
- 작업 참고: Cities: Skylines 안내는 직선/곡선/자유형 도로 도구를 구분한다. Three.js 브라우저 도시 빌더 SlimCityGame과 GridVille는 노드 기반 도로망·도로 인접 개발을 다룬다. MIT 라이선스인 OpenSplinePlacer는 spline을 따라 배치하는 방식을 보여주지만 Unity 전용이다. 현재 저장소는 이미 JS/Three.js 기반 Bezier 그래프와 곡선 샘플링을 갖췄으므로 독립형 브라우저 도구 사례의 UI 패턴만 참고하고 외부 코드/의존성은 추가하지 않는다. AGPL 프로젝트 코드는 가져오지 않는다.

## 보존 및 제한

- 학생/교사 실자료, 데이터베이스, 인증, 백업, 배포 상태를 열거나 수정하지 않는다.
- 기존 저장 지도와 자산을 일괄 변환하지 않는다. 새 편집 동작만 초안에 반영한다.
- 설치, 커밋, 푸시, 병합, 배포를 하지 않는다.
- 사용자가 검증을 별도로 요청하지 않았으므로 자동 테스트나 브라우저 검증을 추가·실행하지 않는다. 결과 보고서에는 변경 파일, UX, 정적 검토와 미검증 범위를 기록한다.

## 참고

- Cities: Skylines 도로 도구 개요: https://www.spike-chunsoft.co.jp/pages/cities_skylines/tips/
- SlimCityGame (Three.js, AGPL-3.0; 설계만 참고): https://github.com/rbenzing/SlimCityGame
- GridVille (Three.js, MIT; 설계만 참고): https://github.com/KuroiAkuma19/GridVille
- OpenSplinePlacer (Unity, MIT; spline 배치 패턴만 참고): https://github.com/RobProductions/OpenSplinePlacer
