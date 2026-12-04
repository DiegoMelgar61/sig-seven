// Contrato de visibilidad del mapa. Separa tres cosas: capas visibles (grupos y circulación), filtro por categoría
// y registros del catálogo, que nunca se modifican. Inmutable para que W4 pueda reutilizarlo sin efectos ocultos.
import type { GeometryKind, PathTypeCount, ThemeGroup } from './classification';

export interface LayerVisibility {
  hiddenGroups: ReadonlySet<string>;
  hiddenCategories: ReadonlySet<string>;
  hiddenPaths: ReadonlySet<string>;
}

export type VisibilityKey = keyof LayerVisibility;

export const ALL_VISIBLE: LayerVisibility = { hiddenGroups: new Set(), hiddenCategories: new Set(), hiddenPaths: new Set() };

export function toggle(visibility: LayerVisibility, key: VisibilityKey, code: string): LayerVisibility {
  const next = new Set(visibility[key]);
  if (!next.delete(code)) next.add(code);
  return { ...visibility, [key]: next };
}

export function isElementVisible(visibility: LayerVisibility, group: string, category: string): boolean {
  return !visibility.hiddenGroups.has(group) && !visibility.hiddenCategories.has(category);
}

export interface LegendGroup {
  code: string;
  name: string;
  count: number;
  kinds: GeometryKind[];
}

export interface Legend {
  groups: LegendGroup[];
  paths: PathTypeCount[];
}

// Leyenda = lo que se dibuja ahora: grupos visibles con elementos visibles y con geometría
export function legendFor(groups: readonly ThemeGroup[], paths: readonly PathTypeCount[], visibility: LayerVisibility): Legend {
  const legendGroups: LegendGroup[] = [];
  for (const group of groups) {
    let count = 0;
    const kinds = new Set<GeometryKind>();
    for (const category of group.categories) {
      if (!isElementVisible(visibility, group.code, category.code)) continue;
      for (const [kind, n] of Object.entries(category.drawn) as [GeometryKind, number][]) {
        count += n;
        kinds.add(kind);
      }
    }
    if (count > 0) legendGroups.push({ code: group.code, name: group.name, count, kinds: [...kinds].sort() });
  }
  return { groups: legendGroups, paths: paths.filter((p) => p.count > 0 && !visibility.hiddenPaths.has(p.type)) };
}
