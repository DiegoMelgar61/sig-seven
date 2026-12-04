import { describe, expect, it } from 'vitest';
import { buildMask, signedArea } from '../../../../src/features/campus/domain/mask';
import type { BBox } from '../../../../src/features/campus/domain/bounds';
import type { MultiPolygonGeometry, Ring } from '../../../../src/features/campus/domain/models';
import { MOD_EAST, MOD_WEST, square } from '../../../fixtures';
import { maskCovers } from './mask_support';

const OUTER: BBox = [-64, -18.5, -62.5, -17];

function expectRfc7946(mask: MultiPolygonGeometry) {
  for (const [shell, ...holes] of mask.coordinates) {
    expect(signedArea(shell!)).toBeGreaterThan(0);
    for (const hole of holes) expect(signedArea(hole)).toBeLessThan(0);
  }
}

describe('buildMask', () => {
  it('polígono simple: un exterior con el predio como hueco', () => {
    const mask = buildMask({ type: 'Polygon', coordinates: [square(-63.2, -17.78, 0.01)] }, OUTER)!;
    expect(mask.coordinates).toHaveLength(1);
    expect(mask.coordinates[0]).toHaveLength(2);
    expect(maskCovers(mask, [-63.195, -17.775])).toBe(false);
    expect(maskCovers(mask, [-63.3, -17.7])).toBe(true);
    expectRfc7946(mask);
  });

  it('MOD: las dos partes quedan visibles y el espacio entre ellas se oculta', () => {
    const mask = buildMask({ type: 'MultiPolygon', coordinates: [[MOD_WEST], [MOD_EAST]] }, OUTER)!;
    expect(mask.coordinates).toHaveLength(1);
    expect(mask.coordinates[0]).toHaveLength(3); // rectángulo + 2 huecos en el MISMO polígono
    expect(maskCovers(mask, [-63.1975, -17.7775])).toBe(false);
    expect(maskCovers(mask, [-63.1875, -17.7775])).toBe(false);
    expect(maskCovers(mask, [-63.1925, -17.7775])).toBe(true);
    expectRfc7946(mask);
  });

  it('un hueco del predio se oculta y una isla dentro del hueco vuelve a verse', () => {
    const outer = square(-63.2, -17.78, 0.03);
    const courtyard = square(-63.19, -17.77, 0.01).reverse();
    const island = square(-63.187, -17.767, 0.004);
    const mask = buildMask({ type: 'MultiPolygon', coordinates: [[outer, courtyard], [island]] }, OUTER)!;
    expect(mask.coordinates).toHaveLength(2); // rectángulo y patio
    expect(maskCovers(mask, [-63.195, -17.775])).toBe(false); // predio
    expect(maskCovers(mask, [-63.189, -17.769])).toBe(true); // patio (fuera del predio)
    expect(maskCovers(mask, [-63.185, -17.765])).toBe(false); // isla (parte del predio)
    expectRfc7946(mask);
  });

  it('el resultado no depende del giro de los anillos recibidos', () => {
    const cw: Ring = [...square(-63.2, -17.78, 0.01)].reverse();
    expect(signedArea(cw)).toBeLessThan(0);
    const mask = buildMask({ type: 'Polygon', coordinates: [cw] }, OUTER)!;
    expect(maskCovers(mask, [-63.195, -17.775])).toBe(false);
    expectRfc7946(mask);
  });

  it('sin geometría o con anillos degenerados no hay máscara', () => {
    expect(buildMask(null, OUTER)).toBeNull();
    const flat: Ring = [[0, 0], [1, 0], [2, 0], [0, 0]];
    expect(buildMask({ type: 'Polygon', coordinates: [flat] }, OUTER)).toBeNull();
  });
});
