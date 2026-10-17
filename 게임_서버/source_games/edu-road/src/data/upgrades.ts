import type { UpgradeCard } from '../types/game';

export const UPGRADE_CARDS_POOL: UpgradeCard[] = [
  {
    id: 'card_roads_plenty',
    title: '도로망 확충 지원금',
    subtitle: '도로 타일 +15개',
    icon: '🛣️',
    description: '고장의 연결망을 더 넓고 촘촘하게 확장할 수 있는 아스팔트 포장 지원!',
    learningTip: '새로운 마을이나 목적지가 등장할 때 필요한 우회 경로를 준비하세요.',
    reward: {
      road_tiles: 15,
    },
  },
  {
    id: 'card_roundabout_pack',
    title: '친환경 회전교차로',
    subtitle: '회전교차로 +1개, 도로 +8개',
    icon: '🔄',
    description: '신호등 없이 차량이 멈춤 없이 원형으로 부드럽게 흐르는 최신 로터리 교차로!',
    learningTip: '차가 많이 꼬이는 사거리에 설치하면 대기 시간과 충돌 위험을 줄여줍니다.',
    reward: {
      roundabouts: 1,
      road_tiles: 8,
    },
  },
  {
    id: 'card_smart_traffic_light',
    title: '스마트 지능형 신호등',
    subtitle: '신호등 +2개, 도로 +5개',
    icon: '🚥',
    description: '사거리에서 차량 통행 우선순위를 정돈하여 사고와 혼잡을 방지하는 신호등 체계!',
    learningTip: '복잡한 주요 교차로에 설치하여 질서 있는 교행을 만듭니다.',
    reward: {
      traffic_lights: 2,
      road_tiles: 5,
    },
  },
  {
    id: 'card_bridge_engineer',
    title: '하천 극복 대교 건설',
    subtitle: '다리 +2개, 도로 +6개',
    icon: '🌉',
    description: '강을 건너 생산지와 소비지를 일직선으로 빠르게 연결하는 튼튼한 교량!',
    learningTip: '강을 빙 돌아가지 않고 직선 통과하여 이동 시간과 물류비를 절약합니다.',
    reward: {
      bridges: 2,
      road_tiles: 6,
    },
  },
  {
    id: 'card_mountain_tunnel',
    title: '산악 관통 터널',
    subtitle: '터널 +2개, 도로 +6개',
    icon: '🚇',
    description: '험준한 산을 뚫어 최단 거리 지름길을 개통하는 스마트 터널 인프라!',
    learningTip: '산맥을 우회하지 않고 지름길을 뚫어 탄소 배출과 차량 정체를 줄입니다.',
    reward: {
      tunnels: 2,
      road_tiles: 6,
    },
  },
  {
    id: 'card_bus_rapid_transit',
    title: '친환경 대중교통 활성화',
    subtitle: '버스 전용차로 +10개, 도로 +8개',
    icon: '🚌',
    description: '승용차 대수를 줄이고 온실가스 배출을 억제하는 친환경 버스 우선 통행로!',
    learningTip: '한 번에 많은 승객을 이동시켜 도심 병목 현상을 획기적으로 완화합니다.',
    reward: {
      bus_lanes: 10,
      road_tiles: 8,
    },
  },
];

export function getRandomUpgrades(count: number = 3): UpgradeCard[] {
  const shuffled = [...UPGRADE_CARDS_POOL].sort(() => 0.5 - Math.random());
  return shuffled.slice(0, count);
}
