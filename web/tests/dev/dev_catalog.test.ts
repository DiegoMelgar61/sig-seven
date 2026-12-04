// @vitest-environment node
// Integración opcional contra el backend DEV (solo lectura). Se ejecuta con SIG_DEV_API=http://127.0.0.1:8000.
// Los conteos son la línea base de DEV verificada en W1, no constantes de la aplicación.
import { describe, expect, it } from 'vitest';
import { ApiClient } from '../../src/core/api_client';
import { createCampusApi } from '../../src/features/campus/data/campus_api';
import { categoryOptions, filterRows, NO_FILTERS, tableTotals } from '../../src/features/campus/domain/attribute_table';
import { cameraLimits, geometryBounds, maskOuterBounds } from '../../src/features/campus/domain/bounds';
import { summarize } from '../../src/features/campus/domain/catalog';
import { buildCategoryIndex, classify, OTHER_GROUP } from '../../src/features/campus/domain/classification';
import { GLYPH_RANGES, isUnnamed, labelCandidates } from '../../src/features/campus/domain/labels';
import { ALL_VISIBLE } from '../../src/features/campus/domain/layer_filters';
import { buildMask } from '../../src/features/campus/domain/mask';
import type { AreaGeometry, Position, Ring } from '../../src/features/campus/domain/models';
import { servicesOf, unitsOf } from '../../src/features/campus/domain/relations';
import { searchElements } from '../../src/features/campus/domain/search';
import { maskCovers } from '../features/campus/domain/mask_support';

const DEV = import.meta.env.SIG_DEV_API as string | undefined;
const BASELINE: Record<string, { elements: number; paths: number; parts: number }> = {
  CAM: { elements: 77, paths: 103, parts: 1 },
  MOD: { elements: 166, paths: 222, parts: 2 },
  VAL: { elements: 22, paths: 24, parts: 1 },
};

function inRing(ring: Ring, [x, y]: Position): boolean {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i, i += 1) {
    const [xi, yi] = ring[i]!;
    const [xj, yj] = ring[j]!;
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

// Regla par-impar sobre todos los anillos del predio (independiente de mask.ts)
const insideZone = (zone: AreaGeometry, p: Position) =>
  (zone.type === 'Polygon' ? zone.coordinates : zone.coordinates.flat()).filter((r) => inRing(r, p)).length % 2 === 1;

describe.skipIf(!DEV)('DEV: catálogo real por predio', () => {
  const api = createCampusApi(new ApiClient({ baseUrl: DEV, timeoutMs: 30000 }));

  it('capacidades sin sesión: mantenimiento cerrado, sin caché y sin escritura', async () => {
    expect(await api.maintenance()).toEqual({ available: false, adminUrl: null, canAdd: false, canChange: false });
    const url = `${DEV}/api/infraestructura/capacidades/`;
    const read = await fetch(url);
    expect(read.headers.get('cache-control')).toContain('no-store');
    // Un método de escritura se rechaza antes de tocar datos (405 o 403 por CSRF)
    expect([403, 405]).toContain((await fetch(url, { method: 'POST' })).status);
  });

  it('zonas dinámicas con procedencia y MOD de dos partes', async () => {
    const { items, rejected } = await api.zones();
    expect(rejected).toBe(0);
    expect(items.map((z) => z.code).sort()).toEqual(['CAM', 'MOD', 'VAL']);
    for (const zone of items) {
      expect(zone.geometry?.type).toBe('MultiPolygon');
      expect(zone.geometry?.coordinates).toHaveLength(BASELINE[zone.code]!.parts);
      expect(zone.provenance.sourceRef).not.toBe('');
      expect(zone.provenance.attribution).toContain('OpenStreetMap');
    }
    expect(items.find((z) => z.code === 'VAL')?.name).toBe('Vallecitos');
  });

  it('cada predio carga solo lo suyo, completo y con geometrías válidas', async () => {
    const { items } = await api.zones();
    for (const zone of items) {
      const catalog = await api.catalog(zone);
      const base = BASELINE[zone.code]!;
      expect([catalog.elements.length, catalog.paths.length, catalog.rejected], zone.code).toEqual([base.elements, base.paths, 0]);
      expect(catalog.elements.every((e) => e.zone === zone.code)).toBe(true);
      expect(catalog.paths.every((p) => p.zone === zone.code && p.geometry.type === 'LineString')).toBe(true);
      expect(new Set(catalog.elements.map((e) => e.id)).size).toBe(base.elements);
      expect(catalog.elements.every((e) => e.provenance.source === 'OSM' && e.provenance.sourceRef !== '')).toBe(true);
    }
  });

  it('máscara real: es el complemento exacto del predio en una grilla de puntos, y MOD conserva sus dos partes', async () => {
    const { items } = await api.zones();
    for (const zone of items) {
      const geometry = zone.geometry!;
      const bbox = geometryBounds(geometry)!;
      const mask = buildMask(geometry, maskOuterBounds(bbox))!;
      // Un solo polígono exterior con un hueco por parte (no hay patios en DEV)
      expect(mask.coordinates[0]!.length - 1, zone.code).toBe(BASELINE[zone.code]!.parts);
      const [w, s, e, n] = bbox;
      let inside = 0;
      for (let i = 0; i <= 60; i += 1) {
        for (let j = 0; j <= 60; j += 1) {
          const p: Position = [w + ((e - w) * (i + 0.37)) / 61, s + ((n - s) * (j + 0.41)) / 61];
          const zoneHas = insideZone(geometry, p);
          if (zoneHas) inside += 1;
          expect(maskCovers(mask, p), `${zone.code} ${p}`).toBe(!zoneHas);
        }
      }
      expect(inside).toBeGreaterThan(0);
      expect(cameraLimits(bbox, { width: 1280, height: 720 }, { top: 64, right: 56, bottom: 48, left: 24 })).not.toBeNull();
    }
  });
});

describe.skipIf(!DEV)('DEV: cartografía temática (W3)', () => {
  const api = createCampusApi(new ApiClient({ baseUrl: DEV, timeoutMs: 30000 }));
  const ROOTS = ['ACCESO', 'ALIMENTACION', 'AREA_VERDE', 'DEPORTE', 'EDIFICACION', 'SEGURIDAD', 'SERVICIO'];

  it('categorías reales: jerarquía de 7 raíces y todos los elementos clasificados sin duplicar', async () => {
    const categories = await api.categories();
    const index = buildCategoryIndex(categories);
    expect(categories.filter((c) => c.parent === null).map((c) => c.code).sort()).toEqual(ROOTS);
    expect(categories.every((c) => c.parent === null || ROOTS.includes(index.rootOf(c.code)))).toBe(true);
    let unnamed = 0;
    for (const zone of (await api.zones()).items) {
      const catalog = await api.catalog(zone);
      const groups = classify(catalog.elements, index, ROOTS);
      expect(groups.some((g) => g.code === OTHER_GROUP), zone.code).toBe(false);
      expect(groups.reduce((n, g) => n + g.count, 0), zone.code).toBe(catalog.elements.length);
      const drawn = (code: string) => groups.flatMap((g) => g.categories).find((c) => c.code === code)?.drawn;
      expect(drawn('EDIFICIO'), zone.code).toEqual({ area: expect.any(Number) });
      expect(drawn('ENTRADA'), zone.code).toEqual({ point: expect.any(Number) });
      expect(new Set(catalog.paths.map((p) => p.pathType)).size).toBeGreaterThan(0);
      expect(catalog.paths.every((p) => ['PEATONAL', 'VEHICULAR_INTERNO'].includes(p.pathType))).toBe(true);
      // Todo lo importado es provisional: la leyenda debe decirlo
      const summary = summarize(catalog);
      expect(summary.unverified, zone.code).toBe(summary.records);

      const labels = labelCandidates(catalog.elements);
      unnamed += catalog.elements.filter((e) => e.name.startsWith('Edificio sin nombre en OSM')).length;
      expect(labels.length, zone.code).toBeGreaterThan(0);
      for (const label of labels) {
        expect(label.text).not.toMatch(/sin nombre|(way|node|relation)\/\d+|Portón de acceso al predio/i);
        for (const char of label.text) {
          const code = char.codePointAt(0)!;
          expect(GLYPH_RANGES.some(([a, b]) => code >= a && code <= b), `${label.text} U+${code.toString(16)}`).toBe(true);
        }
        const geometry = label.element.geometry!;
        if (geometry.type !== 'Point' && geometry.type !== 'LineString') {
          expect(insideZone(geometry, label.position), label.text).toBe(true);
        }
      }
    }
    expect(unnamed).toBe(88);
  });
});

describe.skipIf(!DEV)('DEV: consulta de infraestructura (W4)', () => {
  const api = createCampusApi(new ApiClient({ baseUrl: DEV, timeoutMs: 30000 }));
  const load = async (code: string) => api.catalog((await api.zones()).items.find((z) => z.code === code)!);

  it('Módulo 243: búsqueda sin acentos, superficie de la API y procedencia importada', async () => {
    const index = buildCategoryIndex(await api.categories());
    const mod = await load('MOD');
    const hit = searchElements(mod.elements, 'modulo 243', index)[0]!.element;
    expect([hit.id, hit.code, hit.category, hit.areaStatus]).toEqual([41, 'OSM-W250729567', 'EDIFICIO', 'AVAILABLE']);
    expect(hit.areaM2).toBeCloseTo(991.85, 2);
    expect([hit.provenance.verificationStatus, hit.provenance.sourceRef, hit.provenance.sourceVersion]).toEqual(['IMPORTADO', 'way/250729567', '9']);
    expect(hit.capturedAt).not.toBe('');
  });

  it('edificio sin nombre, puntos sin superficie y totales que no convierten null en 0', async () => {
    for (const code of ['CAM', 'MOD', 'VAL']) {
      const catalog = await load(code);
      expect(catalog.elements.filter((e) => e.geometry?.type === 'Point').every((e) => e.areaM2 === null), code).toBe(true);
      const rows = filterRows(catalog.elements, buildCategoryIndex(await api.categories()), ALL_VISIBLE, NO_FILTERS).rows;
      const totals = tableTotals(rows);
      expect(totals.rows, code).toBe(BASELINE[code]!.elements);
      expect(totals.withArea, code).toBe(catalog.elements.filter((e) => e.areaStatus === 'AVAILABLE' && e.areaM2 !== null).length);
      expect(totals.withArea + totals.withoutArea, code).toBe(totals.rows);
    }
    const unnamed = (await load('MOD')).elements.concat((await load('CAM')).elements, (await load('VAL')).elements).find((e) => e.id === 187)!;
    expect(isUnnamed(unnamed.name)).toBe(true);
    expect(unnamed.areaM2).toBeCloseTo(248.165, 2);
  });

  it('categorías definidas sin registros en un predio aparecen con conteo 0', async () => {
    const index = buildCategoryIndex(await api.categories());
    const val = await load('VAL');
    const options = categoryOptions(index, val.elements);
    expect(options.length).toBe(index.byCode.size);
    expect(options.some((o) => o.count === 0)).toBe(true);
  });

  it('unidades y servicios: vínculos por id explícito y sin mezclar predios', async () => {
    const units = await api.units();
    expect(units).toHaveLength(18);
    expect(unitsOf(166, units).map((l) => l.unit.code)).toEqual(['FAC_EXACTAS']);
    expect(unitsOf(158, units).map((l) => l.unit.code)).toEqual(['FAC_AGRICOLAS']);
    const counts: Record<string, number> = {};
    for (const code of ['CAM', 'MOD', 'VAL']) {
      const services = await api.services(code);
      const ids = new Set((await load(code)).elements.map((e) => e.id));
      expect(services.every((s) => s.zone === code && ids.has(s.elementId)), code).toBe(true);
      counts[code] = services.length;
    }
    expect(counts).toEqual({ CAM: 2, MOD: 1, VAL: 0 });
    expect(servicesOf(169, await api.services('MOD')).map((s) => s.category)).toEqual(['PARQUEO']);
  });
});
