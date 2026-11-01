import React, { useState, useEffect } from 'react';
import { STAGES } from './data/stages';
import { StageDefinition } from './types/game';
import { GameCanvas } from './components/GameCanvas';
import { EducationalOverlay } from './components/EducationalOverlay';
import { SandboxSimulator } from './components/SandboxSimulator';
import { StageSelector } from './components/StageSelector';
import {
  Scissors,
  Layers,
  Sparkles,
  BookOpen,
  HelpCircle,
  Trophy,
  Gamepad2,
  CheckCircle,
} from 'lucide-react';
import { sounds } from './utils/audio';

export const App: React.FC = () => {
  // Navigation & Mode
  const [activeTab, setActiveTab] = useState<'adventure' | 'sandbox'>('adventure');
  const [currentStageIndex, setCurrentStageIndex] = useState<number>(0);
  const [restartGeneration, setRestartGeneration] = useState(0);
  const [isSelectorOpen, setIsSelectorOpen] = useState<boolean>(false);
  const [isControlsModalOpen, setIsControlsModalOpen] = useState<boolean>(false);

  // Aux state
  const [showGrid, setShowGrid] = useState<boolean>(true);
  const [showProtractor, setShowProtractor] = useState<boolean>(false);
  const [snapAngle, setSnapAngle] = useState<number>(15);
  const [showHint, setShowHint] = useState<boolean>(false);
  const [isMuted, setIsMuted] = useState<boolean>(false);

  // Active character
  const [activeCharId, setActiveCharId] = useState<'nemoni' | 'semoni'>('nemoni');

  // Real-time evaluation state
  const [areaData, setAreaData] = useState<{
    nemoniRatio: number;
    semoniRatio: number;
    iouAccuracy: number;
    isSuccess: boolean;
  }>({
    nemoniRatio: 1,
    semoniRatio: 1,
    iouAccuracy: 0,
    isSuccess: false,
  });

  // Completed stages
  const [completedStages, setCompletedStages] = useState<Set<string>>(() => {
    try {
      const saved = localStorage.getItem('shape_clippers_completed');
      return saved ? new Set(JSON.parse(saved)) : new Set();
    } catch {
      return new Set();
    }
  });

  const currentStage: StageDefinition = STAGES[currentStageIndex];

  // Stage Completion callback
  const handleStageComplete = () => {
    setCompletedStages((prev) => {
      const next = new Set(prev).add(currentStage.id);
      try {
        localStorage.setItem('shape_clippers_completed', JSON.stringify(Array.from(next)));
      } catch {}
      return next;
    });
  };

  // Next Stage
  const handleNextStage = () => {
    sounds.playClickSound();
    if (currentStageIndex < STAGES.length - 1) {
      setCurrentStageIndex((prev) => prev + 1);
    } else {
      // Finished all stages
      alert('축하합니다! 모든 4개 월드의 도형 퍼즐을 완벽히 마스터했습니다!');
      setIsSelectorOpen(true);
    }
  };

  // Restart Stage
  const handleRestartStage = () => {
    sounds.playClickSound();
    // Re-mount triggers by setting index again
    setRestartGeneration((value) => value + 1);
    setAreaData({
      nemoniRatio: 1,
      semoniRatio: 1,
      iouAccuracy: 0,
      isSuccess: false,
    });
  };

  return (
    <div className="w-screen h-screen flex flex-col bg-slate-100 overflow-hidden select-none">
      {/* Global Top Navigation Bar */}
      <header className="h-14 bg-white border-b border-slate-200 px-6 flex items-center justify-between shrink-0 shadow-sm z-20">
        {/* Left: Brand & Title */}
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 bg-gradient-to-tr from-red-500 to-amber-500 rounded-xl flex items-center justify-center text-white shadow-md">
            <Scissors className="w-5 h-5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-base font-black text-slate-800 tracking-tight">
                싹둑! 도형 공작소 <span className="text-indigo-600 font-extrabold text-xs">Shape Clippers</span>
              </h1>
              <span className="hidden sm:inline-block px-2 py-0.5 bg-indigo-50 text-indigo-700 text-[10px] font-black rounded-full border border-indigo-200">
                초등 3~6학년 도형과 측정
              </span>
            </div>
          </div>
        </div>

        {/* Center: Mode Switcher Tabs */}
        <div className="flex items-center bg-slate-100 p-1 rounded-xl border border-slate-200 gap-1">
          <button
            onClick={() => {
              setActiveTab('adventure');
              sounds.playClickSound();
            }}
            className={`px-3.5 py-1.5 rounded-lg text-xs font-black transition-all flex items-center gap-1.5 ${
              activeTab === 'adventure'
                ? 'bg-white text-indigo-600 shadow-sm'
                : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <BookOpen className="w-3.5 h-3.5" />
            <span>모험 모드 (단원 퍼즐)</span>
          </button>
          <button
            onClick={() => {
              setActiveTab('sandbox');
              sounds.playClickSound();
            }}
            className={`px-3.5 py-1.5 rounded-lg text-xs font-black transition-all flex items-center gap-1.5 ${
              activeTab === 'sandbox'
                ? 'bg-white text-indigo-600 shadow-sm'
                : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <Layers className="w-3.5 h-3.5" />
            <span>자유 실험실 (시뮬레이터)</span>
          </button>
        </div>

        {/* Right: Stage Selector & Controls Guide */}
        <div className="flex items-center gap-2">
          {activeTab === 'adventure' && (
            <button
              onClick={() => {
                setIsSelectorOpen(true);
                sounds.playClickSound();
              }}
              className="px-3 py-1.5 bg-indigo-50 hover:bg-indigo-100 text-indigo-700 border border-indigo-200 rounded-xl text-xs font-black flex items-center gap-1.5 transition-all"
            >
              <Trophy className="w-3.5 h-3.5 text-amber-500" />
              <span>
                스테이지: {currentStage.id} ({completedStages.size}/{STAGES.length})
              </span>
            </button>
          )}

          <button
            onClick={() => {
              setIsControlsModalOpen(true);
              sounds.playClickSound();
            }}
            className="p-2 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl text-xs font-bold transition-all flex items-center gap-1"
            title="조작법 및 키보드 단축키 안내"
          >
            <HelpCircle className="w-4 h-4" />
            <span className="hidden md:inline">조작법</span>
          </button>
        </div>
      </header>

      {/* Main View Area */}
      <main className="flex-1 flex flex-col items-center justify-center p-3 overflow-y-auto">
        {activeTab === 'adventure' ? (
          <div className="w-full max-w-[960px] flex flex-col items-center">
            {/* Top Math HUD */}
            <EducationalOverlay
              stage={currentStage}
              showGrid={showGrid}
              setShowGrid={setShowGrid}
              showProtractor={showProtractor}
              setShowProtractor={setShowProtractor}
              snapAngle={snapAngle}
              setSnapAngle={setSnapAngle}
              showHint={showHint}
              setShowHint={setShowHint}
              nemoniRatio={areaData.nemoniRatio}
              semoniRatio={areaData.semoniRatio}
              iouAccuracy={areaData.iouAccuracy}
              isSuccess={areaData.isSuccess}
              onNextStage={handleNextStage}
              onRestartStage={handleRestartStage}
              isMuted={isMuted}
              setIsMuted={setIsMuted}
            />

            {/* Canvas Playfield */}
            <GameCanvas key={`${currentStage.id}:${restartGeneration}`}
              stage={currentStage}
              showGrid={showGrid}
              showProtractor={showProtractor}
              snapAngle={snapAngle}
              onStageComplete={handleStageComplete}
              onAreaUpdate={setAreaData}
              activeCharId={activeCharId}
              setActiveCharId={setActiveCharId}
            />
          </div>
        ) : (
          <SandboxSimulator />
        )}
      </main>

      {/* Stage Selector Modal */}
      <StageSelector
        currentStageId={currentStage.id}
        onSelectStage={(stg) => {
          const idx = STAGES.findIndex((s) => s.id === stg.id);
          if (idx !== -1) {
            setCurrentStageIndex(idx);
            setAreaData({
              nemoniRatio: 1,
              semoniRatio: 1,
              iouAccuracy: 0,
              isSuccess: false,
            });
          }
        }}
        completedStages={completedStages}
        isOpen={isSelectorOpen}
        onClose={() => setIsSelectorOpen(false)}
      />

      {/* Controls Guide Modal */}
      {isControlsModalOpen && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-3xl shadow-2xl border-4 border-indigo-200 max-w-lg w-full p-6 animate-fadeIn">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3 mb-4">
              <div className="flex items-center gap-2">
                <Gamepad2 className="w-6 h-6 text-indigo-600" />
                <h3 className="text-lg font-black text-slate-800">
                  〈싹둑! 도형 공작소〉 조작법 안내
                </h3>
              </div>
              <button
                onClick={() => setIsControlsModalOpen(false)}
                className="w-7 h-7 rounded-full bg-slate-100 hover:bg-slate-200 text-slate-600 flex items-center justify-center font-bold text-xs"
              >
                ✕
              </button>
            </div>

            <div className="space-y-4 text-xs">
              {/* 1-Player vs 2-Player */}
              <div className="bg-indigo-50 border border-indigo-200 rounded-2xl p-3.5">
                <div className="font-black text-indigo-800 text-sm mb-1">
                  1인 학습 모드 / 2인 협동 모드
                </div>
                <p className="text-slate-600 leading-relaxed">
                  • <b>1인 모드:</b> <kbd className="bg-white px-1.5 py-0.5 rounded border border-indigo-200 font-bold">Tab</kbd> 키 또는 화면 상단 우측 버튼으로 <b>네모니와 세모니를 번갈아 조작</b>합니다. 조작하지 않는 캐릭터는 단단히 고정되어 혼자서도 쉽게 겹쳐 자를 수 있습니다.<br />
                  • <b>터치 / 마우스:</b> 캐릭터를 직접 터치하거나 드래그하여 이동할 수 있습니다.
                </p>
              </div>

              {/* Key bindings table */}
              <div className="grid grid-cols-2 gap-2 text-slate-700">
                <div className="bg-slate-50 p-2.5 rounded-xl border border-slate-200">
                  <div className="font-black text-slate-900 mb-1">🎮 이동 (Move)</div>
                  <div><kbd className="bg-white px-1 rounded border">W</kbd><kbd className="bg-white px-1 rounded border">A</kbd><kbd className="bg-white px-1 rounded border">S</kbd><kbd className="bg-white px-1 rounded border">D</kbd> 또는 <kbd className="bg-white px-1 rounded border">방향키</kbd></div>
                </div>

                <div className="bg-slate-50 p-2.5 rounded-xl border border-slate-200">
                  <div className="font-black text-slate-900 mb-1">🔄 회전 (Rotate)</div>
                  <div><kbd className="bg-white px-1 rounded border">Q</kbd> (좌회전) / <kbd className="bg-white px-1 rounded border">E</kbd> (우회전)</div>
                </div>

                <div className="bg-slate-50 p-2.5 rounded-xl border border-slate-200">
                  <div className="font-black text-slate-900 mb-1">✂️ 싹둑! 자르기</div>
                  <div><kbd className="bg-white px-1.5 py-0.5 rounded border">스페이스바</kbd> 또는 <kbd className="bg-white px-1 rounded border">F</kbd></div>
                </div>

                <div className="bg-slate-50 p-2.5 rounded-xl border border-slate-200">
                  <div className="font-black text-slate-900 mb-1">↺ 원래대로 복원</div>
                  <div><kbd className="bg-white px-1 rounded border">R</kbd> (초기화) / <kbd className="bg-white px-1 rounded border">Ctrl+Z</kbd> (한 단계 취소)</div>
                </div>
              </div>

              {/* Educational math tools */}
              <div className="bg-amber-50 border border-amber-200 rounded-2xl p-3">
                <div className="font-black text-amber-800 mb-1">📐 수학 보조 도구</div>
                <p className="text-slate-600">
                  • <b>모눈종이:</b> 켜면 칸 수를 세어 분수와 넓이를 직관적으로 어림할 수 있습니다.<br />
                  • <b>각도기:</b> 회전할 때 30°, 45°, 60°, 90° 눈금이 표시됩니다.<br />
                  • <b>각도 스냅:</b> 15° 또는 45° 단위로 회전 각도를 정확히 맞출 수 있습니다.
                </p>
              </div>
            </div>

            <button
              onClick={() => setIsControlsModalOpen(false)}
              className="mt-5 w-full py-2.5 bg-indigo-600 hover:bg-indigo-700 text-white font-black rounded-xl text-xs transition-all"
            >
              확인하고 게임 시작하기
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
