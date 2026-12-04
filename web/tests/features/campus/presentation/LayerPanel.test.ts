import { flushPromises, mount } from '@vue/test-utils';
import { describe, expect, it } from 'vitest';
import { buildCategoryIndex, classify, countPathTypes } from '../../../../src/features/campus/domain/classification';
import { ALL_VISIBLE, legendFor, toggle, type LayerVisibility } from '../../../../src/features/campus/domain/layer_filters';
import { parseCategories, parseElements, parsePaths } from '../../../../src/features/campus/domain/models';
import LayerPanel from '../../../../src/features/campus/presentation/LayerPanel.vue';
import { GROUP_ORDER } from '../../../../src/features/campus/presentation/map/layers';
import { categoriesBody, elementFeature, page, pathFeature, point, polygon } from '../../../fixtures';

const index = buildCategoryIndex(parseCategories(categoriesBody()));
const el = (id: number, zone: string, category: string, geometry: unknown = polygon()) =>
  elementFeature(id, zone, geometry, { category });
const MOD = parseElements(
  page([el(1, 'MOD', 'EDIFICIO'), el(2, 'MOD', 'BIBLIOTECA', point()), el(3, 'MOD', 'CAMPO_DEPORTIVO'), el(4, 'MOD', 'ENTRADA', point())]),
).items;
const VAL = parseElements(page([el(5, 'VAL', 'EDIFICIO')])).items;
const PATHS = countPathTypes(parsePaths(page([pathFeature(1, 'MOD'), pathFeature(2, 'MOD')])).items);

function props(elements = MOD, visibility: LayerVisibility = ALL_VISIBLE, paths = PATHS) {
  const groups = classify(elements, index, GROUP_ORDER);
  return { groups, paths, visibility, legend: legendFor(groups, paths, visibility), unverified: 6, total: 6 };
}

describe('LayerPanel', () => {
  it('lista grupos con conteos del campus, categorías hijas y circulación', () => {
    const wrapper = mount(LayerPanel, { props: props() });
    const rows = wrapper.findAll('.groups > li[data-group]').map((li) => `${li.find('.name').text()} ${li.find('.count').text()}`);
    expect(rows).toEqual(['Edificación 2', 'Deporte 1', 'Acceso 1']);
    expect(wrapper.find('[data-group="EDIFICACION"] details').text()).toContain('Biblioteca');
    // Un grupo con una sola categoría no repite la lista
    expect(wrapper.find('[data-group="DEPORTE"] details').exists()).toBe(false);
    expect(wrapper.find('[data-path="PEATONAL"]').text()).toContain('Senderos peatonales');
  });

  it('emite cambios de visibilidad sin tocar el catálogo', async () => {
    const wrapper = mount(LayerPanel, { props: props() });
    await wrapper.find('[data-group="DEPORTE"] input').trigger('change');
    await wrapper.find('[data-category="BIBLIOTECA"] input').trigger('change');
    await wrapper.find('[data-path="PEATONAL"] input').trigger('change');
    expect(wrapper.emitted('toggle')).toEqual([
      ['hiddenGroups', 'DEPORTE'],
      ['hiddenCategories', 'BIBLIOTECA'],
      ['hiddenPaths', 'PEATONAL'],
    ]);
    expect(MOD).toHaveLength(4);
  });

  it('refleja lo oculto, deshabilita categorías de un grupo oculto y ofrece mostrar todo', async () => {
    const wrapper = mount(LayerPanel, { props: props() });
    expect(wrapper.find('.show-all').attributes('disabled')).toBeDefined();
    await wrapper.setProps(props(MOD, toggle(ALL_VISIBLE, 'hiddenGroups', 'EDIFICACION')));
    expect((wrapper.find('[data-group="EDIFICACION"] input').element as HTMLInputElement).checked).toBe(false);
    expect(wrapper.find('[data-category="EDIFICIO"] input').attributes('disabled')).toBeDefined();
    await wrapper.find('.show-all').trigger('click');
    expect(wrapper.emitted('showAll')).toHaveLength(1);
  });

  it('la leyenda muestra solo capas visibles con elementos y se actualiza por campus', async () => {
    const wrapper = mount(LayerPanel, { props: props() });
    const legend = () => wrapper.findAll('.legend li[data-group]').map((li) => li.attributes('data-group'));
    expect(legend()).toEqual(['EDIFICACION', 'DEPORTE', 'ACCESO']);
    expect(wrapper.find('.legend [data-group="EDIFICACION"]').findAll('.swatch').length).toBe(2); // área y punto
    await wrapper.setProps(props(MOD, toggle(ALL_VISIBLE, 'hiddenGroups', 'DEPORTE')));
    expect(legend()).toEqual(['EDIFICACION', 'ACCESO']);
    await wrapper.setProps(props(VAL, ALL_VISIBLE, []));
    expect(legend()).toEqual(['EDIFICACION']);
    expect(wrapper.find('.legend [data-path]').exists()).toBe(false);
    expect(wrapper.find('.legend').text()).toContain('provisionales');
  });

  it('avisa registros sin ubicación y marca el grupo como parcial si hay categorías ocultas', async () => {
    const withUnlocated = parseElements(page([...MOD.map((e) => elementFeature(e.id, 'MOD', e.geometry, { category: e.category })), el(8, 'MOD', 'ENTRADA', null)])).items;
    const wrapper = mount(LayerPanel, { props: props(withUnlocated, toggle(ALL_VISIBLE, 'hiddenCategories', 'BIBLIOTECA')) });
    expect(wrapper.find('[data-group="ACCESO"] .unlocated').text()).toBe('1 sin ubicación en el mapa');
    expect(wrapper.find('[data-group="EDIFICACION"] .unlocated').exists()).toBe(false);
    expect((wrapper.find('[data-group="EDIFICACION"] input').element as HTMLInputElement).indeterminate).toBe(true);
    expect((wrapper.find('[data-group="DEPORTE"] input').element as HTMLInputElement).indeterminate).toBe(false);
  });

  it('campus sin elementos y panel plegable', async () => {
    const wrapper = mount(LayerPanel, { props: props([], ALL_VISIBLE, []), attachTo: document.body });
    expect(wrapper.text()).toContain('Este campus no tiene elementos cargados');
    await wrapper.find('[aria-label="Ocultar capas y leyenda"]').trigger('click');
    await flushPromises();
    expect(wrapper.find('#layer-panel-body').exists()).toBe(false);
    const open = wrapper.find('[aria-label="Mostrar capas y leyenda"]');
    expect(open.attributes('aria-expanded')).toBe('false');
    // El foco no se pierde al desaparecer el botón pulsado
    expect(document.activeElement).toBe(open.element);
    await open.trigger('click');
    await flushPromises();
    expect(wrapper.find('#layer-panel-body').exists()).toBe(true);
    expect(document.activeElement?.getAttribute('aria-label')).toBe('Ocultar capas y leyenda');
    wrapper.unmount();
  });
});
