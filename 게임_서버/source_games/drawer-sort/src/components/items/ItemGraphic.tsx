// src/components/items/ItemGraphic.tsx
import React from 'react';
import { ItemData } from '../../types/game';

interface ItemGraphicProps {
  item: ItemData;
  isDragging?: boolean;
}

export const ItemGraphic: React.FC<ItemGraphicProps> = ({ item, isDragging = false }) => {
  const icon = item.custom_icon || 'default';

  switch (icon) {
    case 'ice':
      return (
        <svg width="100" height="100" viewBox="0 0 100 100" className="drop-shadow-md">
          <defs>
            <linearGradient id="iceGrad" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#E0F2FE" stopOpacity="0.9" />
              <stop offset="50%" stopColor="#BAE6FD" stopOpacity="0.75" />
              <stop offset="100%" stopColor="#7DD3FC" stopOpacity="0.85" />
            </linearGradient>
          </defs>
          <polygon points="20,35 50,15 80,35 50,55" fill="#F0F9FF" />
          <polygon points="20,35 50,55 50,85 20,65" fill="url(#iceGrad)" />
          <polygon points="50,55 80,35 80,65 50,85" fill="#38BDF8" opacity="0.8" />
          {/* Specular shine */}
          <line x1="28" y1="40" x2="45" y2="28" stroke="#FFFFFF" strokeWidth="2.5" strokeLinecap="round" />
          <line x1="24" y1="45" x2="30" y2="40" stroke="#FFFFFF" strokeWidth="1.5" strokeLinecap="round" />
        </svg>
      );

    case 'wood_block':
      return (
        <svg width="110" height="90" viewBox="0 0 110 90" className="drop-shadow-md">
          <polygon points="20,30 55,10 90,30 55,50" fill="#D7A15C" />
          <polygon points="20,30 55,50 55,80 20,60" fill="#B27B38" />
          <polygon points="55,50 90,30 90,60 55,80" fill="#8C581E" />
          {/* Wood grains */}
          <path d="M 28 35 Q 40 45 48 42" stroke="#8C581E" strokeWidth="1.5" fill="none" opacity="0.6" />
          <path d="M 60 48 Q 72 38 82 42" stroke="#5C3A21" strokeWidth="1.5" fill="none" opacity="0.6" />
        </svg>
      );

    case 'beaker_water':
      return (
        <svg width="100" height="110" viewBox="0 0 100 110" className="drop-shadow-md">
          <defs>
            <linearGradient id="waterGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#67E8F9" stopOpacity="0.85" />
              <stop offset="100%" stopColor="#0284C7" stopOpacity="0.9" />
            </linearGradient>
          </defs>
          {/* Beaker Glass body */}
          <path d="M 22 20 L 78 20 L 75 92 Q 75 96 70 96 L 30 96 Q 25 96 25 92 Z" fill="#FFFFFF" fillOpacity="0.25" stroke="#94A3B8" strokeWidth="2.5" />
          {/* Beaker lip */}
          <path d="M 18 20 L 82 20" stroke="#94A3B8" strokeWidth="3" strokeLinecap="round" />
          {/* Water inside with slosh curve */}
          <path d="M 26 50 Q 50 46 74 50 L 73 93 L 27 93 Z" fill="url(#waterGrad)" />
          {/* Bubbles */}
          <circle cx="45" cy="70" r="3" fill="#FFFFFF" opacity="0.6" />
          <circle cx="58" cy="80" r="2" fill="#FFFFFF" opacity="0.6" />
          <circle cx="36" cy="62" r="2.5" fill="#FFFFFF" opacity="0.6" />
          {/* Measurements */}
          <line x1="30" y1="40" x2="42" y2="40" stroke="#64748B" strokeWidth="1.5" />
          <line x1="30" y1="60" x2="42" y2="60" stroke="#FFFFFF" strokeWidth="1.5" />
          <line x1="30" y1="80" x2="42" y2="80" stroke="#FFFFFF" strokeWidth="1.5" />
        </svg>
      );

    case 'milk_pack':
      return (
        <svg width="90" height="110" viewBox="0 0 90 110" className="drop-shadow-md">
          <polygon points="25,35 45,15 65,35 45,55" fill="#F8FAFC" />
          <polygon points="25,35 45,55 45,100 25,80" fill="#E2E8F0" />
          <polygon points="45,55 65,35 65,80 45,100" fill="#CBD5E1" />
          {/* Blue milk label */}
          <rect x="47" y="60" width="16" height="25" fill="#3B82F6" rx="2" />
          <text x="55" y="77" fontSize="10" fill="#FFFFFF" fontWeight="bold" textAnchor="middle">우유</text>
        </svg>
      );

    case 'air_bag':
      return (
        <svg width="110" height="90" viewBox="0 0 110 90" className="drop-shadow-md">
          <rect x="15" y="15" width="80" height="60" rx="12" fill="#F0FDFA" fillOpacity="0.45" stroke="#5EEAD4" strokeWidth="2.5" />
          {/* Ziploc seal */}
          <line x1="15" y1="28" x2="95" y2="28" stroke="#14B8A6" strokeWidth="3" />
          {/* Air puff highlights */}
          <path d="M 28 45 Q 55 35 82 45" stroke="#FFFFFF" strokeWidth="3" strokeLinecap="round" fill="none" opacity="0.8" />
          <circle cx="55" cy="55" r="14" fill="#CCFBF1" fillOpacity="0.4" />
          <text x="55" y="60" fontSize="11" fill="#0D9488" fontWeight="bold" textAnchor="middle">공기</text>
        </svg>
      );

    case 'balloon':
      return (
        <svg width="100" height="120" viewBox="0 0 100 120" className="drop-shadow-md">
          <defs>
            <radialGradient id="balloonGrad" cx="35%" cy="35%" r="65%">
              <stop offset="0%" stopColor="#FCA5A5" />
              <stop offset="40%" stopColor="#EF4444" />
              <stop offset="100%" stopColor="#991B1B" />
            </radialGradient>
          </defs>
          {/* Balloon Body */}
          <ellipse cx="50" cy="45" rx="36" ry="42" fill="url(#balloonGrad)" />
          {/* Balloon Knot */}
          <polygon points="46,87 54,87 50,93" fill="#DC2626" />
          {/* String */}
          <path d="M 50 93 Q 45 105 55 115" stroke="#94A3B8" strokeWidth="1.8" fill="none" strokeDasharray="2,2" />
          {/* Specular */}
          <ellipse cx="38" cy="30" rx="9" ry="14" fill="#FFFFFF" fillOpacity="0.5" transform="rotate(-25 38 30)" />
        </svg>
      );

    case 'paper_clip':
      return (
        <svg width="80" height="90" viewBox="0 0 80 90" className="drop-shadow-sm">
          <path d="M 32 65 L 32 30 A 12 12 0 0 1 56 30 L 56 60 A 18 18 0 0 1 20 60 L 20 25 A 24 24 0 0 1 68 25 L 68 65" 
                fill="none" stroke="#64748B" strokeWidth="4.5" strokeLinecap="round" />
          <path d="M 32 65 L 32 30 A 12 12 0 0 1 56 30 L 56 60 A 18 18 0 0 1 20 60 L 20 25 A 24 24 0 0 1 68 25 L 68 65" 
                fill="none" stroke="#E2E8F0" strokeWidth="2" strokeLinecap="round" opacity="0.8" />
        </svg>
      );

    case 'iron_nail':
      return (
        <svg width="80" height="90" viewBox="0 0 80 90" className="drop-shadow-md">
          {/* Nail head */}
          <rect x="25" y="16" width="30" height="8" rx="2" fill="#475569" stroke="#1E293B" strokeWidth="1.5" />
          {/* Nail body */}
          <path d="M 37 24 L 43 24 L 41 72 L 40 82 L 39 72 Z" fill="#64748B" stroke="#334155" strokeWidth="1.5" />
          <line x1="39" y1="24" x2="39" y2="70" stroke="#94A3B8" strokeWidth="1" />
        </svg>
      );

    case 'push_pin':
      return (
        <svg width="80" height="80" viewBox="0 0 80 80" className="drop-shadow-md">
          <ellipse cx="40" cy="25" rx="18" ry="10" fill="#EF4444" stroke="#B91C1C" strokeWidth="1.5" />
          <path d="M 32 25 L 35 48 L 45 48 L 48 25 Z" fill="#DC2626" />
          <circle cx="40" cy="48" r="8" fill="#B91C1C" />
          <line x1="40" y1="54" x2="40" y2="74" stroke="#94A3B8" strokeWidth="2.5" strokeLinecap="round" />
        </svg>
      );

    case 'aluminum_can':
      return (
        <svg width="80" height="100" viewBox="0 0 80 100" className="drop-shadow-md">
          <ellipse cx="40" cy="20" rx="26" ry="8" fill="#CBD5E1" stroke="#94A3B8" strokeWidth="2" />
          <path d="M 14 20 L 14 80 A 26 8 0 0 0 66 80 L 66 20 Z" fill="#E2E8F0" stroke="#94A3B8" strokeWidth="2" />
          <ellipse cx="40" cy="80" rx="26" ry="8" fill="#94A3B8" />
          {/* Red Stripe label */}
          <path d="M 14 40 L 66 40 L 66 65 L 14 65 Z" fill="#DC2626" />
          <text x="40" y="57" fontSize="12" fill="#FFFFFF" fontWeight="bold" textAnchor="middle">캔</text>
        </svg>
      );

    case 'glass_marble':
      return (
        <svg width="80" height="80" viewBox="0 0 80 80" className="drop-shadow-md">
          <defs>
            <radialGradient id="marbleGrad" cx="30%" cy="30%" r="70%">
              <stop offset="0%" stopColor="#FFFFFF" />
              <stop offset="35%" stopColor="#67E8F9" stopOpacity="0.9" />
              <stop offset="70%" stopColor="#0891B2" stopOpacity="0.8" />
              <stop offset="100%" stopColor="#164E63" />
            </radialGradient>
          </defs>
          <circle cx="40" cy="40" r="28" fill="url(#marbleGrad)" stroke="#E0F2FE" strokeWidth="1.5" />
          {/* Inner Swirl */}
          <path d="M 28 42 Q 40 25 52 40 Q 42 55 30 42" fill="none" stroke="#FDE047" strokeWidth="3" opacity="0.8" />
        </svg>
      );

    case 'eraser':
      return (
        <svg width="80" height="80" viewBox="0 0 80 80" className="drop-shadow-md">
          <polygon points="15,45 45,25 75,45 45,65" fill="#F43F5E" />
          <polygon points="15,45 45,65 45,75 15,55" fill="#E11D48" />
          <polygon points="45,65 75,45 75,55 45,75" fill="#BE123C" />
          {/* Paper sleeve */}
          <polygon points="25,48 45,35 65,48 45,61" fill="#3B82F6" />
          <text x="45" y="52" fontSize="9" fill="#FFFFFF" fontWeight="bold" textAnchor="middle">지우개</text>
        </svg>
      );

    case 'salt_bottle':
    case 'dye_bottle':
    case 'sand_bottle':
    case 'iron_powder':
      const isRed = icon === 'dye_bottle';
      const isYellow = icon === 'sand_bottle';
      const isBlack = icon === 'iron_powder';
      const powderColor = isRed ? '#EF4444' : isYellow ? '#D97706' : isBlack ? '#334155' : '#F1F5F9';
      return (
        <svg width="80" height="100" viewBox="0 0 80 100" className="drop-shadow-md">
          {/* Cork Cap */}
          <rect x="30" y="10" width="20" height="12" rx="2" fill="#D97706" stroke="#92400E" strokeWidth="1.5" />
          {/* Glass Jar */}
          <rect x="20" y="22" width="40" height="68" rx="8" fill="#FFFFFF" fillOpacity="0.3" stroke="#94A3B8" strokeWidth="2" />
          {/* Powder inside */}
          <path d="M 22 55 Q 40 50 58 55 L 58 86 Q 58 88 54 88 L 26 88 Q 22 88 22 86 Z" fill={powderColor} />
          <text x="40" y="74" fontSize="10" fill={isBlack || isRed ? '#FFFFFF' : '#1E293B'} fontWeight="bold" textAnchor="middle">
            {item.name.slice(0, 2)}
          </text>
        </svg>
      );

    case 'sugar_cube':
      return (
        <svg width="80" height="80" viewBox="0 0 80 80" className="drop-shadow-md">
          <polygon points="20,35 45,20 70,35 45,50" fill="#FFFFFF" stroke="#CBD5E1" strokeWidth="1.5" />
          <polygon points="20,35 45,50 45,72 20,57" fill="#F1F5F9" stroke="#CBD5E1" strokeWidth="1.5" />
          <polygon points="45,50 70,35 70,57 45,72" fill="#E2E8F0" stroke="#CBD5E1" strokeWidth="1.5" />
          <text x="45" y="47" fontSize="9" fill="#64748B" fontWeight="bold" textAnchor="middle">설탕</text>
        </svg>
      );

    case 'chalk_piece':
      return (
        <svg width="80" height="80" viewBox="0 0 80 80" className="drop-shadow-md">
          <rect x="25" y="45" width="45" height="16" rx="6" fill="#F472B6" stroke="#DB2777" strokeWidth="1.5" transform="rotate(-20 40 40)" />
          <circle cx="28" cy="38" r="7" fill="#FBCFE8" transform="rotate(-20 40 40)" />
        </svg>
      );

    case 'word_card':
      return (
        <div className="w-28 h-20 bg-amber-50 rounded-lg border-2 border-stone-300 shadow-cozy flex flex-col items-center justify-center p-2 relative overflow-hidden group">
          {/* Tape on top */}
          <div className="absolute -top-2 w-10 h-4 bg-yellow-200/80 rotate-2 border border-yellow-300/60 shadow-sm" />
          <span className="text-xl font-bold text-stone-800 tracking-wider font-sans">{item.name}</span>
          <span className="text-[10px] text-stone-600 mt-1">({item.sub_tag})</span>
        </div>
      );

    case 'book_spine':
      return (
        <div className="w-24 h-48 bg-gradient-to-r from-amber-800 via-amber-700 to-amber-900 rounded-sm border border-amber-950 shadow-md flex flex-col items-center justify-between py-4 text-amber-100">
          <div className="w-16 h-1 border-t-2 border-b-2 border-amber-400 opacity-80" />
          <div className="writing-vertical text-xl font-bold tracking-widest text-amber-200" style={{ writingMode: 'vertical-rl' }}>
            {item.name}
          </div>
          <div className="w-8 h-8 rounded-full border border-amber-400/60 flex items-center justify-center text-xs text-amber-300">
            {item.tag.replace('order_', '')}
          </div>
        </div>
      );

    case 'film_card':
      return (
        <div className="w-36 h-36 bg-stone-900 rounded-lg p-2 shadow-cozy flex flex-col items-center justify-between border border-stone-700">
          {/* Film perforations */}
          <div className="flex space-x-1.5 w-full justify-center">
            {[...Array(6)].map((_, i) => (
              <div key={i} className="w-2.5 h-2 bg-stone-200 rounded-sm opacity-80" />
            ))}
          </div>
          {/* Content frame */}
          <div className="w-28 h-20 bg-amber-50 rounded flex flex-col items-center justify-center p-1 text-center shadow-inner">
            <span className="text-xs font-bold text-stone-900 leading-tight">{item.name}</span>
          </div>
          <div className="flex space-x-1.5 w-full justify-center">
            {[...Array(6)].map((_, i) => (
              <div key={i} className="w-2.5 h-2 bg-stone-200 rounded-sm opacity-80" />
            ))}
          </div>
        </div>
      );

    case 'pencil':
      // Variable height based on size_value
      const heightPx = 60 + item.size_value * 22;
      return (
        <div className="flex flex-col items-center drop-shadow-md" style={{ height: `${heightPx}px` }}>
          {/* Pencil Tip */}
          <div className="w-0 h-0 border-l-[10px] border-l-transparent border-r-[10px] border-r-transparent border-b-[20px] border-b-[#E5C185] relative">
            <div className="absolute -bottom-2 -left-[3px] w-0 h-0 border-l-[3px] border-l-transparent border-r-[3px] border-r-transparent border-b-[8px]" 
                 style={{ borderBottomColor: item.color || '#3B82F6' }} />
          </div>
          {/* Pencil Body */}
          <div className="w-5 flex-1 rounded-sm shadow-inner flex flex-col items-center justify-center relative"
               style={{ backgroundColor: item.color || '#3B82F6' }}>
            <div className="w-1 h-full bg-white/20 absolute left-1" />
            <span className="text-[10px] text-white/90 font-bold rotate-90 whitespace-nowrap">{item.size_value * 3}cm</span>
          </div>
          {/* Metal Ferrule + Eraser */}
          <div className="w-5 h-4 bg-slate-300 border-y border-slate-400" />
          <div className="w-5 h-4 bg-rose-400 rounded-b-md" />
        </div>
      );

    case 'shape_tri':
      return (
        <svg width="90" height="90" viewBox="0 0 90 90" className="drop-shadow-md">
          <polygon points="15,75 75,75 15,15" fill="#D7A15C" stroke="#8C581E" strokeWidth="2.5" />
          {/* Right angle marker */}
          <polyline points="15,63 27,63 27,75" fill="none" stroke="#EF4444" strokeWidth="2" />
        </svg>
      );

    case 'shape_sq':
      return (
        <svg width="85" height="85" viewBox="0 0 85 85" className="drop-shadow-md">
          <rect x="15" y="15" width="55" height="55" rx="3" fill="#E2A662" stroke="#8C581E" strokeWidth="2.5" />
          {/* 4 right angle markers */}
          <polyline points="15,25 25,25 25,15" fill="none" stroke="#EF4444" strokeWidth="1.5" />
          <polyline points="60,15 60,25 70,25" fill="none" stroke="#EF4444" strokeWidth="1.5" />
          <polyline points="15,60 25,60 25,70" fill="none" stroke="#EF4444" strokeWidth="1.5" />
          <polyline points="60,70 60,60 70,60" fill="none" stroke="#EF4444" strokeWidth="1.5" />
        </svg>
      );

    case 'shape_rect':
      return (
        <svg width="105" height="75" viewBox="0 0 105 75" className="drop-shadow-md">
          <rect x="10" y="15" width="85" height="45" rx="3" fill="#D2B48C" stroke="#8C581E" strokeWidth="2.5" />
          <polyline points="10,25 20,25 20,15" fill="none" stroke="#EF4444" strokeWidth="1.5" />
          <polyline points="85,15 85,25 95,25" fill="none" stroke="#EF4444" strokeWidth="1.5" />
        </svg>
      );

    case 'bead':
      return (
        <div className="w-16 h-16 rounded-full shadow-cozy flex items-center justify-center font-bold text-white text-lg border-2 border-white/60 relative"
             style={{ backgroundColor: item.color || '#EF4444' }}>
          <div className="w-4 h-4 rounded-full bg-black/30 absolute border border-white/40" />
          <span className="relative z-10 drop-shadow">{item.size_value}</span>
        </div>
      );

    case 'magnet_horseshoe':
      return (
        <svg width="90" height="90" viewBox="0 0 90 90" className="drop-shadow-md">
          <path d="M 20 50 A 25 25 0 0 1 70 50 L 70 70 L 55 70 L 55 50 A 10 10 0 0 0 35 50 L 35 70 L 20 70 Z" 
                fill="#DC2626" stroke="#991B1B" strokeWidth="2" />
          {/* Silver Tips */}
          <rect x="20" y="62" width="15" height="10" fill="#E2E8F0" stroke="#94A3B8" strokeWidth="1.5" />
          <rect x="55" y="62" width="15" height="10" fill="#3B82F6" stroke="#1D4ED8" strokeWidth="1.5" />
          <text x="27" y="70" fontSize="8" fill="#1E293B" fontWeight="bold">N</text>
          <text x="62" y="70" fontSize="8" fill="#FFFFFF" fontWeight="bold">S</text>
        </svg>
      );

    default:
      return (
        <div className="w-24 h-24 bg-amber-100 rounded-xl border-2 border-amber-600 shadow-cozy flex flex-col items-center justify-center p-2">
          <span className="text-sm font-bold text-stone-800">{item.name}</span>
        </div>
      );
  }
};
