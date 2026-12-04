import { describe, expect, it } from 'vitest';
import { parseServices, parseUnits, servicesOf, unitsOf } from '../../../../src/features/campus/domain/relations';

const unitsPage = {
  count: 3,
  next: null,
  results: [
    {
      id: 1, code: 'FAC_EXACTAS', name: 'Facultad de Ciencias Exactas', unit_type: 'FACULTAD', verification_status: 'IMPORTADO',
      locations: [{ element_id: 166, element: 'X', zone: 'MOD', role: 'OTRO', reference: '' }, { element: 'sin id' }],
    },
    { id: 2, code: 'RECTORADO', name: '', unit_type: 'RECTORADO', locations: [] },
    { code: 'sin id' },
  ],
};

describe('relations', () => {
  it('lee páginas de DRF y descarta registros o ubicaciones sin id', () => {
    const units = parseUnits([unitsPage]);
    expect(units.map((u) => u.id)).toEqual([1, 2]);
    expect(units[0]?.locations).toEqual([{ elementId: 166, zone: 'MOD', role: 'OTRO', reference: '' }]);
    expect(units[1]?.name).toBe('RECTORADO');
  });

  it('vincula unidades y servicios solo por id explícito de elemento', () => {
    const units = parseUnits([unitsPage]);
    expect(unitsOf(166, units).map((l) => l.unit.code)).toEqual(['FAC_EXACTAS']);
    expect(unitsOf(167, units)).toEqual([]);
    const services = parseServices([[{ id: 9, element_id: 169, zone: 'MOD', category: 'PARQUEO', category_name: 'Parqueo', schedule: '  ' }]]);
    expect(servicesOf(169, services)).toEqual([{ id: 9, elementId: 169, zone: 'MOD', category: 'PARQUEO', categoryName: 'Parqueo', schedule: '' }]);
    expect(servicesOf(1, services)).toEqual([]);
  });

  it('una respuesta sin lista de resultados es un error, no una lista vacía', () => {
    expect(() => parseUnits([{ detail: 'x' }])).toThrow();
  });
});
