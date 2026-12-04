import 'package:apunta_descubre/features/campus/domain/labels.dart';
import 'package:apunta_descubre/features/campus/domain/models.dart';
import 'package:flutter_test/flutter_test.dart';

SpatialElement _element(String name, {String code = 'E-1'}) => SpatialElement(
  id: 1,
  code: code,
  name: name,
  zone: 'ZZ',
  category: 'EDIFICIO',
  categoryName: 'Edificio',
  provenance: const Provenance(source: 'OSM', verificationStatus: 'IMPORTADO'),
);

void main() {
  test('isUnnamed reconoce vacío, referencias de OSM y «sin nombre»', () {
    expect(isUnnamed(''), isTrue);
    expect(isUnnamed('   '), isTrue);
    expect(isUnnamed('Edificio way/123456'), isTrue);
    expect(isUnnamed('node/9'), isTrue);
    expect(isUnnamed('relation/77'), isTrue);
    expect(isUnnamed('Edificio SIN NOMBRE'), isTrue);
    expect(isUnnamed('Módulo 243'), isFalse);
    expect(isUnnamed('Facultad Politécnica'), isFalse);
  });

  test('displayName conserva el nombre oficial', () {
    expect(displayName(_element('Módulo 243'), 'Edificio'), 'Módulo 243');
  });

  test('displayName usa un rótulo neutro con la categoría y el código', () {
    expect(
      displayName(_element('way/55', code: 'OSM-W55'), 'Edificio'),
      'Edificio sin nombre · OSM-W55',
    );
    expect(
      displayName(_element('', code: 'E-9'), ''),
      'Elemento sin nombre · E-9',
    );
  });
}
