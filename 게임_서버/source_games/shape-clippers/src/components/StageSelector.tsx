import React from 'react';
import { STAGES } from '../data/stages';
import { StageDefinition } from '../types/game';
import { BookOpen, Star, Compass, Play, Sparkles } from 'lucide-react';
import { sounds } from '../utils/audio';

interface StageSelectorProps {
  currentStageId: string;
  onSelectStage: (stage: StageDefinition) => void;
  completedStages: Set<string>;
  isOpen: boolean;
  onClose: () => void;
}

export const StageSelector: React.FC<StageSelectorProps> = ({
  currentStageId,
  onSelectStage,
  completedStages,
  isOpen,
  onClose,
}) => {
  if (!isOpen) return null;

  const worlds = [
    { id: 1, name: 'World 1. 도형의 탄생', grade: '3~4학년', desc: '평면도형의 이동, 삼각형과 사각형, 각도' },
    { id: 2, name: 'World 2. 거울의 방', grade: '5학년', desc: '도형의 합동, 선대칭도형, 점대칭도형' },
    { id: 3, name: 'World 3. 조각과 비율', grade: '3~5학년', desc: '분수와 소수, 단위분수, 분수 저울' },
    { id: 4, name: 'World 4. 넓이 변환소', grade: '5학년', desc: '다각형의 넓이, 등적변형, 평행사변형/삼각형' },
  ];

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="bg-white rounded-3xl shadow-2xl border-4 border-indigo-200 max-w-4xl w-full max-h-[90vh] flex flex-col overflow-hidden animate-fadeIn">
        {/* Header */}
        <div className="px-6 py-4 bg-gradient-to-r from-indigo-600 to-violet-600 text-white flex items-center justify-between">
          <div className="flex items-center gap-3">
            <BookOpen className="w-6 h-6" />
            <div>
              <h2 className="text-lg font-black">초등 수학 교육과정 스테이지 선택</h2>
              <p className="text-xs text-indigo-100 font-medium">
                3~6학년 '도형과 측정' 영역 성취기준 연계 퍼즐 (총 14단계)
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="w-8 h-8 rounded-full bg-white/20 hover:bg-white/30 text-white flex items-center justify-center font-bold text-sm transition-all"
          >
            ✕
          </button>
        </div>

        {/* Stages List By World */}
        <div className="p-6 overflow-y-auto flex-1 flex flex-col gap-6">
          {worlds.map((world) => {
            const worldStages = STAGES.filter((s) => s.worldId === world.id);
            return (
              <div key={world.id} className="bg-slate-50 border border-slate-200 rounded-2xl p-4">
                <div className="flex items-center justify-between mb-3 border-b border-slate-200 pb-2">
                  <div className="flex items-center gap-2">
                    <span className="px-2.5 py-0.5 bg-indigo-600 text-white text-xs font-black rounded-lg">
                      {world.grade}
                    </span>
                    <h3 className="font-black text-slate-800 text-base">{world.name}</h3>
                  </div>
                  <span className="text-xs text-slate-500 font-medium">{world.desc}</span>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3">
                  {worldStages.map((stage) => {
                    const isSelected = stage.id === currentStageId;
                    const isDone = completedStages.has(stage.id);

                    return (
                      <button
                        key={stage.id}
                        onClick={() => {
                          sounds.playClickSound();
                          onSelectStage(stage);
                          onClose();
                        }}
                        className={`text-left p-3.5 rounded-xl border-2 transition-all flex flex-col justify-between ${
                          isSelected
                            ? 'bg-indigo-50 border-indigo-500 shadow-md ring-2 ring-indigo-300'
                            : 'bg-white border-slate-200 hover:border-indigo-300 hover:shadow-sm'
                        }`}
                      >
                        <div className="flex items-start justify-between gap-1 mb-1.5">
                          <span className="font-black text-xs text-slate-800">{stage.title}</span>
                          {isDone ? (
                            <span className="text-amber-500">
                              <Star className="w-4 h-4 fill-amber-400 text-amber-500" />
                            </span>
                          ) : (
                            <span className="text-slate-300">
                              <Star className="w-4 h-4" />
                            </span>
                          )}
                        </div>

                        <div className="text-[11px] text-slate-500 line-clamp-2 mb-2 font-medium">
                          {stage.curriculumTopic}
                        </div>

                        <div className="flex items-center justify-between text-[10px] font-bold text-indigo-600 bg-indigo-50/80 px-2 py-1 rounded-lg">
                          <span>{stage.type === 'fraction_scale' ? '⚖️ 분수 저울' : '📐 실루엣'}</span>
                          <span className="flex items-center gap-0.5">
                            도전 <Play className="w-2.5 h-2.5 fill-indigo-600" />
                          </span>
                        </div>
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
