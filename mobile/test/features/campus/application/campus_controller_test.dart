import 'package:apunta_descubre/features/campus/application/campus_controller.dart';
import 'package:apunta_descubre/features/campus/domain/models.dart';
import 'package:flutter_test/flutter_test.dart';

import '../fixtures.dart';

void main() {
  test('carga: loading → ready con los datos', () async {
    final controller = CampusController(devLikeServer().api);
    expect(controller.status, LoadStatus.loading);
    await controller.load();
    expect(controller.status, LoadStatus.ready);
    expect(controller.catalog.zones.length, 3);
  });

  test(
    'error de red → error con mensaje legible; reintentar recupera',
    () async {
      final server = devLikeServer()..failures = 1;
      final controller = CampusController(server.api);
      await controller.load();
      expect(controller.status, LoadStatus.error);
      expect(controller.errorMessage, contains('No se pudo conectar'));
      await controller.load();
      expect(controller.status, LoadStatus.ready);
    },
  );

  test('contrato inesperado no muestra el error técnico', () async {
    final server = devLikeServer();
    server.routes['/api/infraestructura/zonas/'] = {
      'type': 'FeatureCollection',
      'features': [
        {'id': 1},
      ],
    };
    final controller = CampusController(server.api);
    await controller.load();
    expect(controller.status, LoadStatus.error);
    expect(
      controller.errorMessage,
      'No se pudieron interpretar los datos del servidor.',
    );
  });

  test('capas visibles por defecto y conmutables; selección', () {
    final controller = CampusController(devLikeServer().api);
    expect(MapLayer.values.every(controller.isVisible), isTrue);
    controller.toggleLayer(MapLayer.internalRoads);
    expect(controller.isVisible(MapLayer.internalRoads), isFalse);
    controller.select('x');
    expect(controller.selection, 'x');
  });

  group('actualizar datos', () {
    const elements = '/api/infraestructura/elementos/';
    const paths = '/api/infraestructura/senderos/';
    final polygon = {
      'type': 'Polygon',
      'coordinates': [
        [
          [-63.199, -17.779],
          [-63.198, -17.779],
          [-63.198, -17.778],
          [-63.199, -17.779],
        ],
      ],
    };

    Future<(FakeServer, CampusController)> loaded() async {
      final server = devLikeServer();
      final controller = CampusController(server.api);
      await controller.load();
      return (server, controller);
    }

    test('trae infraestructura nueva y re-enlaza la selección', () async {
      final (server, c) = await loaded();
      final zone = c.catalog.zones.first;
      c.select(zone);
      server.routes[elements] = geoPage([
        elementFeature(7, 'Biblioteca central', geometry: polygon),
      ]);
      await c.load();
      expect(c.catalog.elements.single.located, isTrue);
      expect(c.selection, isA<Zone>());
      expect((c.selection! as Zone).id, zone.id);
      expect(
        identical(c.selection, zone),
        isFalse,
      ); // instancia nueva, no obsoleta
      expect(c.networkVersion, 0); // los senderos no cambiaron
    });

    test('un registro eliminado deja de estar seleccionado', () async {
      final (server, c) = await loaded();
      server.routes[elements] = geoPage([elementFeature(7, 'Aula')]);
      await c.load();
      c.select(c.catalog.elements.single);
      server.routes[elements] = geoPage([]);
      await c.load();
      expect(c.selection, isNull);
    });

    test('si falla conserva los datos y no pasa a error', () async {
      final (server, c) = await loaded();
      final before = c.catalog;
      server.failures = 1000;
      await c.load();
      expect(c.status, LoadStatus.ready);
      expect(identical(c.catalog, before), isTrue);
      expect(c.refreshError, contains('No se pudo conectar'));
      expect(c.refreshing, isFalse);
    });

    test('llamadas simultáneas hacen una sola recarga', () async {
      final (server, c) = await loaded();
      server.requests.clear();
      await Future.wait([c.load(), c.load(), c.load()]);
      expect(server.requests.length, 6); // un pedido por recurso del catálogo
    });

    test('un cambio de senderos aumenta networkVersion', () async {
      final (server, c) = await loaded();
      server.routes[paths] = geoPage([pathFeature(99, 'CAM')]);
      await c.load();
      expect(c.networkVersion, 1);
    });
  });
}
