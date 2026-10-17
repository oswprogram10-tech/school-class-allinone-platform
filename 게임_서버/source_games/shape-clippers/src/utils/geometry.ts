import polygonClipping from 'polygon-clipping';
import { Point } from '../types/game';

/**
 * Calculates the area of a polygon using the Shoelace formula (신발끈 공식)
 * Area = 0.5 * |sum(x_i * y_{i+1} - x_{i+1} * y_i)|
 */
export function calculatePolygonArea(points: Point[]): number {
  if (!points || points.length < 3) return 0;
  let sum = 0;
  const n = points.length;
  for (let i = 0; i < n; i++) {
    const j = (i + 1) % n;
    sum += points[i][0] * points[j][1] - points[j][0] * points[i][1];
  }
  return Math.abs(sum) * 0.5;
}

/**
 * Calculates the perimeter (둘레) of a polygon
 */
export function calculatePerimeter(points: Point[]): number {
  if (!points || points.length < 2) return 0;
  let perimeter = 0;
  const n = points.length;
  for (let i = 0; i < n; i++) {
    const j = (i + 1) % n;
    const dx = points[j][0] - points[i][0];
    const dy = points[j][1] - points[i][1];
    perimeter += Math.sqrt(dx * dx + dy * dy);
  }
  return perimeter;
}

/**
 * Calculates the centroid (무게중심) of a non-self-intersecting polygon.
 * Eyes and expressions are anchored to this position.
 */
export function calculateCentroid(points: Point[]): Point {
  if (!points || points.length === 0) return [0, 0];
  if (points.length < 3) {
    let sx = 0, sy = 0;
    points.forEach(([x, y]) => { sx += x; sy += y; });
    return [sx / points.length, sy / points.length];
  }

  let cx = 0;
  let cy = 0;
  let signedArea = 0;
  const n = points.length;

  for (let i = 0; i < n; i++) {
    const j = (i + 1) % n;
    const cross = points[i][0] * points[j][1] - points[j][0] * points[i][1];
    signedArea += cross;
    cx += (points[i][0] + points[j][0]) * cross;
    cy += (points[i][1] + points[j][1]) * cross;
  }

  signedArea *= 0.5;
  if (Math.abs(signedArea) < 1e-4) {
    // Fallback to vertex average
    let sx = 0, sy = 0;
    points.forEach(([x, y]) => { sx += x; sy += y; });
    return [sx / points.length, sy / points.length];
  }

  cx = cx / (6 * signedArea);
  cy = cy / (6 * signedArea);

  return [cx, cy];
}

/**
 * Transform a local point to world space
 */
export function localToWorld(
  point: Point,
  position: { x: number; y: number },
  rotationDeg: number
): Point {
  const rad = (rotationDeg * Math.PI) / 180;
  const cos = Math.cos(rad);
  const sin = Math.sin(rad);
  const [lx, ly] = point;
  const wx = lx * cos - ly * sin + position.x;
  const wy = lx * sin + ly * cos + position.y;
  return [wx, wy];
}

/**
 * Transform a world point to local space
 */
export function worldToLocal(
  point: Point,
  position: { x: number; y: number },
  rotationDeg: number
): Point {
  const rad = (-rotationDeg * Math.PI) / 180;
  const cos = Math.cos(rad);
  const sin = Math.sin(rad);
  const dx = point[0] - position.x;
  const dy = point[1] - position.y;
  const lx = dx * cos - dy * sin;
  const ly = dx * sin + dy * cos;
  return [lx, ly];
}

/**
 * Transform entire polygon to world space
 */
export function transformPolygon(
  polygon: Point[],
  position: { x: number; y: number },
  rotationDeg: number
): Point[] {
  return polygon.map((p) => localToWorld(p, position, rotationDeg));
}

/**
 * Format polygon for polygon-clipping GeoJSON format (requires closed ring: first pt === last pt)
 */
function toClosedRing(points: Point[]): [number, number][] {
  if (points.length === 0) return [];
  const ring = points.map((p) => [p[0], p[1]] as [number, number]);
  const first = ring[0];
  const last = ring[ring.length - 1];
  if (first[0] !== last[0] || first[1] !== last[1]) {
    ring.push([first[0], first[1]]);
  }
  return ring;
}

/**
 * Clean polygon vertices (remove sequential duplicates)
 */
function cleanRing(ring: [number, number][]): Point[] {
  if (ring.length === 0) return [];
  const res: Point[] = [];
  for (let i = 0; i < ring.length - 1; i++) {
    const cur = ring[i];
    const nxt = ring[i + 1];
    const distSq = (cur[0] - nxt[0]) ** 2 + (cur[1] - nxt[1]) ** 2;
    if (distSq > 0.5) {
      res.push([cur[0], cur[1]]);
    }
  }
  // Check closing point
  if (res.length > 2) {
    const first = res[0];
    const last = res[res.length - 1];
    const distSq = (first[0] - last[0]) ** 2 + (first[1] - last[1]) ** 2;
    if (distSq < 0.5) {
      res.pop();
    }
  }
  return res;
}

export interface ClipResult {
  mainPolygon: Point[];
  severedPieces: Point[][];
  totalPiecesCount: number;
}

/**
 * Boolean polygon clipping operation (Difference, Intersection, Union)
 */
export function clipPolygons(
  polyAWorld: Point[],
  polyBWorld: Point[],
  operation: 'difference_A_sub_B' | 'difference_B_sub_A' | 'intersection' | 'union'
): ClipResult | null {
  try {
    const ringA = toClosedRing(polyAWorld);
    const ringB = toClosedRing(polyBWorld);

    if (ringA.length < 4 || ringB.length < 4) {
      return null;
    }

    const geomA: [number, number][][][] = [[ringA]];
    const geomB: [number, number][][][] = [[ringB]];

    let rawMultiPolygon: [number, number][][][];

    switch (operation) {
      case 'difference_A_sub_B':
        rawMultiPolygon = polygonClipping.difference(geomA, geomB);
        break;
      case 'difference_B_sub_A':
        rawMultiPolygon = polygonClipping.difference(geomB, geomA);
        break;
      case 'intersection':
        rawMultiPolygon = polygonClipping.intersection(geomA, geomB);
        break;
      case 'union':
        rawMultiPolygon = polygonClipping.union(geomA, geomB);
        break;
    }

    if (!rawMultiPolygon || rawMultiPolygon.length === 0) {
      return {
        mainPolygon: [],
        severedPieces: [],
        totalPiecesCount: 0,
      };
    }

    // Extract all outer rings
    const allPieces: { polygon: Point[]; area: number }[] = [];

    for (const poly of rawMultiPolygon) {
      if (poly && poly.length > 0) {
        const outerRing = poly[0];
        const cleaned = cleanRing(outerRing);
        const area = calculatePolygonArea(cleaned);
        if (cleaned.length >= 3 && area > 20) {
          allPieces.push({ polygon: cleaned, area });
        }
      }
    }

    if (allPieces.length === 0) {
      return {
        mainPolygon: [],
        severedPieces: [],
        totalPiecesCount: 0,
      };
    }

    // Sort by area descending: the largest is the main body
    allPieces.sort((a, b) => b.area - a.area);

    const mainPolygon = allPieces[0].polygon;
    const severedPieces = allPieces.slice(1).map((p) => p.polygon);

    return {
      mainPolygon,
      severedPieces,
      totalPiecesCount: allPieces.length,
    };
  } catch (err) {
    console.error('Clipping error:', err);
    return null;
  }
}

/**
 * Checks if two polygons in world coordinates intersect
 */
export function checkIntersection(polyAWorld: Point[], polyBWorld: Point[]): Point[][] | null {
  try {
    const ringA = toClosedRing(polyAWorld);
    const ringB = toClosedRing(polyBWorld);
    if (ringA.length < 4 || ringB.length < 4) return null;

    const raw = polygonClipping.intersection([[ringA]], [[ringB]]);
    if (!raw || raw.length === 0) return null;

    const intersectionPieces: Point[][] = [];
    for (const poly of raw) {
      if (poly && poly.length > 0) {
        const cleaned = cleanRing(poly[0]);
        if (cleaned.length >= 3 && calculatePolygonArea(cleaned) > 10) {
          intersectionPieces.push(cleaned);
        }
      }
    }
    return intersectionPieces.length > 0 ? intersectionPieces : null;
  } catch {
    return null;
  }
}

/**
 * Validation engine: Calculates IoU accuracy against target silhouette.
 * Accuracy = Area(Player ∩ Target) / Area(Target)
 * Passes if fillRatio >= 0.88 (88%) and overflowRatio < 0.12 (12%)
 */
export function calculateIoU(
  playerWorldPoly: Point[],
  targetWorldPoly: Point[]
): {
  fillRatio: number;
  overflowRatio: number;
  accuracy: number;
  isSuccess: boolean;
  intersectionArea: number;
  targetArea: number;
  playerArea: number;
} {
  const targetArea = calculatePolygonArea(targetWorldPoly);
  const playerArea = calculatePolygonArea(playerWorldPoly);

  if (targetArea <= 0 || playerArea <= 0) {
    return {
      fillRatio: 0,
      overflowRatio: 0,
      accuracy: 0,
      isSuccess: false,
      intersectionArea: 0,
      targetArea,
      playerArea,
    };
  }

  const intersectResult = checkIntersection(playerWorldPoly, targetWorldPoly);
  let intersectionArea = 0;
  if (intersectResult) {
    for (const piece of intersectResult) {
      intersectionArea += calculatePolygonArea(piece);
    }
  }

  const fillRatio = Math.min(1, intersectionArea / targetArea);
  const overflow = Math.max(0, playerArea - intersectionArea);
  const overflowRatio = overflow / targetArea;

  const isSuccess = fillRatio >= 0.86 && overflowRatio < 0.14;

  return {
    fillRatio,
    overflowRatio,
    accuracy: fillRatio,
    isSuccess,
    intersectionArea,
    targetArea,
    playerArea,
  };
}

/**
 * Basic elementary geometry shapes
 */
export function createSquare(size: number): Point[] {
  const half = size / 2;
  return [
    [-half, -half],
    [half, -half],
    [half, half],
    [-half, half],
  ];
}

export function createRoundedRect(width: number, height: number, radius: number): Point[] {
  const hw = width / 2;
  const hh = height / 2;
  const r = Math.min(radius, hw, hh);
  const points: Point[] = [];
  const segments = 4;

  // Top-right corner
  for (let i = 0; i <= segments; i++) {
    const theta = (i / segments) * (Math.PI / 2);
    points.push([hw - r + r * Math.sin(theta), -hh + r - r * Math.cos(theta)]);
  }
  // Bottom-right corner
  for (let i = 0; i <= segments; i++) {
    const theta = (i / segments) * (Math.PI / 2);
    points.push([hw - r + r * Math.cos(theta), hh - r + r * Math.sin(theta)]);
  }
  // Bottom-left corner
  for (let i = 0; i <= segments; i++) {
    const theta = (i / segments) * (Math.PI / 2);
    points.push([-hw + r - r * Math.sin(theta), hh - r + r * Math.cos(theta)]);
  }
  // Top-left corner
  for (let i = 0; i <= segments; i++) {
    const theta = (i / segments) * (Math.PI / 2);
    points.push([-hw + r - r * Math.cos(theta), -hh + r - r * Math.sin(theta)]);
  }

  return points;
}

export function createCircle(radius: number, segments = 32): Point[] {
  const points: Point[] = [];
  for (let i = 0; i < segments; i++) {
    const theta = (i / segments) * 2 * Math.PI;
    points.push([radius * Math.cos(theta), radius * Math.sin(theta)]);
  }
  return points;
}

export function createRightTriangle(base: number, height: number): Point[] {
  // Centered roughly around centroid
  const cx = base / 3;
  const cy = height / 3;
  return [
    [-cx, -cy],
    [base - cx, -cy],
    [-cx, height - cy],
  ];
}

export function createEquilateralTriangle(side: number): Point[] {
  const h = (Math.sqrt(3) / 2) * side;
  const cy = h / 3;
  const half = side / 2;
  return [
    [0, -h + cy],
    [half, cy],
    [-half, cy],
  ];
}

export function createTrapezoid(topW: number, bottomW: number, height: number): Point[] {
  const hh = height / 2;
  const htw = topW / 2;
  const hbw = bottomW / 2;
  return [
    [-htw, -hh],
    [htw, -hh],
    [hbw, hh],
    [-hbw, hh],
  ];
}

export function createParallelogram(width: number, height: number, skew: number): Point[] {
  const hw = width / 2;
  const hh = height / 2;
  return [
    [-hw + skew, -hh],
    [hw + skew, -hh],
    [hw - skew, hh],
    [-hw - skew, hh],
  ];
}

/**
 * Format an area ratio into kid-friendly fractions (e.g. 0.75 -> 3/4)
 */
export function formatAsFraction(ratio: number): {
  fractionText: string;
  percentageText: string;
  percentage: number;
  numerator: number;
  denominator: number;
} {
  const percentage = Math.round(ratio * 100);
  const commonFractions = [
    { num: 1, den: 8, val: 1 / 8 },
    { num: 1, den: 4, val: 1 / 4 },
    { num: 3, den: 8, val: 3 / 8 },
    { num: 1, den: 3, val: 1 / 3 },
    { num: 1, den: 2, val: 1 / 2 },
    { num: 5, den: 8, val: 5 / 8 },
    { num: 2, den: 3, val: 2 / 3 },
    { num: 3, den: 4, val: 3 / 4 },
    { num: 7, den: 8, val: 7 / 8 },
    { num: 1, den: 1, val: 1.0 },
  ];

  let best = commonFractions[commonFractions.length - 1];
  let minDiff = 999;
  for (const f of commonFractions) {
    const diff = Math.abs(f.val - ratio);
    if (diff < minDiff) {
      minDiff = diff;
      best = f;
    }
  }

  // If close enough (< 4% diff), show fraction
  if (minDiff < 0.04) {
    if (best.den === 1) {
      return {
        fractionText: '1 (전체)',
        percentageText: `${percentage}%`,
        percentage,
        numerator: 1,
        denominator: 1,
      };
    }
    return {
      fractionText: `${best.num}/${best.den}`,
      percentageText: `${percentage}%`,
      percentage,
      numerator: best.num,
      denominator: best.den,
    };
  }

  return {
    fractionText: `약 ${(ratio).toFixed(2)}`,
    percentageText: `${percentage}%`,
    percentage,
    numerator: Math.round(ratio * 10),
    denominator: 10,
  };
}
