import { mount } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { CampusCatalog } from '../../../../../src/features/campus/domain/catalog';
import { buildCategoryIndex } from '../../../../../src/features/campus/domain/classification';
import { ALL_VISIBLE, toggle } from '../../../../../src/features/campus/domain/layer_filters';
import { parseElements, parseZones, type SpatialElement } from '../../../../../src/features/campus/domain/models';
import { SELECTABLE_LAYERS } from '../../../../../src/features/campus/presentation/map/layers';
import { elementFeature, MOD_EAST, MOD_WEST, page, point, polygon, zoneFeature, zonesBody } from '../../../../fixtures';

// Adaptador simulado de MapLibre: jsdom no tiene WebGL
const maps: FakeMap[] = [];
class FakeMap {
  handlers: Record<string, (event?: unknown) => void> = {};
  // Ids que devuelve queryRenderedFeatures (lo que MapLibre tendría dibujado bajo el puntero)
  rendered: { id: number; layer: string }[] = [];
  queried: string[][] = [];
  canvas = document.createElement('canvas');
  fits: { bbox: unknown; options: { padding: unknown; maxZoom: number } }[] = [];
  eases: { center: unknown; zoom: number }[] = [];
  calls: string[] = [];
  data: Record<string, unknown> = {};
  filters: Record<string, unknown> = {};
  setDataCalls = 0;
  removed = false;
  touchZoomRotate = { disableRotation: () => {} };
  constructor(readonly options: { container: HTMLElement }) {
    maps.push(this);
  }
  on(event: string, handler: (event?: unknown) => void) {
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
  fitBounds(bbox: unknown, options: { padding: unknown; maxZoom: number }) {
    this.calls.push('fit');
    this.fits.push({ bbox, options });
  }
  easeTo(options: { center: unknown; zoom: number }) {
    this.calls.push('ease');
    this.eases.push(options);
  }
  queryRenderedFeatures(_point: unknown, options: { layers: string[] }) {
    this.queried.push(options.layers);
    return this.rendered.filter((f) => options.layers.includes(f.layer)).map((f) => ({ id: f.id }));
  }
  getCanvas() {
    return this.canvas;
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
const propsOf = (i: number) => ({ catalog: catalogOf(i), index, visibility: ALL_VISIBLE, selected: null, frameToken: 0 });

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
    expect(Object.keys(map.data).sort()).toEqual(['campus', 'element-areas', 'element-lines', 'element-points', 'labels', 'mask', 'paths', 'selection']);
    expect(wrapper.find('.frame-button').text()).toBe('Ver campus completo');
    expect(wrapper.text()).toContain('Datos provisionales: 1 registros sin verificación en campo');

    // «Actualizar datos»: el mismo predio con datos nuevos conserva la vista del usuario
    map.calls.length = 0;
    await wrapper.setProps({ catalog: { ...catalogOf(0) } });
    expect(map.calls).not.toContain('fit');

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

describe('CampusMap · selección (W4)', () => {
  const [poly, multi, pin, unlocated] = parseElements(
    page([
      elementFeature(11, 'CAM', polygon()),
      elementFeature(12, 'CAM', { type: 'MultiPolygon', coordinates: [[MOD_WEST], [MOD_EAST]] }),
      elementFeature(13, 'CAM', point(-63.198, -17.778)),
      elementFeature(14, 'CAM', null),
    ]),
  ).items as [SpatialElement, SpatialElement, SpatialElement, SpatialElement];

  function ready(selected: SpatialElement | null = null) {
    const wrapper = mount(CampusMap, { props: { ...propsOf(0), selected } });
    const map = maps[0]!;
    map.handlers.load!();
    return { wrapper, map };
  }

  beforeEach(() => {
    maps.length = 0;
    vi.stubGlobal('ResizeObserver', class { observe() {} disconnect() {} });
    // El encuadre de la selección espera un cuadro: aquí se ejecuta en el acto
    vi.stubGlobal('requestAnimationFrame', (cb: FrameRequestCallback) => (cb(0), 1));
    vi.stubGlobal('cancelAnimationFrame', () => {});
    vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(1000);
    vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(700);
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({} as RenderingContext);
  });
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it('el clic emite el elemento dibujado más arriba, solo en capas seleccionables; el vacío no emite', async () => {
    const { wrapper, map } = ready();
    map.rendered = [{ id: 7, layer: 'paths-footpath' }, { id: 5, layer: 'element-points' }, { id: 3, layer: 'areas-fill' }];
    map.handlers.click!({ point: { x: 10, y: 10 } });
    expect(wrapper.emitted('select')).toEqual([[5]]);
    expect(map.queried.at(-1)).toEqual(SELECTABLE_LAYERS);
    expect(SELECTABLE_LAYERS).not.toContain('paths-footpath');

    map.rendered = [];
    map.handlers.click!({ point: { x: 10, y: 10 } });
    expect(wrapper.emitted('select')).toHaveLength(1);
  });

  it('el cursor es una mano solo sobre un elemento seleccionable', () => {
    const { map } = ready();
    map.rendered = [{ id: 3, layer: 'areas-fill' }];
    map.handlers.mousemove!({ point: { x: 1, y: 1 } });
    expect(map.canvas.style.cursor).toBe('pointer');
    map.rendered = [];
    map.handlers.mousemove!({ point: { x: 1, y: 1 } });
    expect(map.canvas.style.cursor).toBe('');
  });

  it('resalta en una fuente propia sin recargar las demás ni recrear el mapa', async () => {
    const { wrapper, map } = ready();
    const loads = map.setDataCalls;
    await wrapper.setProps({ selected: multi });
    const data = map.data.selection as { features: { geometry: { type: string; coordinates: unknown[] } }[] };
    expect(data.features[0]?.geometry.type).toBe('MultiPolygon');
    expect(data.features[0]?.geometry.coordinates).toHaveLength(2);
    expect(map.setDataCalls).toBe(loads + 1);
    await wrapper.setProps({ selected: null });
    expect((map.data.selection as { features: unknown[] }).features).toEqual([]);
    expect(maps).toHaveLength(1);
  });

  it('un elemento de categoría oculta se resalta igual: la capa de selección no usa los filtros de capas', async () => {
    const { wrapper, map } = ready();
    await wrapper.setProps({ visibility: toggle(ALL_VISIBLE, 'hiddenCategories', 'EDIFICIO'), selected: poly, frameToken: 1 });
    expect((map.data.selection as { features: unknown[] }).features).toHaveLength(1);
    expect(Object.keys(map.filters).filter((id) => id.startsWith('selection'))).toEqual([]);
    expect(map.calls).toContain('fit');
  });

  it('encuadra un polígono con margen y zoom máximo, y conserva los límites del campus', async () => {
    const { wrapper, map } = ready();
    map.calls.length = 0;
    await wrapper.setProps({ selected: poly, frameToken: 1 });
    expect(map.fits).toHaveLength(2);
    const fit = map.fits.at(-1)!;
    expect(fit.bbox).toEqual([-63.199, -17.779, -63.198, -17.778]);
    expect(fit.options.maxZoom).toBe(19);
    expect(map.calls).toEqual(['minZoom', 'maxBounds', 'fit']);
  });

  it('un multipolígono se encuadra con todas sus partes', async () => {
    const { wrapper, map } = ready();
    await wrapper.setProps({ selected: multi, frameToken: 1 });
    const [west, south, east, north] = map.fits.at(-1)!.bbox as number[];
    expect(west).toBeCloseTo(-63.2);
    expect(east).toBeCloseTo(-63.185);
    expect(south).toBeCloseTo(-17.78);
    expect(north).toBeCloseTo(-17.775);
  });

  it('un punto se centra a zoom de detalle; sin geometría no mueve la cámara', async () => {
    const { wrapper, map } = ready();
    await wrapper.setProps({ selected: pin, frameToken: 1 });
    expect(map.eases.at(-1)).toMatchObject({ center: [-63.198, -17.778], zoom: 18.5 });
    map.calls.length = 0;
    await wrapper.setProps({ selected: unlocated, frameToken: 2 });
    expect(map.calls).toEqual([]);
    expect((map.data.selection as { features: unknown[] }).features).toEqual([]);
  });

  it('no re-encuadra solo: únicamente cuando cambia frameToken', async () => {
    const { wrapper, map } = ready();
    await wrapper.setProps({ selected: poly, frameToken: 1 });
    const fits = map.fits.length;
    await wrapper.setProps({ visibility: toggle(ALL_VISIBLE, 'hiddenGroups', 'DEPORTE') });
    expect(map.fits).toHaveLength(fits);
    await wrapper.setProps({ frameToken: 2 });
    expect(map.fits).toHaveLength(fits + 1);
  });

  it('una selección previa al montaje se resalta y encuadra al cargar el mapa', () => {
    const { map } = ready(poly);
    expect((map.data.selection as { features: unknown[] }).features).toHaveLength(1);
    expect(map.fits).toHaveLength(2);
  });
});
