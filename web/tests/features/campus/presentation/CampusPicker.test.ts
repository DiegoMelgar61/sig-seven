import { mount } from '@vue/test-utils';
import { describe, expect, it } from 'vitest';
import CampusPicker from '../../../../src/features/campus/presentation/CampusPicker.vue';
import { parseZones } from '../../../../src/features/campus/domain/models';
import { zoneFeature, zonesBody } from '../../../fixtures';

const zones = (...codes: string[]) => parseZones(zonesBody(...codes.map((c, i) => zoneFeature(i + 1, c)))).items;

describe('CampusPicker', () => {
  it('arma las opciones desde las zonas recibidas, sin códigos fijos (4 zonas simuladas)', async () => {
    const wrapper = mount(CampusPicker, {
      props: {
        zones: zones('CAM', 'MOD', 'VAL', 'NUE'),
        sedes: [
          { code: 'SCZ', name: 'Santa Cruz de la Sierra', zones: ['CAM', 'MOD', 'VAL'] },
          { code: 'MTE', name: 'Montero', zones: ['NUE'] },
        ],
        modelValue: '',
        inputId: 'picker',
      },
    });
    const groups = wrapper.findAll('optgroup');
    expect(groups.map((g) => g.attributes('label'))).toEqual(['Santa Cruz de la Sierra', 'Montero']);
    expect(wrapper.findAll('option:not([disabled])').map((o) => o.attributes('value'))).toEqual(['CAM', 'MOD', 'VAL', 'NUE']);
    expect(wrapper.find('label').attributes('for')).toBe('picker');

    await wrapper.find('select').setValue('NUE');
    expect(wrapper.emitted('select')).toEqual([['NUE']]);
    // El valor visible lo decide el estado (sigue vacío hasta que el padre cambie modelValue)
    expect((wrapper.find('select').element as HTMLSelectElement).value).toBe('');
  });

  it('una sola zona y sin sedes: agrupa por el código de sede de la zona', () => {
    const wrapper = mount(CampusPicker, { props: { zones: zones('CAM'), sedes: [], modelValue: 'CAM', inputId: 'p' } });
    expect(wrapper.find('optgroup').attributes('label')).toBe('SCZ');
    expect((wrapper.find('select').element as HTMLSelectElement).value).toBe('CAM');
  });
});
