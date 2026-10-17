export type Answer = 'O' | 'X';
export interface Teacher { id: string; email: string; displayName: string; schoolName: string | null }

export interface Question { id: string; order?: number; statement: string; correctAnswer: Answer; explanation: string }
export interface Rules { timeLimit: number; speed: 'SLOW' | 'NORMAL' | 'FAST'; maxLives: number; theme: 'DESERT' | 'FOREST' | 'SPACE'; shuffle: boolean }

export interface QuizMap {
  id?: string;
  title: string; description: string; gradeLevel: string; subject: string; tags: string[];
  license: string; allowFork: boolean; isPublic: boolean; shareSlug: string;
  rules: Rules; questions: Question[];
  authorName?: string; playCount?: number; forkCount?: number; mine?: boolean;
}
export type SavedMap = QuizMap & { id: string; playCount: number; forkCount: number };

export interface Meta { SUBJECTS: string[]; GRADES: string[]; LICENSES: string[] }
export interface RoomInfo { roomCode: string; hostToken: string }
export interface RecoverableRoom extends RoomInfo { title: string; status: Snapshot['status'] }

export interface StudentRow { studentId: string; nickname: string; connected: boolean; qIndex: number; lives: number; score: number; finished: boolean; eliminated: boolean; endReason: 'completed' | 'eliminated' | 'stopped' | null; correct: number }
export interface QStat { index: number; statement: string; answered: number; correct: number; rate: number | null }
export interface Snapshot {
  roomCode: string; status: 'WAITING' | 'RUNNING' | 'PAUSED' | 'FINISHED'; title: string; total: number; studentCount: number;
  count: { waiting: number; racing: number; finished: number; eliminated: number; stopped: number };
  stats: QStat[]; weak: number[]; students: StudentRow[];
}
