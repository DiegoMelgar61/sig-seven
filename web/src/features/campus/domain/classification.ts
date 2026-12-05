// Clasificación temática del catálogo: cada elemento pertenece al grupo de su categoría raíz (jerarquía real del backend).
import type { CampusPath, Category, Geometry, SpatialElement } from './models';

// Grupo de respaldo para categorías que el índice no conoce (o si las categorías no pudieron cargarse)
export const OTHER_GROUP = 'OTROS';
export const OTHER_GROUP_NAME = 'Otras categorías';

export type GeometryKind = 'area' | 'line' | 'point';

export interface CategoryIndex {
  byCode: ReadonlyMap<string, Category>;
  rootOf(code: string): string;
}

export function buildCategoryIndex(categories: readonly Category[]): CategoryIndex {
  const byCode = new Map(categories.map((c) => [c.code, c]));
  // Sube por los padres; un padre inexistente o un ciclo detienen la subida sin fallar
  const rootOf = (code: string): string => {
    let current = byCode.get(code);
    if (!current) return OTHER_GROUP;
    const seen = new Set<string>();
    while (current.parent && !seen.has(current.code)) {
      seen.add(current.code);
      const parent = byCode.get(current.parent);
      if (!parent) break;
      current = parent;
    }
    return current.code;
  };
  return { byCode, rootOf };
}

export function kindOf(geometry: Geometry | null): GeometryKind | null {
  if (!geometry) return null;
  if (geometry.type === 'Point') return 'point';
  return geometry.type === 'LineString' ? 'line' : 'area';
}

export interface CategoryCount {
  code: string;
  name: string;
  // Registros del catálogo del predio (con o sin geometría)
  count: number;
  // Registros con geometría por tipo: lo que realmente se dibuja
  drawn: Partial<Record<GeometryKind, number>>;
}

export interface ThemeGroup {
  code: string;
  name: string;
  count: number;
  categories: CategoryCount[];
}

// Solo aparecen grupos y categorías con registros en el predio; el orden de grupos lo fija la presentación
export function classify(elements: readonly SpatialElement[], index: CategoryIndex, order: readonly string[] = []): ThemeGroup[] {
  const groups = new Map<string, ThemeGroup>();
  for (const element of elements) {
    const groupCode = index.rootOf(element.category);
    let group = groups.get(groupCode);
    if (!group) {
      group = { code: groupCode, name: index.byCode.get(groupCode)?.name ?? OTHER_GROUP_NAME, count: 0, categories: [] };
      groups.set(groupCode, group);
    }
    // Mismo código que llevan las fuentes del mapa (también vacío), para que el filtro por categoría coincida
    const code = element.category;
    let category = group.categories.find((c) => c.code === code);
    if (!category) {
      const name = index.byCode.get(code)?.name ?? (element.categoryName || code || 'Sin categoría');
      category = { code, name, count: 0, drawn: {} };
      group.categories.push(category);
    }
    group.count += 1;
    category.count += 1;
    const kind = kindOf(element.geometry);
    if (kind) category.drawn[kind] = (category.drawn[kind] ?? 0) + 1;
  }
  const rank = (code: string) => {
    if (code === OTHER_GROUP) return Number.MAX_SAFE_INTEGER;
    const i = order.indexOf(code);
    return i === -1 ? order.length : i;
  };
  const list = [...groups.values()];
  for (const group of list) group.categories.sort((a, b) => b.count - a.count || a.name.localeCompare(b.name, 'es'));
  return list.sort((a, b) => rank(a.code) - rank(b.code) || a.name.localeCompare(b.name, 'es'));
}

export interface PathTypeCount {
  type: string;
  count: number;
}

export function countPathTypes(paths: readonly CampusPath[]): PathTypeCount[] {
  const counts = new Map<string, number>();
  for (const path of paths) counts.set(path.pathType, (counts.get(path.pathType) ?? 0) + 1);
  return [...counts].map(([type, count]) => ({ type, count })).sort((a, b) => a.type.localeCompare(b.type));
}
