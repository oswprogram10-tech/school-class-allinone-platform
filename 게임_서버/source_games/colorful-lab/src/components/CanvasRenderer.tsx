import React, { useRef, useEffect, useState, useCallback } from 'react';
import type {
  Stage,
  InteractiveObject,
  BrushProperty,
  BrushSize,
  ToolMode,
  Player,
  Point,
} from '../types/game';
import { ALL_BRUSHES, ERASER_TOOL } from '../data/brushes';
import { soundEngine } from '../utils/audio';
import { CircuitSimulator } from '../utils/circuitBFS';

interface CanvasRendererProps {
  stage: Stage;
  activeBrush: BrushProperty;
  toolMode: ToolMode;
  brushSize: BrushSize;
  onObjectSolved: (obj: InteractiveObject, feedback: string) => void;
  onStageClear: () => void;
  joystickVector?: Point;
}

interface Particle {
  x: number;
  y: number;
  vx: number;
  vy: number;
  size: number;
  color: string;
  alpha: number;
  life: number;
  maxLife: number;
  type: 'steam' | 'spark' | 'bubble' | 'petal' | 'dust' | 'freeze';
}

export const CanvasRenderer: React.FC<CanvasRendererProps> = ({
  stage,
  activeBrush,
  toolMode,
  brushSize,
  onObjectSolved,
  onStageClear,
  joystickVector,
}) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const visualCanvasRef = useRef<HTMLCanvasElement>(null);
  const mainCanvasRef = useRef<HTMLCanvasElement>(null);

  // Game state references
  const playerRef = useRef<Player>({
    x: stage.playerStart.x,
    y: stage.playerStart.y,
    vx: 0,
    vy: 0,
    speed: 3.8,
    radius: 18,
    direction: 'down',
    isMoving: false,
    isPainting: false,
  });

  const objectsRef = useRef<InteractiveObject[]>(JSON.parse(JSON.stringify(stage.objects)));
  const particlesRef = useRef<Particle[]>([]);
  const isPointerDownRef = useRef<boolean>(false);
  const lastPointerPosRef = useRef<Point | null>(null);
  const keysDownRef = useRef<{ [key: string]: boolean }>({});
  const circuitSimRef = useRef<CircuitSimulator>(new CircuitSimulator(800, 600, 16));
  const animationFrameIdRef = useRef<number | null>(null);

  const [feedbackBanner, setFeedbackBanner] = useState<string | null>(null);

  // Brush radius helper
  const getBrushRadius = useCallback((): number => {
    switch (brushSize) {
      case 'small': return 10;
      case 'medium': return 22;
      case 'large': return 42;
      case 'splat': return 58;
      default: return 22;
    }
  }, [brushSize]);

  // Reset stage objects when stage changes
  useEffect(() => {
    objectsRef.current = JSON.parse(JSON.stringify(stage.objects));
    playerRef.current.x = stage.playerStart.x;
    playerRef.current.y = stage.playerStart.y;
    playerRef.current.vx = 0;
    playerRef.current.vy = 0;
    particlesRef.current = [];
    circuitSimRef.current.resetGrid();

    // Clear visual canvas
    const vCanvas = visualCanvasRef.current;
    if (vCanvas) {
      const vCtx = vCanvas.getContext('2d');
      vCtx?.clearRect(0, 0, vCanvas.width, vCanvas.height);
    }
  }, [stage]);

  // Handle Keyboard inputs for WASD / Arrows
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      const key = e.key.toLowerCase();
      keysDownRef.current[key] = true;
    };

    const handleKeyUp = (e: KeyboardEvent) => {
      const key = e.key.toLowerCase();
      keysDownRef.current[key] = false;
    };

    window.addEventListener('keydown', handleKeyDown);
    window.addEventListener('keyup', handleKeyUp);
    return () => {
      window.removeEventListener('keydown', handleKeyDown);
      window.removeEventListener('keyup', handleKeyUp);
    };
  }, []);

  // Spawn particle helper
  const addParticle = useCallback((
    x: number,
    y: number,
    type: Particle['type'],
    color: string,
    count: number = 1
  ) => {
    for (let i = 0; i < count; i++) {
      let vx = (Math.random() - 0.5) * 2.5;
      let vy = (Math.random() - 0.5) * 2.5;
      let size = 3 + Math.random() * 4;
      let maxLife = 40 + Math.random() * 30;

      if (type === 'steam') {
        vy = -1.2 - Math.random() * 1.5;
        vx = (Math.random() - 0.5) * 1.2;
        size = 8 + Math.random() * 8;
        maxLife = 50;
      } else if (type === 'spark') {
        vx = (Math.random() - 0.5) * 5;
        vy = (Math.random() - 0.5) * 5;
        size = 2.5 + Math.random() * 3;
        maxLife = 25;
      } else if (type === 'bubble') {
        vy = -0.8 - Math.random() * 1.2;
        vx = (Math.random() - 0.5) * 1.5;
        size = 4 + Math.random() * 6;
      } else if (type === 'petal') {
        vy = -0.5 + Math.random() * 1.5;
        vx = (Math.random() - 0.5) * 2;
        size = 4 + Math.random() * 4;
      }

      particlesRef.current.push({
        x,
        y,
        vx,
        vy,
        size,
        color,
        alpha: 1,
        life: 0,
        maxLife,
        type,
      });
    }
  }, []);

  // Trigger scientific reaction on object
  const triggerObjectReaction = useCallback((obj: InteractiveObject, brushUsed: BrushProperty) => {
    obj.isSolved = true;
    obj.lastBrushUsed = brushUsed;

    const brushObj = ALL_BRUSHES.find((b) => b.id === brushUsed);
    obj.paintedColor = brushObj?.color || '#3b82f6';

    if (brushUsed === 'COLD') {
      soundEngine.playFreeze();
      obj.currentState = 'frozen_solid';
      addParticle(obj.x + obj.width / 2, obj.y + obj.height / 2, 'freeze', '#93c5fd', 25);
    } else if (brushUsed === 'HEAT') {
      soundEngine.playSteam();
      obj.currentState = 'boiling_steam';
      addParticle(obj.x + obj.width / 2, obj.y + obj.height / 2, 'steam', '#ffffff', 25);
    } else if (brushUsed === 'WATER' || brushUsed === 'CHLOROPHYLL' || brushUsed === 'LIGHT') {
      soundEngine.playGrow();
      obj.currentState = 'bloomed_vibrant';
      addParticle(obj.x + obj.width / 2, obj.y + obj.height / 2, 'petal', '#4ade80', 20);
    } else if (brushUsed === 'MAGNET_N' || brushUsed === 'MAGNET_S') {
      soundEngine.playMagnet();
      obj.currentState = 'magnetic_active';
      // If it's the rail cart, slide it to target!
      if (obj.metadata && obj.metadata.targetX) {
        obj.x = obj.metadata.targetX;
      }
      addParticle(obj.x + obj.width / 2, obj.y + obj.height / 2, 'spark', '#60a5fa', 15);
    } else if (brushUsed === 'ACID_INDICATOR' || brushUsed === 'PHENOLPHTHALEIN') {
      soundEngine.playBubbling();
      if (obj.metadata?.solutionType === 'acid') {
        obj.currentState = 'red_acid_revealed';
        obj.paintedColor = '#ef4444';
      } else {
        obj.currentState = 'blue_base_revealed';
        obj.paintedColor = brushUsed === 'PHENOLPHTHALEIN' ? '#ec4899' : '#3b82f6';
      }
      addParticle(obj.x + obj.width / 2, obj.y + obj.height / 2, 'bubble', obj.paintedColor, 20);
    } else if (brushUsed === 'BASE_AGENT') {
      soundEngine.playBubbling();
      obj.currentState = 'neutralized_calm';
      obj.isSolid = false;
      addParticle(obj.x + obj.width / 2, obj.y + obj.height / 2, 'bubble', '#a7f3d0', 30);
    } else if (brushUsed === 'CONDUCTOR') {
      soundEngine.playZap();
      obj.currentState = 'powered_on';
      addParticle(obj.x + obj.width / 2, obj.y + obj.height / 2, 'spark', '#facc15', 25);
    }

    if (obj.reactionFeedback) {
      setFeedbackBanner(obj.reactionFeedback);
      setTimeout(() => setFeedbackBanner(null), 4500);
    }

    onObjectSolved(obj, obj.reactionFeedback || '과학 반응 성공!');

    // Check if stage clear conditions met (e.g. key puzzle objects solved or doors unlocked)
    const requiredUnsolved = objectsRef.current.filter(
      (o) => o.type !== 'lab_door' && o.type !== 'exit_portal' && o.acceptedBrushes.length > 0 && !o.isSolved
    );

    if (requiredUnsolved.length === 0) {
      // Unlock all doors
      objectsRef.current.forEach((o) => {
        if (o.type === 'lab_door') {
          o.currentState = 'unlocked';
          o.isSolid = false;
          o.isSolved = true;
        }
      });
      soundEngine.playSuccess();
    }
  }, [addParticle, onObjectSolved]);

  // Painting stroke logic onto visual canvas & logic check
  const paintAt = useCallback((worldX: number, worldY: number, isEraser: boolean = false) => {
    const vCanvas = visualCanvasRef.current;
    if (!vCanvas) return;
    const vCtx = vCanvas.getContext('2d');
    if (!vCtx) return;

    const radius = getBrushRadius();
    const effectiveBrush = isEraser ? 'ERASER' : (toolMode === 'eraser' ? 'ERASER' : activeBrush);
    const brushObj = ALL_BRUSHES.find((b) => b.id === effectiveBrush) || ERASER_TOOL;

    // 1. Draw to visual canvas
    vCtx.save();
    if (effectiveBrush === 'ERASER') {
      vCtx.globalCompositeOperation = 'destination-out';
      vCtx.beginPath();
      vCtx.arc(worldX, worldY, radius * 1.2, 0, Math.PI * 2);
      vCtx.fill();
      soundEngine.playErase();
    } else {
      vCtx.globalCompositeOperation = 'source-over';
      vCtx.fillStyle = brushObj.color;
      vCtx.strokeStyle = brushObj.color;

      // Draw smooth splat or brush dab
      vCtx.beginPath();
      vCtx.arc(worldX, worldY, radius, 0, Math.PI * 2);
      vCtx.fill();

      // Organic splatter effect for Chicory feel
      if (brushSize === 'splat' || brushSize === 'large') {
        for (let i = 0; i < 3; i++) {
          const angle = Math.random() * Math.PI * 2;
          const dist = radius * (0.8 + Math.random() * 0.5);
          const splatX = worldX + Math.cos(angle) * dist;
          const splatY = worldY + Math.sin(angle) * dist;
          const splatR = radius * (0.15 + Math.random() * 0.25);
          vCtx.beginPath();
          vCtx.arc(splatX, splatY, splatR, 0, Math.PI * 2);
          vCtx.fill();
        }
      }

      soundEngine.playBrushStroke(effectiveBrush);
    }
    vCtx.restore();

    // 2. Logic Check for Chapter 4 Circuit Simulator
    const isConductive = effectiveBrush === 'CONDUCTOR';
    const isInsulator = effectiveBrush === 'INSULATOR';
    circuitSimRef.current.paintCell(worldX, worldY, radius, isConductive, isInsulator);

    // If chapter 4 electricity puzzle, run BFS
    if (stage.chapterId === 4) {
      const battery = objectsRef.current.find((o) => o.type === 'battery');
      const bulb = objectsRef.current.find((o) => o.type === 'bulb');
      const fans = objectsRef.current.filter((o) => o.type === 'motor_fan');

      if (battery) {
        const posTerminal = { x: battery.x + 10, y: battery.y + 10, width: 25, height: 25 };
        const negTerminal = { x: battery.x + battery.width - 35, y: battery.y + 10, width: 25, height: 25 };
        const targets = [...(bulb ? [bulb] : []), ...fans];

        const analysis = circuitSimRef.current.analyzeCircuit(posTerminal, negTerminal, targets);

        if (analysis.isClosedCircuit) {
          targets.forEach((dev) => {
            if (analysis.poweredDevices.includes(dev.id) && !dev.isSolved) {
              triggerObjectReaction(dev, 'CONDUCTOR');
            }
          });
        }
      }
    }

    // 3. Logic Check on Interactive Objects
    objectsRef.current.forEach((obj) => {
      // Bounding box collision with brush circle
      const closestX = Math.max(obj.x, Math.min(worldX, obj.x + obj.width));
      const closestY = Math.max(obj.y, Math.min(worldY, obj.y + obj.height));
      const distanceSq = (worldX - closestX) ** 2 + (worldY - closestY) ** 2;

      if (distanceSq <= radius * radius) {
        if (effectiveBrush === 'ERASER') {
          // Erasing slightly resets fill ratio
          obj.currentFillRatio = Math.max(0, obj.currentFillRatio - 0.15);
          if (obj.currentFillRatio === 0 && obj.isSolved) {
            obj.isSolved = false;
            obj.currentState = obj.initialState;
            obj.paintedColor = undefined;
          }
        } else if (obj.acceptedBrushes.includes(effectiveBrush)) {
          // Add fill progress based on brush coverage
          const fillInc = (radius * radius) / (obj.width * obj.height * 0.85);
          obj.currentFillRatio = Math.min(1.0, obj.currentFillRatio + fillInc);

          if (obj.currentFillRatio >= obj.requiredFillRatio && !obj.isSolved) {
            triggerObjectReaction(obj, effectiveBrush);
          }
        }
      }
    });
  }, [activeBrush, toolMode, brushSize, getBrushRadius, stage.chapterId, triggerObjectReaction]);

  // Pointer Event Handlers (Mouse & Touch)
  const getCanvasCoords = (e: React.PointerEvent<HTMLCanvasElement>): Point => {
    const canvas = mainCanvasRef.current;
    if (!canvas) return { x: 0, y: 0 };
    const rect = canvas.getBoundingClientRect();
    const scaleX = canvas.width / rect.width;
    const scaleY = canvas.height / rect.height;
    return {
      x: (e.clientX - rect.left) * scaleX,
      y: (e.clientY - rect.top) * scaleY,
    };
  };

  const handlePointerDown = (e: React.PointerEvent<HTMLCanvasElement>) => {
    (e.target as HTMLElement).setPointerCapture(e.pointerId);
    isPointerDownRef.current = true;
    const coords = getCanvasCoords(e);
    lastPointerPosRef.current = coords;
    playerRef.current.isPainting = true;

    // Right-click is eraser
    const isRightClick = e.button === 2;
    paintAt(coords.x, coords.y, isRightClick);
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (!isPointerDownRef.current) return;
    const coords = getCanvasCoords(e);
    const last = lastPointerPosRef.current;
    const isRightClick = (e.buttons & 2) === 2;

    if (last) {
      // Lerp interpolation to ensure connected strokes
      const dist = Math.hypot(coords.x - last.x, coords.y - last.y);
      const steps = Math.max(1, Math.floor(dist / 6));
      for (let i = 1; i <= steps; i++) {
        const t = i / steps;
        const ix = last.x + (coords.x - last.x) * t;
        const iy = last.y + (coords.y - last.y) * t;
        paintAt(ix, iy, isRightClick);
      }
    } else {
      paintAt(coords.x, coords.y, isRightClick);
    }
    lastPointerPosRef.current = coords;
  };

  const handlePointerUp = (e: React.PointerEvent<HTMLCanvasElement>) => {
    isPointerDownRef.current = false;
    lastPointerPosRef.current = null;
    playerRef.current.isPainting = false;
    try {
      (e.target as HTMLElement).releasePointerCapture(e.pointerId);
    } catch (_) {}
  };

  // Main Render Loop (60 FPS)
  useEffect(() => {
    const mainCanvas = mainCanvasRef.current;
    const vCanvas = visualCanvasRef.current;
    if (!mainCanvas || !vCanvas) return;

    const ctx = mainCanvas.getContext('2d');
    if (!ctx) return;

    let animId: number;

    const updatePhysics = () => {
      const player = playerRef.current;
      const keys = keysDownRef.current;

      // 1. Calculate keyboard movement
      let dx = 0;
      let dy = 0;

      if (keys['w'] || keys['arrowup']) dy -= 1;
      if (keys['s'] || keys['arrowdown']) dy += 1;
      if (keys['a'] || keys['arrowleft']) dx -= 1;
      if (keys['d'] || keys['arrowright']) dx += 1;

      // 2. Add joystick vector if mobile/touch active
      if (joystickVector && (joystickVector.x !== 0 || joystickVector.y !== 0)) {
        dx = joystickVector.x;
        dy = joystickVector.y;
      }

      const len = Math.hypot(dx, dy);
      if (len > 0) {
        player.vx = (dx / len) * player.speed;
        player.vy = (dy / len) * player.speed;
        player.isMoving = true;

        if (Math.abs(dx) > Math.abs(dy)) {
          player.direction = dx > 0 ? 'right' : 'left';
        } else {
          player.direction = dy > 0 ? 'down' : 'up';
        }

        // Spawn gentle footstep dust
        if (Math.random() < 0.2) {
          addParticle(player.x, player.y + 12, 'dust', '#94a3b8', 1);
        }
      } else {
        player.vx = 0;
        player.vy = 0;
        player.isMoving = false;
      }

      // Next tentative position
      let nextX = player.x + player.vx;
      let nextY = player.y + player.vy;

      // Arena boundaries (800 x 600)
      nextX = Math.max(player.radius + 20, Math.min(800 - player.radius - 20, nextX));
      nextY = Math.max(player.radius + 20, Math.min(600 - player.radius - 20, nextY));

      // Obstacle collision check
      objectsRef.current.forEach((obj) => {
        // If solved and walkable (e.g. ice bridge, bloomed lotus leaf), player can walk over it!
        if (obj.isSolved && obj.isWalkableWhenSolved) {
          return;
        }

        if (obj.isSolid) {
          // Circle to Box collision
          const closestX = Math.max(obj.x, Math.min(nextX, obj.x + obj.width));
          const closestY = Math.max(obj.y, Math.min(nextY, obj.y + obj.height));
          const distX = nextX - closestX;
          const distY = nextY - closestY;
          const distSq = distX * distX + distY * distY;

          if (distSq < player.radius * player.radius) {
            // Push player out of obstacle
            const d = Math.sqrt(distSq);
            if (d > 0.001) {
              const overlap = player.radius - d;
              nextX += (distX / d) * overlap;
              nextY += (distY / d) * overlap;
            }
          }
        }

        // Exit Portal or Open Door trigger
        if ((obj.type === 'exit_portal' || (obj.type === 'lab_door' && obj.isSolved)) && !obj.isSolid) {
          const inExitX = nextX > obj.x && nextX < obj.x + obj.width;
          const inExitY = nextY > obj.y && nextY < obj.y + obj.height;
          if (inExitX && inExitY) {
            onStageClear();
          }
        }
      });

      player.x = nextX;
      player.y = nextY;

      // Update particles
      for (let i = particlesRef.current.length - 1; i >= 0; i--) {
        const p = particlesRef.current[i];
        p.x += p.vx;
        p.y += p.vy;
        p.life += 1;
        p.alpha = Math.max(0, 1 - p.life / p.maxLife);
        if (p.life >= p.maxLife) {
          particlesRef.current.splice(i, 1);
        }
      }
    };

    const render = () => {
      updatePhysics();

      // Clear main canvas
      ctx.clearRect(0, 0, mainCanvas.width, mainCanvas.height);

      // 1. Draw Chicory-Style Lab Background (B&W sketch floor & lab equipment)
      drawLabBackground(ctx);

      // 2. Composite Player's Visual Paint Layer
      ctx.drawImage(vCanvas, 0, 0);

      // 3. Draw Interactive Objects with states & animations
      objectsRef.current.forEach((obj) => {
        drawInteractiveObject(ctx, obj);
      });

      // 4. Draw Particles (Steam, sparks, bubbles, petals, dust)
      particlesRef.current.forEach((p) => {
        ctx.save();
        ctx.globalAlpha = p.alpha;
        ctx.fillStyle = p.color;
        ctx.beginPath();
        ctx.arc(p.x, p.y, p.size, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
      });

      // 5. Draw Player Character (Dr. Dot)
      drawPlayer(ctx, playerRef.current);

      animId = requestAnimationFrame(render);
    };

    animId = requestAnimationFrame(render);
    animationFrameIdRef.current = animId;

    return () => {
      cancelAnimationFrame(animId);
    };
  }, [stage, onStageClear, addParticle, joystickVector]);

  // Background drawing helper: Chicory-style hand-drawn laboratory
  const drawLabBackground = (ctx: CanvasRenderingContext2D) => {
    // Warm paper-like lab floor
    ctx.fillStyle = '#f8fafc';
    ctx.fillRect(0, 0, 800, 600);

    // Sketch floor tiles
    ctx.strokeStyle = '#e2e8f0';
    ctx.lineWidth = 1.5;
    for (let x = 40; x < 800; x += 40) {
      ctx.beginPath();
      ctx.moveTo(x, 0);
      ctx.lineTo(x, 600);
      ctx.stroke();
    }
    for (let y = 40; y < 600; y += 40) {
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(800, y);
      ctx.stroke();
    }

    // Outer Laboratory Walls with Chicory hand-drawn sketchy border
    ctx.strokeStyle = '#1e293b';
    ctx.lineWidth = 6;
    ctx.strokeRect(16, 16, 768, 568);

    // Corner bolts
    const corners = [
      [24, 24], [776, 24], [24, 576], [776, 576]
    ];
    ctx.fillStyle = '#64748b';
    corners.forEach(([cx, cy]) => {
      ctx.beginPath();
      ctx.arc(cx, cy, 6, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
    });

    // Lab wall warning stripes at top
    ctx.fillStyle = '#334155';
    for (let i = 24; i < 776; i += 32) {
      ctx.fillRect(i, 20, 16, 6);
    }
  };

  // Draw interactive objects based on scientific type & state
  const drawInteractiveObject = (ctx: CanvasRenderingContext2D, obj: InteractiveObject) => {
    ctx.save();

    // Fill ratio progress bar if actively being painted
    if (obj.currentFillRatio > 0 && !obj.isSolved) {
      ctx.fillStyle = '#e2e8f0';
      ctx.fillRect(obj.x, obj.y - 12, obj.width, 6);
      ctx.fillStyle = '#10b981';
      ctx.fillRect(obj.x, obj.y - 12, obj.width * (obj.currentFillRatio / obj.requiredFillRatio), 6);
      ctx.strokeStyle = '#1e293b';
      ctx.lineWidth = 1.5;
      ctx.strokeRect(obj.x, obj.y - 12, obj.width, 6);
    }

    switch (obj.type) {
      // 1. Water Puddle (Can freeze to ice bridge or boil to steam)
      case 'water_puddle': {
        ctx.lineWidth = 3;
        ctx.strokeStyle = '#1e293b';

        if (obj.currentState === 'frozen_solid') {
          // Solid Ice Bridge
          ctx.fillStyle = '#bae6fd';
          ctx.fillRect(obj.x, obj.y, obj.width, obj.height);
          ctx.strokeRect(obj.x, obj.y, obj.width, obj.height);

          // Snowflake crystalline cracks
          ctx.strokeStyle = '#38bdf8';
          ctx.lineWidth = 2;
          ctx.beginPath();
          ctx.moveTo(obj.x + 20, obj.y + 20);
          ctx.lineTo(obj.x + obj.width - 20, obj.y + obj.height - 20);
          ctx.moveTo(obj.x + obj.width - 20, obj.y + 20);
          ctx.lineTo(obj.x + 20, obj.y + obj.height - 20);
          ctx.stroke();

          // Ice tag
          ctx.fillStyle = '#0369a1';
          ctx.font = 'bold 13px Jua';
          ctx.fillText('❄️ 단단한 얼음 발판 (고체)', obj.x + 8, obj.y + obj.height / 2 + 5);
        } else if (obj.currentState === 'boiling_steam') {
          // Boiling geyser
          ctx.fillStyle = '#fecaca';
          ctx.fillRect(obj.x, obj.y, obj.width, obj.height);
          ctx.strokeRect(obj.x, obj.y, obj.width, obj.height);

          ctx.fillStyle = '#b91c1c';
          ctx.font = 'bold 13px Jua';
          ctx.fillText('♨️ 상승 기류 (기체)', obj.x + 10, obj.y + obj.height / 2 + 5);
        } else {
          // Liquid Water
          ctx.fillStyle = '#e0f2fe';
          ctx.fillRect(obj.x, obj.y, obj.width, obj.height);
          ctx.strokeRect(obj.x, obj.y, obj.width, obj.height);

          // Water ripple lines
          ctx.strokeStyle = '#7dd3fc';
          ctx.lineWidth = 2;
          for (let ry = obj.y + 25; ry < obj.y + obj.height; ry += 35) {
            ctx.beginPath();
            ctx.arc(obj.x + obj.width / 2, ry, 25, 0, Math.PI);
            ctx.stroke();
          }

          ctx.fillStyle = '#0284c7';
          ctx.font = '12px Gowun Dodum';
          ctx.fillText('깊은 물 (액체)', obj.x + 10, obj.y + obj.height / 2);
        }
        break;
      }

      // 2. Seeds & Sprouts (Lotus pads / Bio core)
      case 'seed_sprout': {
        const cx = obj.x + obj.width / 2;
        const cy = obj.y + obj.height / 2;

        if (obj.isSolved) {
          // Giant blooming lotus leaf pad
          ctx.fillStyle = '#86efac';
          ctx.strokeStyle = '#15803d';
          ctx.lineWidth = 3;
          ctx.beginPath();
          ctx.arc(cx, cy, obj.width / 2, 0, Math.PI * 2);
          ctx.fill();
          ctx.stroke();

          // Leaf veins
          ctx.beginPath();
          ctx.moveTo(cx, cy - obj.height / 2 + 5);
          ctx.lineTo(cx, cy + obj.height / 2 - 5);
          ctx.moveTo(cx - obj.width / 2 + 5, cy);
          ctx.lineTo(cx + obj.width / 2 - 5, cy);
          ctx.stroke();

          // Pink lotus flower in center
          ctx.fillStyle = '#f472b6';
          ctx.beginPath();
          ctx.arc(cx, cy, 12, 0, Math.PI * 2);
          ctx.fill();
        } else {
          // Sleeping brown seed
          ctx.fillStyle = '#d1d5db';
          ctx.strokeStyle = '#374151';
          ctx.lineWidth = 2.5;
          ctx.beginPath();
          ctx.ellipse(cx, cy, 18, 12, Math.PI / 4, 0, Math.PI * 2);
          ctx.fill();
          ctx.stroke();

          ctx.fillStyle = '#4b5563';
          ctx.font = '11px Jua';
          ctx.fillText('🌱 잠든 씨앗', obj.x - 5, obj.y - 4);
        }
        break;
      }

      // 3. Withered Vine Ladder
      case 'withered_vine': {
        if (obj.isSolved) {
          // Lush Green Climbable Vine Ladder
          ctx.strokeStyle = '#15803d';
          ctx.lineWidth = 8;
          ctx.beginPath();
          ctx.moveTo(obj.x + 20, obj.y);
          ctx.lineTo(obj.x + 20, obj.y + obj.height);
          ctx.moveTo(obj.x + 60, obj.y);
          ctx.lineTo(obj.x + 60, obj.y + obj.height);
          ctx.stroke();

          // Ladder rungs
          ctx.lineWidth = 4;
          for (let ry = obj.y + 20; ry < obj.y + obj.height; ry += 30) {
            ctx.beginPath();
            ctx.moveTo(obj.x + 20, ry);
            ctx.lineTo(obj.x + 60, ry);
            ctx.stroke();

            // Cute leaves
            ctx.fillStyle = '#22c55e';
            ctx.beginPath();
            ctx.arc(obj.x + 15, ry, 6, 0, Math.PI * 2);
            ctx.fill();
          }
        } else {
          // Dry brittle vine
          ctx.strokeStyle = '#9ca3af';
          ctx.lineWidth = 4;
          ctx.beginPath();
          ctx.moveTo(obj.x + obj.width / 2, obj.y);
          ctx.lineTo(obj.x + obj.width / 2, obj.y + obj.height);
          ctx.stroke();

          ctx.fillStyle = '#6b7280';
          ctx.font = '11px Jua';
          ctx.fillText('🥀 시든 덩굴', obj.x + 4, obj.y - 6);
        }
        break;
      }

      // 4. Steam Pipe
      case 'steam_pipe': {
        ctx.fillStyle = '#64748b';
        ctx.strokeStyle = '#1e293b';
        ctx.lineWidth = 3;
        ctx.fillRect(obj.x, obj.y, obj.width, obj.height);
        ctx.strokeRect(obj.x, obj.y, obj.width, obj.height);

        if (obj.isSolved) {
          ctx.fillStyle = '#38bdf8';
          ctx.font = 'bold 12px Jua';
          ctx.fillText('💧 응결 완료!', obj.x + 8, obj.y + obj.height / 2 + 4);
        } else {
          ctx.fillStyle = '#ef4444';
          ctx.font = 'bold 12px Jua';
          ctx.fillText('♨️ 고열 증기', obj.x + 8, obj.y + obj.height / 2 + 4);
        }
        break;
      }

      // 5. Iron Cart (Magnet Puzzle)
      case 'iron_cart': {
        ctx.fillStyle = obj.paintedColor || (obj.isSolved ? '#93c5fd' : '#e2e8f0');
        ctx.strokeStyle = '#1e293b';
        ctx.lineWidth = 3;
        ctx.fillRect(obj.x, obj.y, obj.width, obj.height);
        ctx.strokeRect(obj.x, obj.y, obj.width, obj.height);

        // Wheels
        ctx.fillStyle = '#334155';
        ctx.beginPath();
        ctx.arc(obj.x + 18, obj.y + obj.height, 8, 0, Math.PI * 2);
        ctx.arc(obj.x + obj.width - 18, obj.y + obj.height, 8, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();

        ctx.fillStyle = '#0f172a';
        ctx.font = 'bold 13px Jua';
        ctx.fillText(obj.name.slice(0, 7), obj.x + 10, obj.y + obj.height / 2 + 4);
        break;
      }

      // 6. Magnetic Gate
      case 'magnetic_gate': {
        ctx.fillStyle = obj.isSolved ? '#bae6fd' : '#cbd5e1';
        ctx.strokeStyle = '#1e293b';
        ctx.lineWidth = 3;
        ctx.fillRect(obj.x, obj.y, obj.width, obj.height);
        ctx.strokeRect(obj.x, obj.y, obj.width, obj.height);

        ctx.fillStyle = '#1e293b';
        ctx.font = 'bold 12px Jua';
        ctx.fillText(obj.isSolved ? '🧲 결합 완료' : '🧲 자기력 브릿지', obj.x + 8, obj.y + obj.height / 2 + 4);
        break;
      }

      // 7. Light Crystal & Shadow
      case 'light_crystal': {
        const cx = obj.x + obj.width / 2;
        const cy = obj.y + obj.height / 2;

        if (obj.id === 'shadow_light_crystal') {
          ctx.fillStyle = obj.isSolved ? '#fef08a' : '#e2e8f0';
          ctx.strokeStyle = '#1e293b';
          ctx.lineWidth = 3;
          ctx.beginPath();
          ctx.arc(cx, cy, 26, 0, Math.PI * 2);
          ctx.fill();
          ctx.stroke();

          // Rays of light projecting forward if solved
          if (obj.isSolved) {
            ctx.fillStyle = 'rgba(253, 224, 71, 0.25)';
            ctx.beginPath();
            ctx.moveTo(cx, cy);
            ctx.lineTo(800, cy - 80);
            ctx.lineTo(800, cy + 80);
            ctx.closePath();
            ctx.fill();
          }

          ctx.fillStyle = '#854d0e';
          ctx.font = 'bold 12px Jua';
          ctx.fillText('☀️ 집광 렌즈', obj.x - 2, obj.y - 8);
        } else {
          // Statue casting shadow
          ctx.fillStyle = '#475569';
          ctx.fillRect(obj.x, obj.y, obj.width, obj.height);
          ctx.strokeStyle = '#0f172a';
          ctx.lineWidth = 3;
          ctx.strokeRect(obj.x, obj.y, obj.width, obj.height);

          ctx.fillStyle = '#ffffff';
          ctx.font = 'bold 12px Jua';
          ctx.fillText('🔑 조각상', obj.x + 6, obj.y + obj.height / 2 + 4);
        }
        break;
      }

      // 8. Mystery Beaker (Chemical Acid/Base)
      case 'mystery_beaker': {
        // Glass outline
        ctx.fillStyle = obj.paintedColor || '#f1f5f9';
        ctx.strokeStyle = '#1e293b';
        ctx.lineWidth = 3;
        ctx.fillRect(obj.x, obj.y, obj.width, obj.height);
        ctx.strokeRect(obj.x, obj.y, obj.width, obj.height);

        // Measurement lines on beaker
        ctx.strokeStyle = '#94a3b8';
        ctx.lineWidth = 2;
        for (let my = obj.y + 15; my < obj.y + obj.height; my += 20) {
          ctx.beginPath();
          ctx.moveTo(obj.x + 4, my);
          ctx.lineTo(obj.x + 18, my);
          ctx.stroke();
        }

        ctx.fillStyle = '#0f172a';
        ctx.font = 'bold 12px Jua';
        if (obj.isSolved) {
          ctx.fillText(obj.metadata?.solutionType === 'acid' ? '🔴 산성 (pH 3)' : '🔵 염기성 (pH 10)', obj.x + 6, obj.y - 8);
        } else {
          ctx.fillText('🧪 미스터리 용액', obj.x, obj.y - 8);
        }
        break;
      }

      // 9. Chemical River
      case 'chemical_river': {
        ctx.fillStyle = obj.paintedColor || (obj.isSolved ? '#fbcfe8' : '#e2e8f0');
        ctx.strokeStyle = '#1e293b';
        ctx.lineWidth = 3;
        ctx.fillRect(obj.x, obj.y, obj.width, obj.height);
        ctx.strokeRect(obj.x, obj.y, obj.width, obj.height);

        ctx.fillStyle = '#0f172a';
        ctx.font = 'bold 12px Jua';
        ctx.fillText(obj.isSolved ? '🌸 안전한 발판' : '⚠️ 화학 수로', obj.x + 4, obj.y + obj.height / 2 + 4);
        break;
      }

      // 10. Acid Slime Boss
      case 'acid_slime': {
        const cx = obj.x + obj.width / 2;
        const cy = obj.y + obj.height / 2;

        if (obj.isSolved) {
          // Neutralized happy blob
          ctx.fillStyle = '#a7f3d0';
          ctx.strokeStyle = '#059669';
          ctx.lineWidth = 3;
          ctx.beginPath();
          ctx.ellipse(cx, cy, 50, 40, 0, 0, Math.PI * 2);
          ctx.fill();
          ctx.stroke();

          // Smiling face
          ctx.fillStyle = '#065f46';
          ctx.beginPath();
          ctx.arc(cx - 15, cy - 8, 4, 0, Math.PI * 2);
          ctx.arc(cx + 15, cy - 8, 4, 0, Math.PI * 2);
          ctx.fill();

          ctx.beginPath();
          ctx.arc(cx, cy + 5, 12, 0, Math.PI);
          ctx.stroke();

          ctx.fillStyle = '#047857';
          ctx.font = 'bold 12px Jua';
          ctx.fillText('🫧 중화 완료 (통과 가능!)', obj.x, obj.y - 10);
        } else {
          // Angry acidic slime
          ctx.fillStyle = '#fca5a5';
          ctx.strokeStyle = '#dc2626';
          ctx.lineWidth = 4;
          ctx.beginPath();
          ctx.ellipse(cx, cy, 60, 50, 0, 0, Math.PI * 2);
          ctx.fill();
          ctx.stroke();

          // Angry eyes
          ctx.fillStyle = '#7f1d1d';
          ctx.beginPath();
          ctx.arc(cx - 18, cy - 8, 6, 0, Math.PI * 2);
          ctx.arc(cx + 18, cy - 8, 6, 0, Math.PI * 2);
          ctx.fill();

          ctx.fillStyle = '#991b1b';
          ctx.font = 'bold 13px Jua';
          ctx.fillText('👿 강산성 슬라임', obj.x + 10, obj.y - 12);
        }
        break;
      }

      // 11. Battery
      case 'battery': {
        ctx.fillStyle = '#334155';
        ctx.strokeStyle = '#0f172a';
        ctx.lineWidth = 3;
        ctx.fillRect(obj.x, obj.y, obj.width, obj.height);
        ctx.strokeRect(obj.x, obj.y, obj.width, obj.height);

        // (+) Terminal Red
        ctx.fillStyle = '#ef4444';
        ctx.fillRect(obj.x + 8, obj.y - 8, 22, 10);
        ctx.fillStyle = '#ffffff';
        ctx.font = 'bold 12px sans-serif';
        ctx.fillText('+', obj.x + 14, obj.y + 24);

        // (-) Terminal Blue
        ctx.fillStyle = '#3b82f6';
        ctx.fillRect(obj.x + obj.width - 30, obj.y - 8, 22, 10);
        ctx.fillStyle = '#ffffff';
        ctx.fillText('-', obj.x + obj.width - 22, obj.y + 24);

        ctx.fillStyle = '#f8fafc';
        ctx.font = 'bold 12px Jua';
        ctx.fillText('⚡ 3V 배터리', obj.x + 10, obj.y + obj.height / 2 + 10);
        break;
      }

      // 12. Bulb
      case 'bulb': {
        const cx = obj.x + obj.width / 2;
        const cy = obj.y + obj.height / 2;

        if (obj.isSolved) {
          // Radiant glowing bulb
          ctx.fillStyle = '#fef08a';
          ctx.strokeStyle = '#ca8a04';
          ctx.lineWidth = 3;
          ctx.beginPath();
          ctx.arc(cx, cy, 32, 0, Math.PI * 2);
          ctx.fill();
          ctx.stroke();

          // Glowing aura
          ctx.fillStyle = 'rgba(250, 204, 21, 0.3)';
          ctx.beginPath();
          ctx.arc(cx, cy, 55, 0, Math.PI * 2);
          ctx.fill();

          ctx.fillStyle = '#854d0e';
          ctx.font = 'bold 13px Jua';
          ctx.fillText('💡 점등 완료!', obj.x + 4, obj.y - 10);
        } else {
          // Dark glass bulb
          ctx.fillStyle = '#e2e8f0';
          ctx.strokeStyle = '#334155';
          ctx.lineWidth = 3;
          ctx.beginPath();
          ctx.arc(cx, cy, 30, 0, Math.PI * 2);
          ctx.fill();
          ctx.stroke();

          ctx.fillStyle = '#475569';
          ctx.font = '12px Jua';
          ctx.fillText('💡 꺼진 전구', obj.x + 6, obj.y - 8);
        }
        break;
      }

      // 13. Motor Fan
      case 'motor_fan': {
        const cx = obj.x + obj.width / 2;
        const cy = obj.y + obj.height / 2;

        ctx.fillStyle = '#94a3b8';
        ctx.strokeStyle = '#1e293b';
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.arc(cx, cy, 32, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();

        // Blades
        const angle = obj.isSolved ? (Date.now() / 80) % (Math.PI * 2) : 0;
        ctx.save();
        ctx.translate(cx, cy);
        ctx.rotate(angle);
        ctx.fillStyle = obj.isSolved ? '#38bdf8' : '#475569';
        for (let i = 0; i < 4; i++) {
          ctx.rotate(Math.PI / 2);
          ctx.beginPath();
          ctx.ellipse(14, 0, 14, 5, 0, 0, Math.PI * 2);
          ctx.fill();
        }
        ctx.restore();

        ctx.fillStyle = '#0f172a';
        ctx.font = 'bold 11px Jua';
        ctx.fillText(obj.isSolved ? '🌀 환풍기 가동' : '환풍기 정지', obj.x, obj.y - 6);
        break;
      }

      // 14. Lab Door
      case 'lab_door': {
        if (obj.isSolved || obj.currentState === 'unlocked') {
          // Open door
          ctx.fillStyle = '#86efac';
          ctx.strokeStyle = '#15803d';
          ctx.lineWidth = 3;
          ctx.fillRect(obj.x, obj.y, obj.width, obj.height);
          ctx.strokeRect(obj.x, obj.y, obj.width, obj.height);

          ctx.fillStyle = '#14532d';
          ctx.font = 'bold 13px Jua';
          ctx.fillText('🔓 개방됨', obj.x + 12, obj.y + obj.height / 2 + 5);
        } else {
          // Locked door
          ctx.fillStyle = '#fca5a5';
          ctx.strokeStyle = '#991b1b';
          ctx.lineWidth = 3;
          ctx.fillRect(obj.x, obj.y, obj.width, obj.height);
          ctx.strokeRect(obj.x, obj.y, obj.width, obj.height);

          ctx.fillStyle = '#7f1d1d';
          ctx.font = 'bold 13px Jua';
          ctx.fillText('🔒 잠김', obj.x + 16, obj.y + obj.height / 2 + 5);
        }
        break;
      }

      // 15. Exit Portal
      case 'exit_portal': {
        const cx = obj.x + obj.width / 2;
        const cy = obj.y + obj.height / 2;

        ctx.fillStyle = '#c7d2fe';
        ctx.strokeStyle = '#4338ca';
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.arc(cx, cy, 34, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();

        ctx.fillStyle = '#312e81';
        ctx.font = 'bold 13px Jua';
        ctx.fillText('🚪 다음 연구실', obj.x - 2, obj.y - 8);
        break;
      }
    }

    ctx.restore();
  };

  // Draw Chicory-style Player Character (Dr. Dot)
  const drawPlayer = (ctx: CanvasRenderingContext2D, player: Player) => {
    ctx.save();
    ctx.translate(player.x, player.y);

    const activeColorObj = ALL_BRUSHES.find((b) => b.id === activeBrush);
    const brushTipColor = activeColorObj?.color || '#3b82f6';

    // Shadow underneath
    ctx.fillStyle = 'rgba(0, 0, 0, 0.15)';
    ctx.beginPath();
    ctx.ellipse(0, 16, 16, 7, 0, 0, Math.PI * 2);
    ctx.fill();

    // Body (cute fluffy researcher in white lab coat)
    ctx.fillStyle = '#ffffff';
    ctx.strokeStyle = '#1e293b';
    ctx.lineWidth = 2.5;

    // Head
    ctx.beginPath();
    ctx.arc(0, -4, 15, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();

    // Cute ears (Chicory style)
    ctx.beginPath();
    ctx.arc(-11, -16, 5, 0, Math.PI * 2);
    ctx.arc(11, -16, 5, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();

    // Lab Goggles
    ctx.fillStyle = '#60a5fa';
    ctx.beginPath();
    ctx.arc(-6, -6, 4.5, 0, Math.PI * 2);
    ctx.arc(6, -6, 4.5, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();

    // Cute nose & smile
    ctx.fillStyle = '#1e293b';
    ctx.beginPath();
    ctx.arc(0, -1, 2, 0, Math.PI * 2);
    ctx.fill();

    // White lab coat body
    ctx.fillStyle = '#f8fafc';
    ctx.beginPath();
    ctx.ellipse(0, 8, 12, 10, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();

    // Giant Paintbrush in Hand
    ctx.save();
    let brushAngle = Math.PI / 4;
    if (player.direction === 'left') brushAngle = -Math.PI / 4;
    if (player.direction === 'up') brushAngle = -Math.PI / 2;
    if (player.direction === 'down') brushAngle = Math.PI / 2;

    ctx.rotate(brushAngle);

    // Wooden handle
    ctx.fillStyle = '#d97706';
    ctx.fillRect(8, -3, 24, 6);
    ctx.strokeStyle = '#1e293b';
    ctx.lineWidth = 2;
    ctx.strokeRect(8, -3, 24, 6);

    // Brush metal ferrule
    ctx.fillStyle = '#94a3b8';
    ctx.fillRect(32, -4, 7, 8);
    ctx.strokeRect(32, -4, 7, 8);

    // Colorful Brush Bristles / Tip!
    ctx.fillStyle = brushTipColor;
    ctx.beginPath();
    ctx.moveTo(39, -4);
    ctx.lineTo(49, 0);
    ctx.lineTo(39, 4);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();

    ctx.restore();

    ctx.restore();
  };

  return (
    <div
      ref={containerRef}
      className="relative w-full max-w-[800px] h-[600px] mx-auto select-none overflow-hidden rounded-2xl border-4 border-slate-800 shadow-2xl bg-white"
      onContextMenu={(e) => e.preventDefault()}
    >
      {/* Visual Drawing Layer (Canvas) */}
      <canvas
        ref={visualCanvasRef}
        width={800}
        height={600}
        className="absolute top-0 left-0 w-full h-full pointer-events-none"
      />

      {/* Main Composite & Event Catching Canvas */}
      <canvas
        ref={mainCanvasRef}
        width={800}
        height={600}
        className="absolute top-0 left-0 w-full h-full cursor-crosshair touch-none"
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerCancel={handlePointerUp}
      />

      {/* Live Science Reaction Feedback Toast */}
      {feedbackBanner && (
        <div className="absolute top-4 left-1/2 -translate-x-1/2 z-30 lab-card px-5 py-2.5 flex items-center gap-3 bg-white border-3 border-slate-900 shadow-lg animate-bounce">
          <span className="text-2xl">💡</span>
          <span className="font-jua text-base text-slate-800">{feedbackBanner}</span>
        </div>
      )}
    </div>
  );
};
