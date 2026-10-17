// src/components/hud/HintModal.tsx
import React from 'react';
import { StageData } from '../../types/game';
import { X, Lightbulb, Info } from 'lucide-react';
import { sound } from '../../utils/audio';

interface HintModalProps {
  isOpen: boolean;
  stage: StageData;
  onClose: () => void;
}

export const HintModal: React.FC<HintModalProps> = ({ isOpen, stage, onClose }) => {
  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-xs p-4 animate-fadeIn">
      <div className="w-[680px] bg-[#FAF8F5] rounded-3xl border-4 border-[#C8B89E] shadow-2xl overflow-hidden flex flex-col">
        {/* Header */}
        <div className="bg-[#EFE7D8] px-6 py-4 flex items-center justify-between border-b-2 border-[#D8CEBA]">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-full bg-amber-500 text-white flex items-center justify-center shadow-sm">
              <Lightbulb className="w-5 h-5" />
            </div>
            <h2 className="text-xl font-black text-stone-800">단원 정리 관찰 힌트</h2>
          </div>
          <button
            onClick={() => {
              sound.playClick();
              onClose();
            }}
            className="w-8 h-8 rounded-full bg-stone-200/80 hover:bg-stone-300 flex items-center justify-center text-stone-700 transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Content */}
        <div className="p-6 space-y-4 max-h-[70vh] overflow-y-auto">
          {/* Main Question Guide */}
          <div className="bg-amber-50 border-2 border-amber-300/80 rounded-2xl p-4 flex items-start gap-3 shadow-xs">
            <Info className="w-6 h-6 text-amber-600 shrink-0 mt-0.5" />
            <div>
              <h3 className="font-bold text-amber-900 text-base mb-1">선생님의 질문</h3>
              <p className="text-stone-700 text-sm leading-relaxed">{stage.guide_question}</p>
            </div>
          </div>

          {/* Sorting Guide & Rules */}
          <div className="bg-stone-50 border border-stone-200 rounded-2xl p-4">
            <h3 className="font-bold text-stone-800 text-sm mb-2 flex items-center gap-1.5">
              <span>🎯</span>
              <span>정리 목표</span>
            </h3>
            <p className="text-stone-600 text-sm leading-relaxed">{stage.description}</p>
          </div>

          {/* Items Hint List */}
          <div>
            <h3 className="font-bold text-stone-800 text-sm mb-2.5 flex items-center gap-1.5">
              <span>🔍</span>
              <span>사물별 관찰 힌트</span>
            </h3>
            <div className="grid grid-cols-2 gap-2.5">
              {stage.items.map((item) => (
                <div
                  key={item.item_id}
                  className="bg-white border border-stone-200 rounded-xl p-3 shadow-xs hover:border-amber-400 transition-colors flex flex-col justify-between"
                >
                  <div className="flex items-center justify-between mb-1">
                    <span className="font-extrabold text-stone-800 text-sm">{item.name}</span>
                    <span className="text-[10px] bg-stone-100 text-stone-600 font-bold px-2 py-0.5 rounded-full">
                      {item.hint_motion === 'rigid_knock'
                        ? '단단함'
                        : item.hint_motion === 'liquid_slosh'
                        ? '출렁임'
                        : item.hint_motion === 'gas_float'
                        ? '가벼움'
                        : item.hint_motion === 'metal_clink'
                        ? '금속소리'
                        : '종이'}
                    </span>
                  </div>
                  <p className="text-xs text-stone-600 leading-snug">{item.hint_text}</p>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Footer */}
        <div className="bg-[#EFE7D8] px-6 py-3.5 flex justify-end border-t-2 border-[#D8CEBA]">
          <button
            onClick={() => {
              sound.playClick();
              onClose();
            }}
            className="px-6 py-2 rounded-xl bg-stone-800 hover:bg-stone-900 text-white font-bold text-sm shadow-sm active:scale-95 transition-all"
          >
            확인하고 정리하기
          </button>
        </div>
      </div>
    </div>
  );
};
