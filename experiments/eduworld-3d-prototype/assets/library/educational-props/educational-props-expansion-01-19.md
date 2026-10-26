# EduWorld 교육용 소품 확장: 1~19번 × 3종

채팅에서 제안한 64종 표의 **1~19번**을 각각 세 가지 구조로 만든 **신규 GLB 57개**입니다.
기존 교육용 소품 8종과 합치면 이 폴더의 교육용 GLB는 65개입니다.

- 파일: `ew3d-prop-edu-{종류}-{001|002|003}-v1.glb`
- 미리보기: 동일 파일명 뒤 `-preview.png`, 1024 × 1024
- 단위: 게임 단위 수치 그대로. 메타데이터 `metersPerGameUnit: null`.
- 좌표: +Y 위, +Z 앞, 바닥 중앙 (0, 0, 0). 외부 텍스처·모델 파일 의존성 없음.
- 스타일: 밝은 저폴리곤, 아이보리 실험면, 파스텔 도장, 목재·금속 강조.
- 바리에이션은 색 외에 기구 구조·부품 배치·전시 내용을 변경.
- 일반 부품은 불투명이며, 프린터·광학·풍동의 일부 아크릴만 별도 BLEND 재질.
- 모든 GLB는 정적 메시입니다. 모터·물·빛·파동 표시는 원리를 설명하는 조형이며 애니메이션이나 시뮬레이션은 포함하지 않습니다.
- 미리보기는 내보낸 것과 동일한 메시를 깊이 버퍼로 그린 이미지입니다. 실제 게임 조명에서 재질 느낌은 달라질 수 있습니다.
- 생성 소스: `../../work/build_educational_expansion.py` (Python + NumPy + Pillow).

## 19종의 구조 바리에이션

| 표 번호 | 소품 | 001 | 002 | 003 |
|---:|---|---|---|---|
| 1 | 지렛대·받침점 실험대 | 중앙 받침점·기울어진 지렛대 | 이동 받침점·비대칭 지렛대 | 방향 전환 꺾임 지렛대 |
| 2 | 도르래 프레임 | 단일 고정 도르래 | 고정·이동 복합 도르래 | 이중 고정 도르래·맞추 |
| 3 | 경사면·구슬 굴리기 실험대 | 단일 목재 경사 트랙 | 이중 마찰 비교 트랙 | 각도 조절 급경사 트랙 |
| 4 | 길이가 다른 진자 전시대 | 길이 비교 3구 진자 | 파동 배열 7구 진자 | 관절식 이중 진자 |
| 5 | 뉴턴의 요람 | 금속 사각 프레임·5구 | 목재 A형 프레임·7구 | 황동 5구·끝 구슬 당김 |
| 6 | 자석·자기장 관찰대 | 말굽자석·자기장 곡선 | 막대자석·나침반 배열 | 구리 코일 전자석 |
| 7 | 전기 회로 학습 보드 | 단일 전구 폐회로 | 두 전구 병렬회로 | 스위치·모터 팬 회로 |
| 8 | 프리즘·빛 분광 전시대 | 단일 프리즘·스펙트럼 | 이중 프리즘·재결합 | 슬릿 분광 장치 |
| 9 | 파동·용수철 시연대 | 막대 배열 횡파 | 압축 간격 종파 코일 | 마주 오는 파형 비교 |
| 10 | 소리 진동 관찰 장치 | 길이가 다른 공명관 | 진동판·마디 무늬 | 소리굽쇠·공명 상자 |
| 11 | 맞물린 기어 전시대 | 3단 기어·회전 손잡이 | 대형 출력 기어 감속기 | 랙 앤 피니언 직선 운동 |
| 12 | 교량 하중 시험 모형 | 삼각 트러스 교량 | 아치 지지 교량 | 케이블 현수 교량 |
| 13 | 유압식 집게 팔 모형 | 소형 펌프 구동 집게 | 긴 붐·넓은 집게 | 주사기 제어 교육용 팔 |
| 14 | 3D 프린터 | 개방형 직교 프린터 | 투명 측면 밀폐 프린터 | 삼각 기둥 델타 프린터 |
| 15 | 소형 풍동·날개 시험대 | 전면 개방 관찰 풍동 | 투명 관찰창·순환 덕트 | 절개 풍동·받음각 비교 |
| 16 | 내진 구조 흔들림 시험대 | 가새 유무 쌍둥이 구조 | 낮은 구조·높은 구조 | 면진 받침 비교 구조 |
| 17 | 물레방아 발전 모형 | 높은 수로·상부 급수 | 낮은 수로·하부 급수 | 이중 수차·벨트 발전기 |
| 18 | 로봇 팔 조작 전시대 | 산업용 관절 팔·2지 집게 | 탁상 평행 링크 로봇 | 다축 로봇·3지 집게 |
| 19 | 바닥형 코딩 미로·로봇 | 기초 단방향 미로 | 반복 회전 지그재그 미로 | 분기 선택 격자 미로 |

## 전체 파일 및 실제 치수

치수는 가로 × 깊이 × 높이이며, 구·기어가 찌그러지지 않도록 균일 배율로 제작했습니다.

| 번호·변형 | GLB | 실제 치수 | 삼각형 |
|---|---|---|---:|
| 01·001 | [ew3d-prop-edu-lever-001-v1.glb](ew3d-prop-edu-lever-001-v1.glb) | 0.896 × 0.473 × 0.800 | 344 |
| 01·002 | [ew3d-prop-edu-lever-002-v1.glb](ew3d-prop-edu-lever-002-v1.glb) | 1.035 × 0.546 × 0.800 | 464 |
| 01·003 | [ew3d-prop-edu-lever-003-v1.glb](ew3d-prop-edu-lever-003-v1.glb) | 0.918 × 0.484 × 0.800 | 324 |
| 02·001 | [ew3d-prop-edu-pulley-001-v1.glb](ew3d-prop-edu-pulley-001-v1.glb) | 0.850 × 0.586 × 1.332 | 1,140 |
| 02·002 | [ew3d-prop-edu-pulley-002-v1.glb](ew3d-prop-edu-pulley-002-v1.glb) | 0.850 × 0.586 × 1.332 | 2,052 |
| 02·003 | [ew3d-prop-edu-pulley-003-v1.glb](ew3d-prop-edu-pulley-003-v1.glb) | 0.850 × 0.586 × 1.332 | 1,720 |
| 03·001 | [ew3d-prop-edu-inclinedplane-001-v1.glb](ew3d-prop-edu-inclinedplane-001-v1.glb) | 1.041 × 0.564 × 0.550 | 324 |
| 03·002 | [ew3d-prop-edu-inclinedplane-002-v1.glb](ew3d-prop-edu-inclinedplane-002-v1.glb) | 1.041 × 0.564 × 0.550 | 648 |
| 03·003 | [ew3d-prop-edu-inclinedplane-003-v1.glb](ew3d-prop-edu-inclinedplane-003-v1.glb) | 0.863 × 0.467 × 0.550 | 646 |
| 04·001 | [ew3d-prop-edu-pendulum-001-v1.glb](ew3d-prop-edu-pendulum-001-v1.glb) | 1.000 × 0.538 × 1.500 | 744 |
| 04·002 | [ew3d-prop-edu-pendulum-002-v1.glb](ew3d-prop-edu-pendulum-002-v1.glb) | 1.000 × 0.492 × 1.371 | 1,544 |
| 04·003 | [ew3d-prop-edu-pendulum-003-v1.glb](ew3d-prop-edu-pendulum-003-v1.glb) | 1.000 × 0.538 × 1.528 | 456 |
| 05·001 | [ew3d-prop-edu-newtonscradle-001-v1.glb](ew3d-prop-edu-newtonscradle-001-v1.glb) | 0.900 × 0.480 × 0.742 | 1,300 |
| 05·002 | [ew3d-prop-edu-newtonscradle-002-v1.glb](ew3d-prop-edu-newtonscradle-002-v1.glb) | 0.900 × 0.480 × 0.742 | 1,556 |
| 05·003 | [ew3d-prop-edu-newtonscradle-003-v1.glb](ew3d-prop-edu-newtonscradle-003-v1.glb) | 0.900 × 0.448 × 0.693 | 1,300 |
| 06·001 | [ew3d-prop-edu-magneticfield-001-v1.glb](ew3d-prop-edu-magneticfield-001-v1.glb) | 0.890 × 0.581 × 0.850 | 1,188 |
| 06·002 | [ew3d-prop-edu-magneticfield-002-v1.glb](ew3d-prop-edu-magneticfield-002-v1.glb) | 0.950 × 0.620 × 0.781 | 756 |
| 06·003 | [ew3d-prop-edu-magneticfield-003-v1.glb](ew3d-prop-edu-magneticfield-003-v1.glb) | 0.950 × 0.620 × 0.759 | 3,262 |
| 07·001 | [ew3d-prop-edu-circuitboard-001-v1.glb](ew3d-prop-edu-circuitboard-001-v1.glb) | 1.000 × 0.650 × 0.665 | 756 |
| 07·002 | [ew3d-prop-edu-circuitboard-002-v1.glb](ew3d-prop-edu-circuitboard-002-v1.glb) | 1.000 × 0.650 × 0.665 | 1,060 |
| 07·003 | [ew3d-prop-edu-circuitboard-003-v1.glb](ew3d-prop-edu-circuitboard-003-v1.glb) | 0.997 × 0.648 × 0.750 | 708 |
| 08·001 | [ew3d-prop-edu-prismoptics-001-v1.glb](ew3d-prop-edu-prismoptics-001-v1.glb) | 1.050 × 0.620 × 0.825 | 724 |
| 08·002 | [ew3d-prop-edu-prismoptics-002-v1.glb](ew3d-prop-edu-prismoptics-002-v1.glb) | 1.050 × 0.620 × 0.780 | 788 |
| 08·003 | [ew3d-prop-edu-prismoptics-003-v1.glb](ew3d-prop-edu-prismoptics-003-v1.glb) | 1.050 × 0.620 × 0.765 | 556 |
| 09·001 | [ew3d-prop-edu-wavestation-001-v1.glb](ew3d-prop-edu-wavestation-001-v1.glb) | 1.200 × 0.570 × 0.864 | 7,432 |
| 09·002 | [ew3d-prop-edu-wavestation-002-v1.glb](ew3d-prop-edu-wavestation-002-v1.glb) | 1.200 × 0.570 × 0.789 | 4,906 |
| 09·003 | [ew3d-prop-edu-wavestation-003-v1.glb](ew3d-prop-edu-wavestation-003-v1.glb) | 1.200 × 0.570 × 0.879 | 2,036 |
| 10·001 | [ew3d-prop-edu-soundvibration-001-v1.glb](ew3d-prop-edu-soundvibration-001-v1.glb) | 0.950 × 0.580 × 0.899 | 864 |
| 10·002 | [ew3d-prop-edu-soundvibration-002-v1.glb](ew3d-prop-edu-soundvibration-002-v1.glb) | 0.950 × 0.580 × 0.589 | 1,534 |
| 10·003 | [ew3d-prop-edu-soundvibration-003-v1.glb](ew3d-prop-edu-soundvibration-003-v1.glb) | 0.950 × 0.580 × 1.115 | 336 |
| 11·001 | [ew3d-prop-edu-geartrain-001-v1.glb](ew3d-prop-edu-geartrain-001-v1.glb) | 1.050 × 0.580 × 0.945 | 1,096 |
| 11·002 | [ew3d-prop-edu-geartrain-002-v1.glb](ew3d-prop-edu-geartrain-002-v1.glb) | 1.050 × 0.566 × 0.954 | 1,128 |
| 11·003 | [ew3d-prop-edu-geartrain-003-v1.glb](ew3d-prop-edu-geartrain-003-v1.glb) | 1.050 × 0.580 × 0.945 | 728 |
| 12·001 | [ew3d-prop-edu-bridgetest-001-v1.glb](ew3d-prop-edu-bridgetest-001-v1.glb) | 1.500 × 0.493 × 0.979 | 424 |
| 12·002 | [ew3d-prop-edu-bridgetest-002-v1.glb](ew3d-prop-edu-bridgetest-002-v1.glb) | 1.500 × 0.493 × 0.679 | 928 |
| 12·003 | [ew3d-prop-edu-bridgetest-003-v1.glb](ew3d-prop-edu-bridgetest-003-v1.glb) | 1.404 × 0.461 × 1.000 | 1,884 |
| 13·001 | [ew3d-prop-edu-hydraulicarm-001-v1.glb](ew3d-prop-edu-hydraulicarm-001-v1.glb) | 1.150 × 0.760 × 0.960 | 1,326 |
| 13·002 | [ew3d-prop-edu-hydraulicarm-002-v1.glb](ew3d-prop-edu-hydraulicarm-002-v1.glb) | 1.150 × 0.760 × 1.090 | 1,326 |
| 13·003 | [ew3d-prop-edu-hydraulicarm-003-v1.glb](ew3d-prop-edu-hydraulicarm-003-v1.glb) | 1.150 × 0.760 × 0.930 | 1,350 |
| 14·001 | [ew3d-prop-edu-printer3d-001-v1.glb](ew3d-prop-edu-printer3d-001-v1.glb) | 0.758 × 0.697 × 1.200 | 776 |
| 14·002 | [ew3d-prop-edu-printer3d-002-v1.glb](ew3d-prop-edu-printer3d-002-v1.glb) | 0.758 × 0.697 × 1.200 | 812 |
| 14·003 | [ew3d-prop-edu-printer3d-003-v1.glb](ew3d-prop-edu-printer3d-003-v1.glb) | 0.691 × 0.635 × 1.200 | 946 |
| 15·001 | [ew3d-prop-edu-windtunnel-001-v1.glb](ew3d-prop-edu-windtunnel-001-v1.glb) | 1.350 × 0.757 × 0.905 | 864 |
| 15·002 | [ew3d-prop-edu-windtunnel-002-v1.glb](ew3d-prop-edu-windtunnel-002-v1.glb) | 1.350 × 0.762 × 0.965 | 956 |
| 15·003 | [ew3d-prop-edu-windtunnel-003-v1.glb](ew3d-prop-edu-windtunnel-003-v1.glb) | 1.350 × 0.757 × 0.905 | 932 |
| 16·001 | [ew3d-prop-edu-shaketable-001-v1.glb](ew3d-prop-edu-shaketable-001-v1.glb) | 1.200 × 0.848 × 1.029 | 2,784 |
| 16·002 | [ew3d-prop-edu-shaketable-002-v1.glb](ew3d-prop-edu-shaketable-002-v1.glb) | 1.115 × 0.789 × 1.100 | 2,796 |
| 16·003 | [ew3d-prop-edu-shaketable-003-v1.glb](ew3d-prop-edu-shaketable-003-v1.glb) | 1.200 × 0.848 × 1.091 | 3,360 |
| 17·001 | [ew3d-prop-edu-waterwheel-001-v1.glb](ew3d-prop-edu-waterwheel-001-v1.glb) | 1.200 × 0.590 × 0.833 | 2,086 |
| 17·002 | [ew3d-prop-edu-waterwheel-002-v1.glb](ew3d-prop-edu-waterwheel-002-v1.glb) | 1.200 × 0.578 × 0.572 | 2,086 |
| 17·003 | [ew3d-prop-edu-waterwheel-003-v1.glb](ew3d-prop-edu-waterwheel-003-v1.glb) | 1.200 × 0.590 × 0.833 | 2,454 |
| 18·001 | [ew3d-prop-edu-robotarm-001-v1.glb](ew3d-prop-edu-robotarm-001-v1.glb) | 1.120 × 0.800 × 1.040 | 964 |
| 18·002 | [ew3d-prop-edu-robotarm-002-v1.glb](ew3d-prop-edu-robotarm-002-v1.glb) | 1.120 × 0.800 × 0.849 | 1,036 |
| 18·003 | [ew3d-prop-edu-robotarm-003-v1.glb](ew3d-prop-edu-robotarm-003-v1.glb) | 1.120 × 0.800 × 1.050 | 964 |
| 19·001 | [ew3d-prop-edu-codingmaze-001-v1.glb](ew3d-prop-edu-codingmaze-001-v1.glb) | 1.500 × 1.200 × 0.330 | 1,236 |
| 19·002 | [ew3d-prop-edu-codingmaze-002-v1.glb](ew3d-prop-edu-codingmaze-002-v1.glb) | 1.500 × 1.200 × 0.330 | 1,280 |
| 19·003 | [ew3d-prop-edu-codingmaze-003-v1.glb](ew3d-prop-edu-codingmaze-003-v1.glb) | 1.500 × 1.200 × 0.330 | 1,236 |

## 검사 결과

57개 GLB를 파일에서 다시 읽어 다음 항목을 확인했습니다.

- GLB 헤더·JSON·BIN 길이 및 외부 리소스 없는 독립 파일 구조
- 유한한 정점·색상 값, 정상 범위 인덱스, 단위 길이 노멀, 삼각형 winding 일치
- 면적 0인 삼각형 없음, 바닥 Y=0, X/Z 중심 정렬, 요청 크기 범위 준수
- 게임 단위 및 미터 환산 없음 메타데이터, 19종별 3개 파일과 서로 다른 메시 해시
- 57개 개별 미리보기와 전체 비교 시트 생성

3가지 바리에이션의 명칭과 구성은 전시 설명용이며, 물리 실험의 정량 결과를 보장하는 시뮬레이션이 아닙니다.

## 비교 시트

![educational-props-expansion-overview-01-07.jpg](educational-props-expansion-overview-01-07.jpg)
![educational-props-expansion-overview-08-13.jpg](educational-props-expansion-overview-08-13.jpg)
![educational-props-expansion-overview-14-19.jpg](educational-props-expansion-overview-14-19.jpg)
![educational-props-expansion-overview-all.jpg](educational-props-expansion-overview-all.jpg)
