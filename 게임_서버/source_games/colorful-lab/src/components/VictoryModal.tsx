import React, { useEffect } from 'react';
import confetti from 'canvas-confetti';
import type { Stage } from '../types/game';
import { soundEngine } from '../utils/audio';
import { Trophy, ArrowRight, BookOpen, Sparkles } from 'lucide-react';

interface VictoryModalProps {
  isOpen: boolean;
  stage: Stage;
  onNextStage: () => void;
  onOpenJournal: () => void;
  isLastStage: boolean;
}

export const VictoryModal: React.FC<VictoryModalProps> = ({
  isOpen,
  stage,
  onNextStage,
  onOpenJournal,
  isLastStage,
}) => {
  useEffect(() => {
    if (isOpen) {
      soundEngine.playSuccess();
      // Burst celebratory colorful confetti!
      confetti({
        particleCount: 80,
        spread: 70,
        origin: { y: 0.6 },
        colors: ['#ef4444', '#3b82f6', '#10b981', '#f59e0b', '#a855f7'],
      });
    }
  }, [isOpen]);

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/75 backdrop-blur-xs">
      <div className="relative w-full max-w-lg bg-white rounded-2xl border-4 border-slate-900 shadow-2xl p-6 lab-card animate-bounce-short">
        {/* Header Icon */}
        <div className="text-center mb-4">
          <div className="inline-flex p-3 bg-amber-400 border-3 border-slate-900 rounded-2xl shadow-md mb-2">
            <Trophy className="w-8 h-8 text-slate-900" />
          </div>
          <h2 className="font-jua text-2xl text-slate-900">
            {isLastStage ? '🎉 컬러풀 랩 완전 복구 성공!' : '✨ 실험 성공 & 스테이지 클리어!'}
          </h2>
          <p className="font-gowun text-sm text-slate-600 mt-1">
            {stage.title}의 과학 기믹을 멋지게 해결했습니다!
          </p>
        </div>

        {/* 3-Line Core Science Concept Card */}
        <div className="bg-amber-50 border-2 border-amber-300 rounded-xl p-4 mb-4">
          <div className="flex items-center gap-1.5 font-jua text-sm text-amber-900 mb-2">
            <Sparkles className="w-4 h-4 text-amber-600" />
            <span>이번 실험에서 발견한 핵심 과학 원리</span>
          </div>

          <ul className="space-y-1.5 font-gowun text-xs text-slate-700 list-disc list-inside leading-relaxed">
            {stage.conceptSummary.keyPoints.map((point, idx) => (
              <li key={idx} className="font-medium text-slate-800">
                {point}
              </li>
            ))}
          </ul>

          <div className="mt-3 pt-2 border-t border-amber-200 text-[11px] font-gowun text-amber-950 flex items-center gap-1">
            <span>💡 <strong>상식:</strong> {stage.conceptSummary.funFact}</span>
          </div>
        </div>

        {/* Action Buttons */}
        <div className="flex items-center gap-3">
          <button
            onClick={() => {
              soundEngine.playClick();
              onOpenJournal();
            }}
            className="flex-1 py-3 px-4 bg-amber-100 hover:bg-amber-200 border-2 border-slate-900 rounded-xl font-jua text-sm text-slate-800 flex items-center justify-center gap-2 lab-btn"
          >
            <BookOpen className="w-4 h-4" />
            관찰 일지 보기
          </button>

          <button
            onClick={() => {
              soundEngine.playClick();
              onNextStage();
            }}
            className="flex-1 py-3 px-4 bg-emerald-500 hover:bg-emerald-600 border-2 border-slate-900 rounded-xl font-jua text-sm text-white flex items-center justify-center gap-2 lab-btn shadow-md"
          >
            <span>{isLastStage ? '처음부터 다시하기' : '다음 실험실로'}</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  );
};
