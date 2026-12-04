import { describe, expect, it } from 'vitest';
import {
  isUnnamed,
  interiorPoint,
  isInformativeName,
  labelCandidates,
  labelText,
  MAJOR_AREA_M2,
  TIER_MIN_ZOOM,
} from '../../../../src/features/campus/domain/labels';
import { parseElements } from '../../../../src/features/campus/domain/models';
import { elementFeature, page, point, polygon, square } from '../../../fixtures';

const el = (id: number, name: string, extra: Record<string, unknown> = {}, geometry: unknown = polygon()) =>
  elementFeature(id, 'MOD', geometry, { name, ...extra });

describe('nombres informativos', () => {
  it('acepta nombres reales', () => {
    expect(isInformativeName('Biblioteca Central', 'Biblioteca')).toBe(true);
    expect(isInformativeName('Módulo 225')).toBe(true);
  });

  it('rechaza relleno de la importación y nombres genéricos', () => {
    expect(isInformativeName('Edificio sin nombre en OSM (way/123456)')).toBe(false);
    expect(isInformativeName('Parqueo (way/987)')).toBe(false);
    expect(isInformativeName('Entrada (node/42)')).toBe(false);
    expect(isInformativeName('   ')).toBe(false);
    expect(isInformativeName('Biblioteca', 'Biblioteca')).toBe(false);
    expect(isInformativeName('ENTRADA', 'Entrada')).toBe(false);
    // Aunque aparezca una sola vez en un campus (VAL)
    expect(isInformativeName('Portón de acceso al predio', 'Entrada')).toBe(false);
  });
});

describe('texto de etiqueta', () => {
  it('conserva tildes, ñ y signos del español (cubiertos por los glyphs locales)', () => {
    expect(labelText('Facultad de Ciencias Económicas')).toBe('Facultad de Ciencias Económicas');
    expect(labelText('¿Señalización? ¡Sí!')).toBe('¿Señalización? ¡Sí!');
    expect(labelText('Aula “Magna” — 2º piso')).toBe('Aula “Magna” — 2º piso');
  });

  it('normaliza a NFC y espacios', () => {
    // Entrada en NFD: o + tilde combinante U+0301
    expect(labelText('Educacio\u0301n   Física\n')).toBe('Educación Física');
  });

  it('quita tildes solo a letras sin glyph y descarta lo que no se puede dibujar', () => {
    expect(labelText('Pabellón Őrs')).toBe('Pabellón Ors');
    expect(labelText('图书馆')).toBeNull();
    expect(labelText('')).toBeNull();
  });
});

describe('candidatos y niveles por zoom', () => {
  it('niveles progresivos: general < intermedio ≤ cercano', () => {
    expect(TIER_MIN_ZOOM.major).toBeLessThan(TIER_MIN_ZOOM.minor);
    expect(TIER_MIN_ZOOM.minor).toBeLessThanOrEqual(TIER_MIN_ZOOM.point);
  });

  it('asigna nivel por geometría y superficie, con prioridad para áreas grandes', () => {
    const elements = parseElements(
      page([
        el(1, 'Rectorado', { area_m2: MAJOR_AREA_M2 + 500 }),
        el(2, 'Kiosco Norte', { area_m2: 120 }),
        el(3, 'Cafetería', { category: 'CAFETERIA', category_name: 'Cafetería' }, point()),
        el(4, 'Biblioteca Central', { category: 'BIBLIOTECA', category_name: 'Biblioteca' }, point()),
        el(5, 'Pabellón', { area_m2: null }),
        el(6, 'Edificio sin nombre en OSM (way/1)', { area_m2: 5000 }),
        el(7, 'Sin geometría', {}, null),
      ]),
    ).items;
    const labels = labelCandidates(elements);
    expect(labels.map((l) => [l.text, l.tier])).toEqual([
      ['Rectorado', 'major'],
      ['Kiosco Norte', 'minor'],
      ['Biblioteca Central', 'point'],
      ['Pabellón', 'minor'],
    ]);
    const [major, minor] = labels;
    expect(major!.rank).toBeLessThan(minor!.rank);
  });

  it('no rotula nombres repetidos en el campus', () => {
    const repeated = [1, 2, 3].map((id) => el(id, 'Portón de acceso al predio', {}, point()));
    const elements = parseElements(page([...repeated, el(9, 'Módulo 236')])).items;
    expect(labelCandidates(elements).map((l) => l.text)).toEqual(['Módulo 236']);
  });

  it('las áreas se rotulan en un punto interior, aun en formas cóncavas', () => {
    const square_ = { type: 'Polygon' as const, coordinates: [square(0, 0, 2)] };
    expect(interiorPoint(square_)).toEqual([1, 1]);
    // Forma de U: el centroide cae en el hueco
    const u = {
      type: 'Polygon' as const,
      coordinates: [[[0, 0], [3, 0], [3, 3], [2, 3], [2, 1], [1, 1], [1, 3], [0, 3], [0, 0]] as [number, number][]],
    };
    const [x, y] = interiorPoint(u);
    expect(x < 1 || x > 2 || y < 1).toBe(true);
    // Edificio pequeño con coordenadas reales: sin desplazamiento por precisión numérica
    const small = {
      type: 'Polygon' as const,
      coordinates: [
        [[-63.1953995, -17.7776711], [-63.195322, -17.7776977], [-63.1953268, -17.7777117], [-63.1952999, -17.7777209],
          [-63.1953181, -17.7777738], [-63.1953449, -17.7777646], [-63.1953633, -17.7778181], [-63.1954408, -17.7777915],
          [-63.1953995, -17.7776711]] as [number, number][],
      ],
    };
    const [sx, sy] = interiorPoint(small);
    expect(sx).toBeGreaterThan(-63.1954408);
    expect(sx).toBeLessThan(-63.1952999);
    expect(sy).toBeGreaterThan(-17.7778181);
    expect(sy).toBeLessThan(-17.7776711);
    expect([sx, sy]).not.toEqual(small.coordinates[0]![0]);
    // MultiPolygon: la parte mayor
    const multi = { type: 'MultiPolygon' as const, coordinates: [[square(0, 0, 1)], [square(10, 10, 4)]] };
    expect(interiorPoint(multi)).toEqual([12, 12]);
  });
});

describe('registros sin nombre propio', () => {
  it('vacío, referencia OSM o «sin nombre» cuentan como sin nombre; un nombre real no', () => {
    expect(isUnnamed('')).toBe(true);
    expect(isUnnamed('way/1210825958')).toBe(true);
    expect(isUnnamed('Edificio sin nombre en OSM (way/1210825958)')).toBe(true);
    expect(isUnnamed('Módulo 243')).toBe(false);
  });
});
