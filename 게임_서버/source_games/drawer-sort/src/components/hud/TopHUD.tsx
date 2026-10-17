// src/components/hud/TopHUD.tsx
import React from 'react';
import { StageData } from '../../types/game';
import { Search, RotateCcw, Volume2, VolumeX, Menu, PlusCircle, Star, LayoutDashboard, QrCode } from 'lucide-react';
import { sound } from '../../utils/audio';

interface TopHUDProps {
  currentStage: StageData;
  starsEarned: number; // 0, 1, 2
  isMuted: boolean;
  onOpenHint: () => void;
  onResetItems: () => void;
  onToggleMute: () => void;
  onOpenStageSelect: () => void;
  onOpenTeacherBuilder: () => void;
  onBackToDashboard?: () => void;
  onOpenStudentJoin?: () => void;
}

export const TopHUD: React.FC<TopHUDProps> = ({
  currentStage,
  starsEarned,
  isMuted,
  onOpenHint,
  onResetItems,
  onToggleMute,
  onOpenStageSelect,
  onOpenTeacherBuilder,
  onBackToDashboard,
  onOpenStudentJoin,
}) => {
  const getSubjectColor = (subject: string) => {
    switch (subject) {
      case '과학':
        return 'bg-emerald-100 text-emerald-800 border-emerald-300';
      case '국어':
        return 'bg-amber-100 text-amber-800 border-amber-300';
      case '수학':
        return 'bg-sky-100 text-sky-800 border-sky-300';
      default:
        return 'bg-purple-100 text-purple-800 border-purple-300';
    }
  };

  return (
    <header className="h-[96px] w-full bg-[#EFE9DB] border-b-2 border-[#D8CEBA] px-6 flex items-center justify-between shadow-sm relative z-40 select-none">
      {/* Left: Stage Information & Stars & Back to Dashboard */}
      <div className="flex items-center gap-3">
        {onBackToDashboard && (
          <button
            onClick={() => {
              sound.playClick();
              onBackToDashboard();
            }}
            className="flex items-center gap-1.5 px-3 py-2 rounded-xl bg-amber-100 hover:bg-amber-200 text-amber-900 border border-amber-300 font-extrabold text-sm shadow-xs transition-colors"
            title="교사용 대시보드로 돌아가기"
          >
            <LayoutDashboard className="w-4 h-4" />
            <span>대시보드</span>
          </button>
        )}

        <span
          className={`px-3 py-1 rounded-full text-xs font-black border ${getSubjectColor(
            currentStage.subject
          )} shadow-xs`}
        >
          {currentStage.subject}
        </span>
        <h1 className="text-xl font-black text-stone-900 tracking-tight flex items-center gap-2">
          <span>{currentStage.stage_title}</span>
        </h1>

        {/* Stars Display */}
        <div className="flex items-center gap-1.5 ml-1 bg-stone-100/90 px-3 py-1 rounded-full border border-stone-200">
          <Star
            className={`w-5 h-5 transition-all duration-300 ${
              starsEarned >= 1 ? 'text-amber-400 fill-amber-400 drop-shadow-sm scale-110' : 'text-stone-300'
            }`}
          />
          <Star
            className={`w-5 h-5 transition-all duration-300 ${
              starsEarned >= 2 ? 'text-amber-400 fill-amber-400 drop-shadow-sm scale-110' : 'text-stone-300'
            }`}
          />
          <span className="text-xs font-bold text-stone-600 ml-0.5">
            {starsEarned === 0 ? '정돈 필요' : starsEarned === 1 ? '기본 (★1)' : '히든 (★2)'}
          </span>
        </div>
      </div>

      {/* Right: Controller buttons */}
      <div className="flex items-center gap-2.5">
        {/* Student Join QR Button */}
        {onOpenStudentJoin && (
          <button
            onClick={() => {
              sound.playClick();
              onOpenStudentJoin();
            }}
            className="flex items-center gap-1.5 px-3 py-2 rounded-xl bg-amber-500 hover:bg-amber-600 text-white font-extrabold text-xs shadow-xs active:scale-95 transition-all animate-pulse"
            title="학생 입장 QR 코드 띄우기"
          >
            <QrCode className="w-4 h-4" />
            <span>학생 입장</span>
          </button>
        )}

        {/* Hint button */}
        <button
          onClick={() => {
            sound.playClick();
            onOpenHint();
          }}
          className="flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-white hover:bg-stone-50 text-stone-700 border-2 border-stone-300 font-bold text-xs shadow-xs active:scale-95 transition-all"
          title="관찰 힌트 보기"
        >
          <Search className="w-4 h-4 text-amber-600" />
          <span>힌트</span>
        </button>

        {/* Reset items button */}
        <button
          onClick={() => {
            sound.playClick();
            onResetItems();
          }}
          className="flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-white hover:bg-stone-50 text-stone-700 border-2 border-stone-300 font-bold text-xs shadow-xs active:scale-95 transition-all"
          title="사물 위치 초기화"
        >
          <RotateCcw className="w-4 h-4 text-stone-600" />
          <span>초기화</span>
        </button>

        {/* Audio Mute toggle */}
        <button
          onClick={() => {
            sound.playClick();
            onToggleMute();
          }}
          className="p-2 rounded-xl bg-white hover:bg-stone-50 text-stone-700 border-2 border-stone-300 shadow-xs active:scale-95 transition-all"
          title={isMuted ? '음소거 해제' : '음소거'}
        >
          {isMuted ? <VolumeX className="w-4 h-4 text-red-500" /> : <Volume2 className="w-4 h-4 text-stone-700" />}
        </button>

        {/* Teacher CMS Builder button */}
        <button
          onClick={() => {
            sound.playClick();
            onOpenTeacherBuilder();
          }}
          className="flex items-center gap-1 px-3 py-2 rounded-xl bg-white hover:bg-stone-50 text-stone-800 font-bold text-xs border border-stone-300 shadow-xs active:scale-95 transition-all"
          title="교사용 나만의 서랍장 만들기"
        >
          <PlusCircle className="w-3.5 h-3.5 text-amber-600" />
          <span>문제 제작</span>
        </button>

        {/* Stage Menu button */}
        <button
          onClick={() => {
            sound.playClick();
            onOpenStageSelect();
          }}
          className="p-2 rounded-xl bg-stone-800 hover:bg-stone-900 text-white shadow-xs active:scale-95 transition-all"
          title="전체 스테이지 목록"
        >
          <Menu className="w-4 h-4" />
        </button>
      </div>
    </header>
  );
};
