import 'package:apunta_descubre/features/campus/domain/catalog.dart';
import 'package:apunta_descubre/features/campus/domain/models.dart';
import 'package:apunta_descubre/features/campus/domain/search.dart';
import 'package:flutter_test/flutter_test.dart';

import '../fixtures.dart';

CampusCatalog catalog() => CampusCatalog(
  zones: [Zone.fromFeature(zoneFeature(1, 'MOD'))],
  categories: categoriesJson.map(Category.fromJson).toList(),
  elements: [
    SpatialElement.fromFeature(
      elementFeature(
        1,
        'Biblioteca central',
        geometry: {
          'type': 'Point',
          'coordinates': [-63.19, -17.77],
        },
      ),
    ),
    SpatialElement.fromFeature(
      elementFeature(2, 'Oficina de admisión', category: 'OFICINA'),
    ),
  ],
  units: [
    OrgUnit.fromJson(unitJson(1, 'Facultad Politécnica')),
    OrgUnit.fromJson(unitJson(2, 'Rectorado', type: 'RECTORADO')),
  ],
);

void main() {
  test('ignora tildes y mayúsculas', () {
    final results = search(catalog(), 'politecnica');
    expect(results.single.title, 'Facultad Politécnica');
  });

  test('facultad sin coordenadas: texto obligatorio y sin acción de mapa', () {
    final r = search(catalog(), 'facultad', kinds: {SearchKind.faculty}).single;
    expect(r.located, isFalse);
    expect(r.subtitle, contains('Ubicación pendiente de levantamiento.'));
  });

  test('filtro por tipo y búsqueda por categoría', () {
    expect(
      search(catalog(), '', kinds: {SearchKind.zone}).single.kind,
      SearchKind.zone,
    );
    expect(search(catalog(), 'rectorado').single.kind, SearchKind.unit);
    final buildings = search(
      catalog(),
      'edificio',
      kinds: {SearchKind.element},
    );
    expect(buildings.single.located, isTrue);
  });

  test('sin coincidencias devuelve lista vacía, no error', () {
    expect(search(catalog(), 'zzz inexistente'), isEmpty);
    expect(search(CampusCatalog(), 'facultad'), isEmpty);
  });

  test('resolveResult devuelve el modelo del resultado', () {
    final c = catalog();
    final r = search(c, 'rectorado').single;
    expect((resolveResult(c, r) as OrgUnit).name, 'Rectorado');
  });

  test('listado: categoría incluye hijas y diferencia localizados', () {
    final c = catalog();
    expect(filterElements(c, category: 'EDIFICACION').length, 2);
    expect(filterElements(c, category: 'OFICINA').single.located, isFalse);
    expect(
      filterElements(c, query: 'biblio').single.name,
      'Biblioteca central',
    );
  });
}
