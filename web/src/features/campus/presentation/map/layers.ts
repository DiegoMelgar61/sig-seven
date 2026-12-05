// Fuentes, simbología temática y capas del visor (W3). Solo importa tipos de maplibre-gl; la biblioteca se carga
// únicamente en CampusMap.vue.
import type { ExpressionSpecification, FilterSpecification, LayerSpecification, StyleSpecification } from 'maplibre-gl';
import { maskOuterBounds, geometryBounds } from '../../domain/bounds';
import type { CampusCatalog } from '../../domain/catalog';
import { OTHER_GROUP, type CategoryIndex } from '../../domain/classification';
import { labelCandidates, TIER_MIN_ZOOM, type LabelTier } from '../../domain/labels';
import type { LayerVisibility } from '../../domain/layer_filters';
import { buildMask } from '../../domain/mask';
import type { Geometry, SpatialElement } from '../../domain/models';

export const COLORS = {
  exterior: '#dfe3e8',
  campus: '#fbfaf7',
  // Mismo azul de zonas que la app móvil (mobile/lib/features/campus/presentation/map_style.dart)
  boundary: '#1565c0',
  road: '#a1887f',
  footpath: '#2e7d32',
  labelInk: '#33291f',
  halo: '#ffffff',
  // Color de selección aprobado (mismo que la app móvil)
  selection: '#ff8f00',
};

export interface GroupStyle {
  fill: string;
  outline: string;
  point: string;
}

// Correspondencia de presentación explícita: categoría raíz del backend → colores. El orden es el de panel y leyenda.
// Una raíz nueva en la base de datos se muestra igual, con el estilo de OTROS, hasta que se le asigne uno aquí.
export const GROUP_STYLES: Record<string, GroupStyle> = {
  EDIFICACION: { fill: '#e6dfd2', outline: '#8d7b68', point: '#6d4c41' },
  DEPORTE: { fill: '#a5d6a7', outline: '#43a047', point: '#2e7d32' },
  AREA_VERDE: { fill: '#dcedc8', outline: '#9ccc65', point: '#689f38' },
  SERVICIO: { fill: '#d5d9de', outline: '#8a939c', point: '#00838f' },
  ALIMENTACION: { fill: '#ffe0b2', outline: '#fb8c00', point: '#ef6c00' },
  SEGURIDAD: { fill: '#ffcdd2', outline: '#e53935', point: '#c62828' },
  ACCESO: { fill: '#bbdefb', outline: '#1e88e5', point: '#1565c0' },
  [OTHER_GROUP]: { fill: '#e0e0e0', outline: '#9e9e9e', point: '#616161' },
};
export const GROUP_ORDER = Object.keys(GROUP_STYLES).filter((code) => code !== OTHER_GROUP);
export const groupStyle = (code: string): GroupStyle => GROUP_STYLES[code] ?? GROUP_STYLES[OTHER_GROUP]!;

// Áreas de suelo (canchas, parqueos, jardines): se dibujan bajo los senderos; las edificaciones, encima
const GROUND_GROUPS = ['DEPORTE', 'AREA_VERDE', 'SERVICIO'];

export const ROAD = 'VEHICULAR_INTERNO';
export const PATH_NAMES: Record<string, string> = { [ROAD]: 'Vías internas', PEATONAL: 'Senderos peatonales' };
export const pathName = (type: string) => PATH_NAMES[type] ?? type.charAt(0) + type.slice(1).toLowerCase().replace(/_/g, ' ');

// Fuentes tipográficas servidas por el propio visor en public/glyphs (Noto Sans, SIL OFL 1.1)
export const FONT_REGULAR = 'Klokantech Noto Sans Regular';
export const FONT_BOLD = 'Klokantech Noto Sans Bold';

// Concatenación (no new URL) para no codificar las llaves de la plantilla
export function glyphsUrl(origin = window.location.origin, base: string = import.meta.env.BASE_URL): string {
  return `${origin}${base}glyphs/{fontstack}/{range}.pbf`;
}

export const SOURCES = ['campus', 'mask', 'element-areas', 'element-lines', 'element-points', 'paths', 'labels'] as const;
export type SourceId = (typeof SOURCES)[number];
// Fuente propia del resaltado: no depende de los filtros de capas, así se ve aunque la categoría esté oculta
export const SELECTION_SOURCE = 'selection';

// Capas donde un clic selecciona un elemento. queryRenderedFeatures devuelve primero lo dibujado encima,
// así la prioridad es determinista (etiqueta o punto > línea > edificio > área de suelo) y lo oculto no se toca
export const SELECTABLE_LAYERS = [
  'areas-ground-fill',
  'areas-fill',
  'element-lines',
  'element-points',
  'labels-minor',
  'labels-points',
  'labels-major',
];

interface Feature {
  type: 'Feature';
  id?: number;
  geometry: Geometry;
  properties: Record<string, string | number>;
}
export interface FeatureCollection {
  type: 'FeatureCollection';
  features: Feature[];
}

const collection = (features: Feature[]): FeatureCollection => ({ type: 'FeatureCollection', features });

const byGroup = (prop: keyof GroupStyle): ExpressionSpecification =>
  [
    'match',
    ['get', 'group'],
    ...GROUP_ORDER.flatMap((code) => [code, GROUP_STYLES[code]![prop]]),
    GROUP_STYLES[OTHER_GROUP]![prop],
  ] as unknown as ExpressionSpecification;

const isGround: ExpressionSpecification = ['in', ['get', 'group'], ['literal', GROUND_GROUPS]];
const zoomed = (low: number, high: number): ExpressionSpecification => ['interpolate', ['linear'], ['zoom'], 15, low, 19, high];

// Filtro propio de cada capa; la visibilidad temática se combina con él (ver layerFilters)
const BASE_FILTERS: Record<string, FilterSpecification> = {
  'areas-ground-fill': isGround,
  'areas-ground-line': isGround,
  'areas-fill': ['!', isGround],
  'areas-line': ['!', isGround],
  'element-lines': true,
  'element-points': true,
  'paths-road': ['==', ['get', 'path_type'], ROAD],
  'paths-footpath': ['!=', ['get', 'path_type'], ROAD],
  'labels-major': ['==', ['get', 'tier'], 'major'],
  'labels-minor': ['==', ['get', 'tier'], 'minor'],
  'labels-points': ['==', ['get', 'tier'], 'point'],
};
const PATH_LAYERS = ['paths-road', 'paths-footpath'];

const hidden = (prop: string, codes: ReadonlySet<string>): ExpressionSpecification => [
  '!',
  ['in', ['get', prop], ['literal', [...codes]]],
];

// Filtros completos para setFilter: ocultar una capa no toca los datos ni recrea el mapa
export function layerFilters(visibility: LayerVisibility): Record<string, FilterSpecification> {
  const elements = ['all', hidden('group', visibility.hiddenGroups), hidden('category', visibility.hiddenCategories)];
  return Object.fromEntries(
    Object.entries(BASE_FILTERS).map(([id, base]) => {
      const theme = PATH_LAYERS.includes(id) ? hidden('path_type', visibility.hiddenPaths) : elements;
      return [id, ['all', base, theme] as FilterSpecification];
    }),
  );
}

const areaFill = (id: string): LayerSpecification => ({
  id,
  type: 'fill',
  source: 'element-areas',
  filter: BASE_FILTERS[id],
  paint: { 'fill-color': byGroup('fill'), 'fill-opacity': 0.9 },
});
const areaLine = (id: string): LayerSpecification => ({
  id,
  type: 'line',
  source: 'element-areas',
  filter: BASE_FILTERS[id],
  paint: { 'line-color': byGroup('outline'), 'line-width': zoomed(0.5, 1.6) },
});

const label = (tier: LabelTier, id: string, layout: Record<string, unknown>, paint: Record<string, unknown> = {}): LayerSpecification =>
  ({
    id,
    type: 'symbol',
    source: 'labels',
    minzoom: TIER_MIN_ZOOM[tier],
    filter: BASE_FILTERS[id],
    layout: {
      'text-field': ['get', 'label'],
      'text-font': [FONT_REGULAR],
      'text-size': zoomed(11, 13),
      'text-max-width': 7,
      'text-padding': 4,
      'text-allow-overlap': false,
      'text-ignore-placement': false,
      'symbol-sort-key': ['get', 'rank'],
      ...layout,
    },
    paint: { 'text-color': COLORS.labelInk, 'text-halo-color': COLORS.halo, 'text-halo-width': 1.5, 'text-halo-blur': 0.5, ...paint },
  }) as LayerSpecification;

// Orden de abajo hacia arriba. MapLibre ubica primero las etiquetas de las capas superiores: más prioridad arriba.
const LAYERS: LayerSpecification[] = [
  { id: 'background', type: 'background', paint: { 'background-color': COLORS.exterior } },
  { id: 'campus-fill', type: 'fill', source: 'campus', paint: { 'fill-color': COLORS.campus } },
  areaFill('areas-ground-fill'),
  areaLine('areas-ground-line'),
  {
    id: 'paths-road',
    type: 'line',
    source: 'paths',
    filter: BASE_FILTERS['paths-road'],
    layout: { 'line-cap': 'round', 'line-join': 'round' },
    paint: { 'line-color': COLORS.road, 'line-width': zoomed(2, 10), 'line-opacity': 0.75 },
  },
  {
    id: 'paths-footpath',
    type: 'line',
    source: 'paths',
    filter: BASE_FILTERS['paths-footpath'],
    layout: { 'line-cap': 'round', 'line-join': 'round' },
    paint: { 'line-color': COLORS.footpath, 'line-width': zoomed(0.7, 2), 'line-dasharray': [2, 1.5] },
  },
  areaFill('areas-fill'),
  areaLine('areas-line'),
  {
    id: 'element-lines',
    type: 'line',
    source: 'element-lines',
    filter: BASE_FILTERS['element-lines'],
    paint: { 'line-color': byGroup('outline'), 'line-width': 1.5 },
  },
  {
    id: 'element-points',
    type: 'circle',
    source: 'element-points',
    filter: BASE_FILTERS['element-points'],
    paint: {
      'circle-color': byGroup('point'),
      'circle-radius': zoomed(3, 6),
      'circle-stroke-color': '#ffffff',
      'circle-stroke-width': 1.2,
    },
  },
  // Resaltado de la selección: sobre los elementos y bajo la máscara
  {
    id: 'selection-fill',
    type: 'fill',
    source: SELECTION_SOURCE,
    filter: ['in', ['geometry-type'], ['literal', ['Polygon', 'MultiPolygon']]],
    paint: { 'fill-color': COLORS.selection, 'fill-opacity': 0.22 },
  },
  {
    id: 'selection-casing',
    type: 'line',
    source: SELECTION_SOURCE,
    filter: ['!', ['in', ['geometry-type'], ['literal', ['Point', 'MultiPoint']]]],
    layout: { 'line-join': 'round', 'line-cap': 'round' },
    paint: { 'line-color': '#ffffff', 'line-width': zoomed(4, 7) },
  },
  {
    id: 'selection-line',
    type: 'line',
    source: SELECTION_SOURCE,
    filter: ['!', ['in', ['geometry-type'], ['literal', ['Point', 'MultiPoint']]]],
    layout: { 'line-join': 'round', 'line-cap': 'round' },
    paint: { 'line-color': COLORS.selection, 'line-width': zoomed(2, 4) },
  },
  {
    id: 'selection-point',
    type: 'circle',
    source: SELECTION_SOURCE,
    filter: ['in', ['geometry-type'], ['literal', ['Point', 'MultiPoint']]],
    paint: {
      'circle-color': 'rgba(255, 143, 0, 0.25)',
      'circle-radius': zoomed(9, 14),
      'circle-stroke-color': COLORS.selection,
      'circle-stroke-width': 3,
    },
  },
  { id: 'mask', type: 'fill', source: 'mask', paint: { 'fill-color': COLORS.exterior, 'fill-antialias': false } },
  { id: 'campus-boundary', type: 'line', source: 'campus', paint: { 'line-color': COLORS.boundary, 'line-width': 2 } },
  label('minor', 'labels-minor', {}),
  label(
    'point',
    'labels-points',
    { 'text-anchor': 'top', 'text-offset': [0, 0.7], 'text-size': zoomed(11, 12.5) },
    { 'text-color': byGroup('point') },
  ),
  label('major', 'labels-major', { 'text-font': [FONT_BOLD], 'text-size': zoomed(11.5, 14) }),
];

// Estilo local: sin teselas ni imágenes externas; los glyphs se sirven desde el mismo origen del visor (D-03, D-04)
export function baseStyle(): StyleSpecification {
  const empty = { type: 'geojson' as const, data: collection([]) };
  return {
    version: 8,
    glyphs: glyphsUrl(),
    sources: Object.fromEntries([...SOURCES, SELECTION_SOURCE].map((id) => [id, { ...empty }])),
    layers: LAYERS,
  };
}

// Reparte el catálogo en las fuentes del mapa; los elementos sin geometría quedan fuera solo del dibujo
export function sourceData(catalog: CampusCatalog, index: CategoryIndex): Record<SourceId, FeatureCollection> {
  const areas: Feature[] = [];
  const lines: Feature[] = [];
  const points: Feature[] = [];
  const groupOf = new Map<string, string>();
  for (const element of catalog.elements) {
    const group = index.rootOf(element.category);
    groupOf.set(element.category, group);
    if (!element.geometry) continue;
    const feature: Feature = {
      type: 'Feature',
      id: element.id,
      geometry: element.geometry,
      properties: { code: element.code, category: element.category, group },
    };
    if (element.geometry.type === 'Point') points.push(feature);
    else if (element.geometry.type === 'LineString') lines.push(feature);
    else areas.push(feature);
  }
  const labels = labelCandidates(catalog.elements).map(
    (c): Feature => ({
      type: 'Feature',
      id: c.element.id,
      geometry: { type: 'Point', coordinates: c.position },
      properties: {
        label: c.text,
        tier: c.tier,
        rank: c.rank,
        category: c.element.category,
        group: groupOf.get(c.element.category) ?? OTHER_GROUP,
      },
    }),
  );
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
    labels: collection(labels),
  };
}

// Geometría del elemento seleccionado (todas las partes de un multipolígono); vacía si no hay selección o ubicación
export function selectionData(element: SpatialElement | null): FeatureCollection {
  return collection(element?.geometry ? [{ type: 'Feature', id: element.id, geometry: element.geometry, properties: {} }] : []);
}
