import React from 'react';
import type { UpgradeCard } from '../types/game';
import { Sparkles } from 'lucide-react';

interface WeeklyUpgradeModalProps {
  isOpen: boolean;
  cards: UpgradeCard[];
  onSelectCard: (card: UpgradeCard) => void;
}

export const WeeklyUpgradeModal: React.FC<WeeklyUpgradeModalProps> = ({
  isOpen,
  cards,
  onSelectCard,
}) => {
  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 backdrop-blur-sm p-4 animate-in fade-in duration-200">
      <div className="bg-white rounded-3xl shadow-2xl border-4 border-amber-300 max-w-2xl w-full p-6 text-center relative overflow-hidden">
        {/* Decorative Header Banner */}
        <div className="absolute top-0 left-0 right-0 h-3 bg-gradient-to-r from-amber-400 via-orange-400 to-amber-400" />

        <div className="flex items-center justify-center gap-2 mb-2 mt-2">
          <Sparkles className="w-6 h-6 text-amber-500 animate-spin" />
          <span className="text-xs font-black uppercase tracking-wider text-amber-700 bg-amber-100 px-3 py-1 rounded-full">
            주간 도시 계획 회의
          </span>
          <Sparkles className="w-6 h-6 text-amber-500 animate-spin" />
        </div>

        <h2 className="text-2xl font-black text-slate-800 tracking-tight mb-2">
          고장 발전을 위한 인프라 지원 카드 선택!
        </h2>
        <p className="text-sm text-slate-600 mb-6 max-w-md mx-auto">
          한 주 동안 마을 주민들의 물류를 안전하게 수송했습니다. 앞으로 늘어날 교통량을 해결할 지원 카드를 하나 골라주세요!
        </p>

        {/* 3 Cards Grid */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-4">
          {cards.map((card) => (
            <div
              key={card.id}
              onClick={() => onSelectCard(card)}
              className="group bg-slate-50 hover:bg-amber-50 border-2 border-slate-200 hover:border-amber-400 rounded-2xl p-4 flex flex-col justify-between text-left cursor-pointer transition-all duration-200 hover:scale-105 hover:shadow-xl relative"
            >
              <div>
                <div className="w-14 h-14 rounded-2xl bg-white shadow-sm flex items-center justify-center text-3xl mb-3 border border-slate-200 group-hover:scale-110 transition-transform">
                  {card.icon}
                </div>

                <span className="inline-block text-[11px] font-black text-amber-800 bg-amber-100 px-2 py-0.5 rounded-md mb-1.5">
                  {card.subtitle}
                </span>

                <h3 className="font-extrabold text-slate-800 text-base mb-1">
                  {card.title}
                </h3>

                <p className="text-xs text-slate-600 leading-relaxed mb-3">
                  {card.description}
                </p>
              </div>

              <div className="mt-2 pt-2 border-t border-slate-200/80 text-[11px] text-slate-500 italic bg-white/70 p-2 rounded-lg">
                💡 <span className="font-semibold text-slate-700">학습 팁:</span> {card.learningTip}
              </div>
            </div>
          ))}
        </div>

        <p className="text-xs text-slate-400">
          카드 선택 시 즉시 보급품이 추가되며 게임이 다시 시작됩니다.
        </p>
      </div>
    </div>
  );
};
