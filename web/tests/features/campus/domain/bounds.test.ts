import { describe, expect, it } from 'vitest';
import {
  cameraLimits,
  expandBounds,
  fitZoom,
  geometryBounds,
  MAX_ZOOM,
  viewportAround,
  type BBox,
} from '../../../../src/features/campus/domain/bounds';
import { MOD_EAST, MOD_WEST, square } from '../../../fixtures';

const contains = (outer: BBox, inner: BBox) =>
  outer[0] <= inner[0] && outer[1] <= inner[1] && outer[2] >= inner[2] && outer[3] >= inner[3];
const NO_PADDING = { top: 0, right: 0, bottom: 0, left: 0 };
const expectBox = (actual: BBox | null, expected: BBox) => expected.forEach((v, i) => expect(actual?.[i]).toBeCloseTo(v, 9));

describe('geometryBounds', () => {
  it('polígono, punto y geometría nula', () => {
    expectBox(geometryBounds({ type: 'Polygon', coordinates: [square(-63.2, -17.78, 0.01)] }), [-63.2, -17.78, -63.19, -17.77]);
    expect(geometryBounds({ type: 'Point', coordinates: [-63.1, -17.7] })).toEqual([-63.1, -17.7, -63.1, -17.7]);
    expect(geometryBounds(null)).toBeNull();
    expect(geometryBounds({ type: 'MultiPolygon', coordinates: [] })).toBeNull();
  });

  it('MOD: cubre las dos partes del multipolígono, no solo la primera', () => {
    const bbox = geometryBounds({ type: 'MultiPolygon', coordinates: [[MOD_WEST], [MOD_EAST]] });
    expectBox(bbox, [-63.2, -17.78, -63.185, -17.775]);
  });
});

describe('margen y zoom', () => {
  it('amplía un 50 % del lado mayor, con 250 m como mínimo', () => {
    // 0,01° de alto ≈ 1106 m es el lado mayor: margen ≈ 553 m por lado
    const big: BBox = [-63.2, -17.78, -63.19, -17.77];
    const [w, s0, e, n] = expandBounds(big, 0.5, 250);
    expect((big[1] - s0) * 110574).toBeCloseTo(552.87, 1);
    expect((n - big[3]) * 110574).toBeCloseTo(552.87, 1);
    expect(e - big[2]).toBeCloseTo(big[0] - w, 12);
    const tiny: BBox = [-63.2, -17.78, -63.1999, -17.7799];
    const [, s] = expandBounds(tiny, 0.5, 250);
    expect((tiny[1] - s) * 110574).toBeCloseTo(250, 0);
  });

  it('calcula el zoom de encuadre en Web Mercator (mosaico de 512 px)', () => {
    const bbox: BBox = [0, 0, 360 / 1024, 1e-9]; // 1/1024 del ancho del mundo
    expect(fitZoom(bbox, { width: 512, height: 512 }, NO_PADDING)).toBeCloseTo(10, 6);
    expect(fitZoom(bbox, { width: 1024, height: 512 }, NO_PADDING)).toBeCloseTo(11, 6);
    // El padding reduce el área útil
    expect(fitZoom(bbox, { width: 1024, height: 512 }, { top: 0, right: 256, bottom: 0, left: 256 })).toBeCloseTo(10, 6);
  });

  it('no calcula antes de conocer el tamaño real del contenedor', () => {
    const bbox: BBox = [-63.2, -17.78, -63.19, -17.77];
    expect(fitZoom(bbox, { width: 0, height: 0 }, NO_PADDING)).toBeNull();
    expect(cameraLimits(bbox, { width: 40, height: 400 }, { top: 0, right: 30, bottom: 0, left: 30 })).toBeNull();
    expect(fitZoom([-63.1, -17.7, -63.1, -17.7], { width: 800, height: 600 }, NO_PADDING)).toBe(MAX_ZOOM);
  });

  it('límites coherentes: minZoom = encuadre − 1 y maxBounds contiene el predio y la vista al zoom mínimo', () => {
    const bbox = geometryBounds({ type: 'MultiPolygon', coordinates: [[MOD_WEST], [MOD_EAST]] })!;
    const size = { width: 1280, height: 720 };
    const limits = cameraLimits(bbox, size, NO_PADDING)!;
    expect(limits.minZoom).toBeCloseTo(limits.fitZoom - 1, 9);
    expect(limits.maxZoom).toBe(20);
    expect(contains(limits.maxBounds, expandBounds(bbox, 0.5, 250))).toBe(true);
    expect(contains(limits.maxBounds, viewportAround(bbox, limits.minZoom, size))).toBe(true);
    // Sigue acotado al entorno del predio: nunca toda la ciudad
    expect(limits.maxBounds[2] - limits.maxBounds[0]).toBeLessThan(0.2);
  });

  it('un predio alto en pantalla ancha no queda recortado por maxBounds', () => {
    const tall: BBox = [-63.2, -17.8, -63.199, -17.77];
    const size = { width: 1600, height: 500 };
    const limits = cameraLimits(tall, size, NO_PADDING)!;
    expect(contains(limits.maxBounds, viewportAround(tall, limits.fitZoom, size))).toBe(true);
  });
});
