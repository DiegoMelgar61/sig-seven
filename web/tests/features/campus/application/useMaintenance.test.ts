import { describe, expect, it } from 'vitest';
import { useMaintenance } from '../../../../src/features/campus/application/useMaintenance';
import { CLOSED, type MaintenanceAccess } from '../../../../src/features/campus/domain/maintenance';

const OPEN: MaintenanceAccess = { available: true, adminUrl: '/admin/infraestructura/spatialelement/', canAdd: true, canChange: true };

describe('useMaintenance', () => {
  it('publica solo la consulta más reciente y ante un fallo queda cerrado', async () => {
    const pending: ((value: MaintenanceAccess) => void)[] = [];
    const state = useMaintenance({ maintenance: () => new Promise((resolve) => pending.push(resolve)) });
    const first = state.load();
    const second = state.load();
    pending[1]!(CLOSED);
    await second;
    pending[0]!(OPEN);
    await first;
    expect(state.access.value).toEqual(CLOSED);

    const failing = useMaintenance({ maintenance: async () => { throw new Error('x'); } });
    await failing.load();
    expect(failing.access.value).toEqual(CLOSED);
  });
});
