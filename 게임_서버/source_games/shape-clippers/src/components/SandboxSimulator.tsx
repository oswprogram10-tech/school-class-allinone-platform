import React, { useState, useRef, useEffect, useCallback } from 'react';
import { Point } from '../types/game';
import {
  calculateCentroid,
  calculatePolygonArea,
  calculatePerimeter,
  clipPolygons,
  checkIntersection,
  transformPolygon,
  localToWorld,
  createSquare,
  createCircle,
  createEquilateralTriangle,
  createRightTriangle,
  createTrapezoid,
  createParallelogram,
  formatAsFraction,
} from '../utils/geometry';
import { sounds } from '../utils/audio';
import {
  Scissors,
  Layers,
  Combine,
  RotateCcw,
  Sparkles,
  Info,
} from 'lucide-react';

const SIM_WIDTH = 800;
const SIM_HEIGHT = 480;

type ShapeType =
  | 'square'
  | 'circle'
  | 'equilateral_triangle'
  | 'right_triangle'
  | 'trapezoid'
  | 'parallelogram';

function getBaseShape(type: ShapeType): Point[] {
  switch (type) {
    case 'square':
      return createSquare(140);
    case 'circle':
      return createCircle(70, 32);
    case 'equilateral_triangle':
      return createEquilateralTriangle(140);
    case 'right_triangle':
      return createRightTriangle(140, 140);
    case 'trapezoid':
      return createTrapezoid(80, 150, 110);
    case 'parallelogram':
      return createParallelogram(130, 110, 30);
  }
}

export const SandboxSimulator: React.FC = () => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  // Shape A state
  const [shapeAType, setShapeAType] = useState<ShapeType>('square');
  const [polyA, setPolyA] = useState<Point[]>(() => createSquare(140));
  const [posA, setPosA] = useState<{ x: number; y: number }>({ x: 320, y: 240 });
  const [rotA, setRotA] = useState<number>(0);
  const [initialAreaA, setInitialAreaA] = useState<number>(() => calculatePolygonArea(createSquare(140)));

  // Shape B state
  const [shapeBType, setShapeBType] = useState<ShapeType>('circle');
  const [polyB, setPolyB] = useState<Point[]>(() => createCircle(70, 32));
  const [posB, setPosB] = useState<{ x: number; y: number }>({ x: 440, y: 240 });
  const [rotB, setRotB] = useState<number>(0);
  const [initialAreaB, setInitialAreaB] = useState<number>(() => calculatePolygonArea(createCircle(70, 32)));

  // History for undo
  const [historyA, setHistoryA] = useState<Point[][]>([]);
  const [historyB, setHistoryB] = useState<Point[][]>([]);

  // Snap settings
  const [snapDeg, setSnapDeg] = useState<number>(15);

  // Dragging state
  const dragRef = useRef<{
    isDragging: boolean;
    target: 'A' | 'B' | null;
    startMouse: { x: number; y: number };
    startPos: { x: number; y: number };
  }>({
    isDragging: false,
    target: null,
    startMouse: { x: 0, y: 0 },
    startPos: { x: 0, y: 0 },
  });

  // Reset Shape A when type changes
  const changeShapeA = (type: ShapeType) => {
    setShapeAType(type);
    const p = getBaseShape(type);
    setPolyA(p);
    const area = calculatePolygonArea(p);
    setInitialAreaA(area);
    setHistoryA([]);
  };

  // Reset Shape B when type changes
  const changeShapeB = (type: ShapeType) => {
    setShapeBType(type);
    const p = getBaseShape(type);
    setPolyB(p);
    const area = calculatePolygonArea(p);
    setInitialAreaB(area);
    setHistoryB([]);
  };

  // Execute Boolean Operation
  const executeOperation = (
    op: 'difference_A_sub_B' | 'difference_B_sub_A' | 'intersection' | 'union'
  ) => {
    const worldA = transformPolygon(polyA, posA, rotA);
    const worldB = transformPolygon(polyB, posB, rotB);

    const res = clipPolygons(worldA, worldB, op);
    if (!res || res.mainPolygon.length === 0) {
      alert('연산 결과가 비어있거나 완전히 잘려나갔습니다.');
      return;
    }

    sounds.playSnipSound();

    if (op === 'difference_A_sub_B' || op === 'intersection') {
      setHistoryA((prev) => [...prev, polyA]);
      // Convert world result back to local coordinates around posA & rotA
      const rad = (-rotA * Math.PI) / 180;
      const cos = Math.cos(rad);
      const sin = Math.sin(rad);
      const newLocal = res.mainPolygon.map(([wx, wy]) => {
        const dx = wx - posA.x;
        const dy = wy - posA.y;
        return [dx * cos - dy * sin, dx * sin + dy * cos] as Point;
      });
      setPolyA(newLocal);
    } else if (op === 'difference_B_sub_A') {
      setHistoryB((prev) => [...prev, polyB]);
      const rad = (-rotB * Math.PI) / 180;
      const cos = Math.cos(rad);
      const sin = Math.sin(rad);
      const newLocal = res.mainPolygon.map(([wx, wy]) => {
        const dx = wx - posB.x;
        const dy = wy - posB.y;
        return [dx * cos - dy * sin, dx * sin + dy * cos] as Point;
      });
      setPolyB(newLocal);
    } else if (op === 'union') {
      // Union puts merged polygon into A
      setHistoryA((prev) => [...prev, polyA]);
      const c = calculateCentroid(res.mainPolygon);
      setPosA({ x: c[0], y: c[1] });
      setRotA(0);
      const newLocal = res.mainPolygon.map(([wx, wy]) => [wx - c[0], wy - c[1]] as Point);
      setPolyA(newLocal);
    }
  };

  const resetAll = () => {
    sounds.playResetSound();
    const a = getBaseShape(shapeAType);
    const b = getBaseShape(shapeBType);
    setPolyA(a);
    setPolyB(b);
    setPosA({ x: 320, y: 240 });
    setPosB({ x: 440, y: 240 });
    setRotA(0);
    setRotB(0);
    setHistoryA([]);
    setHistoryB([]);
  };

  // Drag handlers
  const handlePointerDown = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    const scaleX = SIM_WIDTH / rect.width;
    const scaleY = SIM_HEIGHT / rect.height;
    const mx = (e.clientX - rect.left) * scaleX;
    const my = (e.clientY - rect.top) * scaleY;

    const distA = Math.hypot(mx - posA.x, my - posA.y);
    const distB = Math.hypot(mx - posB.x, my - posB.y);

    let target: 'A' | 'B' | null = null;
    if (distA < 75 && distA <= distB) {
      target = 'A';
    } else if (distB < 75) {
      target = 'B';
    }

    if (target) {
      dragRef.current = {
        isDragging: true,
        target,
        startMouse: { x: mx, y: my },
        startPos: { x: target === 'A' ? posA.x : posB.x, y: target === 'A' ? posA.y : posB.y },
      };
      (e.target as HTMLElement).setPointerCapture(e.pointerId);
    }
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (!dragRef.current.isDragging || !dragRef.current.target) return;
    const canvas = canvasRef.current;
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    const scaleX = SIM_WIDTH / rect.width;
    const scaleY = SIM_HEIGHT / rect.height;
    const mx = (e.clientX - rect.left) * scaleX;
    const my = (e.clientY - rect.top) * scaleY;

    const dx = mx - dragRef.current.startMouse.x;
    const dy = my - dragRef.current.startMouse.y;

    if (dragRef.current.target === 'A') {
      setPosA({
        x: Math.max(50, Math.min(SIM_WIDTH - 50, dragRef.current.startPos.x + dx)),
        y: Math.max(50, Math.min(SIM_HEIGHT - 50, dragRef.current.startPos.y + dy)),
      });
    } else {
      setPosB({
        x: Math.max(50, Math.min(SIM_WIDTH - 50, dragRef.current.startPos.x + dx)),
        y: Math.max(50, Math.min(SIM_HEIGHT - 50, dragRef.current.startPos.y + dy)),
      });
    }
  };

  const handlePointerUp = (e: React.PointerEvent<HTMLCanvasElement>) => {
    dragRef.current.isDragging = false;
    dragRef.current.target = null;
    try {
      (e.target as HTMLElement).releasePointerCapture(e.pointerId);
    } catch {}
  };

  // Rendering Loop
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    ctx.clearRect(0, 0, SIM_WIDTH, SIM_HEIGHT);

    // 1. Grid
    ctx.fillStyle = '#F8FAFC';
    ctx.fillRect(0, 0, SIM_WIDTH, SIM_HEIGHT);
    ctx.strokeStyle = '#E2E8F0';
    ctx.lineWidth = 1;
    for (let x = 0; x <= SIM_WIDTH; x += 40) {
      ctx.beginPath();
      ctx.moveTo(x, 0);
      ctx.lineTo(x, SIM_HEIGHT);
      ctx.stroke();
    }
    for (let y = 0; y <= SIM_HEIGHT; y += 40) {
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(SIM_WIDTH, y);
      ctx.stroke();
    }

    const worldA = transformPolygon(polyA, posA, rotA);
    const worldB = transformPolygon(polyB, posB, rotB);

    // 2. Overlap Highlight
    const overlap = checkIntersection(worldA, worldB);
    if (overlap) {
      ctx.save();
      for (const piece of overlap) {
        ctx.fillStyle = 'rgba(250, 204, 21, 0.45)';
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

        const c = calculateCentroid(piece);
        ctx.font = '18px sans-serif';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText('✂️', c[0], c[1]);
      }
      ctx.restore();
    }

    // 3. Draw Shape A
    ctx.save();
    ctx.fillStyle = '#FF6B6B';
    ctx.strokeStyle = '#C92A2A';
    ctx.lineWidth = 3.5;
    ctx.beginPath();
    worldA.forEach(([x, y], idx) => {
      if (idx === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.closePath();
    ctx.fill();
    ctx.stroke();

    // Centroid of A
    const centA = localToWorld(calculateCentroid(polyA), posA, rotA);
    ctx.fillStyle = '#FFFFFF';
    ctx.beginPath();
    ctx.arc(centA[0], centA[1], 4, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = '#000000';
    ctx.font = 'bold 12px Jua, sans-serif';
    ctx.textAlign = 'center';
    ctx.fillText('도형 A', posA.x, posA.y - 80);
    ctx.restore();

    // 4. Draw Shape B
    ctx.save();
    ctx.fillStyle = '#4DABF7';
    ctx.strokeStyle = '#1864AB';
    ctx.lineWidth = 3.5;
    ctx.beginPath();
    worldB.forEach(([x, y], idx) => {
      if (idx === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.closePath();
    ctx.fill();
    ctx.stroke();

    // Centroid of B
    const centB = localToWorld(calculateCentroid(polyB), posB, rotB);
    ctx.fillStyle = '#FFFFFF';
    ctx.beginPath();
    ctx.arc(centB[0], centB[1], 4, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = '#000000';
    ctx.font = 'bold 12px Jua, sans-serif';
    ctx.textAlign = 'center';
    ctx.fillText('도형 B', posB.x, posB.y - 80);
    ctx.restore();
  }, [polyA, polyB, posA, posB, rotA, rotB]);

  const currentAreaA = calculatePolygonArea(polyA);
  const currentAreaB = calculatePolygonArea(polyB);
  const fractionA = formatAsFraction(currentAreaA / initialAreaA);
  const fractionB = formatAsFraction(currentAreaB / initialAreaB);

  return (
    <div className="w-full max-w-5xl bg-white rounded-3xl shadow-xl border border-slate-200 p-6 flex flex-col gap-6 select-none">
      {/* Title & Introduction Header */}
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-100 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <span className="px-3 py-1 bg-amber-100 text-amber-800 rounded-full font-black text-xs">
              Section 7. 메커니즘 시뮬레이션
            </span>
            <h2 className="text-xl font-black text-slate-800">
              불리언 도형 절단 & 실시간 면적 비율 실험실
            </h2>
          </div>
          <p className="text-xs text-slate-500 font-medium mt-1">
            두 도형을 겹치고 차집합(싹둑 자르기), 교집합, 합집합 연산을 실행하며 신발끈 공식과 분수 비율의 변화를 관찰하세요.
          </p>
        </div>

        <button
          onClick={resetAll}
          className="px-4 py-2 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl text-xs font-black flex items-center gap-1.5 transition-all"
        >
          <RotateCcw className="w-4 h-4" /> 전체 초기화
        </button>
      </div>

      {/* Main Simulation Viewport & Controls */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left: Canvas Area (2 Columns on large screen) */}
        <div className="lg:col-span-2 flex flex-col items-center">
          <div className="relative w-full aspect-[800/480] rounded-2xl overflow-hidden border-2 border-slate-200 shadow-inner bg-slate-50">
            <canvas
              ref={canvasRef}
              width={SIM_WIDTH}
              height={SIM_HEIGHT}
              onPointerDown={handlePointerDown}
              onPointerMove={handlePointerMove}
              onPointerUp={handlePointerUp}
              className="w-full h-full cursor-grab active:cursor-grabbing touch-none"
            />
            <div className="absolute bottom-3 left-3 bg-white/80 backdrop-blur-md px-3 py-1.5 rounded-lg text-[11px] font-bold text-slate-600 border border-slate-200">
              💡 팁: 도형을 마우스나 손가락으로 드래그하여 이동할 수 있습니다.
            </div>
          </div>

          {/* Operation Buttons Toolbar */}
          <div className="w-full flex flex-wrap items-center justify-center gap-2 mt-4">
            <button
              onClick={() => executeOperation('difference_A_sub_B')}
              className="px-4 py-2.5 bg-red-500 hover:bg-red-600 text-white rounded-xl font-black text-xs shadow-md flex items-center gap-1.5 transition-all active:scale-95"
            >
              <Scissors className="w-4 h-4" /> [A - B] A 싹둑 자르기
            </button>
            <button
              onClick={() => executeOperation('difference_B_sub_A')}
              className="px-4 py-2.5 bg-sky-500 hover:bg-sky-600 text-white rounded-xl font-black text-xs shadow-md flex items-center gap-1.5 transition-all active:scale-95"
            >
              <Scissors className="w-4 h-4" /> [B - A] B 싹둑 자르기
            </button>
            <button
              onClick={() => executeOperation('intersection')}
              className="px-4 py-2.5 bg-amber-500 hover:bg-amber-600 text-white rounded-xl font-black text-xs shadow-md flex items-center gap-1.5 transition-all active:scale-95"
            >
              <Layers className="w-4 h-4" /> [A ∩ B] 교집합 남기기
            </button>
            <button
              onClick={() => executeOperation('union')}
              className="px-4 py-2.5 bg-emerald-500 hover:bg-emerald-600 text-white rounded-xl font-black text-xs shadow-md flex items-center gap-1.5 transition-all active:scale-95"
            >
              <Combine className="w-4 h-4" /> [A ∪ B] 풀칠하여 합치기
            </button>
          </div>
        </div>

        {/* Right: Math Inspector & Live Statistics */}
        <div className="flex flex-col gap-4">
          {/* Shape A Panel */}
          <div className="bg-red-50/60 border border-red-200 rounded-2xl p-4">
            <div className="flex items-center justify-between mb-2">
              <span className="font-black text-sm text-red-700 flex items-center gap-1.5">
                <span className="w-3 h-3 rounded-sm bg-red-500 inline-block" />
                도형 A (네모니 계열)
              </span>
              <select
                value={shapeAType}
                onChange={(e) => changeShapeA(e.target.value as ShapeType)}
                className="text-xs font-bold bg-white border border-red-200 rounded-lg px-2 py-1 text-slate-700"
              >
                <option value="square">정사각형</option>
                <option value="circle">원</option>
                <option value="equilateral_triangle">정삼각형</option>
                <option value="right_triangle">직각삼각형</option>
                <option value="trapezoid">사다리꼴</option>
                <option value="parallelogram">평행사변형</option>
              </select>
            </div>

            {/* Rotation slider */}
            <div className="flex items-center gap-2 mb-2">
              <span className="text-[11px] font-bold text-slate-500 w-12">회전:</span>
              <input
                type="range"
                min="0"
                max="360"
                step={snapDeg > 0 ? snapDeg : 1}
                value={rotA}
                onChange={(e) => setRotA(Number(e.target.value))}
                className="w-full accent-red-500"
              />
              <span className="text-xs font-black text-slate-700 w-10 text-right">{rotA}°</span>
            </div>

            {/* Math Statistics */}
            <div className="bg-white/80 rounded-xl p-2.5 border border-red-100 flex flex-col gap-1 text-xs">
              <div className="flex justify-between">
                <span className="text-slate-500">신발끈 넓이:</span>
                <span className="font-black text-slate-800">{Math.round(currentAreaA)} px²</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">초기 대비 분수 비율:</span>
                <span className="font-black text-red-600">
                  {fractionA.fractionText} ({fractionA.percentageText})
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">정점 개수:</span>
                <span className="font-black text-slate-800">{polyA.length}개</span>
              </div>
            </div>
          </div>

          {/* Shape B Panel */}
          <div className="bg-sky-50/60 border border-sky-200 rounded-2xl p-4">
            <div className="flex items-center justify-between mb-2">
              <span className="font-black text-sm text-sky-700 flex items-center gap-1.5">
                <span className="w-3 h-3 rounded-full bg-sky-500 inline-block" />
                도형 B (세모니 계열)
              </span>
              <select
                value={shapeBType}
                onChange={(e) => changeShapeB(e.target.value as ShapeType)}
                className="text-xs font-bold bg-white border border-sky-200 rounded-lg px-2 py-1 text-slate-700"
              >
                <option value="circle">원</option>
                <option value="square">정사각형</option>
                <option value="equilateral_triangle">정삼각형</option>
                <option value="right_triangle">직각삼각형</option>
                <option value="trapezoid">사다리꼴</option>
              </select>
            </div>

            {/* Rotation slider */}
            <div className="flex items-center gap-2 mb-2">
              <span className="text-[11px] font-bold text-slate-500 w-12">회전:</span>
              <input
                type="range"
                min="0"
                max="360"
                step={snapDeg > 0 ? snapDeg : 1}
                value={rotB}
                onChange={(e) => setRotB(Number(e.target.value))}
                className="w-full accent-sky-500"
              />
              <span className="text-xs font-black text-slate-700 w-10 text-right">{rotB}°</span>
            </div>

            {/* Math Statistics */}
            <div className="bg-white/80 rounded-xl p-2.5 border border-sky-100 flex flex-col gap-1 text-xs">
              <div className="flex justify-between">
                <span className="text-slate-500">신발끈 넓이:</span>
                <span className="font-black text-slate-800">{Math.round(currentAreaB)} px²</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">초기 대비 분수 비율:</span>
                <span className="font-black text-sky-600">
                  {fractionB.fractionText} ({fractionB.percentageText})
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">정점 개수:</span>
                <span className="font-black text-slate-800">{polyB.length}개</span>
              </div>
            </div>
          </div>

          {/* Educational Shoelace Formula Box */}
          <div className="bg-slate-50 border border-slate-200 rounded-2xl p-4 text-xs">
            <div className="flex items-center gap-1.5 text-slate-700 font-black mb-1">
              <Info className="w-4 h-4 text-indigo-500" />
              <span>신발끈 공식 (Shoelace Formula) 원리</span>
            </div>
            <p className="text-[11px] text-slate-600 leading-relaxed">
              정점들의 좌표 <code className="bg-slate-200 px-1 py-0.5 rounded text-indigo-700">(xᵢ, yᵢ)</code>를
              신발끈처럼 교차 곱하여 더한 뒤 절반을 구하면 어떠한 불규칙한 다각형의 넓이도 정확하게 계산됩니다:
            </p>
            <div className="bg-white rounded-lg p-2 border border-slate-200 font-mono text-[11px] text-indigo-900 mt-2 text-center">
              Area = ½ | ∑ (xᵢ yᵢ₊₁ - xᵢ₊₁ yᵢ) |
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
