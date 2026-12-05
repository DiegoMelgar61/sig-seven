import { describe, expect, it } from 'vitest';
import { ApiClient } from '../../../../src/core/api_client';
import { createCampusApi } from '../../../../src/features/campus/data/campus_api';
import { parseZones } from '../../../../src/features/campus/domain/models';
import { elementFeature, fakeFetch, MOD_EAST, MOD_WEST, page, pathFeature, point, polygon, zoneFeature, zonesBody, categoriesBody } from '../../../fixtures';

const BASE = 'http://visor.test';
const E = '/api/infraestructura/elementos/';
const S = '/api/infraestructura/senderos/';
const mod = parseZones(zonesBody(zoneFeature(2, 'MOD', [[MOD_WEST], [MOD_EAST]]))).items[0]!;

describe('createCampusApi', () => {
  it('capacidades de mantenimiento: solo lectura del endpoint propio', async () => {
    const { impl, calls } = fakeFetch({
      '/api/infraestructura/capacidades/': {
        authenticated: true,
        maintenance: { available: true, admin_url: '/admin/infraestructura/spatialelement/', can_add_element: false, can_change_element: true },
      },
    });
    const api = createCampusApi(new ApiClient({ baseUrl: BASE, fetchImpl: impl }));
    expect(await api.maintenance()).toEqual({
      available: true,
      adminUrl: '/admin/infraestructura/spatialelement/',
      canAdd: false,
      canChange: true,
    });
    expect(calls).toEqual(['/api/infraestructura/capacidades/']);
  });

  it('lista zonas y sedes desde los endpoints existentes', async () => {
    const { impl, calls } = fakeFetch({
      '/api/infraestructura/zonas/': zonesBody(zoneFeature(1, 'CAM'), zoneFeature(2, 'MOD')),
      '/api/infraestructura/sedes/': [{ code: 'SCZ', name: 'Santa Cruz', zones: ['CAM', 'MOD'] }],
    });
    const api = createCampusApi(new ApiClient({ baseUrl: BASE, fetchImpl: impl }));
    expect((await api.zones()).items.map((z) => z.code)).toEqual(['CAM', 'MOD']);
    expect((await api.sedes())[0]?.zones).toEqual(['CAM', 'MOD']);
    expect(calls).toEqual(['/api/infraestructura/zonas/', '/api/infraestructura/sedes/']);
  });

  it('categorías: lista no paginada con jerarquía por código', async () => {
    const { impl, calls } = fakeFetch({ '/api/infraestructura/categorias/': categoriesBody() });
    const api = createCampusApi(new ApiClient({ baseUrl: BASE, fetchImpl: impl }));
    const categories = await api.categories();
    expect(categories.find((c) => c.code === 'EDIFICIO')).toEqual({
      code: 'EDIFICIO',
      name: 'Edificio',
      parent: 'EDIFICACION',
      geometryKind: 'POLYGON',
    });
    expect(calls).toEqual(['/api/infraestructura/categorias/']);
  });

  it('pide el predio con page_size=1000, sigue las páginas, deduplica y no mezcla zonas', async () => {
    const { impl, calls } = fakeFetch({
      [`${E}?zona=MOD&page_size=1000`]: page(
        [elementFeature(1, 'MOD', polygon()), elementFeature(2, 'MOD', null)],
        `http://127.0.0.1:8000${E}?page=2&page_size=1000&zona=MOD`,
      ),
      [`${E}?page=2&page_size=1000&zona=MOD`]: page([
        elementFeature(2, 'MOD', null), // repetido entre páginas
        elementFeature(3, 'MOD', point()),
        elementFeature(4, 'CAM', point()), // de otro predio
      ]),
      [`${S}?zona=MOD&page_size=1000`]: page([pathFeature(10, 'MOD'), pathFeature(11, 'MOD')]),
    });
    const api = createCampusApi(new ApiClient({ baseUrl: BASE, fetchImpl: impl }));
    const catalog = await api.catalog(mod);
    expect(catalog.zone).toBe(mod);
    expect(catalog.elements.map((e) => e.id)).toEqual([1, 2, 3]);
    expect(catalog.paths.map((p) => p.id)).toEqual([10, 11]);
    expect(catalog.rejected).toBe(1);
    expect(calls).toContain(`${E}?page=2&page_size=1000&zona=MOD`);
  });

  it('una respuesta con formato inesperado es un error de datos', async () => {
    const { impl } = fakeFetch({ [E]: { results: [] }, [S]: page([]) });
    const api = createCampusApi(new ApiClient({ baseUrl: BASE, fetchImpl: impl }));
    await expect(api.catalog(mod)).rejects.toMatchObject({ kind: 'invalid-response' });
  });
});
