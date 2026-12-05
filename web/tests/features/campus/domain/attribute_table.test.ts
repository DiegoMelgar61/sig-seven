import { describe, expect, it } from 'vitest';
import {
  categoryOptions,
  filterRows,
  NO_FILTERS,
  sortRows,
  tableTotals,
} from '../../../../src/features/campus/domain/attribute_table';
import { buildCategoryIndex, OTHER_GROUP } from '../../../../src/features/campus/domain/classification';
import { ALL_VISIBLE, toggle } from '../../../../src/features/campus/domain/layer_filters';
import { parseElements } from '../../../../src/features/campus/domain/models';
import { elementFeature, page, point, polygon } from '../../../fixtures';

const index = buildCategoryIndex([
  { code: 'EDIFICACION', name: 'Edificación', parent: null, geometryKind: 'POLYGON' },
  { code: 'EDIFICIO', name: 'Edificio', parent: 'EDIFICACION', geometryKind: 'POLYGON' },
  { code: 'AULA', name: 'Aula', parent: 'EDIFICIO', geometryKind: 'POLYGON' },
  { code: 'SERVICIO', name: 'Servicio', parent: null, geometryKind: 'POINT' },
  { code: 'CAJERO', name: 'Cajero', parent: 'SERVICIO', geometryKind: 'POINT' },
]);
const elements = parseElements(
  page([
    elementFeature(1, 'MOD', polygon(), { code: 'B', area_m2: 900, area_status: 'AVAILABLE' }),
    elementFeature(2, 'MOD', polygon(), { code: 'A', category: 'AULA', category_name: 'Aula', area_m2: 50, area_status: 'AVAILABLE' }),
    elementFeature(3, 'MOD', polygon(), { code: 'C', area_m2: null, area_status: 'UNAVAILABLE' }),
    elementFeature(4, 'MOD', point(), { code: 'D', category: 'CAJERO', category_name: 'Cajero', verification_status: 'VERIFICADO' }),
    elementFeature(5, 'MOD', null, { code: 'E', category: 'RARO', category_name: 'Rara' }),
  ]),
).items;
const ids = (rows: { id: number }[]) => rows.map((r) => r.id);

describe('attribute_table', () => {
  it('filtra por categoría con toda su rama, y por el grupo de respaldo', () => {
    expect(ids(filterRows(elements, index, ALL_VISIBLE, { ...NO_FILTERS, category: 'EDIFICACION' }).rows)).toEqual([1, 2, 3]);
    expect(ids(filterRows(elements, index, ALL_VISIBLE, { ...NO_FILTERS, category: 'AULA' }).rows)).toEqual([2]);
    expect(ids(filterRows(elements, index, ALL_VISIBLE, { ...NO_FILTERS, category: OTHER_GROUP }).rows)).toEqual([5]);
  });

  it('filtra por verificación, presencia de geometría y texto', () => {
    expect(ids(filterRows(elements, index, ALL_VISIBLE, { ...NO_FILTERS, verification: 'verified' }).rows)).toEqual([4]);
    expect(ids(filterRows(elements, index, ALL_VISIBLE, { ...NO_FILTERS, verification: 'unverified' }).rows)).toEqual([1, 2, 3, 5]);
    expect(ids(filterRows(elements, index, ALL_VISIBLE, { ...NO_FILTERS, geometry: 'unlocated' }).rows)).toEqual([5]);
    expect(ids(filterRows(elements, index, ALL_VISIBLE, { ...NO_FILTERS, geometry: 'located' }).rows)).toEqual([1, 2, 3, 4]);
    expect(ids(filterRows(elements, index, ALL_VISIBLE, { ...NO_FILTERS, text: 'cajero' }).rows)).toEqual([4]);
  });

  it('respeta la visibilidad de capas (W3) y cuenta lo que excluye', () => {
    const result = filterRows(elements, index, toggle(ALL_VISIBLE, 'hiddenGroups', 'EDIFICACION'), NO_FILTERS);
    expect(ids(result.rows)).toEqual([4, 5]);
    expect(result.hiddenByLayers).toBe(3);
    const hiddenCategory = filterRows(elements, index, toggle(ALL_VISIBLE, 'hiddenCategories', 'AULA'), NO_FILTERS);
    expect(ids(hiddenCategory.rows)).toEqual([1, 3, 4, 5]);
  });

  it('ordena la superficie numéricamente con los nulos al final en ambos sentidos', () => {
    expect(ids(sortRows(elements, 'area', 'asc', index))).toEqual([2, 1, 3, 4, 5]);
    expect(ids(sortRows(elements, 'area', 'desc', index))).toEqual([1, 2, 3, 4, 5]);
    expect(ids(sortRows(elements, 'code', 'desc', index))).toEqual([5, 4, 3, 1, 2]);
  });

  it('totales: null no es 0, los puntos no tienen superficie', () => {
    expect(tableTotals(elements)).toEqual({ rows: 5, withArea: 2, withoutArea: 3, areaSum: 950 });
    expect(tableTotals([])).toEqual({ rows: 0, withArea: 0, withoutArea: 0, areaSum: 0 });
  });

  it('opciones de categoría: árbol completo, conteos por rama y categorías sin registros', () => {
    const options = categoryOptions(index, elements);
    expect(options.map((o) => [o.code, o.depth, o.count])).toEqual([
      ['EDIFICACION', 0, 3],
      ['EDIFICIO', 1, 3],
      ['AULA', 2, 1],
      ['SERVICIO', 0, 1],
      ['CAJERO', 1, 1],
      [OTHER_GROUP, 0, 1],
    ]);
  });
});
