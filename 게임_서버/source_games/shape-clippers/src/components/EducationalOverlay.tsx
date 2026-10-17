import React from 'react';
import { StageDefinition } from '../types/game';
import { formatAsFraction } from '../utils/geometry';
import {
  Grid,
  Compass,
  RotateCw,
  Lightbulb,
  Volume2,
  VolumeX,
  Sparkles,
  ArrowRight,
  RefreshCw,
  CheckCircle2,
  BookOpen,
} from 'lucide-react';
import { sounds } from '../utils/audio';

interface EducationalOverlayProps {
  stage: StageDefinition;
  showGrid: boolean;
  setShowGrid: (val: boolean | ((prev: boolean) => boolean)) => void;
  showProtractor: boolean;
  setShowProtractor: (val: boolean | ((prev: boolean) => boolean)) => void;
  snapAngle: number;
  setSnapAngle: (val: number) => void;
  showHint: boolean;
  setShowHint: (val: boolean | ((prev: boolean) => boolean)) => void;
  nemoniRatio: number;
  semoniRatio: number;
  iouAccuracy: number;
  isSuccess: boolean;
  onNextStage: () => void;
  onRestartStage: () => void;
  isMuted: boolean;
  setIsMuted: (val: boolean) => void;
}

export const EducationalOverlay: React.FC<EducationalOverlayProps> = ({
  stage,
  showGrid,
  setShowGrid,
  showProtractor,
  setShowProtractor,
  snapAngle,
  setSnapAngle,
  showHint,
  setShowHint,
  nemoniRatio,
  semoniRatio,
  iouAccuracy,
  isSuccess,
  onNextStage,
  onRestartStage,
  isMuted,
  setIsMuted,
}) => {
  const nemoniFraction = formatAsFraction(nemoniRatio);
  const accuracyPercent = Math.min(100, Math.round(iouAccuracy * 100));

  return (
    <>
      {/* Top Math HUD: Fraction & Real-time Area Gauge */}
      <div className="w-full max-w-[960px] bg-white rounded-2xl shadow-md border border-slate-200 px-6 py-3 flex flex-wrap items-center justify-between gap-4 select-none mb-2">
        {/* Left: Stage Title & Grade */}
        <div className="flex items-center gap-3">
          <span className="px-2.5 py-1 bg-indigo-100 text-indigo-700 rounded-lg font-black text-xs">
            {stage.grade}
          </span>
          <div>
            <h2 className="text-base font-black text-slate-800 leading-tight">
              {stage.title}
            </h2>
            <p className="text-xs text-slate-500 font-medium">
              {stage.concept}
            </p>
          </div>
        </div>

        {/* Center: Real-time Fraction & Area Gauge */}
        <div className="flex items-center gap-5 bg-slate-50 px-4 py-2 rounded-xl border border-slate-200">
          {/* Nemoni Fraction */}
          <div className="flex items-center gap-2">
            <span className="w-3.5 h-3.5 rounded-sm bg-red-500 inline-block shadow-sm" />
            <div className="text-left">
              <div className="text-[10px] font-bold text-slate-400">네모니 넓이 비율</div>
              <div className="text-xs font-black text-slate-800">
                <span className="text-red-500 text-sm font-black mr-1">{nemoniFraction.fractionText}</span>
                <span className="text-slate-400">({nemoniFraction.percentageText})</span>
              </div>
            </div>
          </div>

          <div className="w-px h-8 bg-slate-200" />

          {/* Goal Accuracy Bar */}
          <div className="flex flex-col gap-1 min-w-[140px]">
            <div className="flex justify-between text-[11px] font-black text-slate-600">
              <span>목표 일치율</span>
              <span className={accuracyPercent >= 88 ? 'text-emerald-600 font-black' : 'text-slate-700'}>
                {accuracyPercent}% / 88%
              </span>
            </div>
            <div className="w-full h-2.5 bg-slate-200 rounded-full overflow-hidden p-0.5">
              <div
                className={`h-full rounded-full transition-all duration-300 ${
                  accuracyPercent >= 88 ? 'bg-emerald-500' : 'bg-indigo-500'
                }`}
                style={{ width: `${accuracyPercent}%` }}
              />
            </div>
          </div>
        </div>

        {/* Right: Aux Tools Toggles */}
        <div className="flex items-center gap-1.5">
          {/* Grid Toggle */}
          <button
            onClick={() => {
              setShowGrid((p) => !p);
              sounds.playClickSound();
            }}
            className={`p-2 rounded-xl text-xs font-bold transition-all flex items-center gap-1 ${
              showGrid
                ? 'bg-indigo-500 text-white shadow-sm'
                : 'bg-slate-100 hover:bg-slate-200 text-slate-600'
            }`}
            title="모눈종이 눈금 보기"
          >
            <Grid className="w-4 h-4" />
            <span className="hidden sm:inline">모눈종이</span>
          </button>

          {/* Protractor Toggle */}
          <button
            onClick={() => {
              setShowProtractor((p) => !p);
              sounds.playClickSound();
            }}
            className={`p-2 rounded-xl text-xs font-bold transition-all flex items-center gap-1 ${
              showProtractor
                ? 'bg-indigo-500 text-white shadow-sm'
                : 'bg-slate-100 hover:bg-slate-200 text-slate-600'
            }`}
            title="각도기 가이드 표시"
          >
            <Compass className="w-4 h-4" />
            <span className="hidden sm:inline">각도기</span>
          </button>

          {/* Snap Angle Selector */}
          <button
            onClick={() => {
              const angles = [0, 15, 45, 90];
              const nextIdx = (angles.indexOf(snapAngle) + 1) % angles.length;
              setSnapAngle(angles[nextIdx]);
              sounds.playClickSound();
            }}
            className="px-2.5 py-2 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl text-xs font-black flex items-center gap-1"
            title="회전 각도 스냅 설정"
          >
            <RotateCw className="w-3.5 h-3.5" />
            <span>{snapAngle === 0 ? '자유' : `${snapAngle}° 스냅`}</span>
          </button>

          {/* Hint Toggle */}
          <button
            onClick={() => {
              setShowHint((p) => !p);
              sounds.playClickSound();
            }}
            className={`p-2 rounded-xl text-xs font-bold transition-all flex items-center gap-1 ${
              showHint
                ? 'bg-amber-400 text-slate-900 shadow-sm'
                : 'bg-slate-100 hover:bg-slate-200 text-slate-600'
            }`}
            title="단계별 힌트"
          >
            <Lightbulb className="w-4 h-4" />
            <span className="hidden sm:inline">힌트</span>
          </button>

          {/* Sound Toggle */}
          <button
            onClick={() => {
              const muted = sounds.toggleMute();
              setIsMuted(muted);
            }}
            className="p-2 bg-slate-100 hover:bg-slate-200 text-slate-600 rounded-xl text-xs transition-all"
            title={isMuted ? '음소거 해제' : '음소거'}
          >
            {isMuted ? <VolumeX className="w-4 h-4 text-rose-500" /> : <Volume2 className="w-4 h-4" />}
          </button>
        </div>
      </div>

      {/* Hint Alert Card */}
      {showHint && (
        <div className="w-full max-w-[960px] bg-amber-50 border-2 border-amber-300 rounded-xl p-3 mb-2 flex items-center gap-3 text-slate-800 text-xs font-bold animate-fadeIn">
          <Lightbulb className="w-5 h-5 text-amber-500 shrink-0" />
          <div className="flex-1">
            <span className="text-amber-800 font-black mr-2">[수학 탐구 힌트]</span>
            {stage.hint}
          </div>
        </div>
      )}

      {/* Stage Clear Modal with Learning Summary Card */}
      {isSuccess && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-3xl shadow-2xl border-4 border-emerald-400 max-w-md w-full p-6 text-center transform scale-100 animate-bounceOnce">
            {/* Celebration Badge */}
            <div className="w-16 h-16 mx-auto mb-3 bg-emerald-100 text-emerald-600 rounded-2xl flex items-center justify-center shadow-inner">
              <Sparkles className="w-9 h-9" />
            </div>

            <span className="px-3 py-1 bg-emerald-100 text-emerald-700 text-xs font-black rounded-full inline-block mb-1">
              {stage.worldName}
            </span>
            <h3 className="text-2xl font-black text-slate-900 mb-1">
              스테이지 클리어!
            </h3>
            <p className="text-sm font-bold text-emerald-600 mb-4 flex items-center justify-center gap-1">
              <CheckCircle2 className="w-4 h-4" /> 완벽하게 모양을 완성했어요!
            </p>

            {/* Learning Summary Card */}
            <div className="bg-indigo-50 border border-indigo-200 rounded-2xl p-4 text-left mb-6">
              <div className="flex items-center gap-1.5 text-indigo-700 text-xs font-black uppercase mb-1">
                <BookOpen className="w-4 h-4" />
                <span>오늘 배운 수학 개념</span>
              </div>
              <h4 className="text-base font-black text-slate-800 mb-1">
                {stage.summaryCard.title}
              </h4>
              <p className="text-xs text-slate-600 font-medium mb-3 leading-relaxed">
                {stage.summaryCard.description}
              </p>
              <div className="bg-white/80 rounded-xl p-2.5 border border-indigo-100 text-xs font-bold text-indigo-900">
                💡 <span className="font-black">수학 원리:</span> {stage.summaryCard.mathFact}
              </div>
            </div>

            {/* Action Buttons */}
            <div className="flex items-center gap-3">
              <button
                onClick={onRestartStage}
                className="flex-1 py-3 px-4 bg-slate-100 hover:bg-slate-200 text-slate-700 font-black rounded-xl text-sm flex items-center justify-center gap-1.5 transition-all"
              >
                <RefreshCw className="w-4 h-4" /> 다시 하기
              </button>
              <button
                onClick={onNextStage}
                className="flex-[2] py-3 px-4 bg-emerald-500 hover:bg-emerald-600 text-white font-black rounded-xl text-sm shadow-lg shadow-emerald-500/30 flex items-center justify-center gap-1.5 transition-all active:scale-95"
              >
                다음 스테이지로 <ArrowRight className="w-4 h-4" />
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
};
