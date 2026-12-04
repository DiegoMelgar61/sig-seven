import { mount } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { CampusCatalog } from '../../../../../src/features/campus/domain/catalog';
import { buildCategoryIndex } from '../../../../../src/features/campus/domain/classification';
import { ALL_VISIBLE, toggle } from '../../../../../src/features/campus/domain/layer_filters';
import { parseZones } from '../../../../../src/features/campus/domain/models';
import { MOD_EAST, MOD_WEST, zoneFeature, zonesBody } from '../../../../fixtures';

// Adaptador simulado de MapLibre: jsdom no tiene WebGL
const maps: FakeMap[] = [];
class FakeMap {
  handlers: Record<string, () => void> = {};
  calls: string[] = [];
  data: Record<string, unknown> = {};
  filters: Record<string, unknown> = {};
  setDataCalls = 0;
  removed = false;
  touchZoomRotate = { disableRotation: () => {} };
  constructor(readonly options: { container: HTMLElement }) {
    maps.push(this);
  }
  on(event: string, handler: () => void) {
    this.handlers[event] = handler;
  }
  addControl() {}
  getContainer() {
    return this.options.container;
  }
  getSource(id: string) {
    return {
      setData: (value: unknown) => {
        this.setDataCalls += 1;
        this.data[id] = value;
      },
    };
  }
  setFilter(id: string, filter: unknown) {
    this.filters[id] = filter;
  }
  setMaxBounds(b: unknown) {
    this.calls.push(b ? 'maxBounds' : 'maxBounds:null');
  }
  setMinZoom() {
    this.calls.push('minZoom');
  }
  fitBounds() {
    this.calls.push('fit');
  }
  resize() {}
  remove() {
    this.removed = true;
  }
}
vi.mock('maplibre-gl', () => ({ Map: FakeMap, NavigationControl: class {}, setWorkerUrl: () => {} }));

const { default: CampusMap } = await import('../../../../../src/features/campus/presentation/map/CampusMap.vue');

const zones = parseZones(zonesBody(zoneFeature(1, 'CAM'), zoneFeature(2, 'MOD', [[MOD_WEST], [MOD_EAST]]))).items;
const catalogOf = (i: number): CampusCatalog => ({ zone: zones[i]!, elements: [], paths: [], rejected: 0 });
const index = buildCategoryIndex([]);
const propsOf = (i: number) => ({ catalog: catalogOf(i), index, visibility: ALL_VISIBLE });

describe('CampusMap', () => {
  beforeEach(() => {
    maps.length = 0;
    vi.stubGlobal('ResizeObserver', class { observe() {} disconnect() {} });
    vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(1000);
    vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(700);
  });
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it('sin WebGL 2 muestra un estado comprensible y no crea el mapa', async () => {
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null);
    const wrapper = mount(CampusMap, { props: propsOf(0) });
    await wrapper.vm.$nextTick();
    expect(wrapper.find('[role="alert"]').text()).toContain('El mapa no puede mostrarse en este navegador');
    expect(maps).toHaveLength(0);
    expect(wrapper.text()).toContain('Datos: © colaboradores de OpenStreetMap');
  });

  it('dibuja el predio al cargar, encuadra, muestra controles y atribución, y re-encuadra al cambiar', async () => {
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({} as RenderingContext);
    const wrapper = mount(CampusMap, { props: propsOf(0) });
    const map = maps[0]!;
    expect(wrapper.find('.frame-button').exists()).toBe(false);
    map.handlers.load!();
    await wrapper.vm.$nextTick();
    expect(map.calls).toEqual(['maxBounds:null', 'minZoom', 'fit', 'minZoom', 'maxBounds']);
    expect(Object.keys(map.data).sort()).toEqual(['campus', 'element-areas', 'element-lines', 'element-points', 'labels', 'mask', 'paths']);
    expect(wrapper.find('.frame-button').text()).toBe('Ver campus completo');
    expect(wrapper.text()).toContain('Datos provisionales: 1 registros sin verificación en campo');

    map.calls.length = 0;
    await wrapper.setProps({ catalog: catalogOf(1) });
    expect(map.calls[0]).toBe('maxBounds:null');
    expect((map.data.campus as { features: { properties: { code: string } }[] }).features[0]?.properties.code).toBe('MOD');

    map.calls.length = 0;
    await wrapper.find('.frame-button').trigger('click');
    expect(map.calls).toContain('fit');

    wrapper.unmount();
    expect(map.removed).toBe(true);
  });

  it('ocultar un grupo o un tipo de sendero solo cambia filtros: no recrea el mapa ni recarga datos', async () => {
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({} as RenderingContext);
    const wrapper = mount(CampusMap, { props: propsOf(0) });
    const map = maps[0]!;
    map.handlers.load!();
    await wrapper.vm.$nextTick();
    const loads = map.setDataCalls;
    map.calls.length = 0;
    expect(JSON.stringify(map.filters['areas-fill'])).toContain('"literal",[]');

    await wrapper.setProps({ visibility: toggle(toggle(ALL_VISIBLE, 'hiddenGroups', 'DEPORTE'), 'hiddenPaths', 'PEATONAL') });
    expect(JSON.stringify(map.filters['areas-ground-fill'])).toContain('["DEPORTE"]');
    expect(JSON.stringify(map.filters['labels-major'])).toContain('["DEPORTE"]');
    expect(JSON.stringify(map.filters['paths-footpath'])).toContain('["PEATONAL"]');
    expect(JSON.stringify(map.filters['paths-road'])).toContain('["PEATONAL"]');
    expect(map.setDataCalls).toBe(loads);
    expect(maps).toHaveLength(1);
    expect(map.calls).not.toContain('fit');
  });

  it('pérdida del contexto WebGL: aviso en lugar de un área negra', async () => {
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({} as RenderingContext);
    const wrapper = mount(CampusMap, { props: propsOf(0) });
    maps[0]!.handlers.webglcontextlost!();
    await wrapper.vm.$nextTick();
    expect(wrapper.find('[role="alert"]').text()).toContain('El mapa dejó de responder');
  });
});
