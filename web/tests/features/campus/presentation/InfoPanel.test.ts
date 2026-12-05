import { mount } from '@vue/test-utils';
import { describe, expect, it } from 'vitest';
import type { LoadStatus } from '../../../../src/features/campus/application/useRelations';
import { buildCategoryIndex } from '../../../../src/features/campus/domain/classification';
import { parseElements, parseZones, type SpatialElement } from '../../../../src/features/campus/domain/models';
import type { ElementUnit, Service } from '../../../../src/features/campus/domain/relations';
import InfoPanel from '../../../../src/features/campus/presentation/InfoPanel.vue';
import { elementFeature, page, point, polygon, zoneFeature, zonesBody } from '../../../fixtures';

const zone = parseZones(zonesBody(zoneFeature(2, 'MOD'))).items[0]!;
const index = buildCategoryIndex([
  { code: 'EDIFICACION', name: 'Edificación', parent: null, geometryKind: 'POLYGON' },
  { code: 'EDIFICIO', name: 'Edificio', parent: 'EDIFICACION', geometryKind: 'POLYGON' },
]);
const [building, pin, unnamed, bare] = parseElements(
  page([
    elementFeature(41, 'MOD', polygon(), {
      name: 'Módulo 243', code: 'OSM-W250729567', area_m2: 991.8509329524712, area_status: 'AVAILABLE',
      parent: 'EL-1', captured_at: '2026-12-04T01:21:06-04:00', source_ref: 'way/250729567', source_version: '9', notes: 'Importado de OSM',
    }),
    elementFeature(5, 'MOD', point(-63.198, -17.778), { name: 'Cajero', area_m2: null, area_status: 'UNAVAILABLE', verification_status: 'VERIFICADO' }),
    elementFeature(187, 'MOD', polygon(), { name: 'Edificio sin nombre en OSM (way/1210825958)', area_m2: 12500, area_status: 'AVAILABLE' }),
    elementFeature(9, 'MOD', null, { name: 'Pendiente', source: '', attribution: '', source_ref: '', source_version: '', verification_status: '' }),
  ]),
).items as [SpatialElement, SpatialElement, SpatialElement, SpatialElement];

const ready = <T,>(items: T[]) => ({ status: 'ready' as LoadStatus, items });

function render(element: SpatialElement, extra: Record<string, unknown> = {}) {
  return mount(InfoPanel, {
    props: {
      element,
      zone,
      sedeName: 'Santa Cruz de la Sierra',
      index,
      container: null,
      units: ready<ElementUnit>([]),
      services: ready<Service>([]),
      hiddenInMap: false,
      excludedFromTable: false,
      ...extra,
    },
  });
}
const field = (wrapper: ReturnType<typeof render>, section: string) => wrapper.find(`[data-section="${section}"]`).text();

describe('InfoPanel', () => {
  it('Módulo 243: identificación, clasificación, ubicación, superficie y procedencia', () => {
    const wrapper = render(building, { container: { ...building, name: 'Bloque central', code: 'EL-1' } });
    expect(wrapper.find('h2').text()).toBe('Módulo 243');
    expect(field(wrapper, 'identification')).toContain('OSM-W250729567');
    expect(field(wrapper, 'identification')).toContain('41');
    expect(field(wrapper, 'classification')).toContain('Edificación');
    expect(field(wrapper, 'location')).toContain('Predio MOD');
    expect(field(wrapper, 'location')).toContain('Santa Cruz de la Sierra');
    expect(field(wrapper, 'location')).toContain('Bloque central (EL-1)');
    expect(field(wrapper, 'location')).toContain('Piso');
    expect(wrapper.find('[data-field="area"]').text()).toBe('991,9 m²');
    expect(field(wrapper, 'geography')).toContain('Polígono');
    const provenance = field(wrapper, 'provenance');
    expect(provenance).toContain('Importado (sin verificar)');
    expect(provenance).toContain('04/12/2026');
    expect(provenance).toContain('way/250729567');
    expect(provenance).toContain('Importado de OSM');
    expect(wrapper.find('[data-flag="provisional"]').exists()).toBe(true);
  });

  it('punto: coordenadas lat/lon separadas y superficie que no aplica', () => {
    const wrapper = render(pin);
    expect(wrapper.find('[data-field="area"]').text()).toBe('No aplica (elemento puntual)');
    expect(field(wrapper, 'geography')).toContain('lat -17,778000, lon -63,198000');
    expect(wrapper.find('[data-flag="provisional"]').exists()).toBe(false);
  });

  it('sin nombre propio: título neutro, aviso y hectáreas para superficies grandes', () => {
    const wrapper = render(unnamed);
    expect(wrapper.find('h2').text()).toBe('Edificio sin nombre registrado');
    expect(wrapper.find('[data-flag="unnamed"]').text()).toContain('Pendiente de identificación');
    expect(wrapper.find('[data-field="area"]').text()).toBe('12.500,0 m² (1,25 ha)');
  });

  it('datos ausentes: «No registrado», sin geometría y sin inventar valores', () => {
    const wrapper = render(bare);
    expect(wrapper.find('[data-flag="unlocated"]').text()).toContain('Ubicación pendiente de levantamiento');
    expect((wrapper.find('.frame').element as HTMLButtonElement).disabled).toBe(true);
    expect(field(wrapper, 'provenance')).toContain('No registrado');
    expect(field(wrapper, 'location')).toContain('No registrado');
    expect(wrapper.find('[data-field="area"]').text()).toBe('No disponible');
  });

  it('relaciones: carga, error con reintento, unidades con función y servicios con horario solo si existe', async () => {
    const loading = render(building, { units: { status: 'loading', items: [] }, services: { status: 'error', items: [] } });
    expect(field(loading, 'units')).toContain('Cargando unidades');
    await loading.find('[data-section="services"] button').trigger('click');
    expect(loading.emitted('retry')).toHaveLength(1);

    const unit = { id: 1, code: 'FAC', name: 'Facultad de Ciencias Exactas', unitType: 'FACULTAD', locations: [], verificationStatus: '' };
    const wrapper = render(building, {
      units: ready<ElementUnit>([{ unit, location: { elementId: 41, zone: 'MOD', role: 'OTRO', reference: '' } }]),
      services: ready<Service>([
        { id: 1, elementId: 41, zone: 'MOD', category: 'PARQUEO', categoryName: 'Parqueo', schedule: '' },
        { id: 2, elementId: 41, zone: 'MOD', category: 'SANITARIO', categoryName: 'Sanitario', schedule: '08:00–20:00' },
      ]),
    });
    expect(field(wrapper, 'units')).toContain('Facultad de Ciencias Exactas · Facultad · relación: Otro');
    expect(field(wrapper, 'services')).toContain('Parqueo');
    expect(field(wrapper, 'services')).not.toContain('Parqueo · horario');
    expect(field(wrapper, 'services')).toContain('horario: 08:00–20:00');
  });

  it('avisos de capa oculta y de exclusión de la tabla; cerrar y ver en el mapa emiten', async () => {
    const wrapper = render(building, { hiddenInMap: true, excludedFromTable: true });
    expect(wrapper.find('[data-flag="hidden"]').exists()).toBe(true);
    expect(wrapper.find('[data-flag="table"]').exists()).toBe(true);
    await wrapper.find('.frame').trigger('click');
    await wrapper.find('.close').trigger('click');
    expect(wrapper.emitted('frame')).toHaveLength(1);
    expect(wrapper.emitted('close')).toHaveLength(1);
  });
});
