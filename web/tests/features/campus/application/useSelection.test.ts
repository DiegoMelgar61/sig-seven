import { nextTick, shallowRef } from 'vue';
import { describe, expect, it } from 'vitest';
import { useSelection } from '../../../../src/features/campus/application/useSelection';
import type { CampusCatalog } from '../../../../src/features/campus/domain/catalog';
import { parseElements, parseZones } from '../../../../src/features/campus/domain/models';
import { elementFeature, page, polygon, zoneFeature, zonesBody } from '../../../fixtures';

const zones = parseZones(zonesBody(zoneFeature(1, 'CAM'), zoneFeature(2, 'MOD'), zoneFeature(3, 'VAL'))).items;
const catalogOf = (code: string, ids: number[]): CampusCatalog => ({
  zone: zones.find((z) => z.code === code)!,
  elements: parseElements(page(ids.map((id) => elementFeature(id, code, polygon())))).items,
  paths: [],
  rejected: 0,
});
const CAM = catalogOf('CAM', [1, 2]);
const MOD = catalogOf('MOD', [30]);
const VAL = catalogOf('VAL', [50]);

function setup(initialUrl: string | null = null) {
  const active = shallowRef<CampusCatalog | null>(null);
  const requested: string[] = [];
  const url = { value: initialUrl as string | null };
  const selection = useSelection(
    { active, select: async (code) => void requested.push(code) },
    { read: () => url.value, write: (v) => void (url.value = v), remove: () => void (url.value = null) },
  );
  return { active, requested, url, selection };
}

describe('useSelection', () => {
  it('selecciona por zona e id, resuelve atributos del catálogo vigente y escribe la URL', () => {
    const { active, url, selection } = setup();
    active.value = CAM;
    selection.select({ zone: 'CAM', id: 2 }, 'table');
    expect(selection.element.value).toBe(CAM.elements[1]);
    expect(selection.origin.value).toBe('table');
    expect(selection.frameToken.value).toBe(1);
    expect(url.value).toBe('2');
  });

  it('re-seleccionar o «Ver en el mapa» pide un nuevo encuadre', () => {
    const { active, selection } = setup();
    active.value = CAM;
    selection.select({ zone: 'CAM', id: 1 }, 'map');
    selection.select({ zone: 'CAM', id: 1 }, 'map');
    selection.reframe();
    expect(selection.frameToken.value).toBe(3);
  });

  it('limpiar quita la ficha y la URL', () => {
    const { active, url, selection } = setup();
    active.value = CAM;
    selection.select({ zone: 'CAM', id: 1 }, 'search');
    selection.clear();
    expect(selection.element.value).toBeNull();
    expect(url.value).toBeNull();
  });

  it('un id inexistente se informa y no deja ninguna selección', () => {
    const { active, url, selection } = setup();
    active.value = CAM;
    selection.select({ zone: 'CAM', id: 1 }, 'map');
    selection.select({ zone: 'CAM', id: 999 }, 'map');
    expect(selection.element.value).toBeNull();
    expect(selection.missing.value).toEqual({ zone: 'CAM', id: '999' });
    expect(url.value).toBeNull();
  });

  it('URL: restaura un id válido; rechaza uno inválido o de otro predio', () => {
    const ok = setup('2');
    ok.active.value = CAM;
    ok.selection.restoreFromUrl();
    expect(ok.selection.element.value?.id).toBe(2);
    expect(ok.selection.origin.value).toBe('url');

    for (const raw of ['abc', '-1', '30', '1e1', '0x2', '2.0']) {
      const bad = setup(raw);
      bad.active.value = CAM;
      bad.selection.restoreFromUrl();
      expect(bad.selection.element.value).toBeNull();
      expect(bad.selection.missing.value).toEqual({ zone: 'CAM', id: raw });
      expect(bad.url.value).toBeNull();
    }
  });

  it('URL sin predio cargado (falló la carga) no se valida ni se borra', () => {
    const { url, selection } = setup('2');
    selection.restoreFromUrl();
    expect(selection.missing.value).toBeNull();
    expect(url.value).toBe('2');
  });

  it('cambiar de campus limpia una selección incompatible', async () => {
    const { active, url, selection } = setup();
    active.value = CAM;
    selection.select({ zone: 'CAM', id: 1 }, 'map');
    active.value = MOD;
    await nextTick();
    expect(selection.selected.value).toBeNull();
    expect(url.value).toBeNull();
  });

  it('otro predio: pide el cambio, espera su catálogo y entonces selecciona', async () => {
    const { active, requested, url, selection } = setup();
    active.value = CAM;
    selection.select({ zone: 'MOD', id: 30 }, 'search');
    expect(requested).toEqual(['MOD']);
    expect(selection.pending.value).toEqual({ zone: 'MOD', id: 30 });
    active.value = MOD;
    await nextTick();
    expect(selection.element.value?.id).toBe(30);
    expect(selection.origin.value).toBe('search');
    expect(url.value).toBe('30');
  });

  it('respuesta tardía: si llega otro predio antes, la selección pendiente se descarta', async () => {
    const { active, selection } = setup();
    active.value = CAM;
    selection.select({ zone: 'MOD', id: 30 }, 'search');
    active.value = VAL;
    await nextTick();
    expect(selection.pending.value).toBeNull();
    expect(selection.element.value).toBeNull();
    active.value = MOD;
    await nextTick();
    expect(selection.element.value).toBeNull();
  });
});
