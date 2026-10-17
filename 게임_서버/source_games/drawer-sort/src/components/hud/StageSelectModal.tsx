// src/components/hud/StageSelectModal.tsx
import React from 'react';
import { StageData } from '../../types/game';
import { X, Star, CheckCircle } from 'lucide-react';
import { sound } from '../../utils/audio';

interface StageSelectModalProps {
  isOpen: boolean;
  stages: StageData[];
  currentStageId: string;
  stageProgress: Record<string, number>; // stageId -> starsEarned
  onSelectStage: (stageId: string) => void;
  onClose: () => void;
}

export const StageSelectModal: React.FC<StageSelectModalProps> = ({
  isOpen,
  stages,
  currentStageId,
  stageProgress,
  onSelectStage,
  onClose,
}) => {
  if (!isOpen) return null;

  const chapters = [
    { id: 'CH_1', title: 'Chapter 1. 과학 실험실', subject: '과학' },
    { id: 'CH_2', title: 'Chapter 2. 국어 책상', subject: '국어' },
    { id: 'CH_3', title: 'Chapter 3. 수학 공작실', subject: '수학' },
    { id: 'FINAL', title: 'Final. 방과 후 교실 대청소', subject: '통합' },
  ];

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4 animate-fadeIn">
      <div className="w-[840px] max-h-[85vh] bg-[#FAF8F5] rounded-3xl border-4 border-[#C8B89E] shadow-2xl overflow-hidden flex flex-col">
        {/* Header */}
        <div className="bg-[#EFE7D8] px-8 py-5 flex items-center justify-between border-b-2 border-[#D8CEBA]">
          <div>
            <h2 className="text-2xl font-black text-stone-800">단원별 서랍장 선택</h2>
            <p className="text-xs text-stone-600 mt-0.5">원하는 단원의 서랍장을 선택해 개념을 정리해 보세요.</p>
          </div>
          <button
            onClick={() => {
              sound.playClick();
              onClose();
            }}
            className="w-9 h-9 rounded-full bg-stone-200 hover:bg-stone-300 flex items-center justify-center text-stone-700 transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Stages by Chapter */}
        <div className="p-8 space-y-6 overflow-y-auto">
          {chapters.map((ch) => {
            const chStages = stages.filter((s) => s.chapter_id === ch.id);
            if (chStages.length === 0) return null;

            return (
              <div key={ch.id} className="space-y-3">
                <div className="flex items-center gap-2">
                  <span className="text-sm font-extrabold text-stone-700">{ch.title}</span>
                  <div className="h-px flex-1 bg-stone-200" />
                </div>

                <div className="grid grid-cols-3 gap-3.5">
                  {chStages.map((stage) => {
                    const stars = stageProgress[stage.stage_id] || 0;
                    const isCurrent = stage.stage_id === currentStageId;

                    return (
                      <button
                        key={stage.stage_id}
                        onClick={() => {
                          sound.playClick();
                          onSelectStage(stage.stage_id);
                          onClose();
                        }}
                        className={`text-left p-4 rounded-2xl border-2 transition-all duration-200 relative flex flex-col justify-between h-32 ${
                          isCurrent
                            ? 'bg-amber-100/80 border-amber-500 shadow-md ring-2 ring-amber-400/50'
                            : 'bg-white hover:bg-stone-50 border-stone-200 hover:border-amber-300 shadow-xs'
                        }`}
                      >
                        <div>
                          <div className="flex items-center justify-between mb-1.5">
                            <span className="text-[11px] font-extrabold text-amber-700 bg-amber-50 px-2 py-0.5 rounded-md border border-amber-200">
                              {stage.stage_id.split('_')[0]}
                            </span>
                            {/* Stars */}
                            <div className="flex items-center gap-0.5">
                              <Star
                                className={`w-4 h-4 ${
                                  stars >= 1 ? 'text-amber-400 fill-amber-400' : 'text-stone-300'
                                }`}
                              />
                              <Star
                                className={`w-4 h-4 ${
                                  stars >= 2 ? 'text-amber-400 fill-amber-400' : 'text-stone-300'
                                }`}
                              />
                            </div>
                          </div>
                          <h4 className="font-extrabold text-stone-900 text-sm leading-snug">{stage.stage_title}</h4>
                        </div>

                        <span className="text-[11px] text-stone-600 line-clamp-1 mt-2">{stage.theme_space}</span>

                        {isCurrent && (
                          <div className="absolute top-2 right-2 text-amber-600">
                            <CheckCircle className="w-4 h-4" />
                          </div>
                        )}
                      </button>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};
