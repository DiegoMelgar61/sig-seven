// Datos sintéticos con la forma real de /api/infraestructura/ (no son datos universitarios).
import type { Position, Ring } from '../src/features/campus/domain/models';

export const square = (west: number, south: number, size: number): Ring => [
  [west, south],
  [west + size, south],
  [west + size, south + size],
  [west, south + size],
  [west, south],
];

// Predio de dos partes separadas, como MOD
export const MOD_WEST = square(-63.2, -17.78, 0.005);
export const MOD_EAST = square(-63.19, -17.78, 0.005);

const props = (extra: Record<string, unknown>) => ({
  verification_status: 'IMPORTADO',
  source: 'OSM',
  attribution: '© colaboradores de OpenStreetMap',
  source_ref: 'way/1',
  source_version: '3',
  ...extra,
});

export function zoneFeature(id: number, code: string, parts: Ring[][] = [[square(-63.2 + id, -17.78, 0.005)]]) {
  return {
    id,
    type: 'Feature',
    geometry: { type: 'MultiPolygon', coordinates: parts },
    properties: props({ code, name: `Predio ${code}`, campus: 'SCZ', area_m2: 250000, area_status: 'AVAILABLE' }),
  };
}

export const zonesBody = (...features: unknown[]) => ({ type: 'FeatureCollection', features });

export function elementFeature(id: number, zone: string, geometry: unknown, extra: Record<string, unknown> = {}) {
  return {
    id,
    type: 'Feature',
    geometry,
    properties: props({ code: `EL-${id}`, name: `Elemento ${id}`, zone, category: 'EDIFICIO', category_name: 'Edificio', ...extra }),
  };
}

export function pathFeature(id: number, zone: string, coordinates: Position[] = [[-63.2, -17.78], [-63.199, -17.779]]) {
  return {
    id,
    type: 'Feature',
    geometry: { type: 'LineString', coordinates },
    properties: props({ zone, path_type: 'PEATONAL', name: '', length_m: 10 }),
  };
}

export const page = (features: unknown[], next: string | null = null) => ({
  type: 'FeatureCollection',
  count: features.length,
  next,
  previous: null,
  features,
});

export const point = (lon = -63.198, lat = -17.778) => ({ type: 'Point', coordinates: [lon, lat] });
export const polygon = (ring: Ring = square(-63.199, -17.779, 0.001)) => ({ type: 'Polygon', coordinates: [ring] });

// fetch simulado: responde por ruta + query; registra las URL pedidas
export function fakeFetch(routes: Record<string, unknown | (() => unknown)>) {
  const calls: string[] = [];
  const impl = (async (input: RequestInfo | URL) => {
    const url = new URL(String(input));
    const key = `${url.pathname}${url.search}`;
    calls.push(key);
    const match = routes[key] ?? routes[url.pathname];
    if (match === undefined) return new Response('{}', { status: 404 });
    const body = typeof match === 'function' ? (match as () => unknown)() : match;
    if (body instanceof Response) return body;
    return new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } });
  }) as typeof fetch;
  return { impl, calls };
}

// Jerarquía con la forma de /api/infraestructura/categorias/ (lista no paginada)
export const categoriesBody = () => [
  { id: 1, code: 'EDIFICACION', name: 'Edificación', parent: null, geometry_kind: 'POLYGON' },
  { id: 2, code: 'EDIFICIO', name: 'Edificio', parent: 'EDIFICACION', geometry_kind: 'POLYGON' },
  { id: 3, code: 'BIBLIOTECA', name: 'Biblioteca', parent: 'EDIFICACION', geometry_kind: 'POINT' },
  { id: 4, code: 'AULA', name: 'Aula', parent: 'EDIFICACION', geometry_kind: 'POINT' },
  { id: 5, code: 'DEPORTE', name: 'Deporte', parent: null, geometry_kind: 'POLYGON' },
  { id: 6, code: 'CAMPO_DEPORTIVO', name: 'Campo deportivo', parent: 'DEPORTE', geometry_kind: 'POLYGON' },
  { id: 7, code: 'ACCESO', name: 'Acceso', parent: null, geometry_kind: 'POINT' },
  { id: 8, code: 'ENTRADA', name: 'Entrada', parent: 'ACCESO', geometry_kind: 'POINT' },
];
