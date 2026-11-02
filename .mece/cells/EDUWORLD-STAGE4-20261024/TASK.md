# TASK: EduWorld 3D 단계 4 — 해저·동굴 시각화 심화 (EDUWORLD-STAGE4-20261024)

계약: `integration/STAGE0_CONTRACT.md` (확정본, 작업 브랜치에 포함 확인).
브랜치: `codex/eduworld-stage4` (기존 미커밋 단계 0~3 기반을 보존한 별도 브랜치).

## 범위

1. 해저 수심·등심선: 표면 높이와 별도 파생 수심 필드(육지 거리 기반 + 교사 지정 심해 지점), 등심선 시각화(2D/3D 같은 기준).
2. 동굴 통로 지하 단면·내부 시점: 기존 cave 선형 피처를 통로 중심선으로 사용(저장 중복 없음), 링 지오메트리 + 통로 중심선 고정 카메라.
3. sea/cave 레이어 제어·교사 편집·미리보기 연결, 학생 실행 화면 지하 시점/표면 복귀.

## 단계 0 계약 준수

- `seafloorVersion?: 1` 선택 버전 (신규). 누락 시 버전 1 기본값 정규화, 명시적 미지원 버전은 `SEAFLOOR_VERSION_INVALID` 거부.
- 검증은 읽기·회차 시작만으로 저장 초안을 바꾸지 않는다 (입력 비변경 확인 테스트 포함).
- schema 1은 seafloor 필드를 추가하지 않는다.
- 동굴 데이터는 새 저장 필드 없이 기존 `features`의 cave 선형 피처(중심선·폭)를 재사용 → 임시 필드명 확정 저장 없음.
- 수심·동굴은 표면 보행 높이·도로 경사·학생 이동 판정에 영향을 주지 않는다 (테스트로 고정).
- 서버 판정: 수업 검증은 서버 `Lessons.validate()`가 담당(기존 경로). 카메라·레이어는 화면 전용 상태로 서버 스냅샷을 수정하지 않는다.

## 선행 조사 요약 (2026-10-24, GitHub)

| 프로젝트 | 라이선스·활동 | 참고 점 | 채택 결정 |
| --- | --- | --- | --- |
| [three-tile](https://github.com/sxguojf/three-tile) | 라이선스 표기 확인 필요. 676 커밋으로 활동적. three.js 단일 의존성, 70KB 이하 | 등심선 지형 예제 제공 | 의존성 추가하지 않음. 등심선은 자체 marching-squares로 직접 구현 |
| [openwatersio/seascape](https://github.com/openwatersio/seascape) | BSD-3-Clause + 타일 CC BY 4.0. 920 커밋, 활발 | 수심 음영·등심선(isobaths)·수심 수치의 해도 스타일 참고. MapLibre 타일 파이프라인 기반이라 무겁고 데이터 의존 | 코드·데이터 미가져오기. 수심 음영+등심선 표현 방식만 설계 참고 |
| [aardgoose/CaveView.js](https://github.com/aardgoose/CaveView.js) | MIT. 3,373 커밋, 활동적 | 측량 데이터 기반 동굴 3D 뷰어. 세션 데이터 포맷 의존 | 미채택. 통로 중심선+링 지오메트리 방식만 참고해 기존 cave 피처에서 파생 |
| [andrewisen-tikab/three-tunnel](https://github.com/andrewisen-tikab/three-tunnel) | 터널·그라우팅 시각화 | 지하 터널 지오메트리 표현 참고 | 미채택 (의존성·범위 불일치) |
| [three.js 이슈 #3336](https://github.com/mrdoob/three.js/issues/3336)·[셰이더 아이솔린 토의](https://discourse.threejs.org/t/drawing-isolines-using-shaders/54382) | three.js 공식 자료 | 등심선을 셰이더 fract 기법 또는 지오메트리 선분으로 그리는 표준 접근 | 저사양 기기를 고려해 셰이더 대신 경량 선분 지오메트리(LineSegments) 선택 |

의존성 추가 없음. 외부 코드·에셋 복사 없음.

## 완료 기준

- 신규 수업 seafloor 저장·복원, 기존 수업 무변형 (계약 테스트).
- 수심·등심선이 표면 판정과 분리 (walkable/canStep 동일성 테스트).
- 교사 편집기 해저 지점 배치·삭제·되돌리기 + 2D 등심선·3D 해저 바닥.
- 지하 시점 열기/복귀(교사 미리보기+학생 화면), 통로 중심선 고정 카메라.
- 결정적 생성, 기존 fingerprint 보존(빈 seafloor), seafloor 편집 시 fingerprint 변경.
- 패키지 문서 목록에 본 보고서 포함.
