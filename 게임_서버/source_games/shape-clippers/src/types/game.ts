export type Point = [number, number];

export interface CharacterState {
  id: 'nemoni' | 'semoni';
  name: string;
  color: {
    fill: string;
    stroke: string;
    inner: string;
    shadow: string;
    eye: string;
  };
  position: { x: number; y: number };
  rotation: number; // degrees 0-360
  polygon: Point[]; // local polygon coordinates (relative to center)
  initialPolygon: Point[];
  initialArea: number;
  currentArea: number;
  history: Point[][]; // for undo
  isPinned: boolean; // hold/anchor mode
  expression: 'idle' | 'happy' | 'snip' | 'surprised' | 'focused';
}

export interface FlyingPiece {
  id: string;
  polygon: Point[]; // world coordinates
  color: string;
  stroke: string;
  position: { x: number; y: number };
  velocity: { x: number; y: number };
  rotation: number;
  angularVelocity: number;
  opacity: number;
  life: number; // 0 to 1
}

export type BooleanOperation = 'difference_A_sub_B' | 'difference_B_sub_A' | 'intersection' | 'union';

export interface StageDefinition {
  id: string;
  worldId: number;
  worldName: string;
  title: string;
  grade: string; // e.g. "초등 3~4학년"
  curriculumTopic: string; // e.g. "평면도형의 이동, 삼각형과 사각형"
  concept: string; // e.g. "정사각형을 대각선으로 자르면 직각이등변삼각형이 됩니다."
  summaryCard: {
    title: string;
    description: string;
    mathFact: string;
  };
  type: 'silhouette' | 'fraction_scale' | 'symmetry' | 'equiareal';
  instruction: string;
  hint: string;
  nemoniStart: { x: number; y: number; rotation: number; shape?: 'square' | 'roundSquare' | 'circle' };
  semoniStart: { x: number; y: number; rotation: number; shape?: 'circle' | 'square' };
  targetSilhouette?: {
    polygon: Point[]; // world coordinates
    position: { x: number; y: number };
    rotation: number;
    requiredCharacter?: 'nemoni' | 'semoni' | 'any';
    label?: string;
  };
  secondarySilhouette?: {
    polygon: Point[];
    position: { x: number; y: number };
    rotation: number;
    requiredCharacter?: 'nemoni' | 'semoni' | 'any';
    label?: string;
  };
  fractionGoal?: {
    targetNumerator: number;
    targetDenominator: number;
    targetPercentage: number;
    tolerance: number; // e.g. 0.04 (4%)
    scalePosition: { x: number; y: number; width: number; height: number };
  };
  symmetryGoal?: {
    type: 'line' | 'point';
    axisX?: number;
    axisY?: number;
    center?: { x: number; y: number };
  };
}
