# EduWorld 이동 수단 24종

8종을 각각 구조가 다른 3변형으로 제작했습니다. 기존 건물 중심 크기 5.2 × 4.8 × 5.84 게임 단위와 비례를 맞췄습니다.

- 단위: 게임 수치 그대로 저장. metersPerGameUnit: null. 미터 환산을 적용하지 않습니다.
- 좌표: +Y 위, +Z 차량 앞, 바닥 중앙 피벗. 타이어 최저점 Y=0.
- 스타일: 밝은 파스텔 도장, 아이보리와 금속 강조, 큰 단색 창문과 분리된 램프.
- 외부 텍스처 없는 불투명 PBR + 선형 정점 색상. 창문은 게임 거리에서 읽히는 불투명 청록 유리 표현입니다.
- 차량은 정적 메시이며 바퀴 회전, 도어 개폐, 조향, 라이트 애니메이션, 물리·충돌체를 포함하지 않습니다.
- 개별 PNG는 동일 메시의 깊이 버퍼 렌더입니다. 게임 조명에서는 느낌이 달라질 수 있습니다.

| 종류 | 001 | 002 | 003 |
|---|---|---|---|
| 자전거 | 바구니 시티 자전거 | 롱테일 화물 자전거 | 보조바퀴 어린이 자전거 |
| 스쿠터 | 스탠딩 킥스쿠터 | 좌석형 전동 스쿠터 | 배달 박스 스쿠터 |
| 승용차 | 컴팩트 해치백 | 3박스 세단 | 루프랙 왜건 |
| 버스 | 보닛형 스쿨버스 | 플랫프런트 시내버스 | 수하물함 관광버스 |
| 배송 밴 | 소형 택배 밴 | 하이루프 냉장 밴 | 사다리랙 작업 밴 |
| 소형 화물차 | 적재함 상자 화물차 | 밀폐 박스 화물차 | 보강 리브 덤프트럭 |
| 구급차 | 통합형 구급 밴 | 박스형 구급차 | 산악 구조 트럭 |
| 소방차 | 호스릴 펌프차 | 3축 사다리차 | 물탱크 소방차 |

## 실제 파일과 치수

치수는 가로 × 깊이 × 높이입니다. 구와 타이어가 찌그러지지 않게 균일 배율을 적용했습니다.

| 파일 | 변형 | 크기 | 삼각형 |
|---|---|---|---:|
| [ew3d-vehicle-bicycle-001-v1.glb](ew3d-vehicle-bicycle-001-v1.glb) | 바구니 시티 자전거 | 0.520 × 1.850 × 1.128 | 1,668 |
| [ew3d-vehicle-bicycle-002-v1.glb](ew3d-vehicle-bicycle-002-v1.glb) | 롱테일 화물 자전거 | 0.468 × 1.850 × 1.015 | 1,632 |
| [ew3d-vehicle-bicycle-003-v1.glb](ew3d-vehicle-bicycle-003-v1.glb) | 보조바퀴 어린이 자전거 | 0.420 × 1.400 × 0.884 | 1,704 |
| [ew3d-vehicle-scooter-001-v1.glb](ew3d-vehicle-scooter-001-v1.glb) | 스탠딩 킥스쿠터 | 0.617 × 1.584 × 1.200 | 464 |
| [ew3d-vehicle-scooter-002-v1.glb](ew3d-vehicle-scooter-002-v1.glb) | 좌석형 전동 스쿠터 | 0.589 × 1.650 × 1.145 | 476 |
| [ew3d-vehicle-scooter-003-v1.glb](ew3d-vehicle-scooter-003-v1.glb) | 배달 박스 스쿠터 | 0.536 × 1.650 × 1.043 | 524 |
| [ew3d-vehicle-car-001-v1.glb](ew3d-vehicle-car-001-v1.glb) | 컴팩트 해치백 | 1.250 × 2.372 × 1.217 | 1,368 |
| [ew3d-vehicle-car-002-v1.glb](ew3d-vehicle-car-002-v1.glb) | 3박스 세단 | 1.229 × 2.600 × 1.197 | 1,368 |
| [ew3d-vehicle-car-003-v1.glb](ew3d-vehicle-car-003-v1.glb) | 루프랙 왜건 | 1.190 × 2.600 × 1.270 | 1,420 |
| [ew3d-vehicle-bus-001-v1.glb](ew3d-vehicle-bus-001-v1.glb) | 보닛형 스쿨버스 | 1.400 × 3.644 × 1.758 | 1,456 |
| [ew3d-vehicle-bus-002-v1.glb](ew3d-vehicle-bus-002-v1.glb) | 플랫프런트 시내버스 | 1.317 × 3.800 × 1.708 | 1,504 |
| [ew3d-vehicle-bus-003-v1.glb](ew3d-vehicle-bus-003-v1.glb) | 수하물함 관광버스 | 1.355 × 3.800 × 1.822 | 1,636 |
| [ew3d-vehicle-delivery-van-001-v1.glb](ew3d-vehicle-delivery-van-001-v1.glb) | 소형 택배 밴 | 1.300 × 2.787 × 1.331 | 1,392 |
| [ew3d-vehicle-delivery-van-002-v1.glb](ew3d-vehicle-delivery-van-002-v1.glb) | 하이루프 냉장 밴 | 1.281 × 2.900 × 1.695 | 1,416 |
| [ew3d-vehicle-delivery-van-003-v1.glb](ew3d-vehicle-delivery-van-003-v1.glb) | 사다리랙 작업 밴 | 1.235 × 2.900 × 1.420 | 1,536 |
| [ew3d-vehicle-truck-001-v1.glb](ew3d-vehicle-truck-001-v1.glb) | 적재함 상자 화물차 | 1.400 × 3.163 × 1.474 | 1,476 |
| [ew3d-vehicle-truck-002-v1.glb](ew3d-vehicle-truck-002-v1.glb) | 밀폐 박스 화물차 | 1.400 × 3.365 × 1.739 | 1,428 |
| [ew3d-vehicle-truck-003-v1.glb](ew3d-vehicle-truck-003-v1.glb) | 보강 리브 덤프트럭 | 1.388 × 3.400 × 1.462 | 1,536 |
| [ew3d-vehicle-ambulance-001-v1.glb](ew3d-vehicle-ambulance-001-v1.glb) | 통합형 구급 밴 | 1.421 × 3.200 × 1.860 | 1,440 |
| [ew3d-vehicle-ambulance-002-v1.glb](ew3d-vehicle-ambulance-002-v1.glb) | 박스형 구급차 | 1.408 × 3.200 × 1.842 | 1,632 |
| [ew3d-vehicle-ambulance-003-v1.glb](ew3d-vehicle-ambulance-003-v1.glb) | 산악 구조 트럭 | 1.450 × 3.077 × 1.777 | 1,752 |
| [ew3d-vehicle-fire-engine-001-v1.glb](ew3d-vehicle-fire-engine-001-v1.glb) | 호스릴 펌프차 | 1.500 × 3.463 × 1.736 | 2,328 |
| [ew3d-vehicle-fire-engine-002-v1.glb](ew3d-vehicle-fire-engine-002-v1.glb) | 3축 사다리차 | 1.485 × 3.800 × 1.713 | 2,640 |
| [ew3d-vehicle-fire-engine-003-v1.glb](ew3d-vehicle-fire-engine-003-v1.glb) | 물탱크 소방차 | 1.500 × 3.534 × 1.661 | 1,980 |

## 검사

24개 GLB의 독립 파일 구조, 정점·색·노멀 유한성, 인덱스 범위, 삼각형 면적과 winding, 바닥 접지와 중심 정렬, 게임 단위 및 범위 메타데이터를 바이너리에서 다시 읽어 확인했습니다.
세 변형의 메시 해시가 모두 다릅니다. 차체·적재함·좌석·사다리 구조가 달라 색상만 바꾼 변형이 아닙니다.

![24개 전체 비교](vehicles-overview-all.jpg)


## 추가 이동 수단

[96유형 × 3변형 · 새 모델 288개 갤러리](expansion-96x3/gallery.html). 새 컬렉션은 -Z 정면이며 기존 24개 모델은 +Z 정면입니다.
