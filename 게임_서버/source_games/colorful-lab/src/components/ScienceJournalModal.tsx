import React, { useState } from 'react';
import { X, BookOpen, CheckCircle2, Sparkles } from 'lucide-react';
import type { Chapter } from '../types/game';
import { soundEngine } from '../utils/audio';

interface ScienceJournalModalProps {
  isOpen: boolean;
  onClose: () => void;
  chapters: Chapter[];
  solvedStages: Set<string>;
}

export const ScienceJournalModal: React.FC<ScienceJournalModalProps> = ({
  isOpen,
  onClose,
  chapters,
  solvedStages,
}) => {
  const [selectedChapterId, setSelectedChapterId] = useState<number>(1);

  if (!isOpen) return null;

  const currentChapter = chapters.find((c) => c.id === selectedChapterId) || chapters[0];

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/70 backdrop-blur-xs">
      <div className="relative w-full max-w-2xl bg-amber-50 rounded-2xl border-4 border-slate-900 shadow-2xl overflow-hidden flex flex-col max-h-[88vh]">
        {/* Notebook Spiral Top Header */}
        <div className="bg-amber-100 border-b-3 border-slate-900 p-4 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="p-2 bg-amber-400 border-2 border-slate-900 rounded-xl">
              <BookOpen className="w-5 h-5 text-slate-900" />
            </div>
            <div>
              <h2 className="font-jua text-xl text-slate-900 flex items-center gap-2">
                📖 닥터 도트의 실험 관찰 일지
              </h2>
              <p className="font-gowun text-xs text-slate-600">
                초등 과학 교과 성취기준 연계 핵심 탐구 도감
              </p>
            </div>
          </div>

          <button
            onClick={() => {
              soundEngine.playClick();
              onClose();
            }}
            className="p-1.5 bg-white border-2 border-slate-900 rounded-xl hover:bg-rose-100 lab-btn text-slate-800"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Chapter Tabs */}
        <div className="flex border-b-2 border-slate-300 bg-amber-100/60 overflow-x-auto p-1.5 gap-1.5">
          {chapters.map((ch) => {
            const isCur = ch.id === selectedChapterId;
            const solvedCount = ch.stages.filter((s) => solvedStages.has(s.id)).length;
            return (
              <button
                key={ch.id}
                onClick={() => {
                  soundEngine.playClick();
                  setSelectedChapterId(ch.id);
                }}
                className={`px-3 py-1.5 rounded-xl font-jua text-xs whitespace-nowrap border-2 transition-all flex items-center gap-1.5 ${
                  isCur
                    ? 'bg-white border-slate-900 shadow-sm text-slate-900 font-bold -translate-y-0.5'
                    : 'bg-amber-50/50 border-transparent text-slate-600 hover:bg-white/80'
                }`}
              >
                <span>Ch.{ch.id}</span>
                <span>{ch.theme.split('&')[0]}</span>
                <span className="text-[10px] bg-slate-200 text-slate-700 px-1.5 py-0.2 rounded-full">
                  {solvedCount}/{ch.stages.length}
                </span>
              </button>
            );
          })}
        </div>

        {/* Notebook Body Content */}
        <div className="flex-1 overflow-y-auto p-5 space-y-4 font-gowun">
          <div className="p-3 bg-white border-2 border-slate-800 rounded-xl shadow-xs">
            <div className="font-jua text-sm text-slate-900 mb-1 flex items-center gap-1.5">
              <span>🔬 {currentChapter.title}</span>
              <span className="text-xs bg-emerald-100 text-emerald-800 px-2 py-0.5 rounded-full border border-emerald-300">
                {currentChapter.targetGrades}
              </span>
            </div>
            <p className="text-xs text-slate-600 leading-relaxed">
              {currentChapter.theme}의 핵심 과학 원리를 직접 물감으로 관찰하고 기록한 탐구 카드입니다.
            </p>
          </div>

          {/* Stage Science Concept Cards */}
          <div className="space-y-3.5">
            {currentChapter.stages.map((stage) => {
              const isDiscovered = solvedStages.has(stage.id);
              return (
                <div
                  key={stage.id}
                  className={`p-4 rounded-xl border-2 transition-all ${
                    isDiscovered
                      ? 'bg-white border-slate-900 shadow-sm'
                      : 'bg-slate-100/80 border-slate-300 opacity-80'
                  }`}
                >
                  <div className="flex items-center justify-between mb-2 pb-2 border-b border-slate-200">
                    <div className="flex items-center gap-2">
                      <span className="font-jua text-xs bg-amber-200 text-amber-900 px-2 py-0.5 rounded-md border border-amber-300">
                        Stage {stage.stageNumber}
                      </span>
                      <h3 className="font-jua text-base text-slate-900">
                        {stage.title}
                      </h3>
                    </div>

                    {isDiscovered ? (
                      <span className="flex items-center gap-1 text-xs font-jua text-emerald-700 bg-emerald-50 px-2.5 py-1 rounded-full border border-emerald-300">
                        <CheckCircle2 className="w-3.5 h-3.5" />
                        탐구 완료!
                      </span>
                    ) : (
                      <span className="text-xs font-jua text-slate-500 bg-slate-200 px-2 py-1 rounded-full">
                        🔒 미발견 (실험 진행 필요)
                      </span>
                    )}
                  </div>

                  <div className="text-xs text-indigo-700 font-jua mb-2">
                    🎯 교과 단원: {stage.curriculum}
                  </div>

                  {/* 3-Line Core Science Concept */}
                  <div className="bg-amber-50/70 p-3 rounded-lg border border-amber-200 mb-2">
                    <div className="font-jua text-xs text-slate-800 mb-1.5 flex items-center gap-1">
                      <Sparkles className="w-3.5 h-3.5 text-amber-600" />
                      핵심 과학 3줄 요약:
                    </div>
                    <ul className="space-y-1 text-xs text-slate-700 list-disc list-inside leading-relaxed">
                      {stage.conceptSummary.keyPoints.map((point, idx) => (
                        <li key={idx} className="leading-snug">{point}</li>
                      ))}
                    </ul>
                  </div>

                  {/* Fun Fact */}
                  <div className="text-[11px] text-slate-600 bg-slate-50 p-2 rounded-lg border border-slate-200 flex items-start gap-1.5">
                    <span>💡</span>
                    <span><strong>호기심 쏙쏙:</strong> {stage.conceptSummary.funFact}</span>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Footer */}
        <div className="bg-amber-100/90 border-t-2 border-slate-300 p-3 text-center">
          <p className="font-gowun text-xs text-slate-600">
            총 {Array.from(solvedStages).length}개의 과학 원리를 실험으로 증명했습니다! 🌟
          </p>
        </div>
      </div>
    </div>
  );
};
