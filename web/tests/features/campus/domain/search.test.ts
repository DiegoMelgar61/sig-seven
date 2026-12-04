import { describe, expect, it } from 'vitest';
import { buildCategoryIndex } from '../../../../src/features/campus/domain/classification';
import { parseElements } from '../../../../src/features/campus/domain/models';
import { normalizeText, searchElements } from '../../../../src/features/campus/domain/search';
import { elementFeature, page, polygon } from '../../../fixtures';

const index = buildCategoryIndex([
  { code: 'EDIFICACION', name: 'Edificación', parent: null, geometryKind: 'POLYGON' },
  { code: 'EDIFICIO', name: 'Edificio', parent: 'EDIFICACION', geometryKind: 'POLYGON' },
  { code: 'PARQUEO', name: 'Parqueo', parent: null, geometryKind: 'POLYGON' },
]);
const elements = parseElements(
  page([
    elementFeature(1, 'MOD', polygon(), { name: 'Módulo 243', code: 'OSM-W250729567' }),
    elementFeature(2, 'MOD', polygon(), { name: 'Módulo 24', code: 'OSM-W2' }),
    elementFeature(3, 'MOD', polygon(), { name: 'Estacionamiento norte', code: 'P-1', category: 'PARQUEO', category_name: 'Parqueo' }),
    elementFeature(4, 'MOD', null, { name: 'Biblioteca central', code: 'BIB' }),
  ]),
).items;
const ids = (query: string) => searchElements(elements, query, index).map((h) => h.element.id);

describe('search', () => {
  it('normaliza mayúsculas, acentos y espacios', () => {
    expect(normalizeText('  MÓDULO   243 ')).toBe('modulo 243');
  });

  it('«modulo 243» encuentra «Módulo 243» sin depender de acentos ni mayúsculas', () => {
    expect(ids('modulo 243')).toEqual([1]);
    expect(ids('MODULO')).toEqual([2, 1]);
  });

  it('busca por código exacto con prioridad máxima', () => {
    const hits = searchElements(elements, 'osm-w2', index);
    expect(hits[0]?.element.id).toBe(2);
    expect(hits[0]?.score).toBe(0);
  });

  it('busca por categoría y por su categoría padre', () => {
    expect(ids('parqueo')).toEqual([3]);
    expect(ids('edificacion')).toEqual([4, 2, 1]);
  });

  it('incluye elementos sin geometría; sin coincidencias o consulta vacía no devuelve nada', () => {
    expect(ids('biblioteca')).toEqual([4]);
    expect(ids('zzz')).toEqual([]);
    expect(ids('   ')).toEqual([]);
  });
});
