import { describe, expect, it } from 'vitest';
import { changeUrl, CLOSED, parseMaintenance } from '../../../../src/features/campus/domain/maintenance';

const ADMIN = '/admin/infraestructura/spatialelement/';
const open = (extra: Record<string, unknown> = {}) => ({
  authenticated: true,
  maintenance: { available: true, admin_url: ADMIN, can_add_element: true, can_change_element: true, ...extra },
});

describe('parseMaintenance', () => {
  it('acceso abierto solo cuando el backend lo informa con una ruta del Admin propio', () => {
    expect(parseMaintenance(open())).toEqual({ available: true, adminUrl: ADMIN, canAdd: true, canChange: true });
    expect(parseMaintenance(open({ can_change_element: false })).canChange).toBe(false);
  });

  it('cualquier respuesta dudosa deja el mantenimiento cerrado', () => {
    for (const body of [
      null,
      'html',
      {},
      { authenticated: false, maintenance: { available: false, admin_url: null } },
      open({ available: 'true' }),
      open({ admin_url: 'https://otro.sitio/admin/' }),
      open({ admin_url: '//otro.sitio/admin/x/' }),
      open({ admin_url: '/admin/x/?next=https://otro.sitio' }),
      open({ admin_url: 'javascript:alert(1)' }),
    ]) {
      expect(parseMaintenance(body)).toEqual(CLOSED);
    }
  });
});

describe('changeUrl', () => {
  it('enlace de edición solo con permiso de modificación', () => {
    expect(changeUrl(parseMaintenance(open()), 7)).toBe(`${ADMIN}7/change/`);
    expect(changeUrl(parseMaintenance(open({ can_change_element: false })), 7)).toBeNull();
    expect(changeUrl(CLOSED, 7)).toBeNull();
  });
});
