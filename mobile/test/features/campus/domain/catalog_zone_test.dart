import 'package:apunta_descubre/features/campus/domain/catalog.dart';
import 'package:apunta_descubre/features/campus/domain/models.dart';
import 'package:flutter_test/flutter_test.dart';

import '../fixtures.dart';

Map<String, dynamic> _inZone(Map<String, dynamic> feature, String zone) {
  final props = Map<String, dynamic>.from(feature['properties'] as Map)
    ..['zone'] = zone;
  return {...feature, 'properties': props};
}

Map<String, dynamic> _location(int elementId, String zone) => {
  'element_id': elementId,
  'element': 'E-$elementId',
  'zone': zone,
  'role': 'SEDE',
};

/// Cuatro zonas sintéticas: ninguna lógica depende de códigos concretos.
CampusCatalog _catalog() => CampusCatalog(
  zones: [
    for (var i = 0; i < 4; i++)
      Zone.fromFeature(zoneFeature(i + 1, 'Z$i', lon: -63.2 + i * 0.02)),
  ],
  categories: categoriesJson.map(Category.fromJson).toList(),
  paths: [
    CampusPath.fromFeature(pathFeature(1, 'Z0')),
    CampusPath.fromFeature(pathFeature(2, 'Z1')),
    CampusPath.fromFeature(pathFeature(3, 'Z1')),
  ],
  elements: [
    SpatialElement.fromFeature(_inZone(elementFeature(10, 'Aula A'), 'Z0')),
    SpatialElement.fromFeature(_inZone(elementFeature(11, 'Aula B'), 'Z1')),
  ],
  units: [
    OrgUnit.fromJson(unitJson(1, 'En Z0', locations: [_location(10, 'Z0')])),
    OrgUnit.fromJson(unitJson(2, 'En Z1', locations: [_location(11, 'Z1')])),
    OrgUnit.fromJson(
      unitJson(
        3,
        'En ambas',
        locations: [_location(10, 'Z0'), _location(11, 'Z1')],
      ),
    ),
    OrgUnit.fromJson(unitJson(4, 'Sin ubicar')),
  ],
  services: [
    Service.fromJson({
      'id': 1,
      'element_id': 10,
      'element': 'E-10',
      'zone': 'Z0',
      'category': 'BAÑO',
    }),
    Service.fromJson({
      'id': 2,
      'element_id': 11,
      'element': 'E-11',
      'zone': 'Z1',
      'category': 'BAÑO',
    }),
  ],
);

void main() {
  test('forZone deja solo lo de la zona y todas las zonas y categorías', () {
    final view = _catalog().forZone('Z1');
    expect(view.zones.length, 4);
    expect(view.categories.length, 3);
    expect(view.elements.map((e) => e.id), [11]);
    expect(view.paths.map((p) => p.id), [2, 3]);
    expect(view.services.map((s) => s.id), [2]);
  });

  test('forZone muestra las unidades con alguna ubicación en la zona', () {
    final view = _catalog().forZone('Z0');
    expect(view.units.map((u) => u.code), ['U1', 'U3']);
    expect(_catalog().forZone('Z1').units.map((u) => u.code), ['U2', 'U3']);
  });

  test('forZone de una zona sin datos o sin zona queda vacío', () {
    for (final code in ['Z3', null, 'NO-EXISTE']) {
      final view = _catalog().forZone(code);
      expect(view.elements, isEmpty);
      expect(view.paths, isEmpty);
      expect(view.units, isEmpty);
      expect(view.services, isEmpty);
      expect(view.zones.length, 4);
    }
  });

  test('el elemento de otra zona no se resuelve en la vista', () {
    final view = _catalog().forZone('Z0');
    expect(view.elementById(11), isNull);
    expect(view.elementById(10), isNotNull);
  });
}
