import React, { useState } from 'react';
import { Lightbulb, ChevronDown, ChevronUp } from 'lucide-react';
import { soundEngine } from '../utils/audio';

interface HintCardProps {
  hint: string;
  curriculum: string;
  stageTitle: string;
}

export const HintCard: React.FC<HintCardProps> = ({ hint, curriculum, stageTitle }) => {
  const [isOpen, setIsOpen] = useState<boolean>(true);

  return (
    <div className="w-full max-w-[800px] mx-auto mb-2.5">
      <div className="lab-card-sm bg-amber-100 border-2 border-slate-900 px-3.5 py-2 shadow-sm flex flex-col transition-all">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <div className="p-1 bg-amber-400 border border-slate-800 rounded-lg text-slate-900">
              <Lightbulb className="w-4 h-4" />
            </div>
            <div>
              <span className="font-jua text-sm text-slate-900 mr-2">
                실험 팁 💡 [{stageTitle}]
              </span>
              <span className="text-xs font-gowun text-slate-700 bg-white/70 px-2 py-0.5 rounded-full border border-slate-400">
                {curriculum}
              </span>
            </div>
          </div>

          <button
            onClick={() => {
              soundEngine.playClick();
              setIsOpen(!isOpen);
            }}
            className="text-xs font-jua text-slate-700 hover:text-slate-900 flex items-center gap-1 bg-white/80 px-2 py-1 rounded-lg border border-slate-400"
          >
            {isOpen ? '힌트 접기' : '힌트 보기'}
            {isOpen ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
          </button>
        </div>

        {isOpen && (
          <div className="mt-2 pt-2 border-t border-amber-200/80 font-gowun text-xs text-slate-800 leading-relaxed bg-white/60 p-2 rounded-lg">
            {hint}
          </div>
        )}
      </div>
    </div>
  );
};
