import { flushPromises, mount } from '@vue/test-utils';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import App from '../src/App.vue';
import { ApiError } from '../src/core/api_client';
import { useCampusCatalog } from '../src/features/campus/application/useCampusCatalog';
import { useMaintenance } from '../src/features/campus/application/useMaintenance';
import { useRelations } from '../src/features/campus/application/useRelations';
import { useSearch } from '../src/features/campus/application/useSearch';
import { useSelection } from '../src/features/campus/application/useSelection';
import type { CampusApi } from '../src/features/campus/data/campus_api';
import type { CampusCatalog } from '../src/features/campus/domain/catalog';
import { CLOSED, type MaintenanceAccess } from '../src/features/campus/domain/maintenance';
import { parseElements, parseZones } from '../src/features/campus/domain/models';
import type { Service, Unit } from '../src/features/campus/domain/relations';
import { elementFeature, page, polygon, zoneFeature, zonesBody } from './fixtures';

const ZONES = parseZones(zonesBody(zoneFeature(1, 'CAM'), zoneFeature(2, 'MOD'))).items;
const CATEGORIES = [
  { code: 'EDIFICACION', name: 'Edificación', parent: null, geometryKind: 'POLYGON' },
  { code: 'EDIFICIO', name: 'Edificio', parent: 'EDIFICACION', geometryKind: 'POLYGON' },
];
const ELEMENTS = parseElements(page([elementFeature(1, 'CAM', polygon()), elementFeature(2, 'CAM', null)])).items;
const UNITS: Unit[] = [
  {
    id: 1,
    code: 'FAC_X',
    name: 'Facultad X',
    unitType: 'FACULTAD',
    verificationStatus: 'IMPORTADO',
    locations: [{ elementId: 1, zone: 'CAM', role: 'OTRO', reference: '' }],
  },
];
const SERVICES: Service[] = [{ id: 1, elementId: 1, zone: 'CAM', category: 'SANITARIO', categoryName: 'Sanitario', schedule: '' }];

function memoryUrl(initial: string | null = null) {
  const state = { value: initial };
  return { state, url: { read: () => state.value, write: (v: string) => void (state.value = v), remove: () => void (state.value = null) } };
}

interface BuildOptions {
  url?: string | null;
  elemento?: string | null;
  catalog?: (code: string) => Promise<CampusCatalog>;
  zones?: () => Promise<unknown>;
  categoriesFail?: boolean;
  unitsFail?: () => boolean;
  maintenance?: () => Promise<MaintenanceAccess>;
}

function build(options: BuildOptions = {}) {
  const requested: string[] = [];
  const calls: string[] = [];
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
    units: async () => {
      calls.push('units');
      if (options.unitsFail?.()) throw new ApiError('network', 'x');
      return UNITS;
    },
    services: async (zone) => SERVICES.filter((s) => s.zone === zone),
    maintenance: async () => {
      calls.push('maintenance');
      return options.maintenance ? options.maintenance() : CLOSED;
    },
  };
  const catalog = useCampusCatalog(api, { read: () => options.url ?? null, write: () => {} });
  const element = memoryUrl(options.elemento ?? null);
  const selection = useSelection(catalog, element.url);
  const relations = useRelations(api);
  const search = useSearch({ api, zones: catalog.zones, active: catalog.active, index: catalog.index });
  const maintenance = useMaintenance(api);
  // El mapa real necesita WebGL: aquí se reemplaza por un doble que muestra el predio recibido
  const wrapper = mount(App, {
    props: { catalog, selection, relations, search, maintenance },
    attachTo: document.body,
    global: {
      stubs: {
        CampusMap: {
          name: 'MapStub',
          props: ['catalog', 'index', 'visibility', 'selected', 'frameToken'],
          emits: ['select'],
          template:
            '<div class="map-stub" :data-hidden="[...visibility.hiddenGroups].join()" :data-selected="selected?.id" :data-frame="frameToken">{{ catalog.zone.code }}</div>',
        },
      },
    },
  });
  const boot = async () => {
    await maintenance.load();
    await catalog.start();
    selection.restoreFromUrl();
    await flushPromises();
  };
  return { wrapper, catalog, selection, requested, calls, element: element.state, boot };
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

describe('App · consulta de infraestructura (W4)', () => {
  const MOD_ELEMENTS = parseElements(page([elementFeature(30, 'MOD', polygon(), { name: 'Aula Magna' })])).items;
  const byZone = async (code: string): Promise<CampusCatalog> => ({
    zone: ZONES.find((z) => z.code === code)!,
    elements: code === 'CAM' ? ELEMENTS : MOD_ELEMENTS,
    paths: [],
    rejected: 0,
  });
  const map = (wrapper: ReturnType<typeof build>['wrapper']) => wrapper.findComponent({ name: 'MapStub' });
  // jsdom no implementa scrollIntoView; se registra quién se desplaza
  const scrolled: string[] = [];
  beforeEach(() => {
    scrolled.length = 0;
    Element.prototype.scrollIntoView = function (this: Element) {
      scrolled.push(this.getAttribute('data-id') ?? this.id);
    };
  });

  it('clic en el mapa: ficha con siete secciones, fila resaltada, URL y encuadre', async () => {
    const { wrapper, boot, element } = build({ url: 'CAM' });
    await boot();
    await wrapper.find('.attribute-table .toggle').trigger('click');
    map(wrapper).vm.$emit('select', 1);
    await flushPromises();
    const panel = wrapper.find('.info-panel');
    expect(panel.find('h2').text()).toBe('Elemento 1');
    expect(panel.findAll('section[data-section]').map((s) => s.attributes('data-section'))).toEqual([
      'identification', 'classification', 'location', 'geography', 'units', 'services', 'provenance',
    ]);
    expect(panel.find('[data-flag="provisional"]').text()).toContain('Dato importado, sin verificar en campo');
    expect(panel.text()).toContain('Santa Cruz de la Sierra');
    expect(panel.text()).toContain('Facultad X');
    expect(panel.text()).toContain('Sanitario');
    expect(wrapper.find('tr[data-id="1"]').classes()).toContain('selected');
    expect(map(wrapper).attributes('data-selected')).toBe('1');
    expect(map(wrapper).attributes('data-frame')).toBe('1');
    expect(element.value).toBe('1');
    wrapper.unmount();
  });

  it('cerrar con ✕ o Escape limpia la selección y la URL', async () => {
    const { wrapper, boot, element } = build({ url: 'CAM' });
    await boot();
    map(wrapper).vm.$emit('select', 1);
    await flushPromises();
    await wrapper.find('.info-panel .close').trigger('click');
    expect(wrapper.find('.info-panel').exists()).toBe(false);
    expect(element.value).toBeNull();

    map(wrapper).vm.$emit('select', 1);
    await flushPromises();
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
    await flushPromises();
    expect(wrapper.find('.info-panel').exists()).toBe(false);
    wrapper.unmount();
  });

  it('enlace directo válido abre la ficha; uno inexistente avisa sin mostrar datos', async () => {
    const ok = build({ url: 'CAM', elemento: '1' });
    await ok.boot();
    expect(ok.wrapper.find('.info-panel h2').text()).toBe('Elemento 1');
    ok.wrapper.unmount();

    const bad = build({ url: 'CAM', elemento: '999' });
    await bad.boot();
    expect(bad.wrapper.find('.info-panel').exists()).toBe(false);
    expect(bad.wrapper.text()).toContain('El elemento «999» no existe en Predio CAM');
    expect(bad.element.value).toBeNull();
    bad.wrapper.unmount();
  });

  it('búsqueda con teclado: elemento sin geometría abre la ficha sin mover la cámara', async () => {
    const { wrapper, boot } = build({ url: 'CAM' });
    await boot();
    const input = wrapper.find('#search-input');
    await input.setValue('  ELEMENTO   2 ');
    await input.trigger('keydown', { key: 'ArrowDown' });
    expect(wrapper.find('[role="option"][aria-selected="true"]').text()).toContain('Elemento 2');
    await input.trigger('keydown', { key: 'Enter' });
    await flushPromises();
    const panel = wrapper.find('.info-panel');
    expect(panel.find('[data-flag="unlocated"]').text()).toContain('Ubicación pendiente de levantamiento');
    expect((panel.find('.frame').element as HTMLButtonElement).disabled).toBe(true);
    expect(map(wrapper).attributes('data-frame')).toBe('1');
    // Con la lista ya cerrada, Escape en el buscador cierra la ficha
    input.element.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
    await flushPromises();
    expect(wrapper.find('.info-panel').exists()).toBe(false);
    wrapper.unmount();
  });

  it('búsqueda sin resultados muestra un estado vacío', async () => {
    const { wrapper, boot } = build({ url: 'CAM' });
    await boot();
    await wrapper.find('#search-input').setValue('zzz');
    expect(wrapper.text()).toContain('Sin resultados para «zzz»');
    wrapper.unmount();
  });

  it('fila de la tabla selecciona; un filtro que la excluye se avisa en ficha y tabla', async () => {
    const { wrapper, boot } = build({ url: 'CAM' });
    await boot();
    await wrapper.find('.attribute-table .toggle').trigger('click');
    await wrapper.find('tr[data-id="1"]').trigger('click');
    await flushPromises();
    expect(wrapper.find('.info-panel h2').text()).toBe('Elemento 1');
    const geometry = wrapper.findAll('.attribute-table select')[2]!;
    await geometry.setValue('unlocated');
    expect(wrapper.findAll('tbody tr').map((r) => r.attributes('data-id'))).toEqual(['2']);
    expect(wrapper.find('[data-flag="table"]').exists()).toBe(true);
    expect(wrapper.find('[data-note="selected"]').exists()).toBe(true);
    wrapper.unmount();
  });

  it('categoría oculta: la búsqueda la selecciona, la ficha lo explica y el filtro de capas se mantiene', async () => {
    const { wrapper, boot } = build({ url: 'CAM' });
    await boot();
    await wrapper.find('.layer-panel [data-group="EDIFICACION"] input').trigger('change');
    await wrapper.find('.attribute-table .toggle').trigger('click');
    expect(wrapper.find('[data-note="layers"]').text()).toContain('2 elementos de capas ocultas');
    await wrapper.find('#search-input').setValue('elemento 1');
    await wrapper.find('[role="option"]').trigger('click');
    await flushPromises();
    expect(wrapper.find('[data-flag="hidden"]').exists()).toBe(true);
    expect(map(wrapper).attributes('data-hidden')).toBe('EDIFICACION');
    expect(map(wrapper).attributes('data-selected')).toBe('1');
    wrapper.unmount();
  });

  it('un fallo de unidades queda en su sección y se puede reintentar', async () => {
    let fail = true;
    const { wrapper, boot } = build({ url: 'CAM', unitsFail: () => fail });
    await boot();
    map(wrapper).vm.$emit('select', 1);
    await flushPromises();
    const units = wrapper.find('[data-section="units"]');
    expect(units.text()).toContain('No se pudieron cargar las unidades vinculadas');
    expect(wrapper.find('[data-section="services"]').text()).toContain('Sanitario');
    fail = false;
    await units.find('button').trigger('click');
    await flushPromises();
    expect(wrapper.find('[data-section="units"]').text()).toContain('Facultad X');
    wrapper.unmount();
  });

  it('cambiar de campus cierra la ficha del predio anterior', async () => {
    const { wrapper, boot, element } = build({ url: 'CAM', catalog: byZone });
    await boot();
    map(wrapper).vm.$emit('select', 1);
    await flushPromises();
    await wrapper.find('#campus-header').setValue('MOD');
    await flushPromises();
    expect(map(wrapper).text()).toBe('MOD');
    expect(wrapper.find('.info-panel').exists()).toBe(false);
    expect(element.value).toBeNull();
    wrapper.unmount();
  });

  it('resultado de otro campus: cambia de predio, selecciona y abre la ficha', async () => {
    const { wrapper, boot, element, requested } = build({ url: 'CAM', catalog: byZone });
    await boot();
    await wrapper.find('.search .scope input').setValue(true);
    await wrapper.find('#search-input').setValue('aula');
    await flushPromises();
    const option = wrapper.find('[role="option"]');
    expect(option.text()).toContain('Ver en Predio MOD');
    expect(requested).toEqual(['CAM', 'MOD']);
    await option.trigger('click');
    await flushPromises();
    expect(map(wrapper).text()).toBe('MOD');
    expect(wrapper.find('.info-panel h2').text()).toBe('Aula Magna');
    expect(element.value).toBe('30');
    wrapper.unmount();
  });

  it('selección desde el mapa: la tabla abierta desplaza la fila; plegada no se abre sola', async () => {
    const { wrapper, boot } = build({ url: 'CAM' });
    await boot();
    map(wrapper).vm.$emit('select', 2);
    await flushPromises();
    expect(wrapper.find('.attribute-table').classes()).not.toContain('expanded');
    expect(scrolled).toEqual([]);
    await wrapper.find('.attribute-table .toggle').trigger('click');
    await flushPromises();
    map(wrapper).vm.$emit('select', 1);
    await flushPromises();
    expect(scrolled.at(-1)).toBe('1');
    expect(wrapper.find('tr.selected').attributes('data-id')).toBe('1');
    wrapper.unmount();
  });

  it('Escape en un filtro de la tabla no cierra la ficha; al cerrar, el foco vuelve a quien la abrió', async () => {
    const { wrapper, boot } = build({ url: 'CAM' });
    await boot();
    await wrapper.find('.attribute-table .toggle').trigger('click');
    const row = wrapper.find('tr[data-id="1"]');
    (row.element as HTMLElement).focus();
    await row.trigger('keydown', { key: 'Enter' });
    await flushPromises();
    const filter = wrapper.find('.attribute-table .filters input[type="search"]');
    filter.element.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
    await flushPromises();
    expect(wrapper.find('.info-panel').exists()).toBe(true);
    await wrapper.find('.info-panel .close').trigger('click');
    expect(document.activeElement?.getAttribute('data-id')).toBe('1');
    wrapper.unmount();
  });

  it('el aviso de id inexistente se puede cerrar', async () => {
    const { wrapper, boot } = build({ url: 'CAM', elemento: '999' });
    await boot();
    const notice = wrapper.findAll('.notice').find((n) => n.text().includes('«999»'))!;
    await notice.find('button').trigger('click');
    expect(wrapper.text()).not.toContain('«999»');
    wrapper.unmount();
  });
});

describe('App · mantenimiento SIG (W5)', () => {
  const ADMIN = '/admin/infraestructura/spatialelement/';
  const editor: MaintenanceAccess = { available: true, adminUrl: ADMIN, canAdd: true, canChange: true };
  const map = (wrapper: ReturnType<typeof build>['wrapper']) => wrapper.findComponent({ name: 'MapStub' });
  const refreshButton = (wrapper: ReturnType<typeof build>['wrapper']) =>
    wrapper.findAll('.topbar button').find((b) => b.text() === 'Actualizar datos')!;
  beforeEach(() => {
    Element.prototype.scrollIntoView = () => {};
  });

  it('sin permisos no hay enlace de mantenimiento ni de edición', async () => {
    const { wrapper, boot } = build({ url: 'CAM' });
    await boot();
    map(wrapper).vm.$emit('select', 1);
    await flushPromises();
    expect(wrapper.find('a.maintenance').exists()).toBe(false);
    expect(wrapper.find('.info-panel a.edit').exists()).toBe(false);
    expect(wrapper.text()).not.toContain('Mantenimiento SIG');
    wrapper.unmount();
  });

  it('con permisos abre el Admin del mismo origen en otra pestaña, y la ficha enlaza a su edición', async () => {
    const { wrapper, boot } = build({ url: 'CAM', maintenance: async () => editor });
    await boot();
    const link = wrapper.find('a.maintenance');
    expect(link.text()).toBe('Mantenimiento SIG');
    expect(link.attributes()).toMatchObject({ href: ADMIN, target: '_blank', rel: 'noopener' });
    map(wrapper).vm.$emit('select', 1);
    await flushPromises();
    expect(wrapper.find('.info-panel a.edit').attributes('href')).toBe(`${ADMIN}1/change/`);
    wrapper.unmount();
  });

  it('solo permiso de alta: enlace al mantenimiento, pero no a la edición del elemento', async () => {
    const { wrapper, boot } = build({ url: 'CAM', maintenance: async () => ({ ...editor, canChange: false }) });
    await boot();
    map(wrapper).vm.$emit('select', 1);
    await flushPromises();
    expect(wrapper.find('a.maintenance').exists()).toBe(true);
    expect(wrapper.find('.info-panel a.edit').exists()).toBe(false);
    wrapper.unmount();
  });

  it('un fallo al consultar capacidades deja el mantenimiento cerrado sin afectar al visor', async () => {
    const { wrapper, boot } = build({
      url: 'CAM',
      maintenance: async () => {
        throw new ApiError('http', 'x', 500);
      },
    });
    await boot();
    expect(wrapper.find('a.maintenance').exists()).toBe(false);
    expect(wrapper.find('.map-stub').text()).toBe('CAM');
    wrapper.unmount();
  });

  it('«Actualizar datos» muestra los atributos guardados sin perder la selección ni mover la cámara', async () => {
    let version = 1;
    const catalogFor = async (code: string): Promise<CampusCatalog> => ({
      zone: ZONES.find((z) => z.code === code)!,
      elements: parseElements(
        page([
          version === 1
            ? elementFeature(1, 'CAM', polygon(), { name: 'Cancha', category: 'EDIFICIO', area_m2: 600, area_status: 'AVAILABLE', source: 'CAMPO' })
            : elementFeature(1, 'CAM', polygon(), { name: 'Bloque nuevo', category: 'EDIFICIO', area_m2: 120, area_status: 'AVAILABLE', source: 'CAMPO' }),
        ]),
      ).items,
      paths: [],
      rejected: 0,
    });
    const { wrapper, boot, requested, calls, element } = build({ url: 'CAM', catalog: catalogFor, maintenance: async () => editor });
    await boot();
    map(wrapper).vm.$emit('select', 1);
    await flushPromises();
    expect(wrapper.find('.info-panel [data-field="area"]').text()).toBe('600,0 m²');
    const frame = map(wrapper).attributes('data-frame');
    version = 2;
    await refreshButton(wrapper).trigger('click');
    await flushPromises();
    expect(requested).toEqual(['CAM', 'CAM']);
    expect(calls.filter((c) => c === 'maintenance')).toHaveLength(2);
    expect(calls.filter((c) => c === 'units')).toHaveLength(2);
    expect(wrapper.find('.info-panel h2').text()).toBe('Bloque nuevo');
    expect(wrapper.find('.info-panel [data-field="area"]').text()).toBe('120,0 m²');
    await wrapper.find('.attribute-table .toggle').trigger('click');
    expect(wrapper.find('tr[data-id="1"]').text()).toContain('Bloque nuevo');
    expect(wrapper.find('tr[data-id="1"]').classes()).toContain('selected');
    expect(map(wrapper).attributes('data-selected')).toBe('1');
    expect(map(wrapper).attributes('data-frame')).toBe(frame);
    expect(element.value).toBe('1');
    wrapper.unmount();
  });

  it('si falla la actualización se conserva el catálogo y la ficha, con aviso y reintento', async () => {
    let fail = false;
    const { wrapper, boot } = build({
      url: 'CAM',
      catalog: async (code) => {
        if (fail) throw new ApiError('network', 'x');
        return { zone: ZONES.find((z) => z.code === code)!, elements: ELEMENTS, paths: [], rejected: 0 };
      },
    });
    await boot();
    map(wrapper).vm.$emit('select', 1);
    await flushPromises();
    fail = true;
    await refreshButton(wrapper).trigger('click');
    await flushPromises();
    expect(wrapper.find('.map-stub').text()).toBe('CAM');
    expect(wrapper.find('.info-panel h2').text()).toBe('Elemento 1');
    expect(wrapper.find('.notice.error').text()).toContain('No se pudo cargar Predio CAM');
    expect(wrapper.find('.notice.error button').text()).toBe('Reintentar');
    wrapper.unmount();
  });

  it('si el elemento seleccionado ya no existe tras actualizar, se avisa y se cierra la ficha', async () => {
    let removed = false;
    const { wrapper, boot, element } = build({
      url: 'CAM',
      catalog: async (code) => ({
        zone: ZONES.find((z) => z.code === code)!,
        elements: removed ? ELEMENTS.filter((e) => e.id !== 1) : ELEMENTS,
        paths: [],
        rejected: 0,
      }),
    });
    await boot();
    map(wrapper).vm.$emit('select', 1);
    await flushPromises();
    removed = true;
    await refreshButton(wrapper).trigger('click');
    await flushPromises();
    expect(wrapper.find('.info-panel').exists()).toBe(false);
    expect(wrapper.text()).toContain('El elemento «1» no existe en Predio CAM');
    expect(element.value).toBeNull();
    wrapper.unmount();
  });
});
