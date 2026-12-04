import { mount } from '@vue/test-utils';
import { describe, expect, it } from 'vitest';
import { categoryOptions, NO_FILTERS, type TableFilters } from '../../../../src/features/campus/domain/attribute_table';
import { buildCategoryIndex } from '../../../../src/features/campus/domain/classification';
import { parseElements } from '../../../../src/features/campus/domain/models';
import AttributeTable from '../../../../src/features/campus/presentation/AttributeTable.vue';
import { elementFeature, page, point, polygon } from '../../../fixtures';

const index = buildCategoryIndex([
  { code: 'EDIFICIO', name: 'Edificio', parent: null, geometryKind: 'POLYGON' },
  { code: 'CANCHA', name: 'Cancha', parent: null, geometryKind: 'POLYGON' },
]);
const rows = parseElements(
  page([
    elementFeature(1, 'MOD', polygon(), { code: 'A', area_m2: 900, area_status: 'AVAILABLE' }),
    elementFeature(2, 'MOD', polygon(), { code: 'B', area_m2: 50.25, area_status: 'AVAILABLE' }),
    elementFeature(3, 'MOD', point(), { code: 'C' }),
    elementFeature(4, 'MOD', null, { code: 'D' }),
  ]),
).items;

type Props = Partial<{ rows: typeof rows; filters: TableFilters; selectedId: number | null; hiddenByLayers: number }>;

function mountTable(props: Props = {}) {
  const list = props.rows ?? rows;
  return mount(AttributeTable, {
    props: {
      rows: list,
      hiddenByLayers: props.hiddenByLayers ?? 0,
      total: 4,
      options: categoryOptions(index, rows),
      filters: props.filters ?? NO_FILTERS,
      index,
      selectedId: props.selectedId ?? null,
      selectedExcluded: false,
      zoneName: 'Predio MOD',
    },
  });
}
// Abierta: el cuerpo solo existe expandido
async function render(props: Props = {}) {
  const wrapper = mountTable(props);
  await wrapper.find('.toggle').trigger('click');
  return wrapper;
}
// jsdom no implementa scrollIntoView
Element.prototype.scrollIntoView = () => {};
const order = (wrapper: ReturnType<typeof mountTable>) => wrapper.findAll('tbody tr').map((r) => r.attributes('data-id'));

describe('AttributeTable', () => {
  it('plegada por defecto y sin filas en el DOM; el botón la expande con aria-expanded', async () => {
    const wrapper = mountTable();
    expect(wrapper.find('.toggle').attributes('aria-expanded')).toBe('false');
    expect(wrapper.find('tbody').exists()).toBe(false);
    await wrapper.find('.toggle').trigger('click');
    expect(wrapper.find('.toggle').attributes('aria-expanded')).toBe('true');
    expect(wrapper.findAll('tbody tr')).toHaveLength(4);
    expect(wrapper.find('.count').text()).toBe('4 de 4 elementos');
  });

  it('columnas por defecto y opcionales', async () => {
    const wrapper = await render();
    expect(wrapper.findAll('th').map((th) => th.text().replace(/[▲▼]/g, '').trim())).toEqual([
      'Código', 'Nombre', 'Categoría', 'Geometría', 'Superficie m²', 'Verificación', 'Fuente',
    ]);
    await wrapper.find('.columns input[value="sourceRef"]').setValue(true);
    expect(wrapper.findAll('th').at(-1)?.text()).toContain('ID de origen');
  });

  it('ordena superficie numéricamente, nulos al final y aria-sort coherente', async () => {
    const wrapper = await render();
    const area = wrapper.findAll('th')[4]!;
    await area.find('button').trigger('click');
    expect(area.attributes('aria-sort')).toBe('ascending');
    expect(order(wrapper)).toEqual(['2', '1', '3', '4']);
    await area.find('button').trigger('click');
    expect(area.attributes('aria-sort')).toBe('descending');
    expect(order(wrapper)).toEqual(['1', '2', '3', '4']);
    expect(wrapper.find('tr[data-id="3"] td.numeric').text()).toBe('Sin dato');
  });

  it('fila: clic y Enter seleccionan; la seleccionada se marca', async () => {
    const wrapper = await render({ selectedId: 2 });
    expect(wrapper.find('tr.selected').attributes('data-id')).toBe('2');
    expect(wrapper.find('tr.selected').attributes('aria-current')).toBe('true');
    await wrapper.find('tr[data-id="4"]').trigger('click');
    await wrapper.find('tr[data-id="1"]').trigger('keydown', { key: 'Enter' });
    expect(wrapper.emitted('select')).toEqual([[4], [1]]);
  });

  it('totales: suma solo superficies disponibles y declara cuántas quedan fuera', async () => {
    const wrapper = await render();
    const totals = wrapper.find('.totals').text();
    expect(totals).toContain('Suma de superficies de elementos filtrados');
    expect(wrapper.find('[data-total="area"]').text()).toBe('950,3 m²');
    expect(totals).toContain('2 sin superficie, fuera de la suma');
  });

  it('filtros: emite cambios y ofrece limpiar; estado vacío y categoría sin registros', async () => {
    const wrapper = await render();
    await wrapper.findAll('.filters select')[2]!.setValue('unlocated');
    expect(wrapper.emitted('update:filters')?.[0]).toEqual([{ ...NO_FILTERS, geometry: 'unlocated' }]);

    const empty = await render({ rows: [], filters: { ...NO_FILTERS, text: 'zzz' } });
    expect(empty.find('.empty-state').text()).toContain('Ningún elemento cumple los filtros');
    await empty.find('.empty-state button').trigger('click');
    expect(empty.emitted('update:filters')?.[0]).toEqual([NO_FILTERS]);

    const none = await render({ rows: [], filters: { ...NO_FILTERS, category: 'CANCHA' } });
    expect(none.find('.empty-state').text()).toContain('Categoría definida, sin registros en Predio MOD');
  });

  it('capas ocultas: lo informa y permite mostrarlas todas', async () => {
    const wrapper = await render({ hiddenByLayers: 3 });
    expect(wrapper.find('[data-note="layers"]').text()).toContain('3 elementos de capas ocultas');
    await wrapper.find('[data-note="layers"] button').trigger('click');
    expect(wrapper.emitted('showAllLayers')).toHaveLength(1);
  });

  it('teclado: un solo punto de tabulación y flechas entre filas', async () => {
    const wrapper = mountTable({ selectedId: 2 });
    document.body.appendChild(wrapper.element);
    await wrapper.find('.toggle').trigger('click');
    expect(wrapper.findAll('tbody tr').map((r) => r.attributes('tabindex'))).toEqual(['-1', '0', '-1', '-1']);
    const second = wrapper.find('tr[data-id="2"]');
    (second.element as HTMLElement).focus();
    await second.trigger('keydown', { key: 'ArrowDown' });
    expect(document.activeElement?.getAttribute('data-id')).toBe('3');
    wrapper.unmount();
  });

  it('sin superficies registradas no muestra una suma de 0', async () => {
    const wrapper = await render({ rows: rows.slice(2) });
    expect(wrapper.find('[data-total="area"]').text()).toBe('Sin superficies registradas');
  });
});
