import { nextTick, ref, shallowRef } from 'vue';
import { describe, expect, it } from 'vitest';
import { ApiError } from '../../../../src/core/api_client';
import { useSearch } from '../../../../src/features/campus/application/useSearch';
import type { CampusCatalog } from '../../../../src/features/campus/domain/catalog';
import { buildCategoryIndex } from '../../../../src/features/campus/domain/classification';
import { parseElements, parseZones, type Zone } from '../../../../src/features/campus/domain/models';
import { elementFeature, page, polygon, zoneFeature, zonesBody } from '../../../fixtures';

const zones = parseZones(zonesBody(zoneFeature(1, 'CAM'), zoneFeature(2, 'MOD'), zoneFeature(3, 'VAL'))).items;
const catalogOf = (zone: Zone, name: string, id: number): CampusCatalog => ({
  zone,
  elements: parseElements(page([elementFeature(id, zone.code, polygon(), { name })])).items,
  paths: [],
  rejected: 0,
});
const flush = () => new Promise((r) => setTimeout(r, 0));

function setup(fail: (code: string) => boolean = () => false) {
  const requested: string[] = [];
  const signals: AbortSignal[] = [];
  const api = {
    catalog: async (zone: Zone, signal?: AbortSignal) => {
      requested.push(zone.code);
      if (signal) signals.push(signal);
      await flush();
      if (signal?.aborted) throw new ApiError('aborted', 'x');
      if (fail(zone.code)) throw new ApiError('network', 'x');
      return catalogOf(zone, `Aula ${zone.code}`, zone.id * 10);
    },
  };
  const active = shallowRef<CampusCatalog | null>(catalogOf(zones[0]!, 'Aula CAM', 10));
  const search = useSearch({ api, zones: ref(zones), active, index: ref(buildCategoryIndex([])) });
  return { search, requested, signals };
}

describe('useSearch', () => {
  it('por defecto busca solo en el campus activo, sin pedir otros catálogos', async () => {
    const { search, requested } = setup();
    search.query.value = 'aula';
    await flush();
    expect(search.results.value.map((r) => r.zone)).toEqual(['CAM']);
    expect(requested).toEqual([]);
  });

  it('en todos los campus carga los demás una sola vez, de a uno, y etiqueta cada resultado', async () => {
    const { search, requested } = setup();
    search.allCampuses.value = true;
    search.query.value = 'aula';
    await nextTick();
    expect(search.loading.value).toBe(true);
    await flush();
    await flush();
    await flush();
    expect(search.loading.value).toBe(false);
    expect(search.results.value.map((r) => `${r.zone}:${r.zoneName}`)).toEqual(['CAM:Predio CAM', 'MOD:Predio MOD', 'VAL:Predio VAL']);
    search.query.value = 'aula v';
    await flush();
    expect(requested).toEqual(['MOD', 'VAL']);
  });

  it('invalidate descarta los otros predios en caché y los vuelve a pedir', async () => {
    const { search, requested } = setup();
    search.allCampuses.value = true;
    search.query.value = 'aula';
    await nextTick();
    for (let i = 0; i < 4; i++) await flush();
    expect(requested).toEqual(['MOD', 'VAL']);
    search.invalidate();
    for (let i = 0; i < 4; i++) await flush();
    expect(requested).toEqual(['MOD', 'VAL', 'MOD', 'VAL']);
    expect(search.results.value).toHaveLength(3);
  });

  it('desmarcar la opción cancela la carga y no publica resultados viejos', async () => {
    const { search, signals } = setup();
    search.allCampuses.value = true;
    search.query.value = 'aula';
    await nextTick();
    search.allCampuses.value = false;
    await nextTick();
    expect(signals[0]?.aborted).toBe(true);
    expect(search.loading.value).toBe(false);
    await flush();
    await flush();
    expect(search.failedZones.value).toEqual([]);
    expect(search.results.value.map((r) => r.zone)).toEqual(['CAM']);
  });

  it('un predio que falla se informa, el resto sigue y se puede reintentar', async () => {
    let down = true;
    const { search } = setup((code) => code === 'MOD' && down);
    search.allCampuses.value = true;
    search.query.value = 'aula';
    for (let i = 0; i < 4; i++) await flush();
    expect(search.failedZones.value).toEqual(['MOD']);
    expect(search.results.value.map((r) => r.zone)).toEqual(['CAM', 'VAL']);
    down = false;
    await search.retry();
    expect(search.failedZones.value).toEqual([]);
    expect(search.results.value.map((r) => r.zone)).toEqual(['CAM', 'MOD', 'VAL']);
  });

  it('desmarcar la opción descarta el aviso de predios fallidos', async () => {
    const { search } = setup((code) => code === 'MOD');
    search.allCampuses.value = true;
    search.query.value = 'aula';
    for (let i = 0; i < 4; i++) await flush();
    expect(search.failedZones.value).toEqual(['MOD']);
    search.allCampuses.value = false;
    await nextTick();
    expect(search.failedZones.value).toEqual([]);
  });
});
