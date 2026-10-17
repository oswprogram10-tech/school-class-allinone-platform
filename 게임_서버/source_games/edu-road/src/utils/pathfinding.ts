import type { GridPosition, TileType } from '../types/game';

interface Node {
  x: number;
  y: number;
  g: number;
  h: number;
  f: number;
  parent: Node | null;
}

export function heuristic(a: GridPosition, b: GridPosition): number {
  // Manhattan distance
  return Math.abs(a[0] - b[0]) + Math.abs(a[1] - b[1]);
}

export function isPassable(
  grid: TileType[][],
  pos: GridPosition,
  targetPos: GridPosition,
  originPos: GridPosition
): boolean {
  const [x, y] = pos;
  const width = grid.length;
  const height = grid[0]?.length || 0;

  if (x < 0 || x >= width || y < 0 || y >= height) return false;

  // Origin or destination building tiles are passable for that specific trip
  if ((x === targetPos[0] && y === targetPos[1]) || (x === originPos[0] && y === originPos[1])) {
    return true;
  }

  const tile = grid[x][y];
  if (tile === 'road' || tile === 'bridge' || tile === 'tunnel' || tile === 'roundabout') {
    return true;
  }

  if (tile === 'bus_lane') {
    return true; // Both can pass, but bus gets massive speed / no congestion penalty
  }

  return false;
}

export function findPath(
  grid: TileType[][],
  start: GridPosition,
  goal: GridPosition,
  congestionMap: number[][],
  vehicleType: string = 'car'
): GridPosition[] | null {
  const width = grid.length;
  if (width === 0) return null;

  const openList: Node[] = [];
  const closedSet = new Set<string>();

  const startNode: Node = {
    x: start[0],
    y: start[1],
    g: 0,
    h: heuristic(start, goal),
    f: heuristic(start, goal),
    parent: null,
  };

  openList.push(startNode);

  const key = (x: number, y: number) => `${x},${y}`;

  const directions = [
    [0, -1], // Up
    [1, 0],  // Right
    [0, 1],  // Down
    [-1, 0], // Left
  ];

  while (openList.length > 0) {
    // Find node with lowest f
    let lowestIdx = 0;
    for (let i = 1; i < openList.length; i++) {
      if (openList[i].f < openList[lowestIdx].f) {
        lowestIdx = i;
      }
    }

    const current = openList.splice(lowestIdx, 1)[0];
    const currentKey = key(current.x, current.y);

    if (current.x === goal[0] && current.y === goal[1]) {
      // Reconstruct path
      const path: GridPosition[] = [];
      let curr: Node | null = current;
      while (curr !== null) {
        path.unshift([curr.x, curr.y]);
        curr = curr.parent;
      }
      return path;
    }

    closedSet.add(currentKey);

    for (const [dx, dy] of directions) {
      const nx = current.x + dx;
      const ny = current.y + dy;
      const neighborKey = key(nx, ny);

      if (closedSet.has(neighborKey)) continue;

      if (!isPassable(grid, [nx, ny], goal, start)) {
        continue;
      }

      // Cost calculation
      let stepCost = 1.0;
      const tile = grid[nx]?.[ny] || 'empty';

      // Congestion penalty
      const congestion = (congestionMap[nx]?.[ny] || 0);
      if (vehicleType === 'bus' && tile === 'bus_lane') {
        stepCost = 0.5; // Bus lane bonus for buses!
      } else {
        stepCost += congestion * 0.35; // Congestion penalty
      }

      // Roundabout encourages smooth routing
      if (tile === 'roundabout') {
        stepCost *= 0.8;
      }

      const g = current.g + stepCost;
      const h = heuristic([nx, ny], goal);
      const f = g + h;

      const existingOpen = openList.find(n => n.x === nx && n.y === ny);
      if (existingOpen) {
        if (g < existingOpen.g) {
          existingOpen.g = g;
          existingOpen.f = f;
          existingOpen.parent = current;
        }
      } else {
        openList.push({
          x: nx,
          y: ny,
          g,
          h,
          f,
          parent: current,
        });
      }
    }
  }

  return null; // No path found
}
