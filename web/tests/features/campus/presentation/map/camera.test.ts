import { describe, expect, it } from 'vitest';
import { geometryBounds, type BBox } from '../../../../../src/features/campus/domain/bounds';
import { frameCampus, refreshLimits, type CameraTarget } from '../../../../../src/features/campus/presentation/map/camera';
import { sourceData } from '../../../../../src/features/campus/presentation/map/layers';
import { buildCategoryIndex } from '../../../../../src/features/campus/domain/classification';
import { parseElements, parsePaths, parseZones } from '../../../../../src/features/campus/domain/models';
import { elementFeature, MOD_EAST, MOD_WEST, page, pathFeature, point, polygon, square, zoneFeature, zonesBody } from '../../../../fixtures';

// Mapa simulado que registra la secuencia de llamadas de cámara (sin WebGL)
function fakeMap(width: number, height: number) {
  const log: string[] = [];
  const el = { clientWidth: width, clientHeight: height } as HTMLElement;
  const map: CameraTarget = {
    getContainer: () => el,
    setMaxBounds: (b) => log.push(b ? 'maxBounds' : 'maxBounds:null'),
    setMinZoom: (z) => log.push(`minZoom:${z === 0 ? 0 : 'n'}`),
    fitBounds: (_b, o) => log.push(`fit:animate=${o.animate}`),
  };
  return { map, log, el };
}

const CAM: BBox = [-63.19, -17.78, -63.18, -17.77];
const VAL: BBox = [-63.15, -17.70, -63.14, -17.69];

describe('frameCampus', () => {
  it('quita los límites anteriores, encuadra sin animación y fija los nuevos (CAM → VAL → MOD → CAM)', () => {
    const { map, log } = fakeMap(1280, 720);
    const mod = geometryBounds({ type: 'MultiPolygon', coordinates: [[MOD_WEST], [MOD_EAST]] })!;
    for (const bbox of [CAM, VAL, mod, CAM]) {
      log.length = 0;
      expect(frameCampus(map, bbox)).toBe(true);
      expect(log).toEqual(['maxBounds:null', 'minZoom:0', 'fit:animate=false', 'minZoom:n', 'maxBounds']);
    }
  });

  it('espera a que el contenedor tenga tamaño', () => {
    const { map, log, el } = fakeMap(0, 0);
    expect(frameCampus(map, CAM)).toBe(false);
    expect(log).toEqual([]);
    Object.assign(el, { clientWidth: 800, clientHeight: 600 });
    expect(frameCampus(map, CAM)).toBe(true);
    log.length = 0;
    expect(refreshLimits(map, CAM)).toBe(true);
    expect(log).toEqual(['minZoom:n', 'maxBounds']);
  });
});

describe('sourceData', () => {
  it('reparte el catálogo por tipo de geometría y deja la máscara con las dos partes de MOD como huecos', () => {
    const zone = parseZones(zonesBody(zoneFeature(2, 'MOD', [[MOD_WEST], [MOD_EAST]]))).items[0]!;
    const elements = parseElements(
      page([
        elementFeature(1, 'MOD', polygon()),
        elementFeature(2, 'MOD', point()),
        elementFeature(3, 'MOD', null),
        elementFeature(4, 'MOD', { type: 'MultiPolygon', coordinates: [[square(-63.199, -17.779, 0.001)]] }),
        elementFeature(5, 'MOD', { type: 'LineString', coordinates: [[-63.2, -17.78], [-63.199, -17.78]] }),
      ]),
    ).items;
    const paths = parsePaths(page([pathFeature(10, 'MOD')])).items;
    const data = sourceData({ zone, elements, paths, rejected: 0 }, buildCategoryIndex([]));
    expect(data['element-areas'].features.map((f) => f.id)).toEqual([1, 4]);
    expect(data['element-points'].features.map((f) => f.id)).toEqual([2]);
    expect(data['element-lines'].features.map((f) => f.id)).toEqual([5]);
    expect(data.paths.features[0]?.properties.path_type).toBe('PEATONAL');
    expect(data.campus.features).toHaveLength(1);
    const mask = data.mask.features[0]!.geometry;
    expect(mask.type === 'MultiPolygon' && mask.coordinates[0]).toHaveLength(3);
    // El elemento sin geometría sigue en el catálogo
    expect(elements.find((e) => e.id === 3)?.geometry).toBeNull();
  });
});
