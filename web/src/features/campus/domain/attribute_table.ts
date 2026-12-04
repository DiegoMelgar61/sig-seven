// Filas, orden y totales de la tabla SIG. Reutiliza la visibilidad de capas (W3) y la búsqueda; el catálogo no se modifica.
import { OTHER_GROUP, OTHER_GROUP_NAME, type CategoryIndex } from './classification';
import { geometryLabel, isVerified, verificationLabel } from './format';
import { isElementVisible, type LayerVisibility } from './layer_filters';
import type { SpatialElement } from './models';
import { matchesQuery } from './search';

export type VerificationFilter = '' | 'verified' | 'unverified';
export type GeometryFilter = '' | 'located' | 'unlocated';

export interface TableFilters {
  text: string;
  // Código de categoría o de grupo; incluye su rama. Vacío = todas
  category: string;
  verification: VerificationFilter;
  geometry: GeometryFilter;
}

export const NO_FILTERS: TableFilters = { text: '', category: '', verification: '', geometry: '' };

// ¿code es ancestor o desciende de él? Tolera ciclos y padres inexistentes
export function inBranch(index: CategoryIndex, code: string, ancestor: string): boolean {
  const seen = new Set<string>();
  let current: string | null | undefined = code;
  while (current && !seen.has(current)) {
    if (current === ancestor) return true;
    seen.add(current);
    current = index.byCode.get(current)?.parent;
  }
  return false;
}

// El grupo «Otras categorías» reúne códigos que el índice no conoce
const inCategoryFilter = (index: CategoryIndex, code: string, filter: string): boolean =>
  filter === OTHER_GROUP ? index.rootOf(code) === OTHER_GROUP : inBranch(index, code, filter);

export interface CategoryOption {
  code: string;
  name: string;
  depth: number;
  // Elementos del predio en la rama (0 = categoría definida sin registros)
  count: number;
}

// Árbol completo de categorías del backend, en orden jerárquico, con el conteo por rama en el predio
export function categoryOptions(index: CategoryIndex, elements: readonly SpatialElement[]): CategoryOption[] {
  const children = new Map<string | null, string[]>();
  for (const c of index.byCode.values()) {
    const parent = c.parent && index.byCode.has(c.parent) && c.parent !== c.code ? c.parent : null;
    children.set(parent, [...(children.get(parent) ?? []), c.code]);
  }
  const byName = (a: string, b: string) => (index.byCode.get(a)?.name ?? a).localeCompare(index.byCode.get(b)?.name ?? b, 'es');
  const options: CategoryOption[] = [];
  const seen = new Set<string>();
  const visit = (code: string, depth: number) => {
    if (seen.has(code)) return;
    seen.add(code);
    const count = elements.filter((e) => inBranch(index, e.category, code)).length;
    options.push({ code, name: index.byCode.get(code)?.name ?? code, depth, count });
    for (const child of (children.get(code) ?? []).sort(byName)) visit(child, depth + 1);
  };
  for (const root of (children.get(null) ?? []).sort(byName)) visit(root, 0);
  // Categorías atrapadas en un ciclo de padres: se listan igual, como raíces
  for (const code of index.byCode.keys()) visit(code, 0);
  const others = elements.filter((e) => index.rootOf(e.category) === OTHER_GROUP).length;
  if (others > 0) options.push({ code: OTHER_GROUP, name: OTHER_GROUP_NAME, depth: 0, count: others });
  return options;
}

export interface TableRows {
  rows: SpatialElement[];
  // Elementos que pasan los filtros de la tabla, pero pertenecen a capas ocultas en el mapa
  hiddenByLayers: number;
}

export function filterRows(
  elements: readonly SpatialElement[],
  index: CategoryIndex,
  visibility: LayerVisibility,
  filters: TableFilters,
): TableRows {
  let hiddenByLayers = 0;
  const rows = elements.filter((e) => {
    if (filters.category && !inCategoryFilter(index, e.category, filters.category)) return false;
    if (filters.verification === 'verified' && !isVerified(e.provenance.verificationStatus)) return false;
    if (filters.verification === 'unverified' && isVerified(e.provenance.verificationStatus)) return false;
    if (filters.geometry === 'located' && !e.geometry) return false;
    if (filters.geometry === 'unlocated' && e.geometry) return false;
    if (!matchesQuery(e, filters.text, index)) return false;
    if (!isElementVisible(visibility, index.rootOf(e.category), e.category)) {
      hiddenByLayers += 1;
      return false;
    }
    return true;
  });
  return { rows, hiddenByLayers };
}

export type SortKey =
  | 'code'
  | 'name'
  | 'category'
  | 'geometry'
  | 'area'
  | 'verification'
  | 'source'
  | 'parentCategory'
  | 'container'
  | 'floor'
  | 'capturedAt'
  | 'sourceRef';

// Superficie solo si el backend la informa como disponible; nunca se recalcula ni se convierte null en 0
export const availableArea = (e: SpatialElement): number | null => (e.areaStatus === 'AVAILABLE' ? e.areaM2 : null);

export function cellValue(e: SpatialElement, key: SortKey, index: CategoryIndex): string | number | null {
  const category = index.byCode.get(e.category);
  switch (key) {
    case 'code': return e.code;
    case 'name': return e.name;
    case 'category': return category?.name ?? e.categoryName;
    case 'geometry': return geometryLabel(e.geometry);
    case 'area': return availableArea(e);
    case 'verification': return verificationLabel(e.provenance.verificationStatus);
    case 'source': return e.provenance.source;
    case 'parentCategory': return category?.parent ? (index.byCode.get(category.parent)?.name ?? category.parent) : '';
    case 'container': return e.parent ?? '';
    case 'floor': return e.floor;
    case 'capturedAt': return e.capturedAt;
    case 'sourceRef': return e.provenance.sourceRef;
  }
}

export type SortDirection = 'asc' | 'desc';

// Números como números; vacíos y nulos siempre al final, en ambos sentidos
export function sortRows(
  rows: readonly SpatialElement[],
  key: SortKey,
  direction: SortDirection,
  index: CategoryIndex,
): SpatialElement[] {
  const sign = direction === 'asc' ? 1 : -1;
  const empty = (v: string | number | null) => v === null || v === '';
  return [...rows].sort((a, b) => {
    const va = cellValue(a, key, index);
    const vb = cellValue(b, key, index);
    if (empty(va) || empty(vb)) return empty(va) === empty(vb) ? a.id - b.id : empty(va) ? 1 : -1;
    const diff = typeof va === 'number' && typeof vb === 'number'
      ? va - vb
      : String(va).localeCompare(String(vb), 'es', { numeric: true, sensitivity: 'base' });
    return diff !== 0 ? sign * diff : a.id - b.id;
  });
}

export interface TableTotals {
  rows: number;
  withArea: number;
  withoutArea: number;
  // Suma de superficies de los elementos filtrados: puede contar superposiciones, no es el área del predio
  areaSum: number;
}

export function tableTotals(rows: readonly SpatialElement[]): TableTotals {
  let withArea = 0;
  let areaSum = 0;
  for (const row of rows) {
    const area = availableArea(row);
    if (area === null) continue;
    withArea += 1;
    areaSum += area;
  }
  return { rows: rows.length, withArea, withoutArea: rows.length - withArea, areaSum };
}
