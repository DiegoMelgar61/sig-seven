import { describe, expect, it } from 'vitest';
import { useRelations } from '../../../../src/features/campus/application/useRelations';

describe('useRelations', () => {
  it('pide unidades una vez y servicios una vez por predio', async () => {
    const calls: string[] = [];
    const relations = useRelations({
      units: async () => (calls.push('units'), []),
      services: async (zone) => (calls.push(zone), [{ id: 1, elementId: 5, zone, category: 'X', categoryName: 'X', schedule: '' }]),
    });
    await relations.ensure('CAM');
    await relations.ensure('CAM');
    await relations.ensure('MOD');
    expect(calls).toEqual(['units', 'CAM', 'MOD']);
    expect(relations.units.value.status).toBe('ready');
    expect(relations.servicesFor('MOD').data[0]?.zone).toBe('MOD');
    expect(relations.servicesFor('VAL').status).toBe('idle');
  });

  it('invalidate obliga a pedir de nuevo unidades y servicios', async () => {
    const calls: string[] = [];
    const relations = useRelations({ units: async () => (calls.push('units'), []), services: async (zone) => (calls.push(zone), []) });
    await relations.ensure('CAM');
    relations.invalidate();
    expect(relations.units.value.status).toBe('idle');
    expect(relations.servicesFor('CAM').status).toBe('idle');
    await relations.ensure('CAM');
    expect(calls).toEqual(['units', 'CAM', 'units', 'CAM']);
  });

  it('una respuesta anterior a la invalidación no pisa el estado nuevo', async () => {
    let release: (units: never[]) => void = () => {};
    const relations = useRelations({ units: () => new Promise((resolve) => (release = resolve)), services: async () => [] });
    const old = relations.ensure('CAM');
    relations.invalidate();
    release([]);
    await old;
    expect(relations.units.value.status).toBe('idle');
    expect(relations.servicesFor('CAM').status).toBe('idle');
  });

  it('un error queda en su sección y se reintenta en la siguiente llamada', async () => {
    let fail = true;
    const relations = useRelations({
      units: async () => {
        if (fail) throw new Error('x');
        return [];
      },
      services: async () => [],
    });
    await relations.ensure('CAM');
    expect(relations.units.value.status).toBe('error');
    expect(relations.servicesFor('CAM').status).toBe('ready');
    fail = false;
    await relations.ensure('CAM');
    expect(relations.units.value.status).toBe('ready');
  });
});
