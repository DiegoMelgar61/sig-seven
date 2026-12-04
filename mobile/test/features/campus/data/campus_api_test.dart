import 'package:apunta_descubre/core/api_client.dart';
import 'package:flutter_test/flutter_test.dart';

import '../fixtures.dart';

void main() {
  test('recorre todas las páginas de senderos y descarta duplicados', () async {
    final server = FakeServer({
      '/api/infraestructura/senderos/': geoPage(
        [pathFeature(1, 'CAM'), pathFeature(2, 'MOD')],
        next:
            'http://localhost:8000/api/infraestructura/senderos/?page=2&page_size=500',
      ),
      '/api/infraestructura/senderos/?page=2': geoPage([
        pathFeature(2, 'MOD'),
        pathFeature(3, 'VAL'),
      ]),
    });
    final paths = await server.api.paths();
    expect(paths.map((p) => p.id), [1, 2, 3]);
    expect(server.requests.first.queryParameters['page_size'], '500');
    expect(
      server.requests.last.host,
      'test',
    ); // base configurada, no el host del enlace
  });

  test('listas paginadas (results) y no paginadas (lista o GeoJSON)', () async {
    final server = devLikeServer();
    expect((await server.api.units()).length, 2);
    expect((await server.api.categories()).length, 3);
    expect((await server.api.zones()).map((z) => z.code), [
      'CAM',
      'MOD',
      'VAL',
    ]);
  });

  test('catálogo completo; vacío no es error', () async {
    final catalog = await devLikeServer(pathsPerZone: 3).api.loadCatalog();
    expect(catalog.paths.length, 9);
    expect(catalog.elements, isEmpty);
    expect(catalog.services, isEmpty);
  });

  test('un recurso caído falla la carga con ApiException', () async {
    final server = devLikeServer();
    server.routes.remove('/api/infraestructura/unidades/');
    await expectLater(server.api.loadCatalog(), throwsA(isA<ApiException>()));
  });

  test('paginación cíclica no cuelga la app', () async {
    final server = FakeServer({
      '/api/infraestructura/senderos/': geoPage([
        pathFeature(1, 'CAM'),
      ], next: 'http://test:8000/api/infraestructura/senderos/'),
    });
    await expectLater(server.api.paths(), throwsA(isA<ApiException>()));
  });
}
