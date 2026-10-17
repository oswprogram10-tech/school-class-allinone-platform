import { useState, useEffect, useCallback } from 'react';
import { STAGES } from './data/stages';
import { useGameSimulation } from './hooks/useGameSimulation';
import { GameCanvas } from './components/GameCanvas';
import { HUD } from './components/HUD';
import { WeeklyUpgradeModal } from './components/WeeklyUpgradeModal';
import { LearningReportModal } from './components/LearningReportModal';
import { StageSelectModal } from './components/StageSelectModal';
import { TeacherGuideModal } from './components/TeacherGuideModal';
import { HelpModal } from './components/HelpModal';
import type { StageData } from './types/game';
import { sounds } from './utils/audio';

export function App() {
  const [currentStageIndex, setCurrentStageIndex] = useState<number>(0);
  const [isStageSelectOpen, setIsStageSelectOpen] = useState<boolean>(false);
  const [isTeacherGuideOpen, setIsTeacherGuideOpen] = useState<boolean>(false);
  const [isHelpOpen, setIsHelpOpen] = useState<boolean>(false);
  const [isMuted, setIsMuted] = useState<boolean>(sounds.isMuted);

  const simulation = useGameSimulation(STAGES[currentStageIndex]);

  const handleSelectStage = useCallback((selectedStage: StageData) => {
    const idx = STAGES.findIndex(s => s.stage_id === selectedStage.stage_id);
    if (idx !== -1) {
      setCurrentStageIndex(idx);
    }
    simulation.loadStage(selectedStage);
  }, [simulation]);

  const handleRestartStage = useCallback(() => {
    simulation.loadStage(STAGES[currentStageIndex]);
  }, [simulation, currentStageIndex]);

  const handleNextStage = useCallback(() => {
    const nextIdx = currentStageIndex + 1;
    if (nextIdx < STAGES.length) {
      setCurrentStageIndex(nextIdx);
      simulation.loadStage(STAGES[nextIdx]);
      simulation.setReportModalOpen(false);
    }
  }, [currentStageIndex, simulation]);

  const handleToggleMute = useCallback(() => {
    sounds.isMuted = !sounds.isMuted;
    setIsMuted(sounds.isMuted);
  }, []);

  // Keyboard accessibility shortcuts for classroom use
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      // Don't trigger if modal is open
      if (
        simulation.upgradeModalOpen || 
        simulation.reportModalOpen || 
        isStageSelectOpen || 
        isTeacherGuideOpen || 
        isHelpOpen
      ) {
        if (e.key === 'Escape') {
          setIsStageSelectOpen(false);
          setIsTeacherGuideOpen(false);
          setIsHelpOpen(false);
        }
        return;
      }

      if (e.code === 'Space') {
        e.preventDefault();
        simulation.setGameSpeed(simulation.gameSpeed === 0 ? 1 : 0);
      } else if (e.key === '1') {
        simulation.setGameSpeed(1);
      } else if (e.key === '2') {
        simulation.setGameSpeed(2);
      } else if (e.key === '3') {
        simulation.setGameSpeed(3);
      } else if (e.key.toLowerCase() === 'r') {
        simulation.setActiveTool('road');
      } else if (e.key.toLowerCase() === 'e') {
        simulation.setActiveTool('eraser');
      } else if (e.key.toLowerCase() === 'h') {
        simulation.setShowHeatmap(!simulation.showHeatmap);
      } else if (e.key.toLowerCase() === 'm') {
        handleToggleMute();
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [simulation, isStageSelectOpen, isTeacherGuideOpen, isHelpOpen, handleToggleMute]);

  const hasNextStage = currentStageIndex + 1 < STAGES.length && STAGES[currentStageIndex + 1].stage_number > 0;

  return (
    <div className="relative w-screen h-screen overflow-hidden bg-emerald-50 select-none">
      {/* HUD Header & Toolbar */}
      <HUD
        stage={simulation.stage}
        score={simulation.score}
        gameSpeed={simulation.gameSpeed}
        elapsedSeconds={simulation.elapsedSeconds}
        pollutionLevel={simulation.pollutionLevel}
        activeTool={simulation.activeTool}
        resources={simulation.resources}
        showHeatmap={simulation.showHeatmap}
        onSetGameSpeed={simulation.setGameSpeed}
        onSelectTool={simulation.setActiveTool}
        onToggleHeatmap={() => simulation.setShowHeatmap(!simulation.showHeatmap)}
        onRestartStage={handleRestartStage}
        onOpenStageSelect={() => setIsStageSelectOpen(true)}
        onOpenTeacherGuide={() => setIsTeacherGuideOpen(true)}
        onOpenHelp={() => setIsHelpOpen(true)}
        isMuted={isMuted}
        onToggleMute={handleToggleMute}
      />

      {/* Main Interactive Canvas */}
      <main className="w-full h-full pt-14 pb-16 flex items-center justify-center">
        <GameCanvas
          gridSize={simulation.gridSize}
          grid={simulation.grid}
          trafficLights={simulation.trafficLights}
          buildings={simulation.buildings}
          vehicles={simulation.vehicles}
          congestionMap={simulation.congestionMap}
          peakBottleneck={simulation.peakBottleneck}
          activeTool={simulation.activeTool}
          resources={simulation.resources}
          showHeatmap={simulation.showHeatmap}
          gameSpeed={simulation.gameSpeed}
          onModifyTile={simulation.handleModifyTile}
        />
      </main>

      {/* Weekly Upgrade Modal */}
      <WeeklyUpgradeModal
        isOpen={simulation.upgradeModalOpen}
        cards={simulation.upgradeChoices}
        onSelectCard={simulation.handleSelectUpgrade}
      />

      {/* Learning Review & End of Stage Report Modal */}
      <LearningReportModal
        isOpen={simulation.reportModalOpen}
        result={simulation.stageResult}
        stage={simulation.stage}
        onRetry={handleRestartStage}
        onNextStage={handleNextStage}
        hasNextStage={hasNextStage}
        onSelectStageList={() => {
          simulation.setReportModalOpen(false);
          setIsStageSelectOpen(true);
        }}
      />

      {/* Stage Selection Modal */}
      <StageSelectModal
        isOpen={isStageSelectOpen}
        currentStageId={simulation.stage.stage_id}
        onSelectStage={handleSelectStage}
        onClose={() => setIsStageSelectOpen(false)}
      />

      {/* Teacher's Curriculum Guide Modal */}
      <TeacherGuideModal
        isOpen={isTeacherGuideOpen}
        onClose={() => setIsTeacherGuideOpen(false)}
      />

      {/* How to Play Help Modal */}
      <HelpModal
        isOpen={isHelpOpen}
        onClose={() => setIsHelpOpen(false)}
      />
    </div>
  );
}

export default App;
