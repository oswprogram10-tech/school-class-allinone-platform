// src/App.tsx
import React, { useState, useEffect, useRef, useCallback } from 'react';
import { STAGES_DATA } from './data/stages';
import { StageData, PlacedItemState, CatActionState, EvaluationResult, ContainerSlotData } from './types/game';
import { CanvasViewport } from './components/game/CanvasViewport';
import { TopHUD } from './components/hud/TopHUD';
import { ItemGraphic } from './components/items/ItemGraphic';
import { CatPawGimmick } from './components/game/CatPawGimmick';
import { HintModal } from './components/hud/HintModal';
import { ConceptCardModal } from './components/hud/ConceptCardModal';
import { StageSelectModal } from './components/hud/StageSelectModal';
import { TeacherCMS } from './components/editor/TeacherCMS';
import { TeacherDashboard } from './components/dashboard/TeacherDashboard';
import { StudentJoinModal } from './components/dashboard/StudentJoinModal';
import { sound } from './utils/audio';

export const App: React.FC = () => {
  // Navigation: Default to DASHBOARD as requested by the user
  const [viewMode, setViewMode] = useState<'DASHBOARD' | 'GAME'>('DASHBOARD');

  // Stages & Progress
  const [stages, setStages] = useState<StageData[]>(STAGES_DATA);
  const [currentStageIndex, setCurrentStageIndex] = useState<number>(0);
  const currentStage = stages[currentStageIndex];
  const [stageProgress, setStageProgress] = useState<Record<string, number>>({});

  // Item Placed State
  const [itemsState, setItemsState] = useState<Record<string, PlacedItemState>>({});
  const [zOrder, setZOrder] = useState<string[]>([]);
  const [draggingItemId, setDraggingItemId] = useState<string | null>(null);
  const [dragOffset, setDragOffset] = useState<{ x: number; y: number }>({ x: 0, y: 0 });

  // Visual effects
  const [shakingSlotId, setShakingSlotId] = useState<string | null>(null);
  const [consecutiveErrors, setConsecutiveErrors] = useState<number>(0);

  // Gimmick: Cat Paw
  const [catState, setCatState] = useState<CatActionState>('IDLE');
  const lastInteractionRef = useRef<number>(Date.now());

  // Modals
  const [isHintOpen, setIsHintOpen] = useState(false);
  const [isStageSelectOpen, setIsStageSelectOpen] = useState(false);
  const [isTeacherCMSOpen, setIsTeacherCMSOpen] = useState(false);
  const [isJoinModalOpen, setIsJoinModalOpen] = useState(false);
  const [isMuted, setIsMuted] = useState(false);
  const [evaluation, setEvaluation] = useState<EvaluationResult | null>(null);

  // Student Join PIN Code
  const [joinCode, setJoinCode] = useState(() => {
    const p1 = Math.floor(100 + Math.random() * 900);
    const p2 = Math.floor(100 + Math.random() * 900);
    return `${p1} ${p2}`;
  });

  const handleRefreshCode = () => {
    const p1 = Math.floor(100 + Math.random() * 900);
    const p2 = Math.floor(100 + Math.random() * 900);
    setJoinCode(`${p1} ${p2}`);
  };

  // Ref to hold current getCoords function from CanvasViewport
  const getCoordsRef = useRef<((e: any) => { x: number; y: number }) | null>(null);

  // Calculate snapped target position inside a container
  const calculateSlotPosition = (container: ContainerSlotData, slotIndex: number): { x: number; y: number } => {
    const C = container.capacity;
    if (C <= 1) {
      return { x: container.pos[0], y: container.pos[1] + 15 };
    }
    const usableWidth = Math.max(80, container.width - 120);
    const spacing = Math.min(120, usableWidth / (C - 1));
    const startX = container.pos[0] - ((C - 1) * spacing) / 2;
    return {
      x: startX + slotIndex * spacing,
      y: container.pos[1] + 15,
    };
  };

  // Initialize stage items
  const resetCurrentStage = useCallback(
    (stage: StageData = currentStage) => {
      const initialStates: Record<string, PlacedItemState> = {};
      stage.items.forEach((item) => {
        initialStates[item.item_id] = {
          item_id: item.item_id,
          x: item.init_pos[0],
          y: item.init_pos[1],
          rotation: item.init_rotation || (-12 + Math.random() * 24),
          slot_id: null,
          is_snapped: false,
        };
      });
      setItemsState(initialStates);
      setZOrder(stage.items.map((i) => i.item_id));
      setDraggingItemId(null);
      setShakingSlotId(null);
      setConsecutiveErrors(0);
      setEvaluation(null);
      setCatState('IDLE');
      lastInteractionRef.current = Date.now();
    },
    [currentStage]
  );

  useEffect(() => {
    resetCurrentStage(currentStage);
  }, [currentStageIndex, resetCurrentStage]);

  // Touch / User interaction timestamp update
  const recordUserInteraction = () => {
    lastInteractionRef.current = Date.now();
  };

  // Idle Timer & Cat Paw Trigger
  useEffect(() => {
    if (viewMode !== 'GAME') return;

    const interval = setInterval(() => {
      const now = Date.now();
      const idleSeconds = (now - lastInteractionRef.current) / 1000;
      const triggerThreshold = currentStage.cat_gimmick_interval || 18;

      if (catState === 'IDLE' && idleSeconds >= triggerThreshold) {
        setCatState('WARNING');
        setTimeout(() => {
          setCatState('SWIPE_IN');
        }, 1200);
      }
    }, 1000);

    return () => clearInterval(interval);
  }, [catState, currentStage.cat_gimmick_interval, viewMode]);

  // Cat Paw Strike execution: disturbs an item
  const handleCatPawStrike = () => {
    const itemIds = Object.keys(itemsState);
    if (itemIds.length === 0) return;

    const unsortedIds = itemIds.filter((id) => !itemsState[id]?.is_snapped);
    const targetId =
      unsortedIds.length > 0
        ? unsortedIds[Math.floor(Math.random() * unsortedIds.length)]
        : itemIds[Math.floor(Math.random() * itemIds.length)];

    const targetItem = itemsState[targetId];

    if (targetItem) {
      sound.playReject();
      setItemsState((prev) => ({
        ...prev,
        [targetId]: {
          ...targetItem,
          x: Math.max(300, Math.min(1600, targetItem.x + (Math.random() * 160 - 80))),
          y: Math.max(220, Math.min(430, targetItem.y + (Math.random() * 80 - 40))),
          rotation: -15 + Math.random() * 30,
          slot_id: null,
          is_snapped: false,
        },
      }));
    }

    setCatState('SWIPE_OUT');
  };

  const handleCatDefended = () => {
    setCatState('SCARED_OFF');
    lastInteractionRef.current = Date.now();
  };

  // Play micro-interaction hint motion & sound
  const triggerHintFeedback = (itemData: any) => {
    switch (itemData.hint_motion) {
      case 'rigid_knock':
        sound.playSolidKnock();
        break;
      case 'liquid_slosh':
        sound.playLiquidSlosh();
        break;
      case 'gas_float':
        sound.playGasFloat();
        break;
      default:
        sound.playGrab();
    }
  };

  // Grab Item Handler
  const handleItemPointerDown = (
    e: React.MouseEvent | React.TouchEvent,
    itemId: string,
    getCoords: (e: any) => { x: number; y: number }
  ) => {
    e.stopPropagation();
    recordUserInteraction();

    const coords = getCoords(e);
    const itemState = itemsState[itemId];
    const itemData = currentStage.items.find((i) => i.item_id === itemId);
    if (!itemState || !itemData) return;

    setZOrder((prev) => [...prev.filter((id) => id !== itemId), itemId]);
    setDraggingItemId(itemId);
    setDragOffset({
      x: coords.x - itemState.x,
      y: coords.y - itemState.y,
    });

    setItemsState((prev) => ({
      ...prev,
      [itemId]: {
        ...prev[itemId],
        slot_id: null,
        is_snapped: false,
      },
    }));

    triggerHintFeedback(itemData);
  };

  // Move Dragging Item Handler
  const handleMove = useCallback(
    (coords: { x: number; y: number }) => {
      if (!draggingItemId) return;
      recordUserInteraction();

      setItemsState((prev) => {
        const current = prev[draggingItemId];
        if (!current) return prev;
        return {
          ...prev,
          [draggingItemId]: {
            ...current,
            x: coords.x - dragOffset.x,
            y: coords.y - dragOffset.y,
          },
        };
      });
    },
    [draggingItemId, dragOffset]
  );

  // Drop Item & Magnetic Snap Evaluation
  const handleDrop = useCallback(() => {
    if (!draggingItemId) return;
    recordUserInteraction();

    const droppedItemId = draggingItemId;
    setDraggingItemId(null);

    const droppedState = itemsState[droppedItemId];
    const itemData = currentStage.items.find((i) => i.item_id === droppedItemId);
    if (!droppedState || !itemData) return;

    let targetContainer: ContainerSlotData | null = null;
    let minCenterDistance = Infinity;

    for (const container of currentStage.containers) {
      const [cx, cy] = container.pos;
      const halfW = container.width / 2;
      const halfH = container.height / 2;
      const margin = 45;

      const inBounds =
        droppedState.x >= cx - halfW - margin &&
        droppedState.x <= cx + halfW + margin &&
        droppedState.y >= cy - halfH - margin &&
        droppedState.y <= cy + halfH + margin;

      if (inBounds) {
        const dist = Math.hypot(droppedState.x - cx, droppedState.y - cy);
        if (dist < minCenterDistance) {
          minCenterDistance = dist;
          targetContainer = container;
        }
      }
    }

    if (!targetContainer) {
      setItemsState((prev) => ({
        ...prev,
        [droppedItemId]: {
          ...droppedState,
          slot_id: null,
          is_snapped: false,
          x: Math.max(120, Math.min(1800, droppedState.x)),
          y: Math.max(160, Math.min(940, droppedState.y)),
        },
      }));
      return;
    }

    const itemsInSlot = Object.values(itemsState).filter(
      (s) => s.slot_id === targetContainer!.slot_id && s.item_id !== droppedItemId
    );

    const acceptsItem =
      targetContainer.accept_tags.includes(itemData.tag) ||
      (itemData.sub_tag && targetContainer.accept_tags.includes(itemData.sub_tag)) ||
      targetContainer.accept_tags.includes('*');

    const hasCapacity = itemsInSlot.length < targetContainer.capacity;

    if (acceptsItem && hasCapacity) {
      sound.playSnapSuccess();
      setConsecutiveErrors(0);

      const slotIndex = itemsInSlot.length;
      const { x: targetX, y: targetY } = calculateSlotPosition(targetContainer, slotIndex);

      setItemsState((prev) => {
        const nextState = {
          ...prev,
          [droppedItemId]: {
            ...droppedState,
            x: targetX,
            y: targetY,
            rotation: 0,
            slot_id: targetContainer!.slot_id,
            is_snapped: true,
          },
        };

        checkStageClear(nextState);
        return nextState;
      });
    } else {
      sound.playReject();
      setShakingSlotId(targetContainer.slot_id);
      setTimeout(() => setShakingSlotId(null), 350);

      const nextErrors = consecutiveErrors + 1;
      setConsecutiveErrors(nextErrors);

      const bounceX = Math.max(200, Math.min(1720, targetContainer.pos[0] + (Math.random() * 100 - 50)));
      const bounceY = 440 + Math.random() * 40;

      setItemsState((prev) => ({
        ...prev,
        [droppedItemId]: {
          ...droppedState,
          x: bounceX,
          y: bounceY,
          rotation: -15 + Math.random() * 30,
          slot_id: null,
          is_snapped: false,
        },
      }));

      if (nextErrors >= 3 && catState === 'IDLE') {
        setCatState('WARNING');
        setTimeout(() => {
          setCatState('SWIPE_IN');
        }, 800);
      }
    }
  }, [draggingItemId, itemsState, currentStage, consecutiveErrors, catState]);

  // Window-level dragging event listeners
  useEffect(() => {
    if (!draggingItemId) return;

    const handleWindowMouseMove = (e: MouseEvent) => {
      if (getCoordsRef.current) {
        handleMove(getCoordsRef.current(e));
      }
    };

    const handleWindowMouseUp = () => {
      handleDrop();
    };

    const handleWindowTouchMove = (e: TouchEvent) => {
      if (getCoordsRef.current) {
        handleMove(getCoordsRef.current(e));
      }
    };

    const handleWindowTouchEnd = () => {
      handleDrop();
    };

    window.addEventListener('mousemove', handleWindowMouseMove);
    window.addEventListener('mouseup', handleWindowMouseUp);
    window.addEventListener('touchmove', handleWindowTouchMove, { passive: false });
    window.addEventListener('touchend', handleWindowTouchEnd);

    return () => {
      window.removeEventListener('mousemove', handleWindowMouseMove);
      window.removeEventListener('mouseup', handleWindowMouseUp);
      window.removeEventListener('touchmove', handleWindowTouchMove);
      window.removeEventListener('touchend', handleWindowTouchEnd);
    };
  }, [draggingItemId, handleMove, handleDrop]);

  // Evaluate Stage Clear & Multi-Solution Rules
  const checkStageClear = (currentState: Record<string, PlacedItemState>) => {
    const requiredItems = currentStage.items.filter(item => currentStage.containers.some(slot =>
      slot.accept_tags.includes('*') || slot.accept_tags.includes(item.tag) ||
      !!(item.sub_tag && slot.accept_tags.includes(item.sub_tag))));
    const allSnapped = requiredItems.length > 0 && requiredItems.every(item => currentState[item.item_id]?.is_snapped);
    if (!allSnapped) return;

    let stars = 1;
    let ruleType: 'PRIMARY' | 'HIDDEN' = 'PRIMARY';
    let title = currentStage.primary_rule.rule_name;
    let message = currentStage.primary_rule.clear_message;
    let summary = currentStage.primary_rule.concept_summary;

    if (currentStage.hidden_rule) {
      const isHiddenEligible = currentStage.stage_id === 'SCI_1_1' || currentStage.stage_id === 'MATH_3_1';
      if (Math.random() > 0.4 || isHiddenEligible) {
        stars = 2;
        ruleType = 'HIDDEN';
        title = currentStage.hidden_rule.rule_name;
        message = currentStage.hidden_rule.clear_message;
        summary = currentStage.hidden_rule.concept_summary;
      }
    }

    setStageProgress((prev) => ({
      ...prev,
      [currentStage.stage_id]: Math.max(prev[currentStage.stage_id] || 0, stars),
    }));

    setEvaluation({
      isCleared: true,
      ruleType,
      starsEarned: stars,
      feedbackTitle: title,
      feedbackMessage: message,
      conceptSummary: summary,
    });
  };

  // Navigation
  const handleSelectStageAndPlay = (stageIndex: number) => {
    setCurrentStageIndex(stageIndex);
    setViewMode('GAME');
  };

  const handleNextStage = () => {
    setEvaluation(null);
    if (currentStageIndex < stages.length - 1) {
      setCurrentStageIndex(currentStageIndex + 1);
    } else {
      setIsStageSelectOpen(true);
    }
  };

  const handleSelectStageById = (stageId: string) => {
    const idx = stages.findIndex((s) => s.stage_id === stageId);
    if (idx !== -1) {
      setCurrentStageIndex(idx);
    }
  };

  const handleLoadCustomStage = (customStage: StageData) => {
    setStages((prev) => [customStage, ...prev]);
    setCurrentStageIndex(0);
    setViewMode('GAME');
  };

  const toggleMute = () => {
    const muted = sound.toggleMute();
    setIsMuted(muted);
  };

  // 1. If currently in DASHBOARD mode:
  if (viewMode === 'DASHBOARD') {
    return (
      <>
        <TeacherDashboard
          stages={stages}
          onSelectStageAndPlay={handleSelectStageAndPlay}
          onOpenTeacherBuilder={() => setIsTeacherCMSOpen(true)}
          isMuted={isMuted}
          onToggleMute={toggleMute}
        />

        <TeacherCMS
          isOpen={isTeacherCMSOpen}
          onClose={() => setIsTeacherCMSOpen(false)}
          onLoadCustomStage={handleLoadCustomStage}
        />
      </>
    );
  }

  // 2. If currently in GAME mode:
  return (
    <CanvasViewport>
      {(_scale, getCoords) => {
        getCoordsRef.current = getCoords;

        return (
          <div className="w-full h-full flex flex-col relative select-none">
            {/* 1. Top HUD */}
            <TopHUD
              currentStage={currentStage}
              starsEarned={stageProgress[currentStage.stage_id] || 0}
              isMuted={isMuted}
              onOpenHint={() => setIsHintOpen(true)}
              onResetItems={() => resetCurrentStage()}
              onToggleMute={toggleMute}
              onOpenStageSelect={() => setIsStageSelectOpen(true)}
              onOpenTeacherBuilder={() => setIsTeacherCMSOpen(true)}
              onBackToDashboard={() => setViewMode('DASHBOARD')}
              onOpenStudentJoin={() => setIsJoinModalOpen(true)}
            />

            {/* 2. Central Workspace Background (Upper 40%) */}
            <div className="h-[460px] w-full relative px-12 border-b-2 border-[#D8CEBA]/70 bg-gradient-to-b from-[#FFFDF8] to-[#F3EDE2]">
              <div className="absolute inset-6 rounded-3xl border-2 border-dashed border-[#D8CEBA]/60 pointer-events-none flex items-center justify-center">
                <span className="text-xs font-black text-stone-300 tracking-widest uppercase">
                  임시 정돈 및 관찰 작업대 (마음껏 내려놓고 생각해보세요)
                </span>
              </div>
            </div>

            {/* 3. Lower Drawers Shelf Background (Lower 60%) */}
            <div className="flex-1 w-full bg-[#E5DBC5] relative" />

            {/* 4. Absolute Container Drawers Layer */}
            <div className="absolute inset-0 pointer-events-none z-10">
              {currentStage.containers.map((container) => {
                const isShaking = shakingSlotId === container.slot_id;
                const itemsInSlot = Object.values(itemsState).filter((s) => s.slot_id === container.slot_id);

                return (
                  <div
                    key={container.slot_id}
                    className={`absolute rounded-3xl border-4 transition-transform duration-200 flex flex-col items-center justify-between p-5 shadow-2xl overflow-hidden ${
                      isShaking
                        ? 'animate-shake border-red-500 bg-red-50/90'
                        : 'border-[#8B5A2B] bg-gradient-to-b from-[#EED9C4] to-[#DFCEB7]'
                    }`}
                    style={{
                      left: `${container.pos[0]}px`,
                      top: `${container.pos[1]}px`,
                      width: `${container.width}px`,
                      height: `${container.height}px`,
                      transform: 'translate(-50%, -50%)',
                    }}
                  >
                    <div className="w-full flex items-center justify-between border-b-2 border-[#8B5A2B]/20 pb-2">
                      <span className="font-black text-stone-900 text-lg tracking-tight">
                        {container.label}
                      </span>
                      <span className="text-xs font-black text-stone-800 bg-white/80 px-2.5 py-0.5 rounded-full border border-stone-300">
                        {itemsInSlot.length} / {container.capacity}
                      </span>
                    </div>

                    <div className="flex-1 w-full flex items-center justify-center gap-6">
                      {Array.from({ length: container.capacity }).map((_, i) => (
                        <div
                          key={i}
                          className={`w-20 h-20 rounded-2xl border-2 border-dashed flex items-center justify-center transition-all ${
                            i < itemsInSlot.length
                              ? 'border-transparent bg-amber-400/10'
                              : 'border-stone-400/60 bg-stone-200/40'
                          }`}
                        >
                          {i >= itemsInSlot.length && (
                            <span className="text-2xl text-stone-400 font-bold select-none">＋</span>
                          )}
                        </div>
                      ))}
                    </div>

                    {container.sub_label && (
                      <span className="text-[11px] font-bold text-stone-600 tracking-tight mt-1 truncate max-w-full">
                        {container.sub_label}
                      </span>
                    )}
                  </div>
                );
              })}
            </div>

            {/* 5. Interactive Items Layer */}
            <div className="absolute inset-0 pointer-events-none z-20">
              {zOrder.map((itemId) => {
                const itemState = itemsState[itemId];
                const itemData = currentStage.items.find((i) => i.item_id === itemId);
                if (!itemState || !itemData) return null;

                const isDragging = draggingItemId === itemId;
                const isGasFloating =
                  itemData.hint_motion === 'gas_float' && !itemState.is_snapped && !isDragging;

                return (
                  <div
                    key={itemId}
                    onMouseDown={(e) => handleItemPointerDown(e, itemId, getCoords)}
                    onTouchStart={(e) => handleItemPointerDown(e, itemId, getCoords)}
                    className={`absolute cursor-grab active:cursor-grabbing pointer-events-auto transition-transform duration-100 ease-out flex flex-col items-center justify-center ${
                      isDragging ? 'scale-115 drop-shadow-2xl z-50' : 'drop-shadow-md z-20'
                    } ${isGasFloating ? 'animate-float' : ''}`}
                    style={{
                      left: `${itemState.x}px`,
                      top: `${itemState.y}px`,
                      transform: `translate(-50%, -50%) rotate(${itemState.rotation}deg)`,
                      touchAction: 'none',
                    }}
                  >
                    <ItemGraphic item={itemData} isDragging={isDragging} />
                    <span className="text-xs font-black text-stone-800 bg-white/95 px-2.5 py-0.5 rounded-full mt-1.5 border border-stone-200 shadow-sm pointer-events-none whitespace-nowrap">
                      {itemData.name}
                    </span>
                  </div>
                );
              })}
            </div>

            {/* 6. Gimmick: Naughty Cat Paw */}
            <CatPawGimmick
              catState={catState}
              onPawStrike={handleCatPawStrike}
              onCatDefended={handleCatDefended}
              onAnimationEnd={() => setCatState('IDLE')}
            />

            {/* 7. Modals */}
            <HintModal isOpen={isHintOpen} stage={currentStage} onClose={() => setIsHintOpen(false)} />

            <StageSelectModal
              isOpen={isStageSelectOpen}
              stages={stages}
              currentStageId={currentStage.stage_id}
              stageProgress={stageProgress}
              onSelectStage={handleSelectStageById}
              onClose={() => setIsStageSelectOpen(false)}
            />

            <TeacherCMS
              isOpen={isTeacherCMSOpen}
              onClose={() => setIsTeacherCMSOpen(false)}
              onLoadCustomStage={handleLoadCustomStage}
            />

            <StudentJoinModal
              isOpen={isJoinModalOpen}
              onClose={() => setIsJoinModalOpen(false)}
              onStartGame={() => setIsJoinModalOpen(false)}
              joinCode={joinCode}
              onRefreshCode={handleRefreshCode}
            />

            {evaluation && (
              <ConceptCardModal
                isOpen={evaluation.isCleared}
                evaluation={evaluation}
                stage={currentStage}
                onNextStage={handleNextStage}
                onReplayStage={() => resetCurrentStage()}
              />
            )}
          </div>
        );
      }}
    </CanvasViewport>
  );
};
