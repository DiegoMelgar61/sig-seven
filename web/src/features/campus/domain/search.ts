// Búsqueda de infraestructura sobre el catálogo en memoria: sin distinguir mayúsculas, tildes ni espacios sobrantes.
// La comparten el buscador y el filtro de texto de la tabla. No modifica los nombres originales.
import type { CategoryIndex } from './classification';
import type { SpatialElement } from './models';

export function normalizeText(value: string): string {
  return value.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase().replace(/\s+/g, ' ').trim();
}

// Texto donde se busca: nombre, código, categoría y categoría padre
function haystack(element: SpatialElement, index: CategoryIndex): string {
  const category = index.byCode.get(element.category);
  const parent = category?.parent ? index.byCode.get(category.parent) : undefined;
  return normalizeText(
    [element.name, element.code, element.category, category?.name ?? element.categoryName, parent?.name ?? ''].join(' '),
  );
}

// Todas las palabras de la consulta deben aparecer (en cualquier orden)
export function matchesQuery(element: SpatialElement, query: string, index: CategoryIndex): boolean {
  const words = normalizeText(query).split(' ').filter(Boolean);
  if (words.length === 0) return true;
  const text = haystack(element, index);
  return words.every((w) => text.includes(w));
}

export interface SearchHit {
  element: SpatialElement;
  score: number;
}

// Menor puntaje = más relevante: código exacto, nombre que empieza igual, nombre que contiene la frase, resto
function score(element: SpatialElement, query: string): number {
  const q = normalizeText(query);
  const name = normalizeText(element.name);
  if (normalizeText(element.code) === q) return 0;
  if (name === q) return 1;
  if (name.startsWith(q)) return 2;
  if (name.includes(q)) return 3;
  return 4;
}

export function searchElements(elements: readonly SpatialElement[], query: string, index: CategoryIndex): SearchHit[] {
  if (!normalizeText(query)) return [];
  return elements
    .filter((e) => matchesQuery(e, query, index))
    .map((element) => ({ element, score: score(element, query) }))
    .sort((a, b) => a.score - b.score || a.element.name.localeCompare(b.element.name, 'es', { numeric: true }));
}
