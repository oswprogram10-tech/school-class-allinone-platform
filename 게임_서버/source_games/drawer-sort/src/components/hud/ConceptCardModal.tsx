// src/components/hud/ConceptCardModal.tsx
import React, { useEffect } from 'react';
import { EvaluationResult, StageData } from '../../types/game';
import { Star, Sparkles, ArrowRight, RotateCcw } from 'lucide-react';
import confetti from 'canvas-confetti';
import { sound } from '../../utils/audio';

interface ConceptCardModalProps {
  isOpen: boolean;
  evaluation: EvaluationResult;
  stage: StageData;
  onNextStage: () => void;
  onReplayStage: () => void;
}

export const ConceptCardModal: React.FC<ConceptCardModalProps> = ({
  isOpen,
  evaluation,
  stage,
  onNextStage,
  onReplayStage,
}) => {
  useEffect(() => {
    if (isOpen) {
      sound.playStageClear();
      // Burst confetti
      confetti({
        particleCount: 80,
        spread: 70,
        origin: { y: 0.6 },
        colors: ['#F59E0B', '#10B981', '#3B82F6', '#EC4899', '#8B5CF6'],
      });
    }
  }, [isOpen]);

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4 animate-fadeIn">
      <div className="w-[620px] bg-[#FFFDF9] rounded-3xl border-4 border-amber-300 shadow-2xl overflow-hidden flex flex-col transform animate-scaleUp">
        {/* Banner with Ribbon */}
        <div className="bg-gradient-to-r from-amber-500 via-yellow-500 to-amber-600 px-6 py-6 text-white text-center relative overflow-hidden">
          <div className="absolute top-2 left-6 opacity-30">
            <Sparkles className="w-12 h-12" />
          </div>
          <div className="absolute bottom-2 right-6 opacity-30">
            <Sparkles className="w-12 h-12" />
          </div>

          <div className="flex items-center justify-center gap-2 mb-2">
            {[...Array(2)].map((_, i) => (
              <Star
                key={i}
                className={`w-10 h-10 ${
                  i < evaluation.starsEarned
                    ? 'text-yellow-200 fill-yellow-200 drop-shadow-md animate-bounce'
                    : 'text-white/40'
                }`}
              />
            ))}
          </div>

          <h2 className="text-3xl font-black tracking-tight drop-shadow-sm">
            {evaluation.ruleType === 'HIDDEN' ? '🌟 히든 정리 마스터 달성! 🌟' : '🎉 서랍 정돈 성공! 🎉'}
          </h2>
          <p className="text-amber-100 text-sm font-medium mt-1">
            {evaluation.ruleType === 'HIDDEN'
              ? '창의적인 또 다른 정리 기준(★2)을 발견했습니다!'
              : '알맞은 기준에 따라 물건들을 바르게 분류했습니다!'}
          </p>
        </div>

        {/* Concept Card Body */}
        <div className="p-8 space-y-6">
          {/* Card Frame */}
          <div className="bg-gradient-to-b from-amber-50 to-stone-50 border-2 border-dashed border-amber-300 rounded-2xl p-6 shadow-inner text-center">
            <span className="inline-block px-3 py-1 bg-amber-200 text-amber-900 rounded-full text-xs font-black mb-3">
              오늘의 정리 개념 카드
            </span>
            <h3 className="text-xl font-bold text-stone-800 mb-2">{evaluation.feedbackTitle}</h3>
            <p className="text-stone-600 text-sm leading-relaxed mb-4">{evaluation.feedbackMessage}</p>

            <div className="bg-white/90 border border-amber-200 rounded-xl p-4 shadow-xs">
              <span className="text-xs font-bold text-amber-700 block mb-1">핵심 1줄 요약</span>
              <p className="text-stone-900 font-extrabold text-base leading-snug">
                "{evaluation.conceptSummary || stage.primary_rule.concept_summary}"
              </p>
            </div>
          </div>

          {evaluation.starsEarned === 1 && stage.hidden_rule && (
            <div className="bg-blue-50 border border-blue-200 rounded-xl p-3 flex items-center justify-between text-xs text-blue-800 font-bold">
              <span>💡 이 스테이지에는 또 다른 히든 규칙(★2)이 숨어있어요!</span>
            </div>
          )}
        </div>

        {/* Footer Actions */}
        <div className="bg-stone-100 px-6 py-4 flex items-center justify-between border-t border-stone-200">
          <button
            onClick={() => {
              sound.playClick();
              onReplayStage();
            }}
            className="flex items-center gap-2 px-5 py-2.5 rounded-xl bg-white hover:bg-stone-50 text-stone-700 font-bold text-sm border border-stone-300 shadow-xs active:scale-95 transition-all"
          >
            <RotateCcw className="w-4 h-4 text-stone-500" />
            <span>다시 정돈하기</span>
          </button>

          <button
            onClick={() => {
              sound.playClick();
              onNextStage();
            }}
            className="flex items-center gap-2 px-6 py-2.5 rounded-xl bg-gradient-to-r from-amber-500 to-amber-600 hover:from-amber-600 hover:to-amber-700 text-white font-extrabold text-sm shadow-md active:scale-95 transition-all"
          >
            <span>다음 스테이지로</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  );
};
