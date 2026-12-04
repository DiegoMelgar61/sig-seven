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
    // Las vías internas empiezan apagadas para no saturar el mapa
    expect(MapLayer.values.where((l) => !controller.isVisible(l)), [
      MapLayer.internalRoads,
    ]);
    controller.toggleLayer(MapLayer.internalRoads);
    expect(controller.isVisible(MapLayer.internalRoads), isTrue);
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
      c.selectZone(zone.code);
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
      c.selectZone('MOD');
      c.select(c.view.elements.single);
      server.routes[elements] = geoPage([]);
      await c.load();
      expect(c.selection, isNull);
      expect(
        c.lostSelectionNotice,
        'El elemento «Aula» ya no existe en el catálogo actualizado.',
      );
      c.clearNotices();
      expect(c.lostSelectionNotice, isNull);
    });

    test(
      'un elemento trasladado a otro campus avisa su destino sin cambiar de campus',
      () async {
        final server = zonedServer(['A1', 'B2']);
        final c = CampusController(server.api);
        await c.load();
        c.selectZone('B2');
        c.select(c.view.elements.single);
        final moved = elementFeature(
          101,
          'Aula B2',
          geometry: {
            'type': 'Point',
            'coordinates': [-63.195, -17.775],
          },
        );
        (moved['properties'] as Map<String, dynamic>)['zone'] = 'A1';
        server.routes['/api/infraestructura/elementos/'] = geoPage([moved]);
        await c.load();
        expect(c.activeZoneCode, 'B2'); // nunca se cambia de campus en silencio
        expect(c.selection, isNull);
        expect(c.lostSelectionNotice, isNull); // no fue eliminado
        expect((c.movedSelection! as SpatialElement).zone, 'A1');
        expect(
          c.movedSelectionNotice,
          'El elemento «Aula B2» ahora pertenece a otro campus: '
          '${c.catalog.zoneByCode('A1')!.name} (A1).',
        );
        c.clearNotices();
        expect(c.movedSelection, isNull);
      },
    );

    test(
      'una unidad reubicada en otro campus también avisa su destino',
      () async {
        final server = zonedServer(['A1', 'B2']);
        final c = CampusController(server.api);
        await c.load();
        c.selectZone('B2');
        c.select(c.catalog.units.firstWhere((u) => u.name == 'Facultad B2'));
        expect(c.selection, isA<OrgUnit>());
        // La facultad pasa a ocupar el aula de A1
        server.routes['/api/infraestructura/unidades/'] = listPage([
          unitJson(
            11,
            'Facultad B2',
            locations: [
              {
                'element_id': 100,
                'element': 'E-100',
                'zone': 'A1',
                'role': 'SEDE',
              },
            ],
          ),
        ]);
        await c.load();
        expect(c.activeZoneCode, 'B2');
        expect(c.selection, isNull);
        expect(c.lostSelectionNotice, isNull);
        expect(c.movedSelectionZone?.code, 'A1');
        expect(
          c.movedSelectionNotice,
          contains('ahora pertenece a otro campus'),
        );
      },
    );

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

  group('campus activo', () {
    test('con una sola zona se elige sola', () async {
      final c = CampusController(zonedServer(['SOLA']).api);
      await c.load();
      expect(c.activeZoneCode, 'SOLA');
      expect(c.view.elements.map((e) => e.id), [100]);
    });

    test('con varias zonas no elige ninguna y la vista queda vacía', () async {
      final c = CampusController(zonedServer(['A1', 'B2', 'C3']).api);
      await c.load();
      expect(c.activeZone, isNull);
      expect(c.view.elements, isEmpty);
      expect(c.view.paths, isEmpty);
      expect(c.view.units, isEmpty);
      expect(c.view.zones.length, 3);
      expect(c.filteredElements, isEmpty);
    });

    test(
      'cuatro zonas simuladas: todas seleccionables sin lógica por código',
      () async {
        final codes = ['Q1', 'Q2', 'Q3', 'Q4'];
        final c = CampusController(zonedServer(codes).api);
        await c.load();
        expect(c.view.zones.map((z) => z.code), codes);
        for (var i = 0; i < codes.length; i++) {
          c.selectZone(codes[i]);
          expect(c.activeZone?.code, codes[i]);
          expect(c.view.elements.map((e) => e.id), [100 + i]);
          expect(c.view.paths.single.zone, codes[i]);
          expect(c.view.units.single.name, 'Facultad ${codes[i]}');
        }
      },
    );

    test('un código desconocido se ignora', () async {
      final c = CampusController(zonedServer(['A1', 'B2']).api);
      await c.load();
      c.selectZone('A1');
      final version = c.zoneVersion;
      c.selectZone('NO-EXISTE');
      expect(c.activeZoneCode, 'A1');
      expect(c.zoneVersion, version);
    });

    test(
      'cambiar de campus limpia la selección incompatible y sube zoneVersion',
      () async {
        final c = CampusController(zonedServer(['A1', 'B2']).api);
        await c.load();
        c.selectZone('A1');
        final version = c.zoneVersion;
        c.select(c.view.elements.single);
        c.selectZone('B2');
        expect(c.selection, isNull);
        expect(c.zoneVersion, version + 1);
        c.select(c.view.paths.single);
        c.selectZone('A1');
        expect(c.selection, isNull);
        c.select(c.view.units.single);
        c.selectZone('B2');
        expect(c.selection, isNull);
      },
    );

    test('la selección de la zona activa se conserva al re-elegirla', () async {
      final c = CampusController(zonedServer(['A1', 'B2']).api);
      await c.load();
      c.selectZone('A1');
      final element = c.view.elements.single;
      c.select(element);
      c.selectZone('A1');
      expect(c.selection, same(element));
    });

    test(
      'el filtro de categoría sobrevive al cambio y la búsqueda se acota al campus',
      () async {
        final c = CampusController(zonedServer(['A1', 'B2']).api);
        await c.load();
        c.selectZone('A1');
        c.setElementCategory('EDIFICIO');
        c.setElementQuery('aula');
        expect(c.filteredElements.map((e) => e.code), ['E-100']);
        c.selectZone('B2');
        expect(c.elementCategory, 'EDIFICIO');
        expect(c.filteredElements.map((e) => e.code), ['E-101']);
      },
    );

    test(
      'la recarga conserva el campus y trae atributos nuevos de la selección',
      () async {
        final server = zonedServer(['A1', 'B2']);
        final c = CampusController(server.api);
        await c.load();
        c.selectZone('B2');
        c.select(c.view.elements.single);
        final changed = elementFeature(
          101,
          'Aula renombrada',
          geometry: {
            'type': 'Point',
            'coordinates': [-63.175, -17.775],
          },
        );
        (changed['properties'] as Map<String, dynamic>)['zone'] = 'B2';
        server.routes['/api/infraestructura/elementos/'] = geoPage([changed]);
        await c.load();
        expect(c.activeZoneCode, 'B2');
        expect((c.selection! as SpatialElement).name, 'Aula renombrada');
        expect(c.lostSelectionNotice, isNull);
      },
    );

    test(
      'si el código del campus desaparece, queda sin campus y avisa',
      () async {
        final server = zonedServer(['A1', 'B2']);
        final c = CampusController(server.api);
        await c.load();
        c.selectZone('B2');
        final version = c.zoneVersion;
        server.routes.addAll(zonedServer(['A1', 'C3']).routes);
        await c.load();
        expect(c.activeZone, isNull);
        expect(c.lostZoneCode, 'B2');
        expect(c.zoneVersion, version + 1);
        expect(c.view.elements, isEmpty);
        c.clearNotices();
        expect(c.lostZoneCode, isNull);
      },
    );

    test(
      'si el catálogo queda con una sola zona, se elige sola tras perder la activa',
      () async {
        final server = zonedServer(['A1', 'B2']);
        final c = CampusController(server.api);
        await c.load();
        c.selectZone('B2');
        server.routes.addAll(zonedServer(['A1']).routes);
        await c.load();
        expect(c.activeZoneCode, 'A1');
        expect(c.lostZoneCode, 'B2');
      },
    );

    test(
      'recarga iniciada en X y cambio a Y antes de terminar: queda Y sin datos de X',
      () async {
        final server = zonedServer(['A1', 'B2']);
        final c = CampusController(server.api);
        await c.load();
        c.selectZone('A1');
        final refresh = c.load();
        c.selectZone('B2');
        await refresh;
        expect(c.activeZoneCode, 'B2');
        expect(c.view.elements.map((e) => e.zone).toSet(), {'B2'});
        expect(c.view.paths.map((p) => p.zone).toSet(), {'B2'});
      },
    );

    test(
      'un error en la recarga conserva catálogo y campus; reintentar funciona',
      () async {
        final server = zonedServer(['A1', 'B2']);
        final c = CampusController(server.api);
        await c.load();
        c.selectZone('B2');
        final before = c.catalog;
        server.failures = 1000;
        await c.load();
        expect(identical(c.catalog, before), isTrue);
        expect(c.activeZoneCode, 'B2');
        expect(c.refreshError, isNotNull);
        server.failures = 0;
        await c.load();
        expect(c.refreshError, isNull);
        expect(c.activeZoneCode, 'B2');
        expect(identical(c.catalog, before), isFalse);
      },
    );
  });
}
