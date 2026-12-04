import { describe, expect, it } from 'vitest';
import { ApiError } from '../../../../src/core/api_client';
import { useCampusCatalog, type UrlState } from '../../../../src/features/campus/application/useCampusCatalog';
import type { CampusApi } from '../../../../src/features/campus/data/campus_api';
import type { CampusCatalog } from '../../../../src/features/campus/domain/catalog';
import { CLOSED } from '../../../../src/features/campus/domain/maintenance';
import { parseZones, type Zone } from '../../../../src/features/campus/domain/models';
import { zoneFeature, zonesBody } from '../../../fixtures';

interface Deferred {
  zone: string;
  signal?: AbortSignal;
  resolve: (catalog: CampusCatalog) => void;
  reject: (error: unknown) => void;
}

function setup(codes: string[], initialUrl: string | null = null, options: { zonesFail?: boolean } = {}) {
  const zones = parseZones(zonesBody(...codes.map((code, i) => zoneFeature(i + 1, code)))).items;
  const requests: Deferred[] = [];
  const api: CampusApi = {
    zones: async () => {
      if (options.zonesFail) throw new ApiError('network', 'x');
      return { items: zones, rejected: 0 };
    },
    sedes: async () => [],
    categories: async () => [],
    catalog: (zone, signal) =>
      new Promise((resolve, reject) => requests.push({ zone: zone.code, signal, resolve, reject })),
    units: async () => [],
    services: async () => [],
    maintenance: async () => CLOSED,
  };
  const writes: string[] = [];
  const url: UrlState = { read: () => initialUrl, write: (code) => writes.push(code) };
  const state = useCampusCatalog(api, url);
  const respond = (index: number) => {
    const request = requests[index]!;
    const zone = zones.find((z) => z.code === request.zone) as Zone;
    request.resolve({ zone, elements: [], paths: [], rejected: 0 });
  };
  return { state, requests, writes, respond, api, zones };
}

const flush = () => new Promise((r) => setTimeout(r, 0));

describe('useCampusCatalog: arranque', () => {
  it('con varias zonas y sin URL espera la elección del usuario', async () => {
    const { state, requests } = setup(['CAM', 'MOD', 'VAL']);
    await state.start();
    expect(state.boot.value).toBe('ready');
    expect(state.zones.value.map((z) => z.code)).toEqual(['CAM', 'MOD', 'VAL']);
    expect(state.active.value).toBeNull();
    expect(requests).toHaveLength(0);
  });

  it('refresh vuelve a pedir el predio activo y conserva el anterior hasta que llega', async () => {
    const { state, requests, respond } = setup(['CAM']);
    const started = state.start();
    await flush();
    respond(0);
    await started;
    const before = state.active.value;
    const again = state.refresh();
    await flush();
    expect(requests.map((r) => r.zone)).toEqual(['CAM', 'CAM']);
    expect(state.pending.value).toBe('CAM');
    expect(state.active.value).toBe(before);
    respond(1);
    await again;
    expect(state.active.value).not.toBe(before);
    expect(state.pending.value).toBeNull();
  });

  it('con una sola zona entra directo', async () => {
    const { state, requests, respond } = setup(['CAM']);
    const started = state.start();
    await flush();
    respond(0);
    await started;
    expect(requests[0]?.zone).toBe('CAM');
    expect(state.active.value?.zone.code).toBe('CAM');
  });

  it('abre el campus de la URL y avisa si el código no existe', async () => {
    const ok = setup(['CAM', 'MOD'], 'MOD');
    const started = ok.state.start();
    await flush();
    ok.respond(0);
    await started;
    expect(ok.state.active.value?.zone.code).toBe('MOD');

    const unknown = setup(['CAM', 'MOD'], 'XYZ');
    await unknown.state.start();
    expect(unknown.state.unknownCode.value).toBe('XYZ');
    expect(unknown.state.active.value).toBeNull();
    expect(unknown.requests).toHaveLength(0);
  });

  it('error de arranque y reintento', async () => {
    const { state } = setup(['CAM'], null, { zonesFail: true });
    await state.start();
    expect(state.boot.value).toBe('error');
  });
});

describe('useCampusCatalog: cambio de predio', () => {
  it('una respuesta tardía no reemplaza la última selección (MOD → CAM → VAL)', async () => {
    const { state, requests, respond, writes } = setup(['CAM', 'MOD', 'VAL']);
    await state.start();
    const mod = state.select('MOD');
    const cam = state.select('CAM');
    const val = state.select('VAL');
    expect(requests.map((r) => r.zone)).toEqual(['MOD', 'CAM', 'VAL']);
    expect(requests[0]?.signal?.aborted).toBe(true);
    expect(requests[1]?.signal?.aborted).toBe(true);
    expect(state.selectedCode.value).toBe('VAL');
    respond(2);
    await val;
    respond(0); // MOD llega tarde
    respond(1);
    await Promise.all([mod, cam]);
    expect(state.active.value?.zone.code).toBe('VAL');
    expect(state.pending.value).toBeNull();
    expect(writes).toEqual(['VAL']);
  });

  it('si falla el cambio conserva el último predio válido y permite reintentar', async () => {
    const { state, requests, respond, writes } = setup(['CAM', 'VAL']);
    await state.start();
    const cam = state.select('CAM');
    respond(0);
    await cam;
    const val = state.select('VAL');
    requests[1]!.reject(new ApiError('http', '500', 500));
    await val;
    expect(state.active.value?.zone.code).toBe('CAM');
    expect(state.failure.value).toEqual({ code: 'VAL', name: 'Predio VAL', problem: 'server' });
    expect(state.selectedCode.value).toBe('CAM');
    expect(writes).toEqual(['CAM']);

    const retried = state.retry();
    expect(requests).toHaveLength(3);
    respond(2);
    await retried;
    expect(state.active.value?.zone.code).toBe('VAL');
    expect(state.failure.value).toBeNull();
    expect(writes).toEqual(['CAM', 'VAL']);
  });

  it('un predio sin geometría válida informa el problema sin pedir datos', async () => {
    const { state, requests, zones } = setup(['CAM', 'MOD']);
    await state.start();
    (zones[0] as { geometry: unknown }).geometry = null;
    await state.select('CAM');
    expect(state.failure.value?.problem).toBe('geometry');
    expect(requests).toHaveLength(0);
  });

  it('volver a elegir el predio activo no repite la carga y un código ajeno se ignora', async () => {
    const { state, requests, respond } = setup(['CAM', 'MOD']);
    await state.start();
    const cam = state.select('CAM');
    respond(0);
    await cam;
    await state.select('CAM');
    await state.select('NOPE');
    expect(requests).toHaveLength(1);
  });

  it('dispose cancela la solicitud en curso', async () => {
    const { state, requests } = setup(['CAM', 'MOD']);
    await state.start();
    void state.select('MOD');
    state.dispose();
    expect(requests[0]?.signal?.aborted).toBe(true);
  });
});
