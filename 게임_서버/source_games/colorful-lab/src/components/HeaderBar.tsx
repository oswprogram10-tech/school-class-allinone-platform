import React from 'react';
import type { Chapter, Stage } from '../types/game';
import { BookOpen, HelpCircle } from 'lucide-react';
import { soundEngine } from '../utils/audio';

interface HeaderBarProps {
  chapters: Chapter[];
  currentChapter: Chapter;
  currentStage: Stage;
  onSelectStage: (chapterId: number, stageNumber: number) => void;
  onOpenJournal: () => void;
  onOpenGuide: () => void;
  solvedStagesCount: number;
}

export const HeaderBar: React.FC<HeaderBarProps> = ({
  chapters,
  currentChapter,
  currentStage,
  onSelectStage,
  onOpenJournal,
  onOpenGuide,
  solvedStagesCount,
}) => {
  return (
    <header className="w-full max-w-[800px] mx-auto mb-2 lab-card bg-white border-3 border-slate-900 p-2.5 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2.5">
        {/* Title & Brand */}
        <div className="flex items-center gap-2">
          <div className="w-9 h-9 rounded-xl bg-gradient-to-tr from-amber-400 via-rose-400 to-indigo-400 border-2 border-slate-900 flex items-center justify-center text-lg shadow-xs">
            🧪
          </div>
          <div>
            <h1 className="font-jua text-lg text-slate-900 leading-tight flex items-center gap-1.5">
              <span>컬러풀 랩</span>
              <span className="text-xs bg-indigo-100 text-indigo-700 px-1.5 py-0.2 rounded-md font-sans font-bold">
                Chicory × 초등과학
              </span>
            </h1>
            <p className="font-gowun text-[11px] text-slate-500 hidden sm:block">
              마법 물감으로 되살리는 빛과 색의 과학 연구소
            </p>
          </div>
        </div>

        {/* Chapter & Stage Selectors */}
        <div className="flex items-center gap-1.5 bg-slate-100 p-1 rounded-xl border border-slate-300">
          <select
            value={currentChapter.id}
            onChange={(e) => {
              soundEngine.playClick();
              onSelectStage(Number(e.target.value), 1);
            }}
            className="font-jua text-xs bg-white text-slate-800 py-1 px-2 rounded-lg border border-slate-300 outline-none cursor-pointer"
          >
            {chapters.map((ch) => (
              <option key={ch.id} value={ch.id}>
                Ch.{ch.id} {ch.title.split('. ')[1]}
              </option>
            ))}
          </select>

          <div className="flex items-center gap-1">
            {currentChapter.stages.map((st) => {
              const isCur = st.id === currentStage.id;
              return (
                <button
                  key={st.id}
                  onClick={() => {
                    soundEngine.playClick();
                    onSelectStage(currentChapter.id, st.stageNumber);
                  }}
                  className={`w-6 h-6 rounded-md font-jua text-xs flex items-center justify-center border transition-all ${
                    isCur
                      ? 'bg-slate-900 text-white border-slate-900 shadow-xs'
                      : 'bg-white text-slate-700 border-slate-300 hover:bg-slate-200'
                  }`}
                >
                  {st.stageNumber}
                </button>
              );
            })}
          </div>
        </div>

        {/* Buttons: Journal & Guide */}
        <div className="flex items-center gap-2">
          <button
            onClick={() => {
              soundEngine.playClick();
              onOpenJournal();
            }}
            className="flex items-center gap-1.5 px-2.5 py-1.5 bg-amber-100 hover:bg-amber-200 border-2 border-slate-800 rounded-xl font-jua text-xs text-slate-800 lab-btn"
          >
            <BookOpen className="w-3.5 h-3.5 text-amber-700" />
            <span>관찰 일지</span>
            <span className="bg-amber-400 text-slate-900 text-[10px] px-1 rounded-full font-bold">
              {solvedStagesCount}
            </span>
          </button>

          <button
            onClick={() => {
              soundEngine.playClick();
              onOpenGuide();
            }}
            className="p-1.5 bg-white hover:bg-slate-100 border-2 border-slate-800 rounded-xl text-slate-700 lab-btn"
            title="게임 조작 및 과학 연구소 가이드"
          >
            <HelpCircle className="w-4 h-4" />
          </button>
        </div>
      </div>
    </header>
  );
};
