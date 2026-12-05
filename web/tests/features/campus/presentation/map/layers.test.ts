import { describe, expect, it } from 'vitest';
import { buildCategoryIndex } from '../../../../../src/features/campus/domain/classification';
import { ALL_VISIBLE, toggle } from '../../../../../src/features/campus/domain/layer_filters';
import { parseCategories, parseElements, parseZones } from '../../../../../src/features/campus/domain/models';
import {
  baseStyle,
  FONT_BOLD,
  FONT_REGULAR,
  glyphsUrl,
  groupStyle,
  GROUP_STYLES,
  layerFilters,
  sourceData,
} from '../../../../../src/features/campus/presentation/map/layers';
import { categoriesBody, elementFeature, page, point, polygon, zoneFeature, zonesBody } from '../../../../fixtures';

const index = buildCategoryIndex(parseCategories(categoriesBody()));
const zone = parseZones(zonesBody(zoneFeature(1, 'MOD'))).items[0]!;

describe('estilo del mapa', () => {
  const style = baseStyle();
  const ids = style.layers.map((l) => l.id);

  it('glyphs locales del mismo origen, con la plantilla intacta y sin servicios externos', () => {
    expect(glyphsUrl('http://127.0.0.1:5173', '/')).toBe('http://127.0.0.1:5173/glyphs/{fontstack}/{range}.pbf');
    expect(style.glyphs).toBe(`${window.location.origin}/glyphs/{fontstack}/{range}.pbf`);
    const fonts = new Set(
      style.layers.flatMap((l) => (l.type === 'symbol' ? ((l.layout?.['text-font'] as string[] | undefined) ?? []) : [])),
    );
    expect([...fonts].sort()).toEqual([FONT_BOLD, FONT_REGULAR].sort());
    expect(JSON.stringify(style)).not.toMatch(/https?:\/\/(?!localhost)/);
  });

  it('polígonos, líneas y puntos en capas distintas; sin marcadores sobre polígonos', () => {
    const byId = Object.fromEntries(style.layers.map((l) => [l.id, l]));
    expect(byId['areas-fill']?.type).toBe('fill');
    expect(byId['element-lines']?.type).toBe('line');
    expect(byId['element-points']).toMatchObject({ type: 'circle', source: 'element-points' });
    expect(style.layers.filter((l) => l.type === 'circle' || l.type === 'symbol').every((l) => 'source' in l && l.source !== 'element-areas')).toBe(true);
  });

  it('orden: suelo bajo senderos, edificios encima, máscara y límite sobre los datos, etiquetas arriba', () => {
    const at = (id: string) => ids.indexOf(id);
    expect(at('areas-ground-fill')).toBeLessThan(at('paths-road'));
    expect(at('paths-footpath')).toBeLessThan(at('areas-fill'));
    expect(at('element-points')).toBeLessThan(at('mask'));
    expect(at('mask')).toBeLessThan(at('campus-boundary'));
    // Más arriba = se ubica primero ante colisiones
    expect(at('labels-minor')).toBeLessThan(at('labels-points'));
    expect(at('labels-points')).toBeLessThan(at('labels-major'));
  });

  it('etiquetas con halo, sin superposición y prioridad por rank', () => {
    for (const layer of style.layers.filter((l) => l.type === 'symbol')) {
      if (layer.type !== 'symbol') continue;
      expect(layer.layout?.['text-allow-overlap']).toBe(false);
      expect(layer.layout?.['symbol-sort-key']).toEqual(['get', 'rank']);
      expect(layer.paint?.['text-halo-width']).toBeGreaterThan(0);
      expect(layer.minzoom).toBeGreaterThanOrEqual(15);
    }
  });

  it('cada grupo tiene simbología; un grupo nuevo usa la de OTROS', () => {
    expect(groupStyle('EDIFICACION')).toBe(GROUP_STYLES.EDIFICACION);
    expect(groupStyle('RAIZ_NUEVA')).toBe(GROUP_STYLES.OTROS);
    const fill = style.layers.find((l) => l.id === 'areas-fill');
    expect(JSON.stringify(fill)).toContain(GROUP_STYLES.EDIFICACION!.fill);
  });
});

describe('datos y filtros', () => {
  it('las fuentes llevan grupo y categoría; las etiquetas solo nombres informativos', () => {
    const elements = parseElements(
      page([
        elementFeature(1, 'MOD', polygon(), { name: 'Rectorado', category: 'EDIFICIO', area_m2: 1500 }),
        elementFeature(2, 'MOD', polygon(), { name: 'Edificio sin nombre en OSM (way/2)', category: 'EDIFICIO' }),
        elementFeature(3, 'MOD', point(), { name: 'Acceso principal', category: 'ENTRADA', category_name: 'Entrada' }),
      ]),
    ).items;
    const data = sourceData({ zone, elements, paths: [], rejected: 0 }, index);
    expect(data['element-areas'].features.map((f) => f.properties.group)).toEqual(['EDIFICACION', 'EDIFICACION']);
    expect(data['element-points'].features[0]?.properties).toMatchObject({ category: 'ENTRADA', group: 'ACCESO' });
    expect(data.labels.features.map((f) => [f.properties.label, f.properties.tier, f.properties.group])).toEqual([
      ['Rectorado', 'major', 'EDIFICACION'],
      ['Acceso principal', 'point', 'ACCESO'],
    ]);
    expect(data.labels.features.every((f) => f.geometry.type === 'Point')).toBe(true);
    const blank = parseElements(page([elementFeature(4, 'MOD', point(), { category: '' })])).items;
    expect(sourceData({ zone, elements: blank, paths: [], rejected: 0 }, index)['element-points'].features[0]?.properties).toMatchObject({
      category: '',
      group: 'OTROS',
    });
  });

  it('los filtros combinan la base de cada capa con la visibilidad', () => {
    const all = layerFilters(ALL_VISIBLE);
    expect(Object.keys(all)).toContain('labels-points');
    const v = toggle(toggle(ALL_VISIBLE, 'hiddenCategories', 'EDIFICIO'), 'hiddenPaths', 'VEHICULAR_INTERNO');
    const filters = layerFilters(v);
    expect(JSON.stringify(filters['areas-fill'])).toContain('["EDIFICIO"]');
    expect(JSON.stringify(filters['labels-minor'])).toContain('["EDIFICIO"]');
    expect(JSON.stringify(filters['paths-road'])).toContain('["VEHICULAR_INTERNO"]');
    expect(JSON.stringify(filters['areas-fill'])).not.toContain('VEHICULAR_INTERNO');
  });
});
