import { describe, expect, it } from 'vitest';
import { parseCategories, parseElements, parseGeometry, parsePaths, parseSedes, parseZones } from '../../../../src/features/campus/domain/models';
import { categoriesBody, elementFeature, MOD_EAST, MOD_WEST, page, pathFeature, point, polygon, square, zoneFeature, zonesBody } from '../../../fixtures';

describe('parseGeometry', () => {
  it('acepta Point, LineString, Polygon, MultiPolygon y null', () => {
    expect(parseGeometry(point(-63.1, -17.7))).toEqual({ type: 'Point', coordinates: [-63.1, -17.7] });
    expect(parseGeometry({ type: 'LineString', coordinates: [[0, 0], [1, 1]] })?.type).toBe('LineString');
    expect(parseGeometry(polygon())?.type).toBe('Polygon');
    expect(parseGeometry({ type: 'MultiPolygon', coordinates: [[MOD_WEST], [MOD_EAST]] })?.type).toBe('MultiPolygon');
    expect(parseGeometry(null)).toBeNull();
  });

  it('rechaza formas inválidas sin inventar coordenadas', () => {
    const invalid = [
      undefined,
      'Point',
      { type: 'Point', coordinates: [200, 0] },
      { type: 'Point', coordinates: ['-63', '-17'] },
      { type: 'LineString', coordinates: [[0, 0]] },
      { type: 'Polygon', coordinates: [[[0, 0], [1, 0], [1, 1], [0, 1]]] }, // anillo sin cerrar
      { type: 'Polygon', coordinates: [] },
      { type: 'MultiPolygon', coordinates: [[MOD_WEST], 'x'] },
      { type: 'GeometryCollection', geometries: [] },
    ];
    for (const value of invalid) expect(parseGeometry(value), JSON.stringify(value)).toBeUndefined();
  });
});

describe('parseo de colecciones', () => {
  it('zonas: código estable, id, MultiPolygon y procedencia', () => {
    const { items, rejected } = parseZones(zonesBody(zoneFeature(2, 'MOD', [[MOD_WEST], [MOD_EAST]])));
    expect(rejected).toBe(0);
    expect(items[0]).toMatchObject({
      id: 2,
      code: 'MOD',
      campus: 'SCZ',
      areaM2: 250000,
      provenance: { source: 'OSM', sourceRef: 'way/1', sourceVersion: '3', verificationStatus: 'IMPORTADO' },
    });
    expect(items[0]?.geometry?.coordinates).toHaveLength(2);
  });

  it('una zona con geometría inválida se lista sin geometría', () => {
    const broken = { ...zoneFeature(1, 'CAM'), geometry: { type: 'Polygon', coordinates: [[[0, 0]]] } };
    expect(parseZones(zonesBody(broken)).items[0]?.geometry).toBeNull();
  });

  it('elementos: un registro inválido no bloquea a los demás y la geometría nula se conserva', () => {
    const body = page([
      elementFeature(1, 'MOD', polygon()),
      elementFeature(2, 'MOD', null),
      elementFeature(3, 'MOD', { type: 'Polygon', coordinates: 'roto' }),
      { id: 'x', type: 'Feature', geometry: point(), properties: {} },
      'basura',
    ]);
    const { items, rejected } = parseElements(body);
    expect(items.map((e) => e.id)).toEqual([1, 2]);
    expect(items[1]?.geometry).toBeNull();
    expect(rejected).toBe(3);
  });

  it('senderos: solo LineString', () => {
    const body = page([pathFeature(1, 'MOD'), { ...pathFeature(2, 'MOD'), geometry: point() }]);
    const { items, rejected } = parsePaths(body);
    expect(items).toHaveLength(1);
    expect(items[0]).toMatchObject({ id: 1, zone: 'MOD', pathType: 'PEATONAL', provenance: { attribution: '© colaboradores de OpenStreetMap' } });
    expect(rejected).toBe(1);
  });

  it('respuestas inesperadas lanzan error', () => {
    expect(() => parseZones({ results: [] })).toThrow();
    expect(() => parseElements([])).toThrow();
    expect(() => parseSedes({})).toThrow();
  });

  it('categorías: padre por código, raíces con parent null y entradas sin código descartadas', () => {
    const list = parseCategories([...categoriesBody(), { name: 'sin código' }, 'x']);
    expect(list).toHaveLength(categoriesBody().length);
    expect(list[0]).toEqual({ code: 'EDIFICACION', name: 'Edificación', parent: null, geometryKind: 'POLYGON' });
    expect(() => parseCategories({})).toThrow();
  });

  it('elementos: superficie numérica o null', () => {
    const { items } = parseElements(
      page([elementFeature(1, 'MOD', polygon(), { area_m2: 1234.5 }), elementFeature(2, 'MOD', point(), { area_m2: null })]),
    );
    expect(items.map((e) => e.areaM2)).toEqual([1234.5, null]);
  });

  it('sedes agrupan códigos de zona', () => {
    expect(parseSedes([{ code: 'SCZ', name: 'Santa Cruz', zones: ['CAM', 3] }])).toEqual([
      { code: 'SCZ', name: 'Santa Cruz', zones: ['CAM'] },
    ]);
  });

  it('no altera el orden [lon, lat]', () => {
    const ring = square(-63.2, -17.78, 0.001);
    expect(parseElements(page([elementFeature(1, 'MOD', polygon(ring))])).items[0]?.geometry?.coordinates).toEqual([ring]);
  });
});
