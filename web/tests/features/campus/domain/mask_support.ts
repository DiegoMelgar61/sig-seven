// Comprobación independiente de la máscara: ¿la capa de relleno cubriría este punto? (regla par-impar por polígono)
import type { MultiPolygonGeometry, Position, Ring } from '../../../../src/features/campus/domain/models';

function inRing(ring: Ring, [x, y]: Position): boolean {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i, i += 1) {
    const [xi, yi] = ring[i]!;
    const [xj, yj] = ring[j]!;
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

export function maskCovers(mask: MultiPolygonGeometry, point: Position): boolean {
  return mask.coordinates.some(([shell, ...holes]) => inRing(shell!, point) && !holes.some((h) => inRing(h, point)));
}
