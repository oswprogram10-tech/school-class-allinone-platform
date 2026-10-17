import React, { useRef, useEffect, useCallback } from 'react';
import type { 
  Building, 
  GridPosition, 
  TileType, 
  ToolType, 
  TrafficLightData, 
  Vehicle 
} from '../types/game';

interface GameCanvasProps {
  gridSize: [number, number];
  grid: TileType[][];
  trafficLights: Map<string, TrafficLightData>;
  buildings: Building[];
  vehicles: Vehicle[];
  congestionMap: number[][];
  peakBottleneck: { pos: GridPosition; score: number } | null;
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
  gameSpeed: number;
  onModifyTile: (x: number, y: number, tool: ToolType, isRightClick?: boolean) => void;
}

export const GameCanvas: React.FC<GameCanvasProps> = ({
  gridSize,
  grid,
  trafficLights,
  buildings,
  vehicles,
  congestionMap,
  peakBottleneck,
  activeTool,
  showHeatmap,
  onModifyTile,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const isPointerDownRef = useRef<boolean>(false);
  const isRightClickRef = useRef<boolean>(false);
  const lastTouchedTileRef = useRef<string | null>(null);

  const [cols, rows] = gridSize;

  // Compute tile dimensions based on canvas client size
  const getTileSize = useCallback(() => {
    const canvas = canvasRef.current;
    if (!canvas) return 48;
    const rect = canvas.getBoundingClientRect();
    const sizeX = rect.width / cols;
    const sizeY = rect.height / rows;
    return Math.min(sizeX, sizeY);
  }, [cols, rows]);

  // Pointer to grid coordinate converter
  const getGridCoord = useCallback((clientX: number, clientY: number): GridPosition | null => {
    const canvas = canvasRef.current;
    if (!canvas) return null;
    const rect = canvas.getBoundingClientRect();
    const tileSize = getTileSize();
    
    // Offset to center the grid inside canvas
    const gridPixelWidth = cols * tileSize;
    const gridPixelHeight = rows * tileSize;
    const offsetX = (rect.width - gridPixelWidth) / 2;
    const offsetY = (rect.height - gridPixelHeight) / 2;

    const x = Math.floor((clientX - rect.left - offsetX) / tileSize);
    const y = Math.floor((clientY - rect.top - offsetY) / tileSize);

    if (x >= 0 && x < cols && y >= 0 && y < rows) {
      return [x, y];
    }
    return null;
  }, [cols, rows, getTileSize]);

  // Handle pointer interactions
  const handlePointerDown = (e: React.PointerEvent<HTMLCanvasElement>) => {
    e.preventDefault();
    isPointerDownRef.current = true;
    isRightClickRef.current = e.button === 2; // Right click
    
    const coord = getGridCoord(e.clientX, e.clientY);
    if (coord) {
      const [gx, gy] = coord;
      lastTouchedTileRef.current = `${gx},${gy}`;
      onModifyTile(gx, gy, activeTool, isRightClickRef.current);
    }
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (!isPointerDownRef.current) return;
    const coord = getGridCoord(e.clientX, e.clientY);
    if (!coord) return;

    const [gx, gy] = coord;
    const tileKey = `${gx},${gy}`;
    if (lastTouchedTileRef.current !== tileKey) {
      lastTouchedTileRef.current = tileKey;
      onModifyTile(gx, gy, activeTool, isRightClickRef.current);
    }
  };

  const handlePointerUp = () => {
    isPointerDownRef.current = false;
    isRightClickRef.current = false;
    lastTouchedTileRef.current = null;
  };

  // Check neighbor connectivity
  const isConnected = useCallback((_originX: number, _originY: number, nx: number, ny: number) => {
    if (nx < 0 || nx >= cols || ny < 0 || ny >= rows) return false;
    
    // Building tiles can connect to adjacent road tiles
    const isNeighborBuilding = buildings.some(b => b.isActive && b.pos[0] === nx && b.pos[1] === ny);
    if (isNeighborBuilding) return true;

    const neighborTile = grid[nx]?.[ny];
    return (
      neighborTile === 'road' || 
      neighborTile === 'bridge' || 
      neighborTile === 'tunnel' || 
      neighborTile === 'roundabout' ||
      neighborTile === 'bus_lane'
    );
  }, [cols, rows, grid, buildings]);

  // Main Canvas Rendering Loop
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    let animId: number;

    const render = (time: number) => {
      const rect = canvas.getBoundingClientRect();
      const dpr = window.devicePixelRatio || 1;

      // Ensure crisp high-DPI canvas
      if (canvas.width !== Math.floor(rect.width * dpr) || canvas.height !== Math.floor(rect.height * dpr)) {
        canvas.width = Math.floor(rect.width * dpr);
        canvas.height = Math.floor(rect.height * dpr);
      }

      ctx.save();
      ctx.scale(dpr, dpr);

      const tileSize = getTileSize();
      const gridPixelWidth = cols * tileSize;
      const gridPixelHeight = rows * tileSize;
      const offsetX = (rect.width - gridPixelWidth) / 2;
      const offsetY = (rect.height - gridPixelHeight) / 2;

      // 1. Draw Background Map Terrain (Pleasant pastel green grassy field)
      ctx.fillStyle = '#ECFDF5'; // Soft mint green
      ctx.fillRect(0, 0, rect.width, rect.height);

      ctx.save();
      ctx.translate(offsetX, offsetY);

      // Draw subtle grid tiles & guidelines
      for (let x = 0; x < cols; x++) {
        for (let y = 0; y < rows; y++) {
          const px = x * tileSize;
          const py = y * tileSize;

          // Tile background
          ctx.fillStyle = (x + y) % 2 === 0 ? '#F0FDF4' : '#DCFCE7';
          ctx.fillRect(px, py, tileSize, tileSize);

          // Grid borders
          ctx.strokeStyle = '#BBF7D0';
          ctx.lineWidth = 0.8;
          ctx.strokeRect(px, py, tileSize, tileSize);

          const tile = grid[x]?.[y];

          // 2. Draw Natural Terrain: River
          if (tile === 'water') {
            ctx.fillStyle = '#60A5FA'; // River blue
            ctx.fillRect(px, py, tileSize, tileSize);

            // Animated subtle water wave
            const waveOffset = Math.sin(time * 0.003 + x * 0.5 + y) * 3;
            ctx.strokeStyle = '#93C5FD';
            ctx.lineWidth = 2;
            ctx.beginPath();
            ctx.moveTo(px + 4, py + tileSize / 2 + waveOffset);
            ctx.quadraticCurveTo(
              px + tileSize / 2, 
              py + tileSize / 2 - waveOffset, 
              px + tileSize - 4, 
              py + tileSize / 2 + waveOffset
            );
            ctx.stroke();
          }

          // 3. Draw Natural Terrain: Mountain
          if (tile === 'mountain') {
            ctx.fillStyle = '#E2E8F0';
            ctx.fillRect(px, py, tileSize, tileSize);

            // Mountain peak
            ctx.fillStyle = '#64748B';
            ctx.beginPath();
            ctx.moveTo(px + tileSize * 0.5, py + tileSize * 0.15);
            ctx.lineTo(px + tileSize * 0.85, py + tileSize * 0.85);
            ctx.lineTo(px + tileSize * 0.15, py + tileSize * 0.85);
            ctx.closePath();
            ctx.fill();

            // Snow cap
            ctx.fillStyle = '#F8FAFC';
            ctx.beginPath();
            ctx.moveTo(px + tileSize * 0.5, py + tileSize * 0.15);
            ctx.lineTo(px + tileSize * 0.62, py + tileSize * 0.4);
            ctx.lineTo(px + tileSize * 0.38, py + tileSize * 0.4);
            ctx.closePath();
            ctx.fill();
          }
        }
      }

      // 4. Draw Roads, Bridges, Tunnels, Bus lanes, Roundabouts
      for (let x = 0; x < cols; x++) {
        for (let y = 0; y < rows; y++) {
          const tile = grid[x]?.[y];
          if (!tile || tile === 'empty' || tile === 'water' || tile === 'mountain') continue;

          const cx = x * tileSize + tileSize / 2;
          const cy = y * tileSize + tileSize / 2;
          const halfRoad = tileSize * 0.28;

          const nConnected = isConnected(x, y, x, y - 1);
          const sConnected = isConnected(x, y, x, y + 1);
          const eConnected = isConnected(x, y, x + 1, y);
          const wConnected = isConnected(x, y, x - 1, y);

          // Roundabout rendering
          if (tile === 'roundabout') {
            ctx.save();
            // Outer asphalt circle
            ctx.fillStyle = '#334155';
            ctx.beginPath();
            ctx.arc(cx, cy, tileSize * 0.46, 0, Math.PI * 2);
            ctx.fill();

            // Road arms to connected sides
            if (nConnected) {
              ctx.fillRect(cx - halfRoad, y * tileSize, halfRoad * 2, tileSize * 0.5);
            }
            if (sConnected) {
              ctx.fillRect(cx - halfRoad, cy, halfRoad * 2, tileSize * 0.5);
            }
            if (wConnected) {
              ctx.fillRect(x * tileSize, cy - halfRoad, tileSize * 0.5, halfRoad * 2);
            }
            if (eConnected) {
              ctx.fillRect(cx, cy - halfRoad, tileSize * 0.5, halfRoad * 2);
            }

            // White circular lane divider
            ctx.strokeStyle = '#FFFFFF';
            ctx.setLineDash([4, 4]);
            ctx.lineWidth = 1.5;
            ctx.beginPath();
            ctx.arc(cx, cy, tileSize * 0.33, 0, Math.PI * 2);
            ctx.stroke();
            ctx.setLineDash([]);

            // Central island (green grass + mini fountain / trees)
            ctx.fillStyle = '#22C55E';
            ctx.beginPath();
            ctx.arc(cx, cy, tileSize * 0.22, 0, Math.PI * 2);
            ctx.fill();
            ctx.strokeStyle = '#15803D';
            ctx.lineWidth = 1.5;
            ctx.stroke();

            // Island mini decoration
            ctx.fillStyle = '#FEF08A';
            ctx.beginPath();
            ctx.arc(cx, cy, tileSize * 0.08, 0, Math.PI * 2);
            ctx.fill();

            ctx.restore();
            continue;
          }

          // Bridge rendering
          if (tile === 'bridge') {
            // Draw wooden/steel deck over water
            ctx.fillStyle = '#78350F'; // Dark bridge border
            ctx.fillRect(x * tileSize + 2, y * tileSize + 2, tileSize - 4, tileSize - 4);
            ctx.fillStyle = '#D97706'; // Wood plank surface
            ctx.fillRect(x * tileSize + 5, y * tileSize + 5, tileSize - 10, tileSize - 10);

            // Bridge railings
            ctx.strokeStyle = '#FFFFFF';
            ctx.lineWidth = 2;
            if (nConnected || sConnected) {
              // Vertical bridge
              ctx.strokeRect(x * tileSize + 4, y * tileSize, 2, tileSize);
              ctx.strokeRect(x * tileSize + tileSize - 6, y * tileSize, 2, tileSize);
            } else {
              // Horizontal bridge
              ctx.strokeRect(x * tileSize, y * tileSize + 4, tileSize, 2);
              ctx.strokeRect(x * tileSize, y * tileSize + tileSize - 6, tileSize, 2);
            }
            continue;
          }

          // Tunnel rendering
          if (tile === 'tunnel') {
            // Mountain stone portal
            ctx.fillStyle = '#475569';
            ctx.fillRect(x * tileSize + 4, y * tileSize + 4, tileSize - 8, tileSize - 8);

            // Dark tunnel mouth
            ctx.fillStyle = '#0F172A';
            ctx.beginPath();
            ctx.arc(cx, cy, tileSize * 0.3, 0, Math.PI * 2);
            ctx.fill();

            // Tunnel arch trim
            ctx.strokeStyle = '#CBD5E1';
            ctx.lineWidth = 2.5;
            ctx.stroke();
            continue;
          }

          // Standard Road or Bus Lane
          const isBusLane = tile === 'bus_lane';
          const roadColor = isBusLane ? '#059669' : '#334155'; // Emerald green for bus lane, asphalt for road
          ctx.fillStyle = roadColor;

          // Center junction block
          ctx.beginPath();
          ctx.arc(cx, cy, halfRoad, 0, Math.PI * 2);
          ctx.fill();

          // Connect arms to neighbors
          if (nConnected) {
            ctx.fillRect(cx - halfRoad, y * tileSize, halfRoad * 2, tileSize * 0.5);
          }
          if (sConnected) {
            ctx.fillRect(cx - halfRoad, cy, halfRoad * 2, tileSize * 0.5);
          }
          if (wConnected) {
            ctx.fillRect(x * tileSize, cy - halfRoad, tileSize * 0.5, halfRoad * 2);
          }
          if (eConnected) {
            ctx.fillRect(cx, cy - halfRoad, tileSize * 0.5, halfRoad * 2);
          }

          // Draw lane markings
          ctx.strokeStyle = isBusLane ? '#A7F3D0' : '#FCD34D'; // Light mint or yellow
          ctx.lineWidth = 1.5;
          ctx.setLineDash([3, 4]);

          if ((nConnected || sConnected) && !wConnected && !eConnected) {
            // Straight vertical
            ctx.beginPath();
            ctx.moveTo(cx, y * tileSize);
            ctx.lineTo(cx, y * tileSize + tileSize);
            ctx.stroke();
          } else if ((wConnected || eConnected) && !nConnected && !sConnected) {
            // Straight horizontal
            ctx.beginPath();
            ctx.moveTo(x * tileSize, cy);
            ctx.lineTo(x * tileSize + tileSize, cy);
            ctx.stroke();
          } else if (isBusLane) {
            // Draw bus symbol 'BUS' on bus lane
            ctx.setLineDash([]);
            ctx.fillStyle = '#FFFFFF';
            ctx.font = `bold ${Math.floor(tileSize * 0.22)}px sans-serif`;
            ctx.textAlign = 'center';
            ctx.textBaseline = 'middle';
            ctx.fillText('BUS', cx, cy);
          }
          ctx.setLineDash([]);
        }
      }

      // 5. Draw Traffic Lights
      trafficLights.forEach((tl) => {
        const [tx, ty] = tl.pos;
        const cx = tx * tileSize + tileSize / 2;
        const cy = ty * tileSize + tileSize / 2;

        ctx.save();
        // Traffic light pole base
        ctx.fillStyle = '#1E293B';
        ctx.fillRect(cx - 5, cy - 12, 10, 24);
        ctx.strokeStyle = '#475569';
        ctx.lineWidth = 1;
        ctx.strokeRect(cx - 5, cy - 12, 10, 24);

        // NS light (top)
        ctx.fillStyle = tl.state === 'NS_GREEN' ? '#22C55E' : '#EF4444';
        ctx.beginPath();
        ctx.arc(cx, cy - 6, 3.5, 0, Math.PI * 2);
        ctx.fill();

        // EW light (bottom)
        ctx.fillStyle = tl.state === 'EW_GREEN' ? '#22C55E' : '#EF4444';
        ctx.beginPath();
        ctx.arc(cx, cy + 6, 3.5, 0, Math.PI * 2);
        ctx.fill();

        ctx.restore();
      });

      // 6. Draw Congestion Heatmap Overlay (if enabled)
      if (showHeatmap) {
        for (let x = 0; x < cols; x++) {
          for (let y = 0; y < rows; y++) {
            const cong = congestionMap[x]?.[y] || 0;
            if (cong > 0.5) {
              const cx = x * tileSize + tileSize / 2;
              const cy = y * tileSize + tileSize / 2;
              const intensity = Math.min(1.0, cong / 6.0);

              const gradient = ctx.createRadialGradient(cx, cy, 0, cx, cy, tileSize * 0.7);
              if (intensity > 0.6) {
                gradient.addColorStop(0, `rgba(239, 68, 68, ${0.4 + intensity * 0.4})`); // Red
                gradient.addColorStop(1, 'rgba(239, 68, 68, 0)');
              } else if (intensity > 0.3) {
                gradient.addColorStop(0, `rgba(249, 115, 22, ${0.3 + intensity * 0.3})`); // Orange
                gradient.addColorStop(1, 'rgba(249, 115, 22, 0)');
              } else {
                gradient.addColorStop(0, 'rgba(234, 179, 8, 0.35)'); // Yellow
                gradient.addColorStop(1, 'rgba(234, 179, 8, 0)');
              }

              ctx.fillStyle = gradient;
              ctx.beginPath();
              ctx.arc(cx, cy, tileSize * 0.7, 0, Math.PI * 2);
              ctx.fill();
            }
          }
        }

        // Highlight Peak Bottleneck if detected
        if (peakBottleneck && peakBottleneck.score > 3) {
          const [bx, by] = peakBottleneck.pos;
          const bcx = bx * tileSize + tileSize / 2;
          const bcy = by * tileSize + tileSize / 2;

          ctx.save();
          // Pulsing danger circle
          const pulse = (Math.sin(time * 0.006) + 1) * 0.5;
          ctx.strokeStyle = '#DC2626';
          ctx.lineWidth = 2.5 + pulse * 2;
          ctx.beginPath();
          ctx.arc(bcx, bcy, tileSize * (0.45 + pulse * 0.15), 0, Math.PI * 2);
          ctx.stroke();

          // Bottleneck badge
          ctx.fillStyle = '#DC2626';
          ctx.beginPath();
          ctx.roundRect(bcx - 36, bcy - tileSize * 0.75, 72, 18, 9);
          ctx.fill();

          ctx.fillStyle = '#FFFFFF';
          ctx.font = 'bold 9px sans-serif';
          ctx.textAlign = 'center';
          ctx.textBaseline = 'middle';
          ctx.fillText('🚨 최대 정체지점', bcx, bcy - tileSize * 0.75 + 9);
          ctx.restore();
        }
      }

      // 7. Draw Vehicles
      vehicles.forEach(vehicle => {
        const vx = vehicle.pos.x * tileSize + tileSize / 2;
        const vy = vehicle.pos.y * tileSize + tileSize / 2;

        ctx.save();
        ctx.translate(vx, vy);
        ctx.rotate(vehicle.heading);

        const vSize = tileSize * 0.38;

        // Vehicle shadow
        ctx.fillStyle = 'rgba(0, 0, 0, 0.2)';
        ctx.beginPath();
        ctx.roundRect(-vSize * 0.6, -vSize * 0.35 + 2, vSize * 1.2, vSize * 0.7, 4);
        ctx.fill();

        if (vehicle.type === 'bus') {
          // Bus rendering (longer body)
          ctx.fillStyle = '#10B981'; // Eco green
          ctx.beginPath();
          ctx.roundRect(-vSize * 0.85, -vSize * 0.4, vSize * 1.7, vSize * 0.8, 4);
          ctx.fill();
          ctx.strokeStyle = '#047857';
          ctx.lineWidth = 1.2;
          ctx.stroke();

          // Windows
          ctx.fillStyle = '#E0F2FE';
          [-vSize * 0.5, -vSize * 0.1, vSize * 0.3].forEach(wx => {
            ctx.fillRect(wx, -vSize * 0.32, vSize * 0.28, vSize * 0.64);
          });

          // Headlights
          ctx.fillStyle = '#FEF08A';
          ctx.fillRect(vSize * 0.85 - 2, -vSize * 0.3, 3, 4);
          ctx.fillRect(vSize * 0.85 - 2, vSize * 0.3 - 4, 3, 4);

        } else if (vehicle.type === 'firetruck') {
          // Fire truck rendering
          ctx.fillStyle = '#EF4444'; // Red
          ctx.beginPath();
          ctx.roundRect(-vSize * 0.75, -vSize * 0.4, vSize * 1.5, vSize * 0.8, 3);
          ctx.fill();
          ctx.strokeStyle = '#B91C1C';
          ctx.lineWidth = 1.2;
          ctx.stroke();

          // White ladder on top
          ctx.strokeStyle = '#FFFFFF';
          ctx.lineWidth = 2;
          ctx.beginPath();
          ctx.moveTo(-vSize * 0.5, 0);
          ctx.lineTo(vSize * 0.2, 0);
          ctx.stroke();

          // Flashing emergency siren
          const sirenFlash = Math.floor(time / 120) % 2 === 0;
          ctx.fillStyle = sirenFlash ? '#3B82F6' : '#EF4444';
          ctx.beginPath();
          ctx.arc(vSize * 0.35, 0, 4, 0, Math.PI * 2);
          ctx.fill();

        } else {
          // Standard Passenger Car or Delivery Truck
          ctx.fillStyle = vehicle.color;
          ctx.beginPath();
          ctx.roundRect(-vSize * 0.6, -vSize * 0.38, vSize * 1.2, vSize * 0.76, 4);
          ctx.fill();
          ctx.strokeStyle = '#1E293B';
          ctx.lineWidth = 1;
          ctx.stroke();

          // Windshield
          ctx.fillStyle = '#E0F2FE';
          ctx.beginPath();
          ctx.roundRect(vSize * 0.1, -vSize * 0.28, vSize * 0.3, vSize * 0.56, 2);
          ctx.fill();

          // Wheels
          ctx.fillStyle = '#0F172A';
          ctx.fillRect(-vSize * 0.45, -vSize * 0.46, 5, 3);
          ctx.fillRect(-vSize * 0.45, vSize * 0.46 - 3, 5, 3);
          ctx.fillRect(vSize * 0.25, -vSize * 0.46, 5, 3);
          ctx.fillRect(vSize * 0.25, vSize * 0.46 - 3, 5, 3);

          // Headlights
          ctx.fillStyle = '#FEF08A';
          ctx.fillRect(vSize * 0.6 - 1, -vSize * 0.3, 2, 3);
          ctx.fillRect(vSize * 0.6 - 1, vSize * 0.3 - 3, 2, 3);
        }

        // Exhaust smoke puff when moving or idling in traffic
        if (vehicle.state === 'waiting') {
          // Darker exhaust puff for idle congestion
          ctx.fillStyle = 'rgba(100, 116, 139, 0.4)';
          ctx.beginPath();
          ctx.arc(-vSize * 0.8, (Math.sin(time * 0.01) * 3), 3.5, 0, Math.PI * 2);
          ctx.fill();
        }

        ctx.restore();
      });

      // 8. Draw Buildings & Demand Pins
      buildings.forEach(building => {
        if (!building.isActive) return;

        const [bx, by] = building.pos;
        const px = bx * tileSize;
        const py = by * tileSize;
        const cx = px + tileSize / 2;
        const cy = py + tileSize / 2;

        ctx.save();

        // Building base shadow
        ctx.fillStyle = 'rgba(0, 0, 0, 0.15)';
        ctx.beginPath();
        ctx.roundRect(px + 4, py + 7, tileSize - 8, tileSize - 8, 8);
        ctx.fill();

        // Building body
        ctx.fillStyle = '#FFFFFF';
        ctx.beginPath();
        ctx.roundRect(px + 4, py + 4, tileSize - 8, tileSize - 8, 8);
        ctx.fill();

        // Colored building roof accent
        ctx.fillStyle = building.color;
        ctx.beginPath();
        ctx.roundRect(px + 4, py + 4, tileSize - 8, tileSize * 0.28, [8, 8, 0, 0]);
        ctx.fill();

        // Building border
        ctx.strokeStyle = building.color;
        ctx.lineWidth = 2.5;
        ctx.beginPath();
        ctx.roundRect(px + 4, py + 4, tileSize - 8, tileSize - 8, 8);
        ctx.stroke();

        // Building Icon Emoji
        ctx.font = `${Math.floor(tileSize * 0.36)}px sans-serif`;
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(building.icon, cx, cy + tileSize * 0.1);

        // Building Type Tag (Producer / Consumer / Factory)
        ctx.fillStyle = '#1E293B';
        ctx.font = `bold ${Math.floor(tileSize * 0.15)}px sans-serif`;
        ctx.fillText(building.name, cx, py + tileSize - 2);

        // 9. Draw Demand Pins on Consumer Buildings
        if (building.type === 'consumer' || building.type === 'hub') {
          const pinCount = building.demandCount;
          if (pinCount > 0) {
            const bounce = Math.sin(time * 0.005 + bx) * 2;
            const pinY = py - 6 + bounce;

            // Pin balloon container
            const pinWidth = Math.max(22, 16 + pinCount * 4);
            const pinHeight = 18;

            ctx.fillStyle = building.color;
            ctx.beginPath();
            ctx.roundRect(cx - pinWidth / 2, pinY - pinHeight, pinWidth, pinHeight, 9);
            ctx.fill();

            // Pin pointer tail
            ctx.beginPath();
            ctx.moveTo(cx - 4, pinY);
            ctx.lineTo(cx + 4, pinY);
            ctx.lineTo(cx, pinY + 5);
            ctx.closePath();
            ctx.fill();

            // White text inside pin showing demand count
            ctx.fillStyle = '#FFFFFF';
            ctx.font = 'bold 11px sans-serif';
            ctx.textAlign = 'center';
            ctx.textBaseline = 'middle';
            ctx.fillText(`● ${pinCount}`, cx, pinY - pinHeight / 2);
          }

          // 10. Overload Warning Ring (Timer to Traffic Paralysis)
          if (building.overloadTime > 0) {
            const overloadRatio = Math.min(1.0, building.overloadTime / 15.0);
            const ringRadius = tileSize * 0.48;

            // Warning background ring
            ctx.strokeStyle = 'rgba(239, 68, 68, 0.25)';
            ctx.lineWidth = 4;
            ctx.beginPath();
            ctx.arc(cx, cy, ringRadius, 0, Math.PI * 2);
            ctx.stroke();

            // Danger progress ring filling up
            ctx.strokeStyle = '#DC2626';
            ctx.lineWidth = 4;
            ctx.beginPath();
            ctx.arc(
              cx, 
              cy, 
              ringRadius, 
              -Math.PI / 2, 
              -Math.PI / 2 + overloadRatio * Math.PI * 2
            );
            ctx.stroke();

            // Pulsing exclamation alert icon when high overload
            if (overloadRatio > 0.4) {
              const alertFlash = (Math.sin(time * 0.01) + 1) * 0.5;
              ctx.fillStyle = `rgba(220, 38, 38, ${0.7 + alertFlash * 0.3})`;
              ctx.beginPath();
              ctx.arc(cx + tileSize * 0.35, py + 2, 8, 0, Math.PI * 2);
              ctx.fill();

              ctx.fillStyle = '#FFFFFF';
              ctx.font = 'bold 10px sans-serif';
              ctx.textAlign = 'center';
              ctx.textBaseline = 'middle';
              ctx.fillText('!', cx + tileSize * 0.35, py + 2);
            }
          }
        }

        ctx.restore();
      });

      ctx.restore(); // offset translate
      ctx.restore(); // scale dpr

      animId = requestAnimationFrame(render);
    };

    animId = requestAnimationFrame(render);
    return () => cancelAnimationFrame(animId);
  }, [
    cols, 
    rows, 
    grid, 
    trafficLights, 
    buildings, 
    vehicles, 
    congestionMap, 
    peakBottleneck, 
    showHeatmap, 
    isConnected, 
    getTileSize
  ]);

  return (
    <div className="relative w-full h-full flex items-center justify-center select-none overflow-hidden touch-none">
      <canvas
        ref={canvasRef}
        className="w-full h-full cursor-crosshair block"
        onContextMenu={(e) => e.preventDefault()}
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerCancel={handlePointerUp}
      />
    </div>
  );
};
