import { flushPromises, mount } from '@vue/test-utils';
import { describe, expect, it, vi } from 'vitest';
import App from '../src/App.vue';
import { ApiError } from '../src/core/api_client';
import { useCampusCatalog } from '../src/features/campus/application/useCampusCatalog';
import type { CampusApi } from '../src/features/campus/data/campus_api';
import type { CampusCatalog } from '../src/features/campus/domain/catalog';
import { parseElements, parseZones } from '../src/features/campus/domain/models';
import { elementFeature, page, polygon, zoneFeature, zonesBody } from './fixtures';

const ZONES = parseZones(zonesBody(zoneFeature(1, 'CAM'), zoneFeature(2, 'MOD'))).items;
const CATEGORIES = [
  { code: 'EDIFICACION', name: 'Edificación', parent: null, geometryKind: 'POLYGON' },
  { code: 'EDIFICIO', name: 'Edificio', parent: 'EDIFICACION', geometryKind: 'POLYGON' },
];
const ELEMENTS = parseElements(page([elementFeature(1, 'CAM', polygon()), elementFeature(2, 'CAM', null)])).items;

function build(options: { url?: string | null; catalog?: (code: string) => Promise<CampusCatalog>; zones?: () => Promise<unknown>; categoriesFail?: boolean } = {}) {
  const requested: string[] = [];
  const api: CampusApi = {
    zones: (options.zones ?? (async () => ({ items: ZONES, rejected: 0 }))) as CampusApi['zones'],
    sedes: async () => [{ code: 'SCZ', name: 'Santa Cruz de la Sierra', zones: ['CAM', 'MOD'] }],
    categories: async () => {
      if (options.categoriesFail) throw new ApiError('http', 'x', 500);
      return CATEGORIES;
    },
    catalog: (zone) => {
      requested.push(zone.code);
      return options.catalog ? options.catalog(zone.code) : Promise.resolve({ zone, elements: ELEMENTS, paths: [], rejected: 0 });
    },
  };
  const catalog = useCampusCatalog(api, { read: () => options.url ?? null, write: () => {} });
  // El mapa real necesita WebGL: aquí se reemplaza por un doble que muestra el predio recibido
  const wrapper = mount(App, {
    props: { catalog },
    global: {
      stubs: {
        CampusMap: {
          props: ['catalog', 'index', 'visibility'],
          template: '<div class="map-stub" :data-hidden="[...visibility.hiddenGroups].join()">{{ catalog.zone.code }}</div>',
        },
      },
    },
  });
  return { wrapper, catalog, requested };
}

describe('App', () => {
  it('muestra la carga inicial y luego pide elegir un campus', async () => {
    const { wrapper, catalog } = build();
    expect(wrapper.text()).toContain('Cargando campus disponibles');
    await catalog.start();
    await flushPromises();
    expect(wrapper.text()).toContain('SIG-SEVEN');
    expect(wrapper.text()).toContain('Elija un campus');
    expect(wrapper.find('.map-stub').exists()).toBe(false);
    expect(wrapper.findAll('select')).toHaveLength(2); // encabezado y tarjeta de bienvenida
  });

  it('error de conexión con reintento, sin texto técnico', async () => {
    let fail = true;
    const { wrapper, catalog } = build({
      zones: async () => {
        if (fail) throw new ApiError('network', 'TypeError: Failed to fetch');
        return { items: ZONES, rejected: 0 };
      },
    });
    await catalog.start();
    await flushPromises();
    expect(wrapper.text()).toContain('No se pudo conectar con SIG-SEVEN');
    expect(wrapper.text()).not.toContain('Failed to fetch');
    fail = false;
    await wrapper.find('button').trigger('click');
    await flushPromises();
    expect(wrapper.text()).toContain('Elija un campus');
  });

  it('con un campus seleccionado muestra su nombre, conteos y el mapa', async () => {
    const { wrapper, catalog } = build({ url: 'CAM' });
    await catalog.start();
    await flushPromises();
    expect(wrapper.find('.map-stub').text()).toBe('CAM');
    expect(wrapper.find('.status').text()).toContain('Predio CAM');
    expect(wrapper.find('.status').text()).toContain('2 elementos · 0 senderos · 25 ha');
    expect((wrapper.find('#campus-header').element as HTMLSelectElement).value).toBe('CAM');
  });

  it('predio sin infraestructura: avisa y sigue mostrando el límite', async () => {
    const { wrapper, catalog } = build({
      url: 'MOD',
      catalog: async (code) => ({ zone: ZONES.find((z) => z.code === code)!, elements: [], paths: [], rejected: 0 }),
    });
    await catalog.start();
    await flushPromises();
    expect(wrapper.find('.map-stub').text()).toBe('MOD');
    expect(wrapper.text()).toContain('todavía no tiene infraestructura cargada');
  });

  it('si falla el cambio conserva el predio anterior y ofrece reintentar', async () => {
    let failMod = true;
    const { wrapper, catalog } = build({
      url: 'CAM',
      catalog: async (code) => {
        if (code === 'MOD' && failMod) throw new ApiError('network', 'x');
        return { zone: ZONES.find((z) => z.code === code)!, elements: [], paths: [], rejected: 0 };
      },
    });
    await catalog.start();
    await flushPromises();
    await wrapper.find('#campus-header').setValue('MOD');
    await flushPromises();
    expect(wrapper.find('.map-stub').text()).toBe('CAM');
    expect(wrapper.find('[role="alert"]').text()).toContain('No se pudo cargar Predio MOD');
    expect(wrapper.find('[role="alert"]').text()).toContain('Se mantiene Predio CAM');
    failMod = false;
    await wrapper.find('[role="alert"] button').trigger('click');
    await flushPromises();
    expect(wrapper.find('.map-stub').text()).toBe('MOD');
    expect(wrapper.find('[role="alert"]').exists()).toBe(false);
  });

  it('un campus inexistente en la URL se avisa y no se elige otro en silencio', async () => {
    const { wrapper, catalog } = build({ url: 'XYZ' });
    await catalog.start();
    await flushPromises();
    expect(wrapper.text()).toContain('El campus «XYZ» no existe');
    expect(wrapper.find('.map-stub').exists()).toBe(false);
  });

  it('panel de capas: ocultar un grupo no recarga el catálogo y se conserva al cambiar de campus', async () => {
    const { wrapper, catalog, requested } = build({ url: 'CAM' });
    await catalog.start();
    await flushPromises();
    expect(wrapper.find('.layer-panel [data-group="EDIFICACION"]').text()).toContain('Edificación');
    await wrapper.find('.layer-panel [data-group="EDIFICACION"] input').trigger('change');
    expect(wrapper.find('.map-stub').attributes('data-hidden')).toBe('EDIFICACION');
    expect(requested).toEqual(['CAM']);
    expect(wrapper.find('.legend [data-group]').exists()).toBe(false);
    await wrapper.find('#campus-header').setValue('MOD');
    await flushPromises();
    expect(wrapper.find('.map-stub').text()).toBe('MOD');
    expect(wrapper.find('.map-stub').attributes('data-hidden')).toBe('EDIFICACION');
  });

  it('sin categorías del servidor el visor sigue funcionando con el grupo genérico', async () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
    const { wrapper, catalog } = build({ url: 'CAM', categoriesFail: true });
    await catalog.start();
    await flushPromises();
    expect(wrapper.find('.map-stub').text()).toBe('CAM');
    expect(wrapper.find('.layer-panel [data-group="OTROS"]').text()).toContain('Otras categorías');
    expect(warn).toHaveBeenCalled();
    warn.mockRestore();
  });
});
