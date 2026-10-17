import React from 'react';
import { STAGES } from '../data/stages';
import type { StageData } from '../types/game';
import { X, Play, Flag } from 'lucide-react';

interface StageSelectModalProps {
  isOpen: boolean;
  currentStageId: string;
  onSelectStage: (stage: StageData) => void;
  onClose: () => void;
}

export const StageSelectModal: React.FC<StageSelectModalProps> = ({
  isOpen,
  currentStageId,
  onSelectStage,
  onClose,
}) => {
  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 backdrop-blur-sm p-4 overflow-y-auto">
      <div className="bg-white rounded-3xl shadow-2xl border-4 border-slate-200 max-w-3xl w-full p-6 relative my-auto animate-in zoom-in-95 duration-200">
        {/* Header */}
        <div className="flex items-center justify-between pb-4 border-b border-slate-200 mb-6">
          <div className="text-left">
            <span className="text-xs font-black uppercase text-emerald-600 bg-emerald-50 px-2.5 py-1 rounded-full">
              초등 사회·실과 교육과정 연계
            </span>
            <h2 className="text-2xl font-black text-slate-800 tracking-tight mt-1">
              🗺️ 스테이지 선택 (우리 고장 연결망)
            </h2>
            <p className="text-xs text-slate-500">
              학습 차시와 학년에 맞는 주제별 시뮬레이션 스테이지를 선택하세요.
            </p>
          </div>

          <button
            onClick={onClose}
            className="p-2 rounded-xl text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition-all cursor-pointer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Stage Cards Grid */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-6">
          {STAGES.map((s) => {
            const isCurrent = s.stage_id === currentStageId;
            return (
              <div
                key={s.stage_id}
                onClick={() => {
                  onSelectStage(s);
                  onClose();
                }}
                className={`p-4 rounded-2xl border-2 text-left cursor-pointer transition-all duration-200 hover:shadow-lg relative flex flex-col justify-between ${
                  isCurrent
                    ? 'border-emerald-500 bg-emerald-50/70 shadow-md ring-2 ring-emerald-200'
                    : 'border-slate-200 hover:border-emerald-400 bg-slate-50/50 hover:bg-white'
                }`}
              >
                <div>
                  <div className="flex items-center justify-between mb-2">
                    <span className="px-2 py-0.5 rounded-md text-[11px] font-extrabold bg-blue-100 text-blue-700">
                      {s.grade_tag}
                    </span>
                    <span className="text-xs font-black text-emerald-700 bg-emerald-100/80 px-2 py-0.5 rounded-full flex items-center gap-1">
                      <Flag className="w-3 h-3" /> 목표: {s.clear_condition.target_score}회
                    </span>
                  </div>

                  <h3 className="text-base font-black text-slate-800 mb-1 flex items-center gap-1.5">
                    <span>{s.stage_number > 0 ? `Stage ${s.stage_number}.` : '⭐'}</span>
                    <span>{s.title}</span>
                  </h3>

                  <p className="text-xs text-emerald-700 font-semibold mb-2">
                    {s.curriculum_topic}
                  </p>

                  <p className="text-xs text-slate-600 leading-relaxed mb-3">
                    {s.description}
                  </p>
                </div>

                <div className="mt-2 pt-2 border-t border-slate-200/80 flex items-center justify-between">
                  <span className="text-[11px] text-slate-500">
                    💡 {s.learning_point}
                  </span>
                  <div className="p-1.5 rounded-lg bg-emerald-600 text-white text-xs font-bold flex items-center gap-1 ml-2 shrink-0">
                    <Play className="w-3.5 h-3.5 fill-current" />
                    <span>시작</span>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};
