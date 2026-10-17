import React, { useRef, useEffect, useState, useCallback } from 'react';
import { CharacterState, FlyingPiece, Point, StageDefinition } from '../types/game';
import {
  calculateCentroid,
  calculatePolygonArea,
  checkIntersection,
  clipPolygons,
  calculateIoU,
  transformPolygon,
  localToWorld,
  worldToLocal,
  createSquare,
  createCircle,
  createRoundedRect,
  formatAsFraction,
} from '../utils/geometry';
import { sounds } from '../utils/audio';
import confetti from 'canvas-confetti';

interface GameCanvasProps {
  stage: StageDefinition;
  showGrid: boolean;
  showProtractor: boolean;
  snapAngle: number; // 0 (free), 15, 45, 90
  onStageComplete: () => void;
  onAreaUpdate: (data: {
    nemoniRatio: number;
    semoniRatio: number;
    iouAccuracy: number;
    isSuccess: boolean;
  }) => void;
  activeCharId: 'nemoni' | 'semoni';
  setActiveCharId: (id: 'nemoni' | 'semoni') => void;
}

const CANVAS_WIDTH = 960;
const CANVAS_HEIGHT = 600;

export const GameCanvas: React.FC<GameCanvasProps> = ({
  stage,
  showGrid,
  showProtractor,
  snapAngle,
  onStageComplete,
  onAreaUpdate,
  activeCharId,
  setActiveCharId,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  // Characters state
  const [nemoni, setNemoni] = useState<CharacterState>(() => {
    const basePoly =
      stage.nemoniStart.shape === 'circle'
        ? createCircle(70)
        : stage.nemoniStart.shape === 'square'
        ? createSquare(140)
        : createRoundedRect(140, 140, 24);
    const area = calculatePolygonArea(basePoly);
    return {
      id: 'nemoni',
      name: '네모니',
      color: {
        fill: '#FF6B6B',
        stroke: '#C92A2A',
        inner: '#FFA8A8',
        shadow: 'rgba(201, 42, 42, 0.25)',
        eye: '#212529',
      },
      position: { x: stage.nemoniStart.x, y: stage.nemoniStart.y },
      rotation: stage.nemoniStart.rotation,
      polygon: basePoly,
      initialPolygon: basePoly,
      initialArea: area,
      currentArea: area,
      history: [basePoly],
      isPinned: false,
      expression: 'idle',
    };
  });

  const [semoni, setSemoni] = useState<CharacterState>(() => {
    const basePoly =
      stage.semoniStart.shape === 'square'
        ? createSquare(140)
        : createCircle(70);
    const area = calculatePolygonArea(basePoly);
    return {
      id: 'semoni',
      name: '세모니',
      color: {
        fill: '#4DABF7',
        stroke: '#1864AB',
        inner: '#A5D8FF',
        shadow: 'rgba(24, 100, 171, 0.25)',
        eye: '#212529',
      },
      position: { x: stage.semoniStart.x, y: stage.semoniStart.y },
      rotation: stage.semoniStart.rotation,
      polygon: basePoly,
      initialPolygon: basePoly,
      initialArea: area,
      currentArea: area,
      history: [basePoly],
      isPinned: false,
      expression: 'idle',
    };
  });

  const [flyingPieces, setFlyingPieces] = useState<FlyingPiece[]>([]);
  const [toastMessage, setToastMessage] = useState<string | null>(null);
  const [isCompleted, setIsCompleted] = useState<boolean>(false);

  // Dragging state
  const dragRef = useRef<{
    isDragging: boolean;
    charId: 'nemoni' | 'semoni' | null;
    startMouse: { x: number; y: number };
    startCharPos: { x: number; y: number };
  }>({
    isDragging: false,
    charId: null,
    startMouse: { x: 0, y: 0 },
    startCharPos: { x: 0, y: 0 },
  });

  // Re-initialize characters when stage changes
  useEffect(() => {
    const nemoniBase =
      stage.nemoniStart.shape === 'circle'
        ? createCircle(70)
        : stage.nemoniStart.shape === 'square'
        ? createSquare(140)
        : createRoundedRect(140, 140, 24);
    const nemoniArea = calculatePolygonArea(nemoniBase);

    setNemoni((prev) => ({
      ...prev,
      position: { x: stage.nemoniStart.x, y: stage.nemoniStart.y },
      rotation: stage.nemoniStart.rotation,
      polygon: nemoniBase,
      initialPolygon: nemoniBase,
      initialArea: nemoniArea,
      currentArea: nemoniArea,
      history: [nemoniBase],
      expression: 'idle',
    }));

    const semoniBase =
      stage.semoniStart.shape === 'square'
        ? createSquare(140)
        : createCircle(70);
    const semoniArea = calculatePolygonArea(semoniBase);

    setSemoni((prev) => ({
      ...prev,
      position: { x: stage.semoniStart.x, y: stage.semoniStart.y },
      rotation: stage.semoniStart.rotation,
      polygon: semoniBase,
      initialPolygon: semoniBase,
      initialArea: semoniArea,
      currentArea: semoniArea,
      history: [semoniBase],
      expression: 'idle',
    }));

    setFlyingPieces([]);
    setIsCompleted(false);
    setToastMessage(null);
  }, [stage]);

  // Show toast notification
  const showToast = useCallback((msg: string) => {
    setToastMessage(msg);
    setTimeout(() => {
      setToastMessage((current) => (current === msg ? null : current));
    }, 2500);
  }, []);

  // Cut active character with inactive character
  const performCut = useCallback(
    (targetId?: 'nemoni' | 'semoni') => {
      if (isCompleted) return;
      const cutTargetId = targetId || activeCharId;
      const cutterId = cutTargetId === 'nemoni' ? 'semoni' : 'nemoni';

      const target = cutTargetId === 'nemoni' ? nemoni : semoni;
      const cutter = cutterId === 'nemoni' ? nemoni : semoni;

      const targetWorld = transformPolygon(target.polygon, target.position, target.rotation);
      const cutterWorld = transformPolygon(cutter.polygon, cutter.position, cutter.rotation);

      const intersection = checkIntersection(targetWorld, cutterWorld);
      if (!intersection || intersection.length === 0) {
        showToast('두 도형이 겹쳐있지 않아요! 먼저 몸을 겹쳐주세요.');
        return;
      }

      // Difference: target minus cutter
      const clipResult = clipPolygons(targetWorld, cutterWorld, 'difference_A_sub_B');

      if (!clipResult || clipResult.mainPolygon.length === 0) {
        showToast('도형이 완전히 잘려 사라질 수 없어요!');
        return;
      }

      const newArea = calculatePolygonArea(clipResult.mainPolygon);
      if (newArea < target.initialArea * 0.1) {
        sounds.playPopSound();
        showToast('더 이상 자르면 너무 작아져요! (최소 크기 10% 유지)');
        return;
      }

      sounds.playSnipSound();

      // Convert world polygon back to local space relative to target position & rotation
      const newLocalPolygon = clipResult.mainPolygon.map((p) =>
        worldToLocal(p, target.position, target.rotation)
      );

      // Handle severed pieces: spawn flying particles!
      if (clipResult.severedPieces.length > 0) {
        sounds.playPopSound();
        const newFlying: FlyingPiece[] = clipResult.severedPieces.map((poly, idx) => {
          const c = calculateCentroid(poly);
          const angle = Math.random() * Math.PI * 2;
          const speed = 2 + Math.random() * 4;
          return {
            id: `flying-${Date.now()}-${idx}`,
            polygon: poly,
            color: target.color.fill,
            stroke: target.color.stroke,
            position: { x: c[0], y: c[1] },
            velocity: {
              x: Math.cos(angle) * speed,
              y: -Math.abs(Math.sin(angle) * speed) - 2,
            },
            rotation: 0,
            angularVelocity: (Math.random() - 0.5) * 8,
            opacity: 1,
            life: 1,
          };
        });
        setFlyingPieces((prev) => [...prev, ...newFlying]);
      }

      // Update state and history
      if (cutTargetId === 'nemoni') {
        setNemoni((prev) => ({
          ...prev,
          polygon: newLocalPolygon,
          currentArea: newArea,
          history: [...prev.history, newLocalPolygon],
          expression: 'surprised',
        }));
        setTimeout(() => {
          setNemoni((prev) => ({ ...prev, expression: 'happy' }));
        }, 600);
      } else {
        setSemoni((prev) => ({
          ...prev,
          polygon: newLocalPolygon,
          currentArea: newArea,
          history: [...prev.history, newLocalPolygon],
          expression: 'surprised',
        }));
        setTimeout(() => {
          setSemoni((prev) => ({ ...prev, expression: 'happy' }));
        }, 600);
      }
    },
    [activeCharId, isCompleted, nemoni, semoni, showToast]
  );

  // Undo / Reset character
  const performReset = useCallback(
    (targetId?: 'nemoni' | 'semoni') => {
      const resetId = targetId || activeCharId;
      sounds.playResetSound();
      if (resetId === 'nemoni') {
        setNemoni((prev) => ({
          ...prev,
          polygon: prev.initialPolygon,
          currentArea: prev.initialArea,
          history: [prev.initialPolygon],
          expression: 'idle',
        }));
      } else {
        setSemoni((prev) => ({
          ...prev,
          polygon: prev.initialPolygon,
          currentArea: prev.initialArea,
          history: [prev.initialPolygon],
          expression: 'idle',
        }));
      }
      showToast('원래 모양으로 복원되었습니다!');
    },
    [activeCharId, showToast]
  );

  // Undo single step
  const performUndo = useCallback(() => {
    const cur = activeCharId === 'nemoni' ? nemoni : semoni;
    if (cur.history.length <= 1) {
      showToast('더 이상 되돌릴 수 없어요.');
      return;
    }
    sounds.playResetSound();
    const newHistory = cur.history.slice(0, -1);
    const prevPoly = newHistory[newHistory.length - 1];
    const prevArea = calculatePolygonArea(prevPoly);

    if (activeCharId === 'nemoni') {
      setNemoni((prev) => ({
        ...prev,
        polygon: prevPoly,
        currentArea: prevArea,
        history: newHistory,
        expression: 'idle',
      }));
    } else {
      setSemoni((prev) => ({
        ...prev,
        polygon: prevPoly,
        currentArea: prevArea,
        history: newHistory,
        expression: 'idle',
      }));
    }
  }, [activeCharId, nemoni, semoni, showToast]);

  // Movement & Rotation methods
  const moveActive = useCallback(
    (dx: number, dy: number) => {
      if (isCompleted) return;
      const setter = activeCharId === 'nemoni' ? setNemoni : setSemoni;
      setter((prev) => ({
        ...prev,
        position: {
          x: Math.max(50, Math.min(CANVAS_WIDTH - 50, prev.position.x + dx)),
          y: Math.max(50, Math.min(CANVAS_HEIGHT - 50, prev.position.y + dy)),
        },
      }));
    },
    [activeCharId, isCompleted]
  );

  const rotateActive = useCallback(
    (deltaDeg: number) => {
      if (isCompleted) return;
      const setter = activeCharId === 'nemoni' ? setNemoni : setSemoni;
      setter((prev) => {
        let newRot = (prev.rotation + deltaDeg) % 360;
        if (newRot < 0) newRot += 360;
        if (snapAngle > 0) {
          newRot = Math.round(newRot / snapAngle) * snapAngle;
        }
        return { ...prev, rotation: newRot };
      });
    },
    [activeCharId, isCompleted, snapAngle]
  );

  // Keyboard controls
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) return;

      switch (e.key) {
        case 'ArrowLeft':
        case 'a':
        case 'A':
          moveActive(-8, 0);
          e.preventDefault();
          break;
        case 'ArrowRight':
        case 'd':
        case 'D':
          moveActive(8, 0);
          e.preventDefault();
          break;
        case 'ArrowUp':
        case 'w':
        case 'W':
          moveActive(0, -8);
          e.preventDefault();
          break;
        case 'ArrowDown':
        case 's':
        case 'S':
          moveActive(0, 8);
          e.preventDefault();
          break;
        case 'q':
        case 'Q':
          rotateActive(snapAngle > 0 ? -snapAngle : -5);
          e.preventDefault();
          break;
        case 'e':
        case 'E':
          rotateActive(snapAngle > 0 ? snapAngle : 5);
          e.preventDefault();
          break;
        case 'Tab':
          setActiveCharId(activeCharId === 'nemoni' ? 'semoni' : 'nemoni');
          sounds.playClickSound();
          e.preventDefault();
          break;
        case ' ':
        case 'f':
        case 'F':
          performCut();
          e.preventDefault();
          break;
        case 'r':
        case 'R':
          performReset();
          e.preventDefault();
          break;
        case 'z':
        case 'Z':
          if (e.ctrlKey || e.metaKey) {
            performUndo();
            e.preventDefault();
          }
          break;
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [moveActive, rotateActive, activeCharId, setActiveCharId, performCut, performReset, performUndo, snapAngle]);

  // Mouse & Touch Dragging
  const handlePointerDown = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    const scaleX = CANVAS_WIDTH / rect.width;
    const scaleY = CANVAS_HEIGHT / rect.height;
    const mouseX = (e.clientX - rect.left) * scaleX;
    const mouseY = (e.clientY - rect.top) * scaleY;

    // Check hit test for Nemoni or Semoni
    const distNemoni = Math.hypot(mouseX - nemoni.position.x, mouseY - nemoni.position.y);
    const distSemoni = Math.hypot(mouseX - semoni.position.x, mouseY - semoni.position.y);

    let hitChar: 'nemoni' | 'semoni' | null = null;
    if (distNemoni < 80 && distNemoni <= distSemoni) {
      hitChar = 'nemoni';
    } else if (distSemoni < 80) {
      hitChar = 'semoni';
    }

    if (hitChar) {
      setActiveCharId(hitChar);
      dragRef.current = {
        isDragging: true,
        charId: hitChar,
        startMouse: { x: mouseX, y: mouseY },
        startCharPos: {
          x: hitChar === 'nemoni' ? nemoni.position.x : semoni.position.x,
          y: hitChar === 'nemoni' ? nemoni.position.y : semoni.position.y,
        },
      };
      sounds.playClickSound();
      (e.target as HTMLElement).setPointerCapture(e.pointerId);
    }
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (!dragRef.current.isDragging || !dragRef.current.charId) return;
    const canvas = canvasRef.current;
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    const scaleX = CANVAS_WIDTH / rect.width;
    const scaleY = CANVAS_HEIGHT / rect.height;
    const mouseX = (e.clientX - rect.left) * scaleX;
    const mouseY = (e.clientY - rect.top) * scaleY;

    const dx = mouseX - dragRef.current.startMouse.x;
    const dy = mouseY - dragRef.current.startMouse.y;

    const newX = Math.max(60, Math.min(CANVAS_WIDTH - 60, dragRef.current.startCharPos.x + dx));
    const newY = Math.max(60, Math.min(CANVAS_HEIGHT - 60, dragRef.current.startCharPos.y + dy));

    if (dragRef.current.charId === 'nemoni') {
      setNemoni((prev) => ({ ...prev, position: { x: newX, y: newY } }));
    } else {
      setSemoni((prev) => ({ ...prev, position: { x: newX, y: newY } }));
    }
  };

  const handlePointerUp = (e: React.PointerEvent<HTMLCanvasElement>) => {
    dragRef.current.isDragging = false;
    dragRef.current.charId = null;
    try {
      (e.target as HTMLElement).releasePointerCapture(e.pointerId);
    } catch {}
  };

  // Evaluation and Game Loop
  useEffect(() => {
    let animId: number;

    const checkSuccess = () => {
      if (isCompleted) return;

      const nemoniWorld = transformPolygon(nemoni.polygon, nemoni.position, nemoni.rotation);
      const semoniWorld = transformPolygon(semoni.polygon, semoni.position, semoni.rotation);

      const nemoniRatio = nemoni.currentArea / nemoni.initialArea;
      const semoniRatio = semoni.currentArea / semoni.initialArea;

      let iouAccuracy = 0;
      let stagePassed = false;

      // 1. Silhouette stage
      if (stage.type === 'silhouette' && stage.targetSilhouette) {
        const targetWorld = transformPolygon(
          stage.targetSilhouette.polygon,
          stage.targetSilhouette.position,
          stage.targetSilhouette.rotation
        );

        // Check Nemoni
        const nemoniIoU = calculateIoU(nemoniWorld, targetWorld);
        const semoniIoU = calculateIoU(semoniWorld, targetWorld);

        const bestIoU = Math.max(nemoniIoU.accuracy, semoniIoU.accuracy);
        iouAccuracy = bestIoU;

        if (nemoniIoU.isSuccess || semoniIoU.isSuccess) {
          stagePassed = true;
        }
      }
      // 2. Fraction scale stage
      else if (stage.type === 'fraction_scale' && stage.fractionGoal) {
        const goal = stage.fractionGoal;
        const scale = goal.scalePosition;

        // Check if Nemoni is positioned on scale
        const nemoniOnScale =
          nemoni.position.x >= scale.x - scale.width / 2 &&
          nemoni.position.x <= scale.x + scale.width / 2 &&
          Math.abs(nemoni.position.y - (scale.y - 60)) < 70;

        const targetRatio = goal.targetNumerator / goal.targetDenominator;
        const diff = Math.abs(nemoniRatio - targetRatio);

        iouAccuracy = Math.max(0, 1 - diff * 2);

        if (nemoniOnScale && diff <= goal.tolerance) {
          stagePassed = true;
        }
      }

      onAreaUpdate({
        nemoniRatio,
        semoniRatio,
        iouAccuracy,
        isSuccess: stagePassed,
      });

      if (stagePassed && !isCompleted) {
        setIsCompleted(true);
        sounds.playSnapSound();
        sounds.playSuccessFanfare();
        confetti({
          particleCount: 120,
          spread: 80,
          origin: { y: 0.6 },
          colors: ['#FF6B6B', '#4DABF7', '#FFD43B', '#51CF66'],
        });
        setTimeout(() => {
          onStageComplete();
        }, 1200);
      }
    };

    // Flying particle physics update & render
    const render = () => {
      const canvas = canvasRef.current;
      if (!canvas) return;
      const ctx = canvas.getContext('2d');
      if (!ctx) return;

      // Update flying pieces
      setFlyingPieces((prev) =>
        prev
          .map((piece) => ({
            ...piece,
            position: {
              x: piece.position.x + piece.velocity.x,
              y: piece.position.y + piece.velocity.y,
            },
            velocity: {
              x: piece.velocity.x * 0.98,
              y: piece.velocity.y + 0.25, // gravity
            },
            rotation: piece.rotation + piece.angularVelocity,
            life: piece.life - 0.02,
            opacity: Math.max(0, piece.life),
          }))
          .filter((p) => p.life > 0)
      );

      // Clear Canvas
      ctx.clearRect(0, 0, CANVAS_WIDTH, CANVAS_HEIGHT);

      // 1. Draw Paper Grid Background
      drawBackgroundGrid(ctx, showGrid);

      // 2. Draw Stage Elements (Symmetry axis, Scale, Silhouette)
      drawStageElements(ctx, stage);

      // 3. Draw Overlap Preview (semi-transparent hatching and scissor icon)
      drawOverlapPreview(ctx, nemoni, semoni);

      // 4. Draw Characters (Nemoni, Semoni)
      drawCharacter(ctx, nemoni, activeCharId === 'nemoni');
      drawCharacter(ctx, semoni, activeCharId === 'semoni');

      // 5. Draw Protractor Guide on active character
      if (showProtractor) {
        const activeChar = activeCharId === 'nemoni' ? nemoni : semoni;
        drawProtractor(ctx, activeChar.position, activeChar.rotation, snapAngle);
      }

      // 6. Draw Flying Severed Pieces
      drawFlyingPieces(ctx, flyingPieces);

      checkSuccess();
      animId = requestAnimationFrame(render);
    };

    animId = requestAnimationFrame(render);
    return () => cancelAnimationFrame(animId);
  }, [
    nemoni,
    semoni,
    stage,
    isCompleted,
    showGrid,
    showProtractor,
    snapAngle,
    activeCharId,
    flyingPieces,
    onAreaUpdate,
    onStageComplete,
  ]);

  return (
    <div className="relative w-full h-full flex flex-col items-center justify-center select-none bg-slate-100 p-2">
      {/* Canvas container with paper shadow */}
      <div className="relative w-full max-w-[960px] aspect-[960/600] rounded-2xl overflow-hidden shadow-2xl border-4 border-slate-300 bg-white">
        <canvas
          ref={canvasRef}
          width={CANVAS_WIDTH}
          height={CANVAS_HEIGHT}
          onPointerDown={handlePointerDown}
          onPointerMove={handlePointerMove}
          onPointerUp={handlePointerUp}
          className="w-full h-full cursor-grab active:cursor-grabbing touch-none"
        />

        {/* Toast Alert Message */}
        {toastMessage && (
          <div className="absolute top-4 left-1/2 -translate-x-1/2 bg-amber-500 text-white px-5 py-2.5 rounded-full shadow-lg font-bold text-sm tracking-wide flex items-center gap-2 animate-bounce">
            <span>✂️</span>
            <span>{toastMessage}</span>
          </div>
        )}

        {/* On-Canvas Stage Instruction Badge */}
        <div className="absolute top-4 left-4 bg-white/90 backdrop-blur-md px-4 py-2 rounded-xl shadow-md border border-slate-200 pointer-events-none max-w-sm">
          <div className="text-xs font-bold text-indigo-600 uppercase tracking-wider mb-0.5">
            {stage.curriculumTopic}
          </div>
          <div className="text-sm font-bold text-slate-800 leading-tight">
            {stage.instruction}
          </div>
        </div>

        {/* Active Character Switcher Pill */}
        <div className="absolute top-4 right-4 flex items-center bg-white/90 backdrop-blur-md p-1.5 rounded-2xl shadow-md border border-slate-200 gap-1.5">
          <button
            onClick={() => {
              setActiveCharId('nemoni');
              sounds.playClickSound();
            }}
            className={`px-3 py-1.5 rounded-xl text-xs font-black transition-all flex items-center gap-1.5 ${
              activeCharId === 'nemoni'
                ? 'bg-red-500 text-white shadow-sm scale-105'
                : 'text-slate-600 hover:bg-slate-100'
            }`}
          >
            <span className="w-2.5 h-2.5 rounded-sm bg-white/80 inline-block" />
            네모니 조작 (1)
          </button>
          <button
            onClick={() => {
              setActiveCharId('semoni');
              sounds.playClickSound();
            }}
            className={`px-3 py-1.5 rounded-xl text-xs font-black transition-all flex items-center gap-1.5 ${
              activeCharId === 'semoni'
                ? 'bg-sky-500 text-white shadow-sm scale-105'
                : 'text-slate-600 hover:bg-slate-100'
            }`}
          >
            <span className="w-2.5 h-2.5 rounded-full bg-white/80 inline-block" />
            세모니 조작 (2)
          </button>
        </div>

        {/* Mobile & Touch Quick Controls Toolbar */}
        <div className="absolute bottom-4 left-1/2 -translate-x-1/2 flex items-center gap-2 bg-white/95 backdrop-blur-md px-4 py-2 rounded-2xl shadow-xl border border-slate-200">
          <button
            onClick={() => rotateActive(snapAngle > 0 ? -snapAngle : -15)}
            className="p-2.5 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl font-bold text-xs flex items-center gap-1 active:scale-95 transition-all"
            title="반시계방향 회전 (Q)"
          >
            🔄 좌회전
          </button>

          <button
            onClick={() => performCut()}
            className="px-5 py-2.5 bg-gradient-to-r from-red-500 to-amber-500 hover:from-red-600 hover:to-amber-600 text-white rounded-xl font-black text-sm shadow-md flex items-center gap-1.5 active:scale-95 transition-all"
            title="겹친 부분 싹둑 자르기 (스페이스바)"
          >
            <span className="text-base">✂️</span> 싹둑! 자르기
          </button>

          <button
            onClick={() => rotateActive(snapAngle > 0 ? snapAngle : 15)}
            className="p-2.5 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl font-bold text-xs flex items-center gap-1 active:scale-95 transition-all"
            title="시계방향 회전 (E)"
          >
            우회전 🔄
          </button>

          <div className="w-px h-6 bg-slate-200 mx-1" />

          <button
            onClick={() => performReset()}
            className="p-2.5 bg-slate-100 hover:bg-slate-200 text-slate-600 rounded-xl font-bold text-xs flex items-center gap-1 active:scale-95 transition-all"
            title="원래 모양으로 복원 (R)"
          >
            ↺ 복원
          </button>
        </div>
      </div>
    </div>
  );
};

// ----------------------------------------------------
// Canvas Helper Drawing Functions
// ----------------------------------------------------

function drawBackgroundGrid(ctx: CanvasRenderingContext2D, showGrid: boolean) {
  // Soft graph paper pattern
  ctx.fillStyle = '#FAFCFF';
  ctx.fillRect(0, 0, CANVAS_WIDTH, CANVAS_HEIGHT);

  const step = 40;
  ctx.lineWidth = 1;

  if (showGrid) {
    // Detailed grid lines
    ctx.strokeStyle = '#E2E8F0';
    for (let x = 0; x <= CANVAS_WIDTH; x += step) {
      ctx.beginPath();
      ctx.moveTo(x, 0);
      ctx.lineTo(x, CANVAS_HEIGHT);
      ctx.stroke();
    }
    for (let y = 0; y <= CANVAS_HEIGHT; y += step) {
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(CANVAS_WIDTH, y);
      ctx.stroke();
    }

    // Grid coordinates numbers every 4 squares
    ctx.fillStyle = '#94A3B8';
    ctx.font = '10px Fredoka, sans-serif';
    for (let x = step * 4; x < CANVAS_WIDTH; x += step * 4) {
      ctx.fillText(`${x / step}칸`, x + 3, 14);
    }
  } else {
    // Subtle dotted grid
    ctx.fillStyle = '#CBD5E1';
    for (let x = step; x < CANVAS_WIDTH; x += step) {
      for (let y = step; y < CANVAS_HEIGHT; y += step) {
        ctx.fillRect(x - 1, y - 1, 2, 2);
      }
    }
  }
}

function drawStageElements(ctx: CanvasRenderingContext2D, stage: StageDefinition) {
  // 1. Draw Target Silhouette
  if (stage.targetSilhouette) {
    const sil = stage.targetSilhouette;
    const worldPoly = transformPolygon(sil.polygon, sil.position, sil.rotation);

    ctx.save();
    ctx.fillStyle = 'rgba(79, 70, 229, 0.08)';
    ctx.strokeStyle = '#6366F1';
    ctx.lineWidth = 3;
    ctx.setLineDash([8, 6]);

    ctx.beginPath();
    worldPoly.forEach(([x, y], idx) => {
      if (idx === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.closePath();
    ctx.fill();
    ctx.stroke();

    // Target Label
    if (sil.label) {
      ctx.setLineDash([]);
      ctx.fillStyle = '#4F46E5';
      ctx.font = 'bold 13px Jua, sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText(sil.label, sil.position.x, sil.position.y - 80);
    }
    ctx.restore();
  }

  // 2. Draw Fraction Scale Goal
  if (stage.fractionGoal) {
    const scale = stage.fractionGoal.scalePosition;
    ctx.save();

    // Scale Base
    ctx.fillStyle = '#64748B';
    ctx.beginPath();
    ctx.moveTo(scale.x - 30, scale.y + 40);
    ctx.lineTo(scale.x + 30, scale.y + 40);
    ctx.lineTo(scale.x, scale.y + 10);
    ctx.closePath();
    ctx.fill();

    // Scale Platform Pan
    ctx.fillStyle = '#334155';
    ctx.fillRect(scale.x - scale.width / 2, scale.y, scale.width, 14);

    // Scale Label
    ctx.fillStyle = '#0F172A';
    ctx.font = 'bold 15px Jua, sans-serif';
    ctx.textAlign = 'center';
    ctx.fillText(
      `⚖️ 분수 저울: 목표 ${stage.fractionGoal.targetNumerator}/${stage.fractionGoal.targetDenominator} (${stage.fractionGoal.targetPercentage}%)`,
      scale.x,
      scale.y + 65
    );

    ctx.restore();
  }

  // 3. Draw Symmetry Axis
  if (stage.symmetryGoal && stage.symmetryGoal.axisX) {
    const ax = stage.symmetryGoal.axisX;
    ctx.save();
    ctx.strokeStyle = '#EC4899';
    ctx.lineWidth = 2.5;
    ctx.setLineDash([6, 6]);
    ctx.beginPath();
    ctx.moveTo(ax, 40);
    ctx.lineTo(ax, CANVAS_HEIGHT - 40);
    ctx.stroke();

    ctx.setLineDash([]);
    ctx.fillStyle = '#BE185D';
    ctx.font = 'bold 13px Jua, sans-serif';
    ctx.textAlign = 'center';
    ctx.fillText('대칭축 (Symmetry Axis)', ax, 30);
    ctx.restore();
  }
}

function drawOverlapPreview(
  ctx: CanvasRenderingContext2D,
  nemoni: CharacterState,
  semoni: CharacterState
) {
  const nemoniWorld = transformPolygon(nemoni.polygon, nemoni.position, nemoni.rotation);
  const semoniWorld = transformPolygon(semoni.polygon, semoni.position, semoni.rotation);

  const overlapPieces = checkIntersection(nemoniWorld, semoniWorld);
  if (!overlapPieces || overlapPieces.length === 0) return;

  ctx.save();
  for (const piece of overlapPieces) {
    ctx.fillStyle = 'rgba(255, 230, 0, 0.4)';
    ctx.strokeStyle = '#D97706';
    ctx.lineWidth = 2;
    ctx.setLineDash([4, 4]);

    ctx.beginPath();
    piece.forEach(([x, y], idx) => {
      if (idx === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.closePath();
    ctx.fill();
    ctx.stroke();

    // Draw cute Scissor mark at overlap centroid
    const c = calculateCentroid(piece);
    ctx.font = '20px sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText('✂️', c[0], c[1]);
  }
  ctx.restore();
}

function drawCharacter(
  ctx: CanvasRenderingContext2D,
  char: CharacterState,
  isActive: boolean
) {
  const worldPoly = transformPolygon(char.polygon, char.position, char.rotation);
  if (worldPoly.length < 3) return;

  ctx.save();

  // Active Glow Aura
  if (isActive) {
    ctx.shadowColor = char.color.fill;
    ctx.shadowBlur = 18;
  }

  // Draw Body Polygon
  ctx.fillStyle = char.color.fill;
  ctx.strokeStyle = char.color.stroke;
  ctx.lineWidth = 4;
  ctx.lineJoin = 'round';
  ctx.lineCap = 'round';

  ctx.beginPath();
  worldPoly.forEach(([x, y], idx) => {
    if (idx === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });
  ctx.closePath();
  ctx.fill();
  ctx.stroke();

  // Reset shadow for inner details
  ctx.shadowBlur = 0;

  // Draw Centroid Eyes & Face
  const centroidWorld = localToWorld(
    calculateCentroid(char.polygon),
    char.position,
    char.rotation
  );

  drawCharacterFace(ctx, centroidWorld, char.rotation, char.expression, char.color.eye);

  // Active Player Tag on Top
  if (isActive) {
    ctx.fillStyle = '#1E293B';
    ctx.font = 'bold 12px Jua, sans-serif';
    ctx.textAlign = 'center';
    ctx.fillText(
      `▼ ${char.name} (조작중)`,
      char.position.x,
      char.position.y - 85
    );
  }

  ctx.restore();
}

function drawCharacterFace(
  ctx: CanvasRenderingContext2D,
  pos: Point,
  rotationDeg: number,
  expression: CharacterState['expression'],
  eyeColor: string
) {
  ctx.save();
  ctx.translate(pos[0], pos[1]);
  ctx.rotate((rotationDeg * Math.PI) / 180);

  const eyeSpacing = 16;
  const eyeY = -4;

  if (expression === 'surprised') {
    // Wide open eyes 'O O'
    ctx.fillStyle = '#FFFFFF';
    ctx.beginPath();
    ctx.arc(-eyeSpacing, eyeY, 9, 0, Math.PI * 2);
    ctx.arc(eyeSpacing, eyeY, 9, 0, Math.PI * 2);
    ctx.fill();

    ctx.fillStyle = eyeColor;
    ctx.beginPath();
    ctx.arc(-eyeSpacing, eyeY, 5, 0, Math.PI * 2);
    ctx.arc(eyeSpacing, eyeY, 5, 0, Math.PI * 2);
    ctx.fill();

    // 'O' Mouth
    ctx.strokeStyle = eyeColor;
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    ctx.arc(0, 10, 6, 0, Math.PI * 2);
    ctx.stroke();
  } else if (expression === 'happy') {
    // Happy squint eyes '^ ^'
    ctx.strokeStyle = eyeColor;
    ctx.lineWidth = 3;
    ctx.lineCap = 'round';

    ctx.beginPath();
    ctx.arc(-eyeSpacing, eyeY + 2, 7, Math.PI, 0);
    ctx.stroke();

    ctx.beginPath();
    ctx.arc(eyeSpacing, eyeY + 2, 7, Math.PI, 0);
    ctx.stroke();

    // Big happy smile
    ctx.fillStyle = '#E11D48';
    ctx.beginPath();
    ctx.arc(0, 8, 8, 0, Math.PI);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
  } else {
    // Normal cute eyes
    ctx.fillStyle = '#FFFFFF';
    ctx.beginPath();
    ctx.arc(-eyeSpacing, eyeY, 7.5, 0, Math.PI * 2);
    ctx.arc(eyeSpacing, eyeY, 7.5, 0, Math.PI * 2);
    ctx.fill();

    // Pupils
    ctx.fillStyle = eyeColor;
    ctx.beginPath();
    ctx.arc(-eyeSpacing + 1, eyeY, 4.5, 0, Math.PI * 2);
    ctx.arc(eyeSpacing + 1, eyeY, 4.5, 0, Math.PI * 2);
    ctx.fill();

    // Catchlight twinkle
    ctx.fillStyle = '#FFFFFF';
    ctx.beginPath();
    ctx.arc(-eyeSpacing + 2.5, eyeY - 2, 2, 0, Math.PI * 2);
    ctx.arc(eyeSpacing + 2.5, eyeY - 2, 2, 0, Math.PI * 2);
    ctx.fill();

    // Cute smile
    ctx.strokeStyle = eyeColor;
    ctx.lineWidth = 2.5;
    ctx.lineCap = 'round';
    ctx.beginPath();
    ctx.arc(0, 6, 6, 0.2, Math.PI - 0.2);
    ctx.stroke();
  }

  ctx.restore();
}

function drawProtractor(
  ctx: CanvasRenderingContext2D,
  pos: { x: number; y: number },
  rotationDeg: number,
  snapAngle: number
) {
  ctx.save();
  ctx.translate(pos.x, pos.y);

  const radius = 95;

  // Outer translucent circle
  ctx.strokeStyle = 'rgba(79, 70, 229, 0.4)';
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.arc(0, 0, radius, 0, Math.PI * 2);
  ctx.stroke();

  // Degree markings
  ctx.font = '9px Fredoka, sans-serif';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillStyle = '#6366F1';

  for (let deg = 0; deg < 360; deg += 15) {
    const rad = (deg * Math.PI) / 180;
    const isMajor = deg % 45 === 0;
    const isRightAngle = deg % 90 === 0;

    const innerR = isRightAngle ? radius - 14 : isMajor ? radius - 10 : radius - 6;

    ctx.beginPath();
    ctx.moveTo(Math.cos(rad) * innerR, Math.sin(rad) * innerR);
    ctx.lineTo(Math.cos(rad) * radius, Math.sin(rad) * radius);
    ctx.stroke();

    if (isMajor) {
      const textR = radius + 14;
      ctx.fillText(`${deg}°`, Math.cos(rad) * textR, Math.sin(rad) * textR);
    }
  }

  // Pointer indicating current angle
  const currentRad = (rotationDeg * Math.PI) / 180;
  ctx.strokeStyle = '#EF4444';
  ctx.lineWidth = 2.5;
  ctx.beginPath();
  ctx.moveTo(0, 0);
  ctx.lineTo(Math.cos(currentRad) * radius, Math.sin(currentRad) * radius);
  ctx.stroke();

  // Angle Badge Center
  ctx.fillStyle = '#1E1B4B';
  ctx.beginPath();
  ctx.arc(0, 0, 18, 0, Math.PI * 2);
  ctx.fill();

  ctx.fillStyle = '#FFFFFF';
  ctx.font = 'bold 10px Fredoka, sans-serif';
  ctx.fillText(`${Math.round(rotationDeg)}°`, 0, 0);

  ctx.restore();
}

function drawFlyingPieces(ctx: CanvasRenderingContext2D, pieces: FlyingPiece[]) {
  if (pieces.length === 0) return;

  ctx.save();
  for (const piece of pieces) {
    ctx.globalAlpha = piece.opacity;
    ctx.fillStyle = piece.color;
    ctx.strokeStyle = piece.stroke;
    ctx.lineWidth = 2;

    ctx.save();
    ctx.translate(piece.position.x, piece.position.y);
    ctx.rotate((piece.rotation * Math.PI) / 180);

    const c = calculateCentroid(piece.polygon);

    ctx.beginPath();
    piece.polygon.forEach(([x, y], idx) => {
      const lx = x - c[0];
      const ly = y - c[1];
      if (idx === 0) ctx.moveTo(lx, ly);
      else ctx.lineTo(lx, ly);
    });
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
    ctx.restore();
  }
  ctx.restore();
}
