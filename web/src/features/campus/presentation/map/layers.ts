// Fuentes y capas del visor (simbología provisional de W2; la clasificación por categoría llega en W3).
// Solo importa tipos de maplibre-gl; la biblioteca se carga únicamente en CampusMap.vue.
import type { LayerSpecification, StyleSpecification } from 'maplibre-gl';
import { maskOuterBounds, geometryBounds } from '../../domain/bounds';
import type { CampusCatalog } from '../../domain/catalog';
import { buildMask } from '../../domain/mask';
import type { Geometry } from '../../domain/models';

export const COLORS = {
  exterior: '#dfe3e8',
  campus: '#fbfaf7',
  boundary: '#1f3b5c',
  area: '#d8d2c4',
  areaLine: '#8c8270',
  road: '#b7bcc4',
  footpath: '#7d8591',
  point: '#c2410c',
};

export const SOURCES = ['campus', 'mask', 'element-areas', 'element-lines', 'element-points', 'paths'] as const;
export type SourceId = (typeof SOURCES)[number];

interface Feature {
  type: 'Feature';
  id?: number;
  geometry: Geometry;
  properties: Record<string, string>;
}
export interface FeatureCollection {
  type: 'FeatureCollection';
  features: Feature[];
}

const collection = (features: Feature[]): FeatureCollection => ({ type: 'FeatureCollection', features });

// Estilo local: fondo neutro sin teselas, glyphs ni imágenes externas (D-04)
export function baseStyle(): StyleSpecification {
  const empty = { type: 'geojson' as const, data: collection([]) };
  return {
    version: 8,
    sources: Object.fromEntries(SOURCES.map((id) => [id, { ...empty }])),
    layers: LAYERS,
  };
}

// Orden de abajo hacia arriba: la máscara cubre todo lo exterior y el límite queda por encima de ella
const LAYERS: LayerSpecification[] = [
  { id: 'background', type: 'background', paint: { 'background-color': COLORS.exterior } },
  { id: 'campus-fill', type: 'fill', source: 'campus', paint: { 'fill-color': COLORS.campus } },
  {
    id: 'paths-road',
    type: 'line',
    source: 'paths',
    filter: ['==', ['get', 'path_type'], 'VEHICULAR_INTERNO'],
    layout: { 'line-cap': 'round', 'line-join': 'round' },
    paint: { 'line-color': COLORS.road, 'line-width': ['interpolate', ['linear'], ['zoom'], 15, 2, 19, 9] },
  },
  {
    id: 'paths-footpath',
    type: 'line',
    source: 'paths',
    filter: ['!=', ['get', 'path_type'], 'VEHICULAR_INTERNO'],
    layout: { 'line-cap': 'round', 'line-join': 'round' },
    paint: {
      'line-color': COLORS.footpath,
      'line-width': ['interpolate', ['linear'], ['zoom'], 15, 0.6, 19, 2],
      'line-dasharray': [2, 1.5],
    },
  },
  { id: 'element-areas-fill', type: 'fill', source: 'element-areas', paint: { 'fill-color': COLORS.area, 'fill-opacity': 0.85 } },
  {
    id: 'element-areas-line',
    type: 'line',
    source: 'element-areas',
    paint: { 'line-color': COLORS.areaLine, 'line-width': ['interpolate', ['linear'], ['zoom'], 15, 0.4, 19, 1.4] },
  },
  { id: 'element-lines', type: 'line', source: 'element-lines', paint: { 'line-color': COLORS.areaLine, 'line-width': 1.5 } },
  {
    id: 'element-points',
    type: 'circle',
    source: 'element-points',
    paint: {
      'circle-color': COLORS.point,
      'circle-radius': ['interpolate', ['linear'], ['zoom'], 15, 2.5, 19, 5],
      'circle-stroke-color': '#ffffff',
      'circle-stroke-width': 1,
    },
  },
  { id: 'mask', type: 'fill', source: 'mask', paint: { 'fill-color': COLORS.exterior, 'fill-antialias': false } },
  { id: 'campus-boundary', type: 'line', source: 'campus', paint: { 'line-color': COLORS.boundary, 'line-width': 2 } },
];

// Reparte el catálogo en las fuentes del mapa; los elementos sin geometría quedan fuera solo del dibujo
export function sourceData(catalog: CampusCatalog): Record<SourceId, FeatureCollection> {
  const areas: Feature[] = [];
  const lines: Feature[] = [];
  const points: Feature[] = [];
  for (const element of catalog.elements) {
    if (!element.geometry) continue;
    const feature: Feature = {
      type: 'Feature',
      id: element.id,
      geometry: element.geometry,
      properties: { code: element.code, category: element.category },
    };
    if (element.geometry.type === 'Point') points.push(feature);
    else if (element.geometry.type === 'LineString') lines.push(feature);
    else areas.push(feature);
  }
  const zone = catalog.zone;
  const bbox = geometryBounds(zone.geometry);
  const mask = bbox ? buildMask(zone.geometry, maskOuterBounds(bbox)) : null;
  return {
    campus: collection(zone.geometry ? [{ type: 'Feature', id: zone.id, geometry: zone.geometry, properties: { code: zone.code } }] : []),
    mask: collection(mask ? [{ type: 'Feature', geometry: mask, properties: {} }] : []),
    'element-areas': collection(areas),
    'element-lines': collection(lines),
    'element-points': collection(points),
    paths: collection(
      catalog.paths.map((path) => ({
        type: 'Feature',
        id: path.id,
        geometry: path.geometry,
        properties: { path_type: path.pathType },
      })),
    ),
  };
}
