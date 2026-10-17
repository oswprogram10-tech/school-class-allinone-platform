export type TileType = 
  | 'empty'
  | 'water'
  | 'mountain'
  | 'road'
  | 'bridge'
  | 'tunnel'
  | 'roundabout'
  | 'bus_lane';

export type ToolType = 
  | 'road'
  | 'eraser'
  | 'roundabout'
  | 'traffic_light'
  | 'bridge'
  | 'tunnel'
  | 'bus_lane';

export type Category = 'food' | 'commute' | 'emergency' | 'school' | 'eco_bus';

export interface GridCoord {
  x: number;
  y: number;
}

export type GridPosition = [number, number];

export interface TrafficLightData {
  pos: GridPosition;
  state: 'NS_GREEN' | 'EW_GREEN';
  timer: number;
  interval: number; // seconds per cycle
}

export interface Building {
  id: string;
  type: 'producer' | 'consumer' | 'hub'; // hub is for Stage 2 processing factory
  category: Category;
  color: string;
  pos: GridPosition;
  name: string;
  icon: string;
  demandCount: number;
  maxDemand: number;
  overloadTime: number; // accumulated seconds in overload state
  demandIntervalSec: number;
  lastDemandTime: number;
  spawnTimeSec: number; // when this building appears in the stage
  isActive: boolean;
  // Multi-tier logistics (Stage 2: Farm -> Factory -> Mart)
  requiresItem?: Category;
  storedItems?: number;
}

export interface Vehicle {
  id: string;
  category: Category;
  color: string;
  type: 'car' | 'truck' | 'firetruck' | 'bus';
  originId: string;
  targetId: string;
  isReturn: boolean; // returning to base after delivery
  pos: { x: number; y: number };
  gridPos: GridPosition;
  path: GridPosition[];
  pathIndex: number;
  speed: number;
  currentSpeed: number;
  heading: number; // radians
  state: 'moving' | 'waiting' | 'arrived';
  waitTime: number;
  capacity?: number;
  passengers?: number;
}

export interface SpawnRule {
  time_sec: number;
  type: 'producer' | 'consumer' | 'hub';
  category: Category;
  color: string;
  pos: GridPosition;
  name: string;
  icon?: string;
  demand_interval_sec?: number;
  requires_item?: Category;
}

export interface StageData {
  stage_id: string;
  stage_number: number;
  title: string;
  grade_tag: string;
  curriculum_topic: string;
  description: string;
  learning_point: string;
  grid_size: [number, number]; // [width, height]
  initial_resources: {
    road_tiles: number;
    bridges: number;
    tunnels: number;
    roundabouts: number;
    traffic_lights: number;
    bus_lanes: number;
  };
  river_tiles: GridPosition[];
  mountain_tiles: GridPosition[];
  spawn_rules: SpawnRule[];
  clear_condition: {
    target_score: number;
    max_overload_time: number; // seconds allowed in overload before game over
  };
  has_pollution_meter?: boolean;
  discussion_prompts: {
    question: string;
    explanation: string;
  }[];
}

export interface UpgradeCard {
  id: string;
  title: string;
  subtitle: string;
  icon: string;
  description: string;
  learningTip: string;
  reward: Partial<StageData['initial_resources']>;
}

export interface StageResultStats {
  stageId: string;
  stageTitle: string;
  isSuccess: boolean;
  score: number;
  targetScore: number;
  elapsedSeconds: number;
  inGameDays: number;
  bottleneckTile: GridPosition | null;
  bottleneckName: string;
  bottleneckWaitScore: number;
  pollutionLevel?: number;
  reason: 'target_reached' | 'traffic_paralysis' | 'pollution_overflow';
}
