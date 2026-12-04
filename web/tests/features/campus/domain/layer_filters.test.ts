import { describe, expect, it } from 'vitest';
import { buildCategoryIndex, classify, countPathTypes } from '../../../../src/features/campus/domain/classification';
import { ALL_VISIBLE, isElementVisible, legendFor, toggle } from '../../../../src/features/campus/domain/layer_filters';
import { parseCategories, parseElements, parsePaths } from '../../../../src/features/campus/domain/models';
import { categoriesBody, elementFeature, page, pathFeature, point, polygon } from '../../../fixtures';

const index = buildCategoryIndex(parseCategories(categoriesBody()));
const el = (id: number, category: string, geometry: unknown = polygon()) =>
  elementFeature(id, 'MOD', geometry, { category });
const elements = parseElements(
  page([el(1, 'EDIFICIO'), el(2, 'BIBLIOTECA', point()), el(3, 'CAMPO_DEPORTIVO'), el(4, 'ENTRADA', null)]),
).items;
const groups = classify(elements, index, ['EDIFICACION', 'DEPORTE', 'ACCESO']);
const paths = countPathTypes(parsePaths(page([pathFeature(1, 'MOD')])).items);

describe('visibilidad de capas', () => {
  it('alternar es inmutable y reversible', () => {
    const hidden = toggle(ALL_VISIBLE, 'hiddenGroups', 'DEPORTE');
    expect(hidden.hiddenGroups.has('DEPORTE')).toBe(true);
    expect(ALL_VISIBLE.hiddenGroups.size).toBe(0);
    expect(toggle(hidden, 'hiddenGroups', 'DEPORTE').hiddenGroups.size).toBe(0);
  });

  it('grupo oculto oculta sus categorías; el filtro de categoría es independiente', () => {
    const v = toggle(toggle(ALL_VISIBLE, 'hiddenGroups', 'DEPORTE'), 'hiddenCategories', 'BIBLIOTECA');
    expect(isElementVisible(v, 'DEPORTE', 'CAMPO_DEPORTIVO')).toBe(false);
    expect(isElementVisible(v, 'EDIFICACION', 'BIBLIOTECA')).toBe(false);
    expect(isElementVisible(v, 'EDIFICACION', 'EDIFICIO')).toBe(true);
  });

  it('el catálogo y los conteos no cambian al ocultar capas', () => {
    toggle(ALL_VISIBLE, 'hiddenGroups', 'EDIFICACION');
    expect(elements).toHaveLength(4);
    expect(groups.map((g) => g.count)).toEqual([2, 1, 1]);
  });
});

describe('leyenda', () => {
  it('coincide con lo dibujado: excluye grupos sin geometría y muestra la simbología por tipo', () => {
    const legend = legendFor(groups, paths, ALL_VISIBLE);
    // ACCESO solo tiene una entrada sin geometría: está en el catálogo, pero no en el mapa ni en la leyenda
    expect(legend.groups.map((g) => [g.code, g.count, g.kinds])).toEqual([
      ['EDIFICACION', 2, ['area', 'point']],
      ['DEPORTE', 1, ['area']],
    ]);
    expect(legend.paths).toEqual([{ type: 'PEATONAL', count: 1 }]);
  });

  it('se actualiza al ocultar grupos, categorías o senderos', () => {
    let v = toggle(ALL_VISIBLE, 'hiddenGroups', 'DEPORTE');
    v = toggle(v, 'hiddenCategories', 'BIBLIOTECA');
    v = toggle(v, 'hiddenPaths', 'PEATONAL');
    const legend = legendFor(groups, paths, v);
    expect(legend.groups.map((g) => [g.code, g.count, g.kinds])).toEqual([['EDIFICACION', 1, ['area']]]);
    expect(legend.paths).toEqual([]);
  });

  it('cambia con el campus y queda vacía si no hay datos', () => {
    expect(legendFor([], [], ALL_VISIBLE)).toEqual({ groups: [], paths: [] });
  });
});
