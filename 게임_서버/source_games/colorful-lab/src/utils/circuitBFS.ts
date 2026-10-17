// Circuit BFS / Flood-Fill Pathfinding for Chapter 4 Electricity Puzzle
// Analyzes conductivity grid to determine if current flows from Battery (+) through Devices to Battery (-)

export interface GridCell {
  x: number;
  y: number;
  isConductive: boolean;
  isInsulator: boolean;
  isWaterHazard: boolean;
  hasDevice?: string; // object id e.g. 'bulb', 'motor_fan', 'battery_pos', 'battery_neg'
}

export interface CircuitAnalysisResult {
  isClosedCircuit: boolean;
  poweredDevices: string[];
  isShortCircuit: boolean;
  hazardTriggered: boolean;
  activePathCells: Set<string>;
}

export class CircuitSimulator {
  public gridSizeX: number;
  public gridSizeY: number;
  public cellSize: number;
  public grid: Map<string, GridCell>;

  constructor(width: number = 800, height: number = 600, cellSize: number = 20) {
    this.cellSize = cellSize;
    this.gridSizeX = Math.ceil(width / cellSize);
    this.gridSizeY = Math.ceil(height / cellSize);
    this.grid = new Map();
  }

  private getKey(x: number, y: number): string {
    return `${x},${y}`;
  }

  public resetGrid() {
    this.grid.clear();
  }

  // Paint a stroke of conductor or insulator onto the grid
  public paintCell(worldX: number, worldY: number, radius: number, isConductive: boolean, isInsulator: boolean) {
    const centerGx = Math.floor(worldX / this.cellSize);
    const centerGy = Math.floor(worldY / this.cellSize);
    const cellRadius = Math.max(1, Math.ceil(radius / this.cellSize));

    for (let dy = -cellRadius; dy <= cellRadius; dy++) {
      for (let dx = -cellRadius; dx <= cellRadius; dx++) {
        if (dx * dx + dy * dy <= cellRadius * cellRadius) {
          const gx = centerGx + dx;
          const gy = centerGy + dy;
          if (gx >= 0 && gx < this.gridSizeX && gy >= 0 && gy < this.gridSizeY) {
            const key = this.getKey(gx, gy);
            const existing = this.grid.get(key) || {
              x: gx,
              y: gy,
              isConductive: false,
              isInsulator: false,
              isWaterHazard: false,
            };

            if (isInsulator) {
              existing.isInsulator = true;
              existing.isConductive = false;
            } else if (isConductive) {
              // If it's insulated over a water hazard, it's safe!
              existing.isConductive = true;
            } else {
              // Eraser
              existing.isConductive = false;
              existing.isInsulator = false;
            }

            this.grid.set(key, existing);
          }
        }
      }
    }
  }

  // Mark hazard areas (like wet water puddle that causes short if not insulated)
  public setHazardArea(x: number, y: number, w: number, h: number) {
    const minGx = Math.floor(x / this.cellSize);
    const maxGx = Math.ceil((x + w) / this.cellSize);
    const minGy = Math.floor(y / this.cellSize);
    const maxGy = Math.ceil((y + h) / this.cellSize);

    for (let gy = minGy; gy < maxGy; gy++) {
      for (let gx = minGx; gx < maxGx; gx++) {
        const key = this.getKey(gx, gy);
        const cell = this.grid.get(key) || {
          x: gx,
          y: gy,
          isConductive: false,
          isInsulator: false,
          isWaterHazard: true,
        };
        cell.isWaterHazard = true;
        this.grid.set(key, cell);
      }
    }
  }

  // Check circuit connectivity using BFS
  public analyzeCircuit(
    posTerminal: { x: number; y: number; width: number; height: number },
    negTerminal: { x: number; y: number; width: number; height: number },
    devices: { id: string; x: number; y: number; width: number; height: number }[]
  ): CircuitAnalysisResult {
    const startCells: [number, number][] = [];
    const targetNegCells = new Set<string>();
    const deviceCells = new Map<string, Set<string>>();

    // Helper to get all grid keys for a rectangle
    const getRectGridKeys = (rect: { x: number; y: number; width: number; height: number }) => {
      const keys: [number, number][] = [];
      const minGx = Math.floor(rect.x / this.cellSize);
      const maxGx = Math.ceil((rect.x + rect.width) / this.cellSize);
      const minGy = Math.floor(rect.y / this.cellSize);
      const maxGy = Math.ceil((rect.y + rect.height) / this.cellSize);

      for (let gy = minGy; gy <= maxGy; gy++) {
        for (let gx = minGx; gx <= maxGx; gx++) {
          keys.push([gx, gy]);
        }
      }
      return keys;
    };

    // Positive terminal cells
    getRectGridKeys(posTerminal).forEach(([gx, gy]) => {
      startCells.push([gx, gy]);
    });

    // Negative terminal cells
    getRectGridKeys(negTerminal).forEach(([gx, gy]) => {
      targetNegCells.add(this.getKey(gx, gy));
    });

    // Device cells
    devices.forEach((dev) => {
      const devKeys = new Set<string>();
      getRectGridKeys(dev).forEach(([gx, gy]) => {
        devKeys.add(this.getKey(gx, gy));
      });
      deviceCells.set(dev.id, devKeys);
    });

    // BFS Queue
    const queue: [number, number][] = [...startCells];
    const visited = new Set<string>();
    startCells.forEach(([gx, gy]) => visited.add(this.getKey(gx, gy)));

    const activePathCells = new Set<string>();
    let reachedNeg = false;
    let hazardTriggered = false;
    const reachedDevices = new Set<string>();

    const dirs = [
      [1, 0], [-1, 0], [0, 1], [0, -1],
      [1, 1], [1, -1], [-1, 1], [-1, -1], // 8-connectivity for smooth drawing
    ];

    while (queue.length > 0) {
      const [curGx, curGy] = queue.shift()!;
      const curKey = this.getKey(curGx, curGy);
      activePathCells.add(curKey);

      // Check if reached negative terminal
      if (targetNegCells.has(curKey)) {
        reachedNeg = true;
      }

      // Check if touched any device
      deviceCells.forEach((cells, devId) => {
        if (cells.has(curKey)) {
          reachedDevices.add(devId);
        }
      });

      // Explore neighbors
      for (const [dx, dy] of dirs) {
        const nx = curGx + dx;
        const ny = curGy + dy;
        const nKey = this.getKey(nx, ny);

        if (visited.has(nKey)) continue;

        // Neighbor must be valid grid coordinate
        if (nx < 0 || nx >= this.gridSizeX || ny < 0 || ny >= this.gridSizeY) continue;

        const cell = this.grid.get(nKey);
        const isDeviceOrTerminal = targetNegCells.has(nKey) || Array.from(deviceCells.values()).some((s) => s.has(nKey));

        if (cell?.isWaterHazard && !cell.isInsulator && cell.isConductive) {
          hazardTriggered = true;
        }

        // Cell is walkable in circuit if it has conductive paint OR is terminal/device
        if ((cell && cell.isConductive && !cell.isInsulator) || isDeviceOrTerminal) {
          visited.add(nKey);
          queue.push([nx, ny]);
        }
      }
    }

    const isClosedCircuit = reachedNeg && reachedDevices.size > 0 && !hazardTriggered;
    const isShortCircuit = reachedNeg && reachedDevices.size === 0;

    return {
      isClosedCircuit,
      poweredDevices: isClosedCircuit ? Array.from(reachedDevices) : [],
      isShortCircuit,
      hazardTriggered,
      activePathCells,
    };
  }
}
