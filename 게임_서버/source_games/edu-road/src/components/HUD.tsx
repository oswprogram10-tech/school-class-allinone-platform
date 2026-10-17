import React from 'react';
import { 
  Play, 
  Pause, 
  FastForward, 
  Volume2, 
  VolumeX, 
  HelpCircle, 
  BookOpen, 
  RotateCcw, 
  Flame, 
  Map, 
  Leaf
} from 'lucide-react';
import type { StageData, ToolType } from '../types/game';

interface HUDProps {
  stage: StageData;
  score: number;
  gameSpeed: number;
  elapsedSeconds: number;
  pollutionLevel: number;
  activeTool: ToolType;
  resources: {
    road_tiles: number;
    bridges: number;
    tunnels: number;
    roundabouts: number;
    traffic_lights: number;
    bus_lanes: number;
  };
  showHeatmap: boolean;
  onSetGameSpeed: (speed: number) => void;
  onSelectTool: (tool: ToolType) => void;
  onToggleHeatmap: () => void;
  onRestartStage: () => void;
  onOpenStageSelect: () => void;
  onOpenTeacherGuide: () => void;
  onOpenHelp: () => void;
  isMuted: boolean;
  onToggleMute: () => void;
}

export const HUD: React.FC<HUDProps> = ({
  stage,
  score,
  gameSpeed,
  elapsedSeconds,
  pollutionLevel,
  activeTool,
  resources,
  showHeatmap,
  onSetGameSpeed,
  onSelectTool,
  onToggleHeatmap,
  onRestartStage,
  onOpenStageSelect,
  onOpenTeacherGuide,
  onOpenHelp,
  isMuted,
  onToggleMute,
}) => {
  // Compute Day and Week
  // 1 week = 60s, 1 day = ~8.57s
  const dayIndex = Math.floor((elapsedSeconds % 60) / (60 / 7));
  const weekNumber = Math.floor(elapsedSeconds / 60) + 1;
  const daysOfWeek = ['월', '화', '수', '목', '금', '토', '일'];
  const currentDayName = daysOfWeek[Math.min(dayIndex, 6)];

  // Next weekly upgrade progress (0% ~ 100%)
  const weekProgressPercent = Math.min(100, Math.floor(((elapsedSeconds % 60) / 60) * 100));

  const targetScore = stage.clear_condition.target_score;
  const progressRatio = Math.min(1, score / targetScore);

  return (
    <>
      {/* Top Header Bar */}
      <header className="fixed top-0 left-0 right-0 z-30 bg-white/95 backdrop-blur-md shadow-sm border-b border-slate-200 px-4 py-2 flex items-center justify-between select-none">
        {/* Left: Stage Title & Grade Badge */}
        <div className="flex items-center gap-3">
          <button 
            onClick={onOpenStageSelect}
            className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-emerald-50 hover:bg-emerald-100 text-emerald-800 font-bold text-sm border border-emerald-200 transition-all cursor-pointer"
            title="스테이지 목록 보기"
          >
            <Map className="w-4 h-4 text-emerald-600" />
            <span>스테이지</span>
          </button>

          <div>
            <div className="flex items-center gap-2">
              <span className="px-2 py-0.5 rounded text-xs font-semibold bg-blue-100 text-blue-700">
                {stage.grade_tag}
              </span>
              <h1 className="text-base font-extrabold text-slate-800 tracking-tight">
                {stage.title}
              </h1>
            </div>
            <p className="text-xs text-slate-500 hidden sm:block truncate max-w-xs">
              {stage.curriculum_topic}
            </p>
          </div>
        </div>

        {/* Center: Delivery Goal & Calendar */}
        <div className="flex items-center gap-6">
          {/* Goal Progress */}
          <div className="flex flex-col items-center">
            <div className="flex items-center gap-1.5 text-xs font-bold text-slate-600 mb-0.5">
              <span>🎯 목표 수송:</span>
              <span className="text-emerald-600 font-extrabold text-sm">{score}</span>
              <span className="text-slate-400">/ {targetScore}</span>
            </div>
            <div className="w-32 sm:w-44 h-2.5 bg-slate-100 rounded-full overflow-hidden border border-slate-200">
              <div 
                className="h-full bg-emerald-500 transition-all duration-300 rounded-full"
                style={{ width: `${progressRatio * 100}%` }}
              />
            </div>
          </div>

          {/* Calendar & Weekly Upgrade Clock */}
          <div className="hidden md:flex items-center gap-2 bg-slate-100 px-3 py-1 rounded-xl border border-slate-200 text-xs">
            <span className="font-bold text-slate-700">
              📅 {weekNumber}주차 ({currentDayName}요일)
            </span>
            <div className="w-12 h-1.5 bg-slate-300 rounded-full overflow-hidden" title="주간 인프라 지원까지 진행도">
              <div 
                className="h-full bg-amber-500 transition-all"
                style={{ width: `${weekProgressPercent}%` }}
              />
            </div>
          </div>

          {/* Eco / Pollution Gauge (Stage 4) */}
          {stage.has_pollution_meter && (
            <div className="flex flex-col items-center">
              <div className="flex items-center gap-1 text-xs font-bold text-slate-700">
                <Leaf className="w-3.5 h-3.5 text-emerald-600" />
                <span>대기 오염도:</span>
                <span className={`font-extrabold ${pollutionLevel > 70 ? 'text-red-600' : 'text-slate-700'}`}>
                  {Math.round(pollutionLevel)}%
                </span>
              </div>
              <div className="w-24 h-2.5 bg-slate-200 rounded-full overflow-hidden border border-slate-300">
                <div 
                  className={`h-full transition-all duration-300 rounded-full ${
                    pollutionLevel > 70 ? 'bg-red-500 animate-pulse' : pollutionLevel > 40 ? 'bg-amber-500' : 'bg-emerald-500'
                  }`}
                  style={{ width: `${pollutionLevel}%` }}
                />
              </div>
            </div>
          )}
        </div>

        {/* Right: Speed Controls & Classroom Utilities */}
        <div className="flex items-center gap-2">
          {/* Elementary-friendly Speed Controls */}
          <div className="flex items-center bg-slate-100 p-1 rounded-xl border border-slate-200 shadow-inner">
            <button
              onClick={() => onSetGameSpeed(0)}
              className={`flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-bold transition-all cursor-pointer ${
                gameSpeed === 0 
                  ? 'bg-amber-500 text-white shadow-sm ring-2 ring-amber-300' 
                  : 'text-slate-600 hover:bg-slate-200'
              }`}
              title="시간을 멈추고 안전하게 도로를 수정합니다"
            >
              <Pause className="w-3.5 h-3.5" />
              <span className="hidden lg:inline">⏸ 멈춰서 생각하기</span>
              <span className="lg:hidden">멈춤</span>
            </button>

            <button
              onClick={() => onSetGameSpeed(1)}
              className={`px-2.5 py-1 rounded-lg text-xs font-bold transition-all cursor-pointer ${
                gameSpeed === 1 
                  ? 'bg-emerald-600 text-white shadow-sm' 
                  : 'text-slate-600 hover:bg-slate-200'
              }`}
              title="보통 속도"
            >
              <Play className="w-3.5 h-3.5 inline mr-0.5" />
              <span>1x</span>
            </button>

            <button
              onClick={() => onSetGameSpeed(2)}
              className={`px-2.5 py-1 rounded-lg text-xs font-bold transition-all cursor-pointer ${
                gameSpeed === 2 
                  ? 'bg-blue-600 text-white shadow-sm' 
                  : 'text-slate-600 hover:bg-slate-200'
              }`}
              title="빠른 속도"
            >
              <FastForward className="w-3.5 h-3.5 inline mr-0.5" />
              <span>2x</span>
            </button>

            <button
              onClick={() => onSetGameSpeed(3)}
              className={`px-2.5 py-1 rounded-lg text-xs font-bold transition-all cursor-pointer ${
                gameSpeed === 3 
                  ? 'bg-purple-600 text-white shadow-sm' 
                  : 'text-slate-600 hover:bg-slate-200'
              }`}
              title="초고속"
            >
              <span>3x</span>
            </button>
          </div>

          {/* Restart Stage Button */}
          <button
            onClick={onRestartStage}
            className="p-2 rounded-xl text-slate-500 hover:text-slate-800 hover:bg-slate-100 transition-all cursor-pointer"
            title="스테이지 다시 시작"
          >
            <RotateCcw className="w-4 h-4" />
          </button>

          {/* Sound Toggle */}
          <button
            onClick={onToggleMute}
            className="p-2 rounded-xl text-slate-500 hover:text-slate-800 hover:bg-slate-100 transition-all cursor-pointer"
            title={isMuted ? '음소거 해제' : '음소거'}
          >
            {isMuted ? <VolumeX className="w-4 h-4 text-red-500" /> : <Volume2 className="w-4 h-4" />}
          </button>

          {/* Teacher's Curriculum Guide */}
          <button
            onClick={onOpenTeacherGuide}
            className="flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-indigo-50 hover:bg-indigo-100 text-indigo-700 font-bold text-xs border border-indigo-200 transition-all cursor-pointer"
            title="교육과정 연계 수업 지도안"
          >
            <BookOpen className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">교사 지도안</span>
          </button>

          {/* Help Button */}
          <button
            onClick={onOpenHelp}
            className="p-2 rounded-xl text-slate-500 hover:text-slate-800 hover:bg-slate-100 transition-all cursor-pointer"
            title="게임 도움말"
          >
            <HelpCircle className="w-4 h-4" />
          </button>
        </div>
      </header>

      {/* Bottom Floating Toolbar */}
      <footer className="fixed bottom-4 left-1/2 -translate-x-1/2 z-30 bg-white/95 backdrop-blur-md px-3 py-2 rounded-2xl shadow-xl border border-slate-200 flex items-center gap-2 select-none">
        {/* Tool: Road */}
        <button
          onClick={() => onSelectTool('road')}
          className={`flex items-center gap-1.5 px-3 py-2 rounded-xl text-xs font-extrabold transition-all cursor-pointer ${
            activeTool === 'road'
              ? 'bg-slate-800 text-white shadow-md scale-105'
              : 'bg-slate-100 hover:bg-slate-200 text-slate-700'
          }`}
          title="기본 도로 그리기 (물/산 위 드래그 시 다리/터널 자동 건설)"
        >
          <span className="text-base">🛣️</span>
          <span>도로</span>
          <span className={`px-1.5 py-0.5 rounded-full text-[10px] font-black ${
            resources.road_tiles <= 5 ? 'bg-red-500 text-white animate-bounce' : 'bg-slate-200 text-slate-800'
          }`}>
            {resources.road_tiles}
          </span>
        </button>

        {/* Tool: Eraser */}
        <button
          onClick={() => onSelectTool('eraser')}
          className={`flex items-center gap-1.5 px-3 py-2 rounded-xl text-xs font-extrabold transition-all cursor-pointer ${
            activeTool === 'eraser'
              ? 'bg-red-500 text-white shadow-md scale-105'
              : 'bg-slate-100 hover:bg-red-50 hover:text-red-700 text-slate-700'
          }`}
          title="도로 지우기 (마우스 우클릭으로도 즉시 철거 & 타일 회수 가능)"
        >
          <span className="text-base">❌</span>
          <span>지우개</span>
        </button>

        <div className="h-6 w-px bg-slate-200" />

        {/* Special Infrastructure Tools */}
        {/* Roundabout */}
        <button
          onClick={() => onSelectTool('roundabout')}
          className={`flex items-center gap-1.5 px-3 py-2 rounded-xl text-xs font-extrabold transition-all cursor-pointer ${
            activeTool === 'roundabout'
              ? 'bg-amber-500 text-white shadow-md scale-105'
              : resources.roundabouts > 0
                ? 'bg-slate-100 hover:bg-amber-50 text-slate-700'
                : 'opacity-40 cursor-not-allowed bg-slate-50 text-slate-400'
          }`}
          disabled={resources.roundabouts <= 0 && activeTool !== 'roundabout'}
          title="회전교차로 (신호등 없이 차량이 원활히 회전 합류)"
        >
          <span className="text-base">🔄</span>
          <span className="hidden sm:inline">회전교차로</span>
          <span className="px-1.5 py-0.5 rounded-full text-[10px] bg-slate-200 text-slate-800 font-black">
            {resources.roundabouts}
          </span>
        </button>

        {/* Traffic Light */}
        <button
          onClick={() => onSelectTool('traffic_light')}
          className={`flex items-center gap-1.5 px-3 py-2 rounded-xl text-xs font-extrabold transition-all cursor-pointer ${
            activeTool === 'traffic_light'
              ? 'bg-emerald-600 text-white shadow-md scale-105'
              : resources.traffic_lights > 0
                ? 'bg-slate-100 hover:bg-emerald-50 text-slate-700'
                : 'opacity-40 cursor-not-allowed bg-slate-50 text-slate-400'
          }`}
          disabled={resources.traffic_lights <= 0 && activeTool !== 'traffic_light'}
          title="스마트 신호등 (사거리 충돌 방지 및 순차 통행 제어)"
        >
          <span className="text-base">🚥</span>
          <span className="hidden sm:inline">신호등</span>
          <span className="px-1.5 py-0.5 rounded-full text-[10px] bg-slate-200 text-slate-800 font-black">
            {resources.traffic_lights}
          </span>
        </button>

        {/* Bridge */}
        <button
          onClick={() => onSelectTool('bridge')}
          className={`flex items-center gap-1.5 px-3 py-2 rounded-xl text-xs font-extrabold transition-all cursor-pointer ${
            activeTool === 'bridge'
              ? 'bg-blue-600 text-white shadow-md scale-105'
              : resources.bridges > 0
                ? 'bg-slate-100 hover:bg-blue-50 text-slate-700'
                : 'opacity-40 cursor-not-allowed bg-slate-50 text-slate-400'
          }`}
          disabled={resources.bridges <= 0 && activeTool !== 'bridge'}
          title="하천 대교 (강을 직선으로 건너는 다리)"
        >
          <span className="text-base">🌉</span>
          <span className="hidden sm:inline">다리</span>
          <span className="px-1.5 py-0.5 rounded-full text-[10px] bg-slate-200 text-slate-800 font-black">
            {resources.bridges}
          </span>
        </button>

        {/* Tunnel */}
        <button
          onClick={() => onSelectTool('tunnel')}
          className={`flex items-center gap-1.5 px-3 py-2 rounded-xl text-xs font-extrabold transition-all cursor-pointer ${
            activeTool === 'tunnel'
              ? 'bg-stone-700 text-white shadow-md scale-105'
              : resources.tunnels > 0
                ? 'bg-slate-100 hover:bg-stone-50 text-slate-700'
                : 'opacity-40 cursor-not-allowed bg-slate-50 text-slate-400'
          }`}
          disabled={resources.tunnels <= 0 && activeTool !== 'tunnel'}
          title="산악 터널 (산을 뚫어 최단거리 개통)"
        >
          <span className="text-base">🚇</span>
          <span className="hidden sm:inline">터널</span>
          <span className="px-1.5 py-0.5 rounded-full text-[10px] bg-slate-200 text-slate-800 font-black">
            {resources.tunnels}
          </span>
        </button>

        {/* Bus Lane */}
        <button
          onClick={() => onSelectTool('bus_lane')}
          className={`flex items-center gap-1.5 px-3 py-2 rounded-xl text-xs font-extrabold transition-all cursor-pointer ${
            activeTool === 'bus_lane'
              ? 'bg-teal-600 text-white shadow-md scale-105'
              : resources.bus_lanes > 0
                ? 'bg-slate-100 hover:bg-teal-50 text-slate-700'
                : 'opacity-40 cursor-not-allowed bg-slate-50 text-slate-400'
          }`}
          disabled={resources.bus_lanes <= 0 && activeTool !== 'bus_lane'}
          title="버스 전용차로 (대중교통 우선 통행 및 정체 해소)"
        >
          <span className="text-base">🚌</span>
          <span className="hidden sm:inline">버스차로</span>
          <span className="px-1.5 py-0.5 rounded-full text-[10px] bg-slate-200 text-slate-800 font-black">
            {resources.bus_lanes}
          </span>
        </button>

        <div className="h-6 w-px bg-slate-200" />

        {/* Congestion Heatmap Toggle */}
        <button
          onClick={onToggleHeatmap}
          className={`flex items-center gap-1 px-3 py-2 rounded-xl text-xs font-extrabold transition-all cursor-pointer ${
            showHeatmap
              ? 'bg-orange-500 text-white shadow-md ring-2 ring-orange-300'
              : 'bg-slate-100 hover:bg-orange-50 text-slate-700'
          }`}
          title="교통 혼잡도 히트맵 및 병목 지점 표시 ON/OFF"
        >
          <Flame className={`w-4 h-4 ${showHeatmap ? 'text-white' : 'text-orange-500'}`} />
          <span className="hidden md:inline">혼잡도</span>
        </button>
      </footer>
    </>
  );
};
