import React from 'react';
import type { BrushProperty, BrushSize, ToolMode } from '../types/game';
import { ALL_BRUSHES } from '../data/brushes';
import { soundEngine } from '../utils/audio';
import { Eraser, RotateCcw, Volume2, VolumeX, Music } from 'lucide-react';

interface PaletteBarProps {
  availableBrushes: BrushProperty[];
  activeBrush: BrushProperty;
  onSelectBrush: (brush: BrushProperty) => void;
  toolMode: ToolMode;
  onSetToolMode: (mode: ToolMode) => void;
  brushSize: BrushSize;
  onSetBrushSize: (size: BrushSize) => void;
  onResetCanvas: () => void;
  isMuted: boolean;
  onToggleMute: () => void;
  isBgmOn: boolean;
  onToggleBgm: () => void;
}

export const PaletteBar: React.FC<PaletteBarProps> = ({
  availableBrushes,
  activeBrush,
  onSelectBrush,
  toolMode,
  onSetToolMode,
  brushSize,
  onSetBrushSize,
  onResetCanvas,
  isMuted,
  onToggleMute,
  isBgmOn,
  onToggleBgm,
}) => {
  // Filter brushes that are featured in this stage
  const stageBrushes = ALL_BRUSHES.filter((b) => availableBrushes.includes(b.id));

  return (
    <div className="w-full max-w-[800px] mx-auto mt-3 p-3 lab-card bg-amber-50 border-3 border-slate-900 shadow-md">
      <div className="flex flex-wrap items-center justify-between gap-3">
        {/* Available Stage Brushes */}
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-jua text-sm text-slate-700 mr-1 flex items-center gap-1">
            🎨 팔레트:
          </span>
          {stageBrushes.map((brush) => {
            const isSelected = toolMode === 'brush' && activeBrush === brush.id;
            return (
              <button
                key={brush.id}
                onClick={() => {
                  soundEngine.playClick();
                  onSelectBrush(brush.id);
                  onSetToolMode('brush');
                }}
                className={`relative group flex items-center gap-1.5 px-3 py-1.5 rounded-xl border-2 transition-all lab-btn ${
                  isSelected
                    ? 'border-slate-900 ring-2 ring-slate-900 scale-105 shadow-md -translate-y-0.5'
                    : 'border-slate-400 bg-white hover:border-slate-700'
                }`}
                style={{
                  backgroundColor: isSelected ? brush.color : '#ffffff',
                  color: isSelected ? '#ffffff' : '#1e293b',
                  textShadow: isSelected ? '0 1px 2px rgba(0,0,0,0.6)' : 'none',
                }}
              >
                <span className="text-base">{brush.icon}</span>
                <span className="font-jua text-xs font-bold whitespace-nowrap">
                  {brush.name}
                </span>

                {/* Educational Tooltip on Hover */}
                <div className="absolute bottom-full left-1/2 -translate-x-1/2 mb-2 hidden group-hover:flex flex-col w-56 p-2.5 bg-slate-900 text-white text-xs rounded-xl shadow-xl z-50 pointer-events-none">
                  <div className="font-jua text-amber-300 text-sm mb-1">{brush.name} ({brush.subname})</div>
                  <div className="text-[11px] text-slate-300 mb-1">{brush.grade}</div>
                  <div className="text-[11px] text-slate-200">{brush.scienceTip}</div>
                  <div className="absolute top-full left-1/2 -translate-x-1/2 border-4 border-transparent border-t-slate-900" />
                </div>
              </button>
            );
          })}

          {/* Eraser / Sponge Tool */}
          <button
            onClick={() => {
              soundEngine.playClick();
              onSetToolMode(toolMode === 'eraser' ? 'brush' : 'eraser');
            }}
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-xl border-2 transition-all lab-btn ${
              toolMode === 'eraser'
                ? 'bg-amber-200 border-slate-900 ring-2 ring-slate-900 scale-105'
                : 'bg-white border-slate-400 hover:border-slate-700'
            }`}
          >
            <Eraser className="w-4 h-4 text-slate-700" />
            <span className="font-jua text-xs text-slate-800">지우개 스펀지</span>
          </button>
        </div>

        {/* Brush Size Selector & Sound Controls */}
        <div className="flex items-center gap-3">
          {/* Brush Sizes */}
          <div className="flex items-center bg-white rounded-xl border-2 border-slate-800 p-1 gap-1">
            {(['small', 'medium', 'large', 'splat'] as BrushSize[]).map((size) => {
              const labels = { small: '소', medium: '중', large: '대', splat: '팡팡' };
              const isCur = brushSize === size;
              return (
                <button
                  key={size}
                  onClick={() => {
                    soundEngine.playClick();
                    onSetBrushSize(size);
                  }}
                  className={`px-2 py-1 rounded-lg font-jua text-xs transition-all ${
                    isCur
                      ? 'bg-slate-900 text-white font-bold shadow-sm'
                      : 'text-slate-600 hover:bg-slate-100'
                  }`}
                >
                  {labels[size]}
                </button>
              );
            })}
          </div>

          {/* Canvas Clear Button */}
          <button
            onClick={() => {
              soundEngine.playClick();
              onResetCanvas();
            }}
            title="물감 깨끗이 닦아내기"
            className="p-1.5 bg-white border-2 border-slate-800 rounded-xl hover:bg-rose-50 lab-btn text-rose-600"
          >
            <RotateCcw className="w-4 h-4" />
          </button>

          {/* Sound Mute */}
          <button
            onClick={onToggleMute}
            title={isMuted ? '소리 켜기' : '소리 끄기'}
            className="p-1.5 bg-white border-2 border-slate-800 rounded-xl hover:bg-slate-100 lab-btn text-slate-700"
          >
            {isMuted ? <VolumeX className="w-4 h-4" /> : <Volume2 className="w-4 h-4" />}
          </button>

          {/* BGM Toggle */}
          <button
            onClick={onToggleBgm}
            title={isBgmOn ? '배경음악 끄기' : '배경음악 켜기'}
            className={`p-1.5 border-2 border-slate-800 rounded-xl lab-btn ${
              isBgmOn ? 'bg-indigo-100 text-indigo-700' : 'bg-white text-slate-400'
            }`}
          >
            <Music className="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  );
};
