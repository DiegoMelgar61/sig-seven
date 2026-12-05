import { describe, expect, it } from 'vitest';
import { buildCategoryIndex, classify, countPathTypes, OTHER_GROUP } from '../../../../src/features/campus/domain/classification';
import { parseCategories, parseElements, parsePaths } from '../../../../src/features/campus/domain/models';
import { categoriesBody, elementFeature, page, pathFeature, point, polygon } from '../../../fixtures';

const index = buildCategoryIndex(parseCategories(categoriesBody()));
const el = (id: number, zone: string, category: string, geometry: unknown = polygon()) =>
  elementFeature(id, zone, geometry, { category, category_name: category });
const ORDER = ['EDIFICACION', 'DEPORTE', 'ACCESO'];

describe('clasificación temática', () => {
  it('el grupo es la categoría raíz real: padre e hijas van juntos', () => {
    expect(index.rootOf('EDIFICIO')).toBe('EDIFICACION');
    expect(index.rootOf('EDIFICACION')).toBe('EDIFICACION');
    expect(index.rootOf('ENTRADA')).toBe('ACCESO');
  });

  it('categoría desconocida o vacía cae en OTROS sin perderse', () => {
    expect(index.rootOf('HELIPUERTO')).toBe(OTHER_GROUP);
    expect(index.rootOf('')).toBe(OTHER_GROUP);
    // Sin categoría: conserva el código vacío, el mismo que llevan las fuentes del mapa para filtrar
    const blank = classify(parseElements(page([el(9, 'CAM', '')])).items, index, ORDER);
    expect(blank[0]!.categories[0]).toMatchObject({ code: '', name: 'Sin categoría', count: 1 });
    const elements = parseElements(page([el(1, 'CAM', 'HELIPUERTO')])).items;
    const [group] = classify(elements, index, ORDER);
    expect(group).toMatchObject({ code: OTHER_GROUP, name: 'Otras categorías', count: 1 });
    expect(group!.categories[0]).toMatchObject({ code: 'HELIPUERTO', count: 1 });
  });

  it('ciclos o padres inexistentes no bloquean la clasificación', () => {
    const odd = buildCategoryIndex([
      { code: 'A', name: 'A', parent: 'B', geometryKind: '' },
      { code: 'B', name: 'B', parent: 'A', geometryKind: '' },
      { code: 'C', name: 'C', parent: 'NO_EXISTE', geometryKind: '' },
    ]);
    expect(['A', 'B']).toContain(odd.rootOf('A'));
    expect(odd.rootOf('C')).toBe('C');
  });

  it('cuenta por campus, omite categorías vacías y distingue tipos de geometría', () => {
    const elements = parseElements(
      page([
        el(1, 'MOD', 'EDIFICIO'),
        el(2, 'MOD', 'EDIFICIO'),
        el(3, 'MOD', 'BIBLIOTECA', point()),
        el(4, 'MOD', 'BIBLIOTECA', null),
        el(5, 'MOD', 'ENTRADA', point()),
        el(6, 'MOD', 'CAMPO_DEPORTIVO'),
      ]),
    ).items;
    const groups = classify(elements, index, ORDER);
    expect(groups.map((g) => [g.code, g.count])).toEqual([
      ['EDIFICACION', 4],
      ['DEPORTE', 1],
      ['ACCESO', 1],
    ]);
    const building = groups[0]!;
    // AULA está definida pero sin registros en el campus: no aparece
    expect(building.categories.map((c) => c.code)).toEqual(['BIBLIOTECA', 'EDIFICIO']);
    expect(building.categories.find((c) => c.code === 'BIBLIOTECA')).toMatchObject({ count: 2, drawn: { point: 1 } });
    expect(building.categories.find((c) => c.code === 'EDIFICIO')).toMatchObject({ count: 2, drawn: { area: 2 } });
  });

  it('otro campus da otros conteos con el mismo índice', () => {
    const cam = parseElements(page([el(1, 'CAM', 'ENTRADA', point())])).items;
    expect(classify(cam, index, ORDER).map((g) => [g.code, g.count])).toEqual([['ACCESO', 1]]);
    expect(classify([], index, ORDER)).toEqual([]);
  });

  it('sin categorías del servidor todo queda visible como OTROS', () => {
    const elements = parseElements(page([el(1, 'CAM', 'EDIFICIO'), el(2, 'CAM', 'ENTRADA', point())])).items;
    const groups = classify(elements, buildCategoryIndex([]), ORDER);
    expect(groups.map((g) => [g.code, g.count])).toEqual([[OTHER_GROUP, 2]]);
  });

  it('cuenta senderos por tipo', () => {
    const paths = parsePaths(page([pathFeature(1, 'MOD'), pathFeature(2, 'MOD')])).items;
    expect(countPathTypes(paths)).toEqual([{ type: 'PEATONAL', count: 2 }]);
  });
});
