// src/types/game.ts

export type MatterState = 'solid' | 'liquid' | 'gas';

export type HintMotion = 'rigid_knock' | 'liquid_slosh' | 'gas_float' | 'paper_flutter' | 'metal_clink';

export interface ItemData {
  item_id: string;
  name: string;
  tag: string;         // 'solid', 'liquid', 'gas', 'magnetic', 'noun', 'verb', 'length', etc.
  sub_tag?: string;     // 'wood', 'drink', 'iron', '2char', 'red', etc.
  size_value: number;   // 1 to 5 for sequence ordering
  color?: string;       // HEX or color code for sorting
  shape?: string;       // for math shapes
  hint_motion: HintMotion;
  hint_text: string;
  init_pos: [number, number]; // [x, y] in 1920x1080 workspace
  init_rotation?: number;     // initial degree offset (-15 to +15)
  custom_icon?: string;       // graphic renderer key
}

export interface ContainerSlotData {
  slot_id: string;
  label: string;
  sub_label?: string;
  accept_tags: string[];     // tags accepted for primary rule
  capacity: number;
  pos: [number, number];     // [x, y] center coordinate
  width: number;
  height: number;
  theme?: 'wood' | 'tray' | 'glass' | 'binder' | 'shelf' | 'box' | 'locker';
}

export interface RuleCriteria {
  rule_id: string;
  rule_name: string;
  type: 'category' | 'sequence' | 'special';
  target_property?: 'tag' | 'sub_tag' | 'size_value' | 'color' | 'custom';
  sequence_order?: 'asc' | 'desc';
  clear_message: string;
  concept_summary: string;
}

export interface StageData {
  stage_id: string;
  chapter_id: string;
  stage_title: string;
  subject: '과학' | '국어' | '수학' | '통합';
  theme_space: string;
  description: string;
  guide_question: string;
  containers: ContainerSlotData[];
  items: ItemData[];
  primary_rule: RuleCriteria;
  hidden_rule?: RuleCriteria;
  cat_gimmick_interval?: number; // seconds
}

export interface PlacedItemState {
  item_id: string;
  x: number;
  y: number;
  rotation: number;
  slot_id?: string | null; // null if on workspace
  is_snapped: boolean;
}

export interface EvaluationResult {
  isCleared: boolean;
  ruleType: 'PRIMARY' | 'HIDDEN' | 'NONE';
  starsEarned: number; // 1 or 2
  feedbackTitle: string;
  feedbackMessage: string;
  conceptSummary: string;
}

export type CatActionState = 'IDLE' | 'WARNING' | 'SWIPE_IN' | 'POKE' | 'SWIPE_OUT' | 'SCARED_OFF';
