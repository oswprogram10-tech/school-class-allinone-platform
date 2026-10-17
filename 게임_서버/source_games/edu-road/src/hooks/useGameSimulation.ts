import { useState, useEffect, useRef, useCallback } from 'react';
import confetti from 'canvas-confetti';
import type { 
  Building, 
  GridPosition, 
  StageData, 
  StageResultStats, 
  TileType, 
  ToolType, 
  TrafficLightData, 
  UpgradeCard, 
  Vehicle 
} from '../types/game';
import { findPath } from '../utils/pathfinding';
import { sounds } from '../utils/audio';
import { getRandomUpgrades } from '../data/upgrades';

function createInitialGrid(stage: StageData): TileType[][] {
  const [cols, rows] = stage.grid_size;
  const grid: TileType[][] = Array.from({ length: cols }, () => 
    Array.from({ length: rows }, () => 'empty')
  );

  stage.river_tiles.forEach(([rx, ry]) => {
    if (rx < cols && ry < rows) {
      grid[rx][ry] = 'water';
    }
  });

  stage.mountain_tiles.forEach(([mx, my]) => {
    if (mx < cols && my < rows) {
      grid[mx][my] = 'mountain';
    }
  });

  return grid;
}

function createInitialBuildings(stage: StageData): Building[] {
  return stage.spawn_rules.map((rule, idx) => ({
    id: `b_${idx}_${rule.category}_${rule.pos[0]}_${rule.pos[1]}`,
    type: rule.type,
    category: rule.category,
    color: rule.color,
    pos: rule.pos,
    name: rule.name,
    icon: rule.icon || (rule.type === 'producer' ? '🌾' : '🏪'),
    demandCount: rule.type === 'consumer' ? 1 : 0,
    maxDemand: 6,
    overloadTime: 0,
    demandIntervalSec: rule.demand_interval_sec || 6.0,
    lastDemandTime: 0,
    spawnTimeSec: rule.time_sec,
    isActive: rule.time_sec === 0,
    requiresItem: rule.requires_item,
    storedItems: 0,
  }));
}

export function useGameSimulation(initialStage: StageData) {
  const [stage, setStage] = useState<StageData>(initialStage);
  const [gridSize, setGridSize] = useState<[number, number]>(initialStage.grid_size);
  const [grid, setGrid] = useState<TileType[][]>(() => createInitialGrid(initialStage));
  const [resources, setResources] = useState(() => ({ ...initialStage.initial_resources }));
  const [buildings, setBuildings] = useState<Building[]>(() => createInitialBuildings(initialStage));
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [trafficLights, setTrafficLights] = useState<Map<string, TrafficLightData>>(new Map());

  // Game flow states
  const [score, setScore] = useState<number>(0);
  const [gameSpeed, setGameSpeed] = useState<number>(1); // 0 = pause, 1 = normal, 2 = fast, 3 = super
  const [elapsedSeconds, setElapsedSeconds] = useState<number>(0);
  const [pollutionLevel, setPollutionLevel] = useState<number>(() => initialStage.has_pollution_meter ? 15 : 0);
  const [activeTool, setActiveTool] = useState<ToolType>('road');
  const [showHeatmap, setShowHeatmap] = useState<boolean>(false);

  // Upgrade modal state
  const [upgradeModalOpen, setUpgradeModalOpen] = useState<boolean>(false);
  const [upgradeChoices, setUpgradeChoices] = useState<UpgradeCard[]>([]);

  // Result report state
  const [reportModalOpen, setReportModalOpen] = useState<boolean>(false);
  const [stageResult, setStageResult] = useState<StageResultStats | null>(null);

  // Bottleneck & Congestion Heatmap
  const [congestionMap, setCongestionMap] = useState<number[][]>(() => {
    const [cols, rows] = initialStage.grid_size;
    return Array.from({ length: cols }, () => Array.from({ length: rows }, () => 0));
  });
  const [peakBottleneck, setPeakBottleneck] = useState<{ pos: GridPosition; score: number } | null>(null);

  // Ref tracking latest state for requestAnimationFrame
  const stateRef = useRef({
    grid,
    resources,
    buildings,
    vehicles,
    trafficLights,
    congestionMap,
    peakBottleneck,
    score,
    elapsedSeconds,
    pollutionLevel,
    gameSpeed,
    stage,
    upgradeModalOpen,
    reportModalOpen,
    lastWeekCheck: 0,
  });

  // Keep stateRef up to date safely in effect
  useEffect(() => {
    stateRef.current = {
      grid,
      resources,
      buildings,
      vehicles,
      trafficLights,
      congestionMap,
      peakBottleneck,
      score,
      elapsedSeconds,
      pollutionLevel,
      gameSpeed,
      stage,
      upgradeModalOpen,
      reportModalOpen,
      lastWeekCheck: stateRef.current.lastWeekCheck,
    };
  }, [
    grid,
    resources,
    buildings,
    vehicles,
    trafficLights,
    congestionMap,
    peakBottleneck,
    score,
    elapsedSeconds,
    pollutionLevel,
    gameSpeed,
    stage,
    upgradeModalOpen,
    reportModalOpen,
  ]);

  // Load a new stage
  const loadStage = useCallback((newStage: StageData) => {
    setStage(newStage);
    const [cols, rows] = newStage.grid_size;
    setGridSize(newStage.grid_size);

    setGrid(createInitialGrid(newStage));
    setResources({ ...newStage.initial_resources });
    setScore(0);
    setElapsedSeconds(0);
    setPollutionLevel(newStage.has_pollution_meter ? 15 : 0);
    setVehicles([]);
    setTrafficLights(new Map());
    setUpgradeModalOpen(false);
    setReportModalOpen(false);
    setStageResult(null);
    setGameSpeed(1);

    const newCongestion: number[][] = Array.from({ length: cols }, () => 
      Array.from({ length: rows }, () => 0)
    );
    setCongestionMap(newCongestion);
    setPeakBottleneck(null);
    stateRef.current.lastWeekCheck = 0;

    setBuildings(createInitialBuildings(newStage));
  }, []);

  // Tool modifier handler (Place / Erase tiles)
  const handleModifyTile = useCallback((x: number, y: number, tool: ToolType, isRightClick: boolean = false) => {
    setGrid(prevGrid => {
      const currentTile = prevGrid[x]?.[y];
      if (!currentTile) return prevGrid;

      // Cannot overwrite active buildings
      const isBuilding = buildings.some(b => b.isActive && b.pos[0] === x && b.pos[1] === y);
      if (isBuilding) return prevGrid;

      const nextGrid = prevGrid.map(col => [...col]);

      // Right-click or 'eraser' tool -> Demolish & Refund
      if (isRightClick || tool === 'eraser') {
        if (currentTile === 'road' || currentTile === 'bus_lane') {
          // Refund road tile
          setResources(r => ({ ...r, road_tiles: r.road_tiles + 1 }));
          nextGrid[x][y] = 'empty';
          sounds.playRoadErase();
        } else if (currentTile === 'bridge') {
          // Refund bridge
          setResources(r => ({ ...r, bridges: r.bridges + 1 }));
          nextGrid[x][y] = 'water';
          sounds.playRoadErase();
        } else if (currentTile === 'tunnel') {
          // Refund tunnel
          setResources(r => ({ ...r, tunnels: r.tunnels + 1 }));
          nextGrid[x][y] = 'mountain';
          sounds.playRoadErase();
        } else if (currentTile === 'roundabout') {
          // Refund roundabout
          setResources(r => ({ ...r, roundabouts: r.roundabouts + 1 }));
          nextGrid[x][y] = 'empty';
          sounds.playRoadErase();
        }

        // If traffic light was here, remove and refund
        const tlKey = `${x},${y}`;
        if (trafficLights.has(tlKey)) {
          setTrafficLights(prev => {
            const next = new Map(prev);
            next.delete(tlKey);
            return next;
          });
          setResources(r => ({ ...r, traffic_lights: r.traffic_lights + 1 }));
        }

        return nextGrid;
      }

      // Tool: Road
      if (tool === 'road') {
        if (currentTile === 'empty' && resources.road_tiles > 0) {
          nextGrid[x][y] = 'road';
          setResources(r => ({ ...r, road_tiles: r.road_tiles - 1 }));
          sounds.playRoadDraw();
        } else if (currentTile === 'water' && resources.bridges > 0) {
          // Auto-bridge on water if bridge resource is available
          nextGrid[x][y] = 'bridge';
          setResources(r => ({ ...r, bridges: r.bridges - 1 }));
          sounds.playRoadDraw();
        } else if (currentTile === 'mountain' && resources.tunnels > 0) {
          // Auto-tunnel through mountain if tunnel resource is available
          nextGrid[x][y] = 'tunnel';
          setResources(r => ({ ...r, tunnels: r.tunnels - 1 }));
          sounds.playRoadDraw();
        }
      }

      // Tool: Bridge
      if (tool === 'bridge' && currentTile === 'water' && resources.bridges > 0) {
        nextGrid[x][y] = 'bridge';
        setResources(r => ({ ...r, bridges: r.bridges - 1 }));
        sounds.playRoadDraw();
      }

      // Tool: Tunnel
      if (tool === 'tunnel' && currentTile === 'mountain' && resources.tunnels > 0) {
        nextGrid[x][y] = 'tunnel';
        setResources(r => ({ ...r, tunnels: r.tunnels - 1 }));
        sounds.playRoadDraw();
      }

      // Tool: Roundabout
      if (tool === 'roundabout' && resources.roundabouts > 0) {
        if (currentTile === 'empty' || currentTile === 'road') {
          if (currentTile === 'road') {
            // Refund existing road tile
            setResources(r => ({ ...r, road_tiles: r.road_tiles + 1 }));
          }
          nextGrid[x][y] = 'roundabout';
          setResources(r => ({ ...r, roundabouts: r.roundabouts - 1 }));
          sounds.playRoadDraw();
        }
      }

      // Tool: Bus Lane
      if (tool === 'bus_lane' && resources.bus_lanes > 0) {
        if (currentTile === 'empty' || currentTile === 'road') {
          nextGrid[x][y] = 'bus_lane';
          setResources(r => ({ ...r, bus_lanes: r.bus_lanes - 1 }));
          sounds.playRoadDraw();
        }
      }

      // Tool: Traffic Light
      if (tool === 'traffic_light' && resources.traffic_lights > 0) {
        if (currentTile === 'road' || currentTile === 'bus_lane') {
          const tlKey = `${x},${y}`;
          if (!trafficLights.has(tlKey)) {
            setTrafficLights(prev => {
              const next = new Map(prev);
              next.set(tlKey, {
                pos: [x, y],
                state: 'NS_GREEN',
                timer: 0,
                interval: 4.0, // 4 sec cycle
              });
              return next;
            });
            setResources(r => ({ ...r, traffic_lights: r.traffic_lights - 1 }));
            sounds.playRoadDraw();
          }
        }
      }

      return nextGrid;
    });
  }, [buildings, resources, trafficLights]);

  // Handle Weekly Upgrade Selection
  const handleSelectUpgrade = useCallback((card: UpgradeCard) => {
    sounds.playUpgrade();
    setResources(prev => {
      const next = { ...prev };
      if (card.reward.road_tiles) next.road_tiles += card.reward.road_tiles;
      if (card.reward.bridges) next.bridges += card.reward.bridges;
      if (card.reward.tunnels) next.tunnels += card.reward.tunnels;
      if (card.reward.roundabouts) next.roundabouts += card.reward.roundabouts;
      if (card.reward.traffic_lights) next.traffic_lights += card.reward.traffic_lights;
      if (card.reward.bus_lanes) next.bus_lanes += card.reward.bus_lanes;
      return next;
    });
    setUpgradeModalOpen(false);
  }, []);

  // Main Simulation Loop
  useEffect(() => {
    let lastTime = performance.now();
    let animId: number;

    const tick = (currentTime: number) => {
      const deltaSec = Math.min((currentTime - lastTime) / 1000, 0.1);
      lastTime = currentTime;

      const {
        grid: currGrid,
        buildings: currBuildings,
        vehicles: currVehicles,
        trafficLights: currTrafficLights,
        congestionMap: currCongestion,
        gameSpeed: currSpeed,
        stage: currStage,
        elapsedSeconds: currElapsed,
        upgradeModalOpen: isUpgradeOpen,
        reportModalOpen: isReportOpen,
        lastWeekCheck,
      } = stateRef.current;

      // If paused or modal open, do not advance physics
      if (currSpeed === 0 || isUpgradeOpen || isReportOpen) {
        animId = requestAnimationFrame(tick);
        return;
      }

      const simDelta = deltaSec * currSpeed;
      const nextElapsed = currElapsed + simDelta;
      setElapsedSeconds(nextElapsed);

      // 1. Weekly Upgrade Trigger: Every 60 seconds of game time (1 in-game week)
      const currentWeekNumber = Math.floor(nextElapsed / 60);
      if (currentWeekNumber > lastWeekCheck && nextElapsed > 15) {
        stateRef.current.lastWeekCheck = currentWeekNumber;
        sounds.playWeeklyUpgrade();
        setUpgradeChoices(getRandomUpgrades(3));
        setUpgradeModalOpen(true);
      }

      // 2. Activate scheduled buildings according to spawn rules
      const updatedBuildings = currBuildings.map(b => {
        if (!b.isActive && nextElapsed >= b.spawnTimeSec) {
          sounds.playPinPop();
          return { ...b, isActive: true };
        }
        return b;
      });

      // 3. Update Demand Pins & Overload Timers on Consumer/Hub Buildings
      let gameOverTriggered = false;
      const newBuildingsState = updatedBuildings.map(b => {
        if (!b.isActive) return b;

        let nextDemandCount = b.demandCount;
        let nextOverloadTime = b.overloadTime;
        let nextLastDemand = b.lastDemandTime;

        if (b.type === 'consumer' || b.type === 'hub') {
          // Demand spawn interval
          if (nextElapsed - nextLastDemand >= b.demandIntervalSec) {
            nextLastDemand = nextElapsed;
            if (nextDemandCount < b.maxDemand) {
              nextDemandCount += 1;
              sounds.playPinPop();
            }
          }

          // Overload check
          if (nextDemandCount >= 5) {
            nextOverloadTime += simDelta;
            if (nextOverloadTime > 5.0 && Math.floor(nextOverloadTime * 2) % 4 === 0) {
              sounds.playWarning();
            }

            if (nextOverloadTime >= currStage.clear_condition.max_overload_time) {
              gameOverTriggered = true;
            }
          } else if (nextOverloadTime > 0) {
            // Calm down overload if demand is reduced
            nextOverloadTime = Math.max(0, nextOverloadTime - simDelta * 0.8);
          }
        }

        return {
          ...b,
          demandCount: nextDemandCount,
          overloadTime: nextOverloadTime,
          lastDemandTime: nextLastDemand,
        };
      });

      // Check Traffic Paralysis Game Over
      if (gameOverTriggered && !stateRef.current.reportModalOpen) {
        sounds.playTrafficJam();
        const [cols, rows] = currStage.grid_size;
        let highestCong = 0;
        let highestTile: GridPosition = [Math.floor(cols / 2), Math.floor(rows / 2)];
        for (let x = 0; x < cols; x++) {
          for (let y = 0; y < rows; y++) {
            if ((currCongestion[x]?.[y] || 0) > highestCong) {
              highestCong = currCongestion[x][y];
              highestTile = [x, y];
            }
          }
        }

        setStageResult({
          stageId: currStage.stage_id,
          stageTitle: currStage.title,
          isSuccess: false,
          score: stateRef.current.score,
          targetScore: currStage.clear_condition.target_score,
          elapsedSeconds: nextElapsed,
          inGameDays: Math.floor(nextElapsed / 8.5) + 1,
          bottleneckTile: highestTile,
          bottleneckName: `(${highestTile[0]}, ${highestTile[1]}) 병목 교차로`,
          bottleneckWaitScore: highestCong,
          reason: 'traffic_paralysis',
        });
        setReportModalOpen(true);
        animId = requestAnimationFrame(tick);
        return;
      }

      // 4. Update Traffic Light Cycle Phases
      const updatedTrafficLights = new Map(currTrafficLights);
      updatedTrafficLights.forEach((tl, key) => {
        let newTimer = tl.timer + simDelta;
        let newState = tl.state;
        if (newTimer >= tl.interval) {
          newTimer = 0;
          newState = tl.state === 'NS_GREEN' ? 'EW_GREEN' : 'NS_GREEN';
        }
        updatedTrafficLights.set(key, {
          ...tl,
          timer: newTimer,
          state: newState,
        });
      });
      setTrafficLights(updatedTrafficLights);

      // 5. Update Congestion Heatmap Decay & Tracking
      const [cols, rows] = currStage.grid_size;
      const nextCongestion = currCongestion.map(col => col.map(val => Math.max(0, val - simDelta * 0.25)));

      // 6. Spawn Vehicles from Producers towards Consumers with active demand
      const updatedVehicles = [...currVehicles];

      // Group active vehicles by origin
      const vehiclesByOrigin = new Map<string, number>();
      updatedVehicles.forEach(v => {
        vehiclesByOrigin.set(v.originId, (vehiclesByOrigin.get(v.originId) || 0) + 1);
      });

      // Group consumers with active unserviced demands
      newBuildingsState.forEach(producer => {
        if (!producer.isActive || producer.type !== 'producer') return;

        const activeCount = vehiclesByOrigin.get(producer.id) || 0;
        const maxCapacity = producer.category === 'eco_bus' ? 2 : 3;

        if (activeCount < maxCapacity) {
          // Find consumer matching category or multi-stage logistics
          let candidateTarget: Building | undefined;

          if (currStage.stage_id === 'stage_02_logistics') {
            // Stage 2: Farm -> Processing Factory (Hub) -> Mart (Consumer)
            const hub = newBuildingsState.find(b => b.isActive && b.type === 'hub');
            const mart = newBuildingsState.find(b => b.isActive && b.type === 'consumer');

            if (producer.category === 'food' && hub && (hub.storedItems || 0) < 5) {
              candidateTarget = hub;
            } else if (mart && mart.demandCount > 0) {
              candidateTarget = mart;
            }
          } else {
            // Match same category
            candidateTarget = newBuildingsState.find(
              b => b.isActive && 
              (b.type === 'consumer' || b.type === 'hub') && 
              b.category === producer.category && 
              b.demandCount > 0
            );
          }

          if (candidateTarget) {
            // A* Pathfinding with congestion weighting
            const vType = producer.category === 'eco_bus' ? 'bus' : 
                          producer.category === 'emergency' ? 'firetruck' : 'car';

            const path = findPath(currGrid, producer.pos, candidateTarget.pos, nextCongestion, vType);

            if (path && path.length >= 2) {
              // Spawn vehicle!
              const newVehicle: Vehicle = {
                id: `veh_${Date.now()}_${Math.random().toString(36).substring(2, 6)}`,
                category: producer.category,
                color: producer.color,
                type: vType,
                originId: producer.id,
                targetId: candidateTarget.id,
                isReturn: false,
                pos: { x: path[0][0], y: path[0][1] },
                gridPos: path[0],
                path,
                pathIndex: 0,
                speed: vType === 'bus' ? 2.4 : vType === 'firetruck' ? 3.0 : 2.2,
                currentSpeed: 2.2,
                heading: Math.atan2(path[1][1] - path[0][1], path[1][0] - path[0][0]),
                state: 'moving',
                waitTime: 0,
                capacity: vType === 'bus' ? 4 : 1,
              };

              updatedVehicles.push(newVehicle);
              vehiclesByOrigin.set(producer.id, activeCount + 1);

              if (vType === 'firetruck') {
                sounds.playSiren();
              }
            }
          }
        }
      });

      // 7. Advance Vehicle Movement, AI collision avoidance & Delivery arrival
      let scoreIncrement = 0;
      let idleTimeAccumulator = 0;

      const survivingVehicles: Vehicle[] = [];

      for (let i = 0; i < updatedVehicles.length; i++) {
        const v = updatedVehicles[i];
        let targetWaypoint = v.path[v.pathIndex + 1];

        if (!targetWaypoint) {
          // Reached destination!
          if (!v.isReturn) {
            // Delivered item at destination!
            const targetBuilding = newBuildingsState.find(b => b.id === v.targetId);
            if (targetBuilding) {
              if (targetBuilding.type === 'consumer' && targetBuilding.demandCount > 0) {
                targetBuilding.demandCount = Math.max(0, targetBuilding.demandCount - 1);
                scoreIncrement += 1;
                sounds.playDelivery();
              } else if (targetBuilding.type === 'hub') {
                targetBuilding.storedItems = (targetBuilding.storedItems || 0) + 1;
                scoreIncrement += 1;
                sounds.playDelivery();
              }
            }

            // Reverse path to return home
            v.isReturn = true;
            v.path = [...v.path].reverse();
            v.pathIndex = 0;
            survivingVehicles.push(v);
          } else {
            // Returned to garage! Vehicle completed round trip
            continue;
          }
          continue;
        }

        // Check ahead for other vehicles to prevent bumper collisions
        let isBlocked = false;
        for (let j = 0; j < updatedVehicles.length; j++) {
          if (i === j) continue;
          const other = updatedVehicles[j];
          const distSq = (v.pos.x - other.pos.x) ** 2 + (v.pos.y - other.pos.y) ** 2;
          if (distSq < 0.65) {
            // If other vehicle is closer to the waypoint than v, v must wait
            const distV = (v.pos.x - targetWaypoint[0]) ** 2 + (v.pos.y - targetWaypoint[1]) ** 2;
            const distO = (other.pos.x - targetWaypoint[0]) ** 2 + (other.pos.y - targetWaypoint[1]) ** 2;
            if (distO < distV) {
              isBlocked = true;
              break;
            }
          }
        }

        // Check Traffic Light status at current or target tile
        const nextTileKey = `${targetWaypoint[0]},${targetWaypoint[1]}`;
        const tl = updatedTrafficLights.get(nextTileKey);
        if (tl) {
          const moveDx = targetWaypoint[0] - v.gridPos[0];
          const moveDy = targetWaypoint[1] - v.gridPos[1];
          // If vertical movement and light is EW_GREEN -> wait
          if (Math.abs(moveDy) > 0 && tl.state === 'EW_GREEN') {
            isBlocked = true;
          }
          // If horizontal movement and light is NS_GREEN -> wait
          if (Math.abs(moveDx) > 0 && tl.state === 'NS_GREEN') {
            isBlocked = true;
          }
        }

        if (isBlocked) {
          v.state = 'waiting';
          v.waitTime += simDelta;
          idleTimeAccumulator += simDelta;

          // Add to congestion heatmap
          const gx = Math.round(v.pos.x);
          const gy = Math.round(v.pos.y);
          if (gx >= 0 && gx < cols && gy >= 0 && gy < rows) {
            nextCongestion[gx][gy] = Math.min(10.0, (nextCongestion[gx][gy] || 0) + simDelta * 1.5);
          }
        } else {
          v.state = 'moving';
          const dx = targetWaypoint[0] - v.pos.x;
          const dy = targetWaypoint[1] - v.pos.y;
          const dist = Math.sqrt(dx * dx + dy * dy);

          // Update heading angle smoothly
          const targetHeading = Math.atan2(dy, dx);
          v.heading = targetHeading;

          const moveStep = v.speed * simDelta;
          if (dist <= moveStep) {
            // Reached this waypoint, step to next
            v.pos.x = targetWaypoint[0];
            v.pos.y = targetWaypoint[1];
            v.gridPos = targetWaypoint;
            v.pathIndex += 1;
          } else {
            // Interpolate position
            v.pos.x += (dx / dist) * moveStep;
            v.pos.y += (dy / dist) * moveStep;
            v.gridPos = [Math.round(v.pos.x), Math.round(v.pos.y)];
          }
        }

        survivingVehicles.push(v);
      }

      setVehicles(survivingVehicles);
      setBuildings(newBuildingsState);
      setCongestionMap(nextCongestion);

      // Track Peak Bottleneck
      let maxWait = 0;
      let maxCoord: GridPosition | null = null;
      for (let x = 0; x < cols; x++) {
        for (let y = 0; y < rows; y++) {
          if (nextCongestion[x][y] > maxWait) {
            maxWait = nextCongestion[x][y];
            maxCoord = [x, y];
          }
        }
      }
      if (maxCoord && maxWait > 1.5) {
        setPeakBottleneck({ pos: maxCoord, score: maxWait });
      }

      // Update Stage 4 Carbon Pollution
      if (currStage.has_pollution_meter) {
        setPollutionLevel(prev => {
          // Idling cars increase pollution, clear deliveries reduce pollution
          const pollutionDelta = idleTimeAccumulator * 0.15 - scoreIncrement * 0.4;
          const nextVal = Math.max(5, Math.min(100, prev + pollutionDelta));
          if (nextVal >= 100 && !stateRef.current.reportModalOpen) {
            sounds.playTrafficJam();
            setStageResult({
              stageId: currStage.stage_id,
              stageTitle: currStage.title,
              isSuccess: false,
              score: stateRef.current.score,
              targetScore: currStage.clear_condition.target_score,
              elapsedSeconds: nextElapsed,
              inGameDays: Math.floor(nextElapsed / 8.5) + 1,
              bottleneckTile: maxCoord,
              bottleneckName: maxCoord ? `(${maxCoord[0]}, ${maxCoord[1]}) 상습 정체구간` : '도심 교차로',
              bottleneckWaitScore: maxWait,
              pollutionLevel: nextVal,
              reason: 'pollution_overflow',
            });
            setReportModalOpen(true);
          }
          return nextVal;
        });
      }

      // Check Stage Clear Victory
      if (scoreIncrement > 0) {
        setScore(prev => {
          const newScore = prev + scoreIncrement;
          if (newScore >= currStage.clear_condition.target_score && !stateRef.current.reportModalOpen) {
            sounds.playVictory();
            confetti({
              particleCount: 100,
              spread: 70,
              origin: { y: 0.6 }
            });

            setStageResult({
              stageId: currStage.stage_id,
              stageTitle: currStage.title,
              isSuccess: true,
              score: newScore,
              targetScore: currStage.clear_condition.target_score,
              elapsedSeconds: nextElapsed,
              inGameDays: Math.floor(nextElapsed / 8.5) + 1,
              bottleneckTile: maxCoord,
              bottleneckName: maxCoord ? `(${maxCoord[0]}, ${maxCoord[1]}) 주요 교차로` : '중앙 연결로',
              bottleneckWaitScore: maxWait,
              pollutionLevel: stateRef.current.pollutionLevel,
              reason: 'target_reached',
            });
            setReportModalOpen(true);
          }
          return newScore;
        });
      }

      animId = requestAnimationFrame(tick);
    };

    animId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(animId);
  }, []);

  return {
    stage,
    gridSize,
    grid,
    resources,
    buildings,
    vehicles,
    trafficLights,
    score,
    gameSpeed,
    elapsedSeconds,
    pollutionLevel,
    activeTool,
    showHeatmap,
    upgradeModalOpen,
    upgradeChoices,
    reportModalOpen,
    stageResult,
    congestionMap,
    peakBottleneck,
    setGameSpeed,
    setActiveTool,
    setShowHeatmap,
    setReportModalOpen,
    setUpgradeModalOpen,
    handleModifyTile,
    handleSelectUpgrade,
    loadStage,
  };
}
