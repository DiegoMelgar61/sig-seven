// Máscara «exterior − predio»: oculta lo que está fuera del predio sin modificar su geometría.
//
// El área del predio es la regla par-impar de todos sus anillos (partes, huecos e islas). La máscara es su
// complemento dentro de un rectángulo: cada anillo de nivel par (rectángulo, huecos del predio) es un polígono
// relleno y sus hijos directos de nivel impar (partes del predio, islas) son sus huecos.
// MapLibre (geojson-vt) decide exterior y hueco por la POSICIÓN del anillo dentro del polígono, no por su giro:
// por eso no basta con invertir anillos. Igual se orientan según RFC 7946 (exterior antihorario, hueco horario).
import type { BBox } from './bounds';
import type { AreaGeometry, MultiPolygonGeometry, Ring } from './models';

// Área con signo en grados (positiva = antihoraria)
export function signedArea(ring: Ring): number {
  let sum = 0;
  for (let i = 0; i < ring.length - 1; i += 1) {
    const [x1, y1] = ring[i]!;
    const [x2, y2] = ring[i + 1]!;
    sum += x1 * y2 - x2 * y1;
  }
  return sum / 2;
}

function oriented(ring: Ring, counterClockwise: boolean): Ring {
  return signedArea(ring) > 0 === counterClockwise ? ring : [...ring].reverse();
}

function contains(ring: Ring, [x, y]: [number, number]): boolean {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i, i += 1) {
    const [xi, yi] = ring[i]!;
    const [xj, yj] = ring[j]!;
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

// Un punto representativo del anillo: el punto medio de su primer lado no degenerado evita usar
// un vértice compartido con otro anillo
function probe(ring: Ring): [number, number] {
  for (let i = 0; i < ring.length - 1; i += 1) {
    const [x1, y1] = ring[i]!;
    const [x2, y2] = ring[i + 1]!;
    if (x1 !== x2 || y1 !== y2) return [(x1 + x2) / 2, (y1 + y2) / 2];
  }
  return ring[0]!;
}

export function buildMask(zone: AreaGeometry | null, outer: BBox): MultiPolygonGeometry | null {
  if (!zone) return null;
  const parts = zone.type === 'Polygon' ? [zone.coordinates] : zone.coordinates;
  const rings = parts.flat().filter((r) => r.length >= 4 && signedArea(r) !== 0);
  if (rings.length === 0) return null;

  const [west, south, east, north] = outer;
  const box: Ring = [[west, south], [east, south], [east, north], [west, north], [west, south]];
  // Nivel de anidamiento = cuántos anillos del predio lo contienen (+1 por el rectángulo)
  const nodes = rings.map((ring) => ({ ring, probe: probe(ring), depth: 1, parent: -1 }));
  nodes.forEach((node, i) => {
    let parentDepth = 0;
    nodes.forEach((other, j) => {
      if (i === j || !contains(other.ring, node.probe)) return;
      node.depth += 1;
      // El contenedor directo es el más profundo de los que lo contienen
      const depth = nodes.filter((n, k) => k !== j && contains(n.ring, other.probe)).length + 1;
      if (depth > parentDepth) {
        parentDepth = depth;
        node.parent = j;
      }
    });
  });

  const shells = [{ ring: box, index: -1 }, ...nodes.flatMap((n, i) => (n.depth % 2 === 0 ? [{ ring: n.ring, index: i }] : []))];
  const coordinates = shells.map(({ ring, index }) => [
    oriented(ring, true),
    ...nodes.filter((n) => n.depth % 2 === 1 && n.parent === index).map((n) => oriented(n.ring, false)),
  ]);
  return { type: 'MultiPolygon', coordinates };
}
