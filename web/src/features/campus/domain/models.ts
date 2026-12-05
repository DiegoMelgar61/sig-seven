// Entidades del catálogo por predio y parseo defensivo del GeoJSON de /api/infraestructura/ (WGS84, [lon, lat]).

export type Position = [lon: number, lat: number];
export type Ring = Position[];

export interface PointGeometry { type: 'Point'; coordinates: Position }
export interface LineStringGeometry { type: 'LineString'; coordinates: Position[] }
export interface PolygonGeometry { type: 'Polygon'; coordinates: Ring[] }
export interface MultiPolygonGeometry { type: 'MultiPolygon'; coordinates: Ring[][] }
export type AreaGeometry = PolygonGeometry | MultiPolygonGeometry;
export type Geometry = PointGeometry | LineStringGeometry | AreaGeometry;

export interface Provenance {
  source: string;
  attribution: string;
  sourceRef: string;
  sourceVersion: string;
  verificationStatus: string;
}

export interface Zone {
  id: number;
  code: string;
  name: string;
  campus: string;
  // null si la geometría recibida no es válida: el predio se lista, pero no se puede abrir
  geometry: AreaGeometry | null;
  areaM2: number | null;
  provenance: Provenance;
}

export interface Sede {
  code: string;
  name: string;
  zones: string[];
}

export interface SpatialElement {
  id: number;
  code: string;
  name: string;
  zone: string;
  category: string;
  categoryName: string;
  // Superficie informada por el backend (PostGIS); null si no aplica o no se midió
  areaM2: number | null;
  // AVAILABLE / UNAVAILABLE según el backend
  areaStatus: string;
  // Código del elemento contenedor, si está registrado
  parent: string | null;
  floor: string;
  // Fecha ISO de captura del registro; vacía si no se informó
  capturedAt: string;
  notes: string;
  // null = pendiente de levantamiento: no se dibuja, pero sigue en el catálogo
  geometry: Geometry | null;
  provenance: Provenance;
}

export interface CampusPath {
  id: number;
  zone: string;
  pathType: string;
  name: string;
  geometry: LineStringGeometry;
  provenance: Provenance;
}

// Categoría jerárquica del catálogo (GET /api/infraestructura/categorias/); parent es el código del padre
export interface Category {
  code: string;
  name: string;
  parent: string | null;
  geometryKind: string;
}

export const VERIFIED = 'VERIFICADO';

// Resultado de parsear una colección: lo válido sigue disponible y lo descartado solo se cuenta
export interface Parsed<T> {
  items: T[];
  rejected: number;
}

type Json = Record<string, unknown>;

const isObject = (value: unknown): value is Json => typeof value === 'object' && value !== null && !Array.isArray(value);
const text = (value: unknown): string => (typeof value === 'string' ? value : '');
const finite = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value);

function position(value: unknown): Position | null {
  if (!Array.isArray(value) || value.length < 2) return null;
  const [lon, lat] = value;
  if (!finite(lon) || !finite(lat) || Math.abs(lon) > 180 || Math.abs(lat) > 90) return null;
  return [lon, lat];
}

function positions(value: unknown, min: number): Position[] | null {
  if (!Array.isArray(value) || value.length < min) return null;
  const result: Position[] = [];
  for (const item of value) {
    const p = position(item);
    if (!p) return null;
    result.push(p);
  }
  return result;
}

function ring(value: unknown): Ring | null {
  const points = positions(value, 4);
  if (!points) return null;
  const first = points[0]!;
  const last = points[points.length - 1]!;
  return first[0] === last[0] && first[1] === last[1] ? points : null;
}

function rings(value: unknown): Ring[] | null {
  if (!Array.isArray(value) || value.length === 0) return null;
  const result: Ring[] = [];
  for (const item of value) {
    const r = ring(item);
    if (!r) return null;
    result.push(r);
  }
  return result;
}

// Valida la forma; devuelve undefined si es inválida (null es un valor legítimo: sin geometría)
export function parseGeometry(value: unknown): Geometry | null | undefined {
  if (value === null) return null;
  if (!isObject(value)) return undefined;
  const coordinates = value.coordinates;
  switch (value.type) {
    case 'Point': {
      const p = position(coordinates);
      return p ? { type: 'Point', coordinates: p } : undefined;
    }
    case 'LineString': {
      const line = positions(coordinates, 2);
      return line ? { type: 'LineString', coordinates: line } : undefined;
    }
    case 'Polygon': {
      const polygon = rings(coordinates);
      return polygon ? { type: 'Polygon', coordinates: polygon } : undefined;
    }
    case 'MultiPolygon': {
      if (!Array.isArray(coordinates) || coordinates.length === 0) return undefined;
      const parts: Ring[][] = [];
      for (const part of coordinates) {
        const polygon = rings(part);
        if (!polygon) return undefined;
        parts.push(polygon);
      }
      return { type: 'MultiPolygon', coordinates: parts };
    }
    default:
      return undefined;
  }
}

function provenance(props: Json): Provenance {
  return {
    source: text(props.source),
    attribution: text(props.attribution),
    sourceRef: text(props.source_ref),
    sourceVersion: text(props.source_version),
    verificationStatus: text(props.verification_status),
  };
}

function features(collection: unknown): unknown[] | null {
  if (!isObject(collection) || collection.type !== 'FeatureCollection' || !Array.isArray(collection.features)) {
    return null;
  }
  return collection.features;
}

function parseAll<T>(collection: unknown, parse: (feature: Json, props: Json) => T | null): Parsed<T> {
  const list = features(collection);
  if (!list) throw new TypeError('Se esperaba una FeatureCollection.');
  const items: T[] = [];
  let rejected = 0;
  for (const feature of list) {
    const item = isObject(feature) && isObject(feature.properties) ? parse(feature, feature.properties) : null;
    if (item) items.push(item);
    else rejected += 1;
  }
  return { items, rejected };
}

const validId = (value: unknown): value is number => Number.isInteger(value);

export function parseZones(collection: unknown): Parsed<Zone> {
  return parseAll(collection, (feature, props) => {
    const code = text(props.code);
    if (!validId(feature.id) || !code) return null;
    const geometry = parseGeometry(feature.geometry);
    const area = geometry && (geometry.type === 'Polygon' || geometry.type === 'MultiPolygon') ? geometry : null;
    return {
      id: feature.id,
      code,
      name: text(props.name) || code,
      campus: text(props.campus),
      geometry: area,
      areaM2: finite(props.area_m2) ? props.area_m2 : null,
      provenance: provenance(props),
    };
  });
}

export function parseSedes(value: unknown): Sede[] {
  if (!Array.isArray(value)) throw new TypeError('Se esperaba una lista de sedes.');
  return value.filter(isObject).map((sede) => ({
    code: text(sede.code),
    name: text(sede.name),
    zones: Array.isArray(sede.zones) ? sede.zones.filter((z): z is string => typeof z === 'string') : [],
  }));
}

// Lista no paginada; se descartan las entradas sin código
export function parseCategories(value: unknown): Category[] {
  if (!Array.isArray(value)) throw new TypeError('Se esperaba una lista de categorías.');
  return value.filter(isObject).flatMap((item) => {
    const code = text(item.code);
    if (!code) return [];
    return [{ code, name: text(item.name) || code, parent: text(item.parent) || null, geometryKind: text(item.geometry_kind) }];
  });
}

export function parseElements(collection: unknown): Parsed<SpatialElement> {
  return parseAll(collection, (feature, props) => {
    const geometry = parseGeometry(feature.geometry);
    if (!validId(feature.id) || geometry === undefined) return null;
    return {
      id: feature.id,
      code: text(props.code),
      name: text(props.name),
      zone: text(props.zone),
      category: text(props.category),
      categoryName: text(props.category_name),
      areaM2: finite(props.area_m2) ? props.area_m2 : null,
      areaStatus: text(props.area_status),
      parent: text(props.parent) || null,
      floor: text(props.floor),
      capturedAt: text(props.captured_at),
      notes: text(props.notes),
      geometry,
      provenance: provenance(props),
    };
  });
}

export function parsePaths(collection: unknown): Parsed<CampusPath> {
  return parseAll(collection, (feature, props) => {
    const geometry = parseGeometry(feature.geometry);
    if (!validId(feature.id) || !geometry || geometry.type !== 'LineString') return null;
    return {
      id: feature.id,
      zone: text(props.zone),
      pathType: text(props.path_type),
      name: text(props.name),
      geometry,
      provenance: provenance(props),
    };
  });
}
