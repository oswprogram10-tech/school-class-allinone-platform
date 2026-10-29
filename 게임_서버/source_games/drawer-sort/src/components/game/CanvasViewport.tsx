// src/components/game/CanvasViewport.tsx
import React, { useEffect, useRef, useState } from 'react';

interface CanvasViewportProps {
  children: (scale: number, getCoords: (e: React.MouseEvent | React.TouchEvent | MouseEvent | TouchEvent) => { x: number; y: number }) => React.ReactNode;
}

export const CanvasViewport: React.FC<CanvasViewportProps> = ({ children }) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const [scale, setScale] = useState<number>(1);
  const [offset, setOffset] = useState<{ x: number; y: number }>({ x: 0, y: 0 });

  const VIRTUAL_WIDTH = 1920;
  const VIRTUAL_HEIGHT = 1080;

  useEffect(() => {
    const handleResize = () => {
      const windowWidth = window.innerWidth;
      const windowHeight = window.innerHeight;

      const scaleX = windowWidth / VIRTUAL_WIDTH;
      const scaleY = windowHeight / VIRTUAL_HEIGHT;
      const newScale = Math.min(scaleX, scaleY);

      const actualWidth = VIRTUAL_WIDTH * newScale;
      const actualHeight = VIRTUAL_HEIGHT * newScale;

      const offsetX = (windowWidth - actualWidth) / 2;
      const offsetY = (windowHeight - actualHeight) / 2;

      setScale(newScale);
      setOffset({ x: offsetX, y: offsetY });
    };

    handleResize();
    window.addEventListener('resize', handleResize);
    return () => window.removeEventListener('resize', handleResize);
  }, []);

  // 화면 좌표 -> 가상 1920x1080 좌표 변환 함수
  const getVirtualCoords = (e: React.MouseEvent | React.TouchEvent | MouseEvent | TouchEvent): { x: number; y: number } => {
    let clientX = 0;
    let clientY = 0;

    if ('touches' in e && e.touches.length > 0) {
      clientX = e.touches[0].clientX;
      clientY = e.touches[0].clientY;
    } else if ('changedTouches' in e && e.changedTouches.length > 0) {
      clientX = e.changedTouches[0].clientX;
      clientY = e.changedTouches[0].clientY;
    } else if ('clientX' in e) {
      clientX = (e as MouseEvent).clientX;
      clientY = (e as MouseEvent).clientY;
    }

    if (containerRef.current) {
      const rect = containerRef.current.getBoundingClientRect();
      if (rect.width > 0 && rect.height > 0) {
        const x = ((clientX - rect.left) / rect.width) * VIRTUAL_WIDTH;
        const y = ((clientY - rect.top) / rect.height) * VIRTUAL_HEIGHT;
        return {
          x: Math.max(0, Math.min(VIRTUAL_WIDTH, x)),
          y: Math.max(0, Math.min(VIRTUAL_HEIGHT, y)),
        };
      }
    }

    const x = (clientX - offset.x) / (scale || 1);
    const y = (clientY - offset.y) / (scale || 1);

    return {
      x: Math.max(0, Math.min(VIRTUAL_WIDTH, x)),
      y: Math.max(0, Math.min(VIRTUAL_HEIGHT, y)),
    };
  };

  return (
    <div className="fixed inset-0 bg-[#251E19] flex items-center justify-center overflow-hidden select-none touch-none">
      <div
        ref={containerRef}
        className="relative bg-[#F7F4EB] shadow-2xl overflow-hidden origin-center"
        style={{
          width: `${VIRTUAL_WIDTH}px`,
          height: `${VIRTUAL_HEIGHT}px`,
          // The fixed 1920x1080 stage must not flex-shrink before the CSS
          // transform is applied. If it shrinks, getBoundingClientRect() no
          // longer matches the virtual coordinate space and pointer input is
          // mapped at roughly half speed on tablet-width screens.
          flexShrink: 0,
          transform: `scale(${scale})`,
          transformOrigin: 'center center',
        }}
      >
        {children(scale, getVirtualCoords)}
      </div>
    </div>
  );
};
