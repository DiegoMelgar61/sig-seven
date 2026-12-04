// Etiquetas del mapa: solo nombres informativos, con caracteres que cubren los glyphs locales, y su nivel por zoom.
// Nunca se inventan nombres: lo que no pasa los filtros simplemente no se rotula.
import { signedArea } from './mask';
import type { AreaGeometry, Position, Ring, SpatialElement } from './models';

// Rangos Unicode publicados en public/glyphs (ver scripts/fetch_glyphs.mjs): Latin-1 y puntuación general
export const GLYPH_RANGES: readonly (readonly [number, number])[] = [
  [0, 255],
  [8192, 8447],
];

export type LabelTier = 'major' | 'minor' | 'point';

// Zoom mínimo por nivel: general (edificios grandes), intermedio (resto de edificios y áreas), cercano (puntos)
export const TIER_MIN_ZOOM: Record<LabelTier, number> = { major: 15, minor: 17, point: 17.5 };
// Superficie desde la que un área se rotula en el nivel general
export const MAJOR_AREA_M2 = 1000;
// Un nombre repetido en tantos elementos del predio es genérico («Portón de acceso al predio»)
export const REPEATED_NAME_LIMIT = 3;

const covered = (char: string) => {
  const code = char.codePointAt(0)!;
  return GLYPH_RANGES.some(([from, to]) => code >= from && code <= to);
};

// Normaliza (NFC, espacios) y quita tildes solo a los caracteres sin glyph; si aun así falta alguno, no hay etiqueta
export function labelText(name: string): string | null {
  const clean = name.normalize('NFC').replace(/[\u0000-\u001f\u007f-\u009f\s]+/g, ' ').trim();
  if (!clean) return null;
  const text = [...clean].map((c) => (covered(c) ? c : c.normalize('NFD').replace(/\p{M}/gu, ''))).join('');
  return [...text].every(covered) ? text : null;
}

const fold = (value: string) => value.normalize('NFD').replace(/\p{M}/gu, '').trim().toLowerCase();

// Descripciones genéricas asignadas por la importación (no son nombres propios); se repiten entre campus
const GENERIC_NAMES = new Set(['porton de acceso al predio']);

// Registro sin nombre propio: vacío, «sin nombre» o con la referencia OSM como nombre (la ficha lo trata como pendiente)
export function isUnnamed(name: string): boolean {
  const folded = fold(name);
  return !folded || /\b(way|node|relation)\/\d+/.test(folded) || folded.includes('sin nombre');
}

// Rechaza nombres de relleno de la importación y nombres que solo repiten la categoría
export function isInformativeName(name: string, categoryName = ''): boolean {
  const folded = fold(name);
  if (isUnnamed(name)) return false;
  if (GENERIC_NAMES.has(folded)) return false;
  return folded !== fold(categoryName);
}

const insideRings = ([x, y]: Position, rings: Ring[]) => {
  let inside = false;
  for (const ring of rings) {
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const [xi, yi] = ring[i]!;
      const [xj, yj] = ring[j]!;
      if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
    }
  }
  return inside;
};

// Punto interior del área (parte mayor): centroide si cae dentro; si no, centro del tramo más ancho a su latitud
export function interiorPoint(geometry: AreaGeometry): Position {
  const parts = geometry.type === 'Polygon' ? [geometry.coordinates] : geometry.coordinates;
  const part = parts.reduce((best, p) => (Math.abs(signedArea(p[0]!)) > Math.abs(signedArea(best[0]!)) ? p : best));
  // Coordenadas relativas al primer vértice: con valores absolutos (~-63, -17) la cancelación desplaza el centroide metros
  const [ox, oy] = part[0]![0]!;
  const outer: Ring = part[0]!.map(([x, y]) => [x - ox, y - oy]);
  const area = signedArea(outer);
  let cx = 0;
  let cy = 0;
  if (area !== 0) {
    for (let i = 0; i < outer.length - 1; i++) {
      const [x0, y0] = outer[i]!;
      const [x1, y1] = outer[i + 1]!;
      const cross = x0 * y1 - x1 * y0;
      cx += (x0 + x1) * cross;
      cy += (y0 + y1) * cross;
    }
    cx /= 6 * area;
    cy /= 6 * area;
  } else {
    for (const [x, y] of outer) {
      cx += x / outer.length;
      cy += y / outer.length;
    }
  }
  cx += ox;
  cy += oy;
  if (insideRings([cx, cy], part)) return [cx, cy];
  const xs: number[] = [];
  for (const ring of part) {
    for (let i = 0; i < ring.length - 1; i++) {
      const [x0, y0] = ring[i]!;
      const [x1, y1] = ring[i + 1]!;
      if (y0 > cy !== y1 > cy) xs.push(x0 + ((cy - y0) * (x1 - x0)) / (y1 - y0));
    }
  }
  xs.sort((a, b) => a - b);
  let best: Position = part[0]![0]!;
  let width = -1;
  for (let i = 0; i + 1 < xs.length; i += 2) {
    if (xs[i + 1]! - xs[i]! > width) {
      width = xs[i + 1]! - xs[i]!;
      best = [(xs[i]! + xs[i + 1]!) / 2, cy];
    }
  }
  return best;
}

export interface LabelCandidate {
  element: SpatialElement;
  text: string;
  tier: LabelTier;
  // Menor = más prioridad ante colisiones (symbol-sort-key): áreas grandes primero
  rank: number;
  position: Position;
}

export function labelCandidates(elements: readonly SpatialElement[]): LabelCandidate[] {
  const repeats = new Map<string, number>();
  for (const element of elements) repeats.set(fold(element.name), (repeats.get(fold(element.name)) ?? 0) + 1);
  const result: LabelCandidate[] = [];
  for (const element of elements) {
    const { geometry } = element;
    if (!geometry || geometry.type === 'LineString') continue;
    if (!isInformativeName(element.name, element.categoryName)) continue;
    if ((repeats.get(fold(element.name)) ?? 0) >= REPEATED_NAME_LIMIT) continue;
    const text = labelText(element.name);
    if (!text) continue;
    if (geometry.type === 'Point') {
      result.push({ element, text, tier: 'point', rank: 0, position: geometry.coordinates });
    } else {
      const area = element.areaM2 ?? 0;
      const tier = area >= MAJOR_AREA_M2 ? 'major' : 'minor';
      result.push({ element, text, tier, rank: -area, position: interiorPoint(geometry) });
    }
  }
  return result;
}
