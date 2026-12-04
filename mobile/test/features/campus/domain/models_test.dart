import 'package:apunta_descubre/features/campus/domain/catalog.dart';
import 'package:apunta_descubre/features/campus/domain/models.dart';
import 'package:flutter_test/flutter_test.dart';

import '../fixtures.dart';

void main() {
  test('Zone toma código, superficie y procedencia del contrato real', () {
    final zone = Zone.fromFeature(zoneFeature(1, 'MOD'));
    expect(zone.code, 'MOD');
    expect(zone.areaM2, 119897.7);
    expect(zone.provenance.attribution, contains('OpenStreetMap'));
    expect(zone.provenance.verified, isFalse);
  });

  test('CampusPath distingue peatonal de vía interna', () {
    expect(
      CampusPath.fromFeature(pathFeature(1, 'CAM')).kind,
      PathKind.pedestrian,
    );
    expect(
      CampusPath.fromFeature(
        pathFeature(2, 'CAM', type: 'VEHICULAR_INTERNO'),
      ).kind,
      PathKind.internalRoad,
    );
  });

  test('elemento sin geometría no está localizado ni ofrece foco', () {
    final element = SpatialElement.fromFeature(
      elementFeature(1, 'Oficina', category: 'OFICINA'),
    );
    final catalog = CampusCatalog(elements: [element]);
    expect(element.located, isFalse);
    expect(catalog.focusPoints(element), isEmpty);
  });

  test(
    'facultad sin ubicaciones: sin foco aunque exista el elemento al que apunte sin geometría',
    () {
      final office = SpatialElement.fromFeature(
        elementFeature(5, 'Decanatura', category: 'OFICINA'),
      );
      final faculty = OrgUnit.fromJson(
        unitJson(
          1,
          'Facultad Politécnica',
          locations: [
            {
              'element_id': 5,
              'element': 'E-5',
              'zone': 'MOD',
              'role': 'DECANATURA',
              'reference': '',
            },
          ],
        ),
      );
      final catalog = CampusCatalog(elements: [office], units: [faculty]);
      expect(catalog.unitLocated(faculty), isFalse);
      expect(catalog.focusPoints(faculty), isEmpty);
      expect(faculty.typeLabel, 'Facultad');
    },
  );

  test('unidad ubicada en un edificio con geometría sí tiene foco', () {
    final building = SpatialElement.fromFeature(
      elementFeature(
        7,
        'Módulo 236',
        geometry: {
          'type': 'Point',
          'coordinates': [-63.19, -17.77],
        },
      ),
    );
    final unit = OrgUnit.fromJson(
      unitJson(
        2,
        'Carrera',
        type: 'CARRERA',
        locations: [
          {
            'element_id': 7,
            'element': 'E-7',
            'zone': 'MOD',
            'role': 'OFICINA',
            'reference': '',
          },
        ],
      ),
    );
    final catalog = CampusCatalog(elements: [building], units: [unit]);
    expect(catalog.focusPoints(unit).single.latitude, -17.77);
    expect(catalog.unitsOf(building), [unit]);
  });

  test('elemento con descripción, fecha de captura y acceso registrado', () {
    final building = elementFeature(1, 'Edificio');
    (building['properties'] as Map)
      ..['notes'] = 'Bloque de aulas.'
      ..['captured_at'] = '2026-12-05T00:00:00-04:00';
    final door = elementFeature(
      2,
      'Entrada norte',
      category: 'ENTRADA',
      geometry: {
        'type': 'Point',
        'coordinates': [-63.1985, -17.7778],
      },
    );
    (door['properties'] as Map)['parent'] = 'E-1';
    final b = SpatialElement.fromFeature(building);
    final catalog = CampusCatalog(
      elements: [b, SpatialElement.fromFeature(door)],
    );
    expect(b.notes, 'Bloque de aulas.');
    expect(b.capturedAt, startsWith('2026-12-05'));
    expect(catalog.entrancesOf(b).single.name, 'Entrada norte');
    expect(b.located, isFalse); // sin polígono no se deduce posición del acceso
  });
}
