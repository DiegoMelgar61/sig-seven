// Extensión, encuadre y límites de cámara de un predio en Web Mercator (mosaicos de 512 px, como MapLibre).
import type { Geometry, Position } from './models';

// [oeste, sur, este, norte] en grados WGS84
export type BBox = [west: number, south: number, east: number, north: number];
export interface Size { width: number; height: number }
export interface Padding { top: number; right: number; bottom: number; left: number }

export interface CameraLimits {
  fitZoom: number;
  minZoom: number;
  maxZoom: number;
  maxBounds: BBox;
}

export const MAX_ZOOM = 20;
const TILE_SIZE = 512;
const MAX_LAT = 85.05;
const METERS_PER_DEG_LAT = 110574;
const METERS_PER_DEG_LON_EQUATOR = 111320;

function allPositions(geometry: Geometry): Position[] {
  switch (geometry.type) {
    case 'Point': return [geometry.coordinates];
    case 'LineString': return geometry.coordinates;
    case 'Polygon': return geometry.coordinates.flat();
    case 'MultiPolygon': return geometry.coordinates.flat(2);
  }
}

// Usa todas las partes y anillos: nunca un centroide ni solo el primer polígono
export function geometryBounds(geometry: Geometry | null): BBox | null {
  if (!geometry) return null;
  const points = allPositions(geometry);
  if (points.length === 0) return null;
  let [west, south, east, north] = [Infinity, Infinity, -Infinity, -Infinity];
  for (const [lon, lat] of points) {
    west = Math.min(west, lon);
    east = Math.max(east, lon);
    south = Math.min(south, lat);
    north = Math.max(north, lat);
  }
  return [west, south, east, north];
}

export function union(a: BBox, b: BBox): BBox {
  return [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[2], b[2]), Math.max(a[3], b[3])];
}

function clampBox([west, south, east, north]: BBox): BBox {
  return [Math.max(west, -180), Math.max(south, -MAX_LAT), Math.min(east, 180), Math.min(north, MAX_LAT)];
}

// Amplía cada lado en `ratio` veces el lado mayor del bbox, con un mínimo en metros
export function expandBounds(bbox: BBox, ratio: number, minMeters: number): BBox {
  const [west, south, east, north] = bbox;
  const lonScale = METERS_PER_DEG_LON_EQUATOR * Math.cos(((south + north) / 2) * (Math.PI / 180));
  const largestM = Math.max((east - west) * lonScale, (north - south) * METERS_PER_DEG_LAT);
  const marginM = Math.max(largestM * ratio, minMeters);
  const dLat = marginM / METERS_PER_DEG_LAT;
  const dLon = marginM / lonScale;
  return clampBox([west - dLon, south - dLat, east + dLon, north + dLat]);
}

const mercatorX = (lon: number) => (lon + 180) / 360;
const mercatorY = (lat: number) =>
  (180 - (180 / Math.PI) * Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360))) / 360;
const lonFromX = (x: number) => x * 360 - 180;
const latFromY = (y: number) => (360 / Math.PI) * Math.atan(Math.exp(((180 - y * 360) * Math.PI) / 180)) - 90;

// Zoom con el que el bbox entra en el área libre del contenedor; null si aún no hay tamaño real
export function fitZoom(bbox: BBox, size: Size, padding: Padding): number | null {
  const width = size.width - padding.left - padding.right;
  const height = size.height - padding.top - padding.bottom;
  if (width <= 0 || height <= 0) return null;
  const dx = (mercatorX(bbox[2]) - mercatorX(bbox[0])) * TILE_SIZE;
  const dy = (mercatorY(bbox[1]) - mercatorY(bbox[3])) * TILE_SIZE;
  const scale = Math.min(dx > 0 ? width / dx : Infinity, dy > 0 ? height / dy : Infinity);
  if (!Number.isFinite(scale)) return MAX_ZOOM;
  return Math.min(Math.max(Math.log2(scale), 0), MAX_ZOOM);
}

// Área geográfica que cubre una vista de `size` centrada en el bbox a cierto zoom
export function viewportAround(bbox: BBox, zoom: number, size: Size): BBox {
  const world = TILE_SIZE * 2 ** zoom;
  const cx = ((mercatorX(bbox[0]) + mercatorX(bbox[2])) / 2) * world;
  const cy = ((mercatorY(bbox[1]) + mercatorY(bbox[3])) / 2) * world;
  return clampBox([
    lonFromX((cx - size.width / 2) / world),
    latFromY((cy + size.height / 2) / world),
    lonFromX((cx + size.width / 2) / world),
    latFromY((cy - size.height / 2) / world),
  ]);
}

// minZoom = encuadre − 1; maxBounds = bbox + 50 % del lado mayor (≥ 250 m), ampliado para que la vista
// al zoom mínimo entre completa (si no, MapLibre forzaría un zoom mayor y recortaría el predio)
export function cameraLimits(bbox: BBox, size: Size, padding: Padding): CameraLimits | null {
  const fit = fitZoom(bbox, size, padding);
  if (fit === null) return null;
  const minZoom = Math.max(fit - 1, 0);
  const atMinZoom = viewportAround(bbox, minZoom, { width: size.width * 1.02, height: size.height * 1.02 });
  return { fitZoom: fit, minZoom, maxZoom: MAX_ZOOM, maxBounds: union(expandBounds(bbox, 0.5, 250), atMinZoom) };
}

// Exterior de la máscara: mucho mayor que cualquier vista permitida, también durante el cambio de predio
export function maskOuterBounds(bbox: BBox): BBox {
  return expandBounds(bbox, 10, 5000);
}
