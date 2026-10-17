// Game Types for Colorful Lab (컬러풀 랩: 빛과 색의 연구소)

export type ScienceCategory = 'thermal' | 'indicator' | 'conductor' | 'plant' | 'magnet' | 'all';

export type BrushProperty = 
  | 'HEAT'            // 태양열/고온 (빨강 #EF4444)
  | 'COLD'            // 저온/냉각 (파랑 #3B82F6)
  | 'ACID_INDICATOR' // 자주색 양배추 지시약 (보라 #A855F7)
  | 'PHENOLPHTHALEIN'// 페놀프탈레인 지시약 (투명/연분홍 #F472B6)
  | 'BASE_AGENT'      // 염기성 제산제/석회수 (청록/연파랑 #06B6D4)
  | 'CONDUCTOR'       // 도체 구리 (황금 노랑 #F59E0B)
  | 'INSULATOR'       // 부도체 고무 (어두운 회색 #64748B)
  | 'CHLOROPHYLL'     // 엽록소/식물 영양 (생생한 초록 #22C55E)
  | 'LIGHT'           // 햇빛/광원 (형광 노랑 #FDE047)
  | 'MAGNET_N'        // 자기장 N극 (선명한 빨강 #DC2626)
  | 'MAGNET_S'        // 자기장 S극 (선명한 파랑 #2563EB)
  | 'WATER'           // 수분/물 (하늘색 #38BDF8)
  | 'ERASER';         // 스펀지/물걸레 지우개

export interface PaintColor {
  id: BrushProperty;
  name: string;
  subname: string;
  color: string;
  category: ScienceCategory;
  grade: string;
  description: string;
  scienceTip: string;
  icon: string;
}

export type ToolMode = 'brush' | 'eraser' | 'picker';
export type BrushSize = 'small' | 'medium' | 'large' | 'splat';

export interface Point {
  x: number;
  y: number;
}

export interface Player {
  x: number;
  y: number;
  vx: number;
  vy: number;
  speed: number;
  radius: number;
  direction: 'up' | 'down' | 'left' | 'right';
  isMoving: boolean;
  isPainting: boolean;
}

export type ObjectType = 
  | 'water_puddle'
  | 'seed_sprout'
  | 'withered_vine'
  | 'steam_pipe'
  | 'iron_cart'
  | 'magnetic_gate'
  | 'light_crystal'
  | 'mystery_beaker'
  | 'chemical_river'
  | 'acid_slime'
  | 'battery'
  | 'bulb'
  | 'motor_fan'
  | 'lab_door'
  | 'exit_portal';

export interface InteractiveObject {
  id: string;
  name: string;
  type: ObjectType;
  x: number;
  y: number;
  width: number;
  height: number;
  initialState: string;
  currentState: string;
  acceptedBrushes: BrushProperty[];
  requiredFillRatio: number; // 0.0 ~ 1.0 (e.g. 0.4 = 40%)
  currentFillRatio: number;
  paintedColor?: string;
  lastBrushUsed?: BrushProperty;
  isSolid: boolean; // blocks player movement
  isWalkableWhenSolved?: boolean; // becomes bridge/passable
  isSolved: boolean;
  metadata?: Record<string, any>;
  reactionFeedback?: string;
}

export interface ScienceConceptSummary {
  title: string;
  gradeCurriculum: string;
  keyPoints: [string, string, string];
  funFact: string;
}

export interface Stage {
  id: string;
  chapterId: number;
  stageNumber: number;
  title: string;
  subtitle: string;
  curriculum: string;
  introStory: string;
  hint: string;
  availableBrushes: BrushProperty[];
  playerStart: Point;
  objects: InteractiveObject[];
  circuitWires?: { x: number; y: number; isConductive: boolean }[];
  clearConditionDescription: string;
  conceptSummary: ScienceConceptSummary;
}

export interface Chapter {
  id: number;
  title: string;
  theme: string;
  targetGrades: string;
  coverColor: string;
  stages: Stage[];
}

export interface JournalDiscovery {
  id: string;
  title: string;
  chapterId: number;
  date: string;
  category: ScienceCategory;
  summary: [string, string, string];
  icon: string;
}
