import 'package:apunta_descubre/features/campus/application/campus_controller.dart';
import 'package:apunta_descubre/features/campus/application/route_controller.dart';
import 'package:apunta_descubre/features/campus/domain/models.dart';
import 'package:apunta_descubre/features/campus/presentation/campus_map_screen.dart';
import 'package:apunta_descubre/features/campus/presentation/map_style.dart';
import 'package:apunta_descubre/features/pointing/presentation/campus_pointing_screen.dart';
import '../../pointing/fixtures.dart' show testInfoBuilder;
import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:latlong2/latlong.dart';

import '../fixtures.dart';

Future<CampusController> pump(
  WidgetTester tester, {
  FakeServer? server,
  String? zone,
  RouteController? route,
}) async {
  server ??= devLikeServer();
  final controller = CampusController(server.api);
  await tester.runAsync(controller.load);
  if (zone != null) controller.selectZone(zone);
  await tester.pumpWidget(
    MaterialApp(
      home: CampusMapScreen(
        controller: controller,
        routeController: route ?? RouteController(server.api),
        showTiles: false,
        pointingBuilder: (_, changes, catalog, zone) => CampusPointingScreen(
          changes: changes,
          catalog: catalog,
          zone: zone,
          infoBuilder: testInfoBuilder,
        ),
      ),
    ),
  );
  await tester.pumpAndSettle();
  return controller;
}

List<Polyline> polylines(WidgetTester tester) => tester
    .widgetList<PolylineLayer>(find.byType(PolylineLayer))
    .expand((l) => l.polylines)
    .toList();

void main() {
  testWidgets(
    'con varios campus y ninguno activo pide elegir y no dibuja datos',
    (tester) async {
      final controller = await pump(tester);
      expect(controller.activeZone, isNull);
      expect(find.text('Elige un campus para comenzar'), findsOneWidget);
      for (final code in ['CAM', 'MOD', 'VAL']) {
        expect(find.byKey(ValueKey('campus-choice-$code')), findsOneWidget);
      }
      final zonePolygons = tester
          .widget<PolygonLayer>(find.byType(PolygonLayer).first)
          .polygons;
      expect(zonePolygons.length, 3); // los contornos siguen visibles
      expect(polylines(tester), isEmpty);
    },
  );

  testWidgets('elegir un campus en la tarjeta dibuja solo sus senderos', (
    tester,
  ) async {
    final controller = await pump(tester);
    await tester.tap(find.byKey(const ValueKey('campus-choice-MOD')));
    await tester.pumpAndSettle();
    expect(controller.activeZoneCode, 'MOD');
    expect(find.text('Elige un campus para comenzar'), findsNothing);
    expect(find.text('Campus: Zona MOD (MOD)'), findsOneWidget);
    expect(polylines(tester).map((p) => (p.hitValue as CampusPath).zone), [
      'MOD',
    ]);
  });

  testWidgets(
    'con campus activo se dibujan sus senderos y los otros contornos atenuados',
    (tester) async {
      await pump(tester, zone: 'CAM');
      final zonePolygons = tester
          .widget<PolygonLayer>(find.byType(PolygonLayer).first)
          .polygons;
      expect(zonePolygons.length, 3);
      expect(zonePolygons.where((p) => p.hitValue != null).length, 1);
      expect(polylines(tester).length, 1); // solo el sendero peatonal de CAM
      expect(find.text('Zona VAL'), findsOneWidget); // el selector ofrece todos
    },
  );

  testWidgets('el selector de chips cambia de campus y el mapa lo sigue', (
    tester,
  ) async {
    final controller = await pump(tester, zone: 'CAM');
    await tester.tap(find.text('Zona VAL'));
    await tester.pumpAndSettle();
    expect(controller.activeZoneCode, 'VAL');
    expect(
      tester
          .widget<ChoiceChip>(find.widgetWithText(ChoiceChip, 'Zona VAL'))
          .selected,
      isTrue,
    );
    expect(polylines(tester).map((p) => (p.hitValue as CampusPath).zone), [
      'VAL',
    ]);
    expect(tester.takeException(), isNull);
  });

  testWidgets('un catálogo de una sola zona la activa sin pedir elección', (
    tester,
  ) async {
    final controller = await pump(tester, server: zonedServer(['UNICA']));
    expect(controller.activeZoneCode, 'UNICA');
    expect(find.text('Elige un campus para comenzar'), findsNothing);
  });

  testWidgets('cuatro campus simulados se ofrecen todos', (tester) async {
    final controller = await pump(
      tester,
      server: zonedServer(['Q1', 'Q2', 'Q3', 'Q4']),
    );
    for (final code in ['Q1', 'Q2', 'Q3', 'Q4']) {
      expect(find.byKey(ValueKey('campus-choice-$code')), findsOneWidget);
    }
    await tester.tap(find.byKey(const ValueKey('campus-choice-Q4')));
    await tester.pumpAndSettle();
    expect(controller.activeZoneCode, 'Q4');
  });

  testWidgets('cambiar de campus solo dibuja los elementos del nuevo campus', (
    tester,
  ) async {
    final controller = await pump(
      tester,
      server: zonedServer(['A1', 'B2']),
      zone: 'A1',
    );
    expect(find.bySemanticsLabel('Aula A1'), findsOneWidget);
    expect(find.bySemanticsLabel('Aula B2'), findsNothing);
    await tester.tap(find.text('Zona B2'));
    await tester.pumpAndSettle();
    expect(controller.activeZoneCode, 'B2');
    expect(find.bySemanticsLabel('Aula A1'), findsNothing);
    expect(find.bySemanticsLabel('Aula B2'), findsOneWidget);
  });

  testWidgets('si el campus activo desaparece en una recarga se avisa', (
    tester,
  ) async {
    final server = zonedServer(['A1', 'B2']);
    final controller = await pump(tester, server: server, zone: 'B2');
    await tester.tap(find.byTooltip('Cómo llegar'));
    await tester.pumpAndSettle();
    expect(find.text('Origen sin elegir'), findsOneWidget);
    server.routes.addAll(zonedServer(['A1', 'C3']).routes);
    await tester.runAsync(controller.load);
    await tester.pumpAndSettle();
    expect(controller.activeZone, isNull);
    expect(find.textContaining('El campus B2 ya no existe'), findsOneWidget);
    expect(find.text('Elige un campus para comenzar'), findsOneWidget);
    // Sin campus la ruta se cierra: ningún toque queda como origen
    expect(find.text('Origen sin elegir'), findsNothing);
  });

  testWidgets('apagar una capa oculta solo sus elementos', (tester) async {
    await pump(tester, zone: 'CAM');
    expect(polylines(tester).length, 1); // las vías internas empiezan apagadas
    await tester.tap(find.byTooltip('Capas y leyenda'));
    await tester.pumpAndSettle();
    expect(find.text('Senderos peatonales'), findsOneWidget);
    await tester.tap(find.text('Vías internas'));
    await tester.pumpAndSettle();
    expect(polylines(tester).length, 2);
    await tester.tap(find.text('Senderos peatonales'));
    await tester.pumpAndSettle();
    expect(
      polylines(
        tester,
      ).every((p) => (p.hitValue as CampusPath).kind == PathKind.internalRoad),
      isTrue,
    );
    expect(polylines(tester).length, 1);
  });

  testWidgets(
    'abrir una zona desde la búsqueda muestra su ficha con código y superficie',
    (tester) async {
      final controller = await pump(tester);
      await tester.tap(find.text('Buscar facultades, zonas, servicios…'));
      await tester.pumpAndSettle();
      await tester.enterText(find.byType(TextField), 'zona mod');
      await tester.pumpAndSettle();
      await tester.tap(
        find
            .descendant(
              of: find.byType(ListTile),
              matching: find.text('Zona MOD'),
            )
            .first,
      );
      await tester.pumpAndSettle();
      await tester.tap(find.text('Ver en el mapa'));
      await tester.pumpAndSettle();
      expect(
        controller.activeZoneCode,
        'MOD',
      ); // abrir una zona cambia de campus
      expect(find.text('Zona universitaria'), findsOneWidget);
      expect(find.textContaining('11.99 ha'), findsOneWidget);
      expect(find.textContaining('OpenStreetMap'), findsWidgets);
      expect(find.text('Ver en el mapa'), findsOneWidget);
      await tester.tap(find.byTooltip('Cerrar'));
      await tester.pumpAndSettle();
      expect(find.text('Zona universitaria'), findsNothing);
    },
  );

  testWidgets(
    'la búsqueda del campus no muestra unidades sin ubicar ni de otro campus',
    (tester) async {
      await pump(tester, server: zonedServer(['A1', 'B2']), zone: 'A1');
      await tester.tap(find.text('Buscar facultades, zonas, servicios…'));
      await tester.pumpAndSettle();
      await tester.enterText(find.byType(TextField), 'facultad');
      await tester.pumpAndSettle();
      expect(find.text('Facultad A1'), findsOneWidget);
      expect(find.text('Facultad B2'), findsNothing);
      await tester.enterText(find.byType(TextField), 'aula');
      await tester.pumpAndSettle();
      expect(find.text('Aula A1'), findsOneWidget);
      expect(find.text('Aula B2'), findsNothing);
    },
  );

  testWidgets(
    'sin campus activo la búsqueda ofrece zonas pero ninguna infraestructura',
    (tester) async {
      await pump(tester, server: zonedServer(['A1', 'B2']));
      await tester.tap(find.text('Buscar facultades, zonas, servicios…'));
      await tester.pumpAndSettle();
      await tester.enterText(find.byType(TextField), 'aula');
      await tester.pumpAndSettle();
      expect(
        find.text('Elige un campus en el mapa para buscar en él.'),
        findsOneWidget,
      );
    },
  );

  testWidgets(
    'cambiar de campus con la búsqueda abierta acota sus resultados',
    (tester) async {
      final controller = await pump(
        tester,
        server: zonedServer(['A1', 'B2']),
        zone: 'A1',
      );
      await tester.tap(find.text('Buscar facultades, zonas, servicios…'));
      await tester.pumpAndSettle();
      await tester.enterText(find.byType(TextField), 'aula');
      await tester.pumpAndSettle();
      expect(find.text('Aula A1'), findsOneWidget);
      controller.selectZone('B2');
      await tester.pumpAndSettle();
      expect(find.text('Aula A1'), findsNothing);
      expect(find.text('Aula B2'), findsOneWidget);
    },
  );

  testWidgets('listado vacío explica que falta el levantamiento', (
    tester,
  ) async {
    await pump(tester, zone: 'CAM');
    await tester.tap(find.byTooltip('Listado de infraestructura'));
    await tester.pumpAndSettle();
    expect(
      find.textContaining('Todavía no hay infraestructura levantada'),
      findsOneWidget,
    );
  });

  testWidgets('error de red: aviso con reintento que recupera los datos', (
    tester,
  ) async {
    final server = devLikeServer()..failures = 1000;
    final controller = await pump(tester, server: server);
    expect(controller.status, LoadStatus.error);
    expect(find.textContaining('No se pudo conectar'), findsOneWidget);
    server.failures = 0;
    await tester.tap(find.text('Reintentar'));
    await tester.pumpAndSettle();
    expect(controller.status, LoadStatus.ready);
    expect(find.text('Reintentar'), findsNothing);
    expect(polylines(tester), isEmpty); // sin campus elegido no se dibuja nada
    expect(find.text('Elige un campus para comenzar'), findsOneWidget);
  });

  testWidgets('cambiar de campus limpia la ruta y los puntos elegidos', (
    tester,
  ) async {
    final server = zonedServer(['A1', 'B2']);
    final route = RouteController(server.api);
    final controller = await pump(
      tester,
      server: server,
      zone: 'A1',
      route: route,
    );
    route.setOrigin(const LatLng(-17.775, -63.195));
    route.setDestination(const LatLng(-17.776, -63.194));
    expect(route.origin, isNotNull);
    controller.selectZone('B2');
    await tester.pumpAndSettle();
    expect(route.origin, isNull);
    expect(route.destination, isNull);
    expect(route.status, RouteStatus.idle);
  });

  testWidgets('un punto de ruta fuera del campus seleccionado se rechaza', (
    tester,
  ) async {
    final server = zonedServer(['A1', 'B2']);
    final route = RouteController(server.api);
    await pump(tester, server: server, zone: 'A1', route: route);
    await tester.tap(find.byTooltip('Cómo llegar'));
    await tester.pumpAndSettle();
    final map = tester.getRect(find.byType(FlutterMap));
    await tester.tapAt(Offset(map.left + 6, map.center.dy));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 300));
    expect(
      find.text('Elige un punto dentro del campus seleccionado.'),
      findsOneWidget,
    );
    expect(route.origin, isNull);
    await tester.tapAt(map.center); // dentro del campus: se acepta
    await tester.pumpAndSettle();
    expect(route.origin, isNotNull);
  });

  testWidgets('sin campus elegido no se abre «Cómo llegar»', (tester) async {
    await pump(tester);
    await tester.tap(find.byTooltip('Cómo llegar'));
    await tester.pumpAndSettle();
    expect(find.text('Elige un campus para trazar una ruta.'), findsOneWidget);
    expect(find.text('Calcular'), findsNothing);
  });

  testWidgets(
    'la ficha muestra el campus y un nombre neutro si no hay nombre propio',
    (tester) async {
      final server = zonedServer(['A1', 'B2']);
      final unnamed = elementFeature(
        100,
        'way/998877',
        geometry: {
          'type': 'Point',
          'coordinates': [-63.195, -17.775],
        },
      );
      (unnamed['properties'] as Map<String, dynamic>)['zone'] = 'A1';
      server.routes['/api/infraestructura/elementos/'] = geoPage([unnamed]);
      final controller = await pump(tester, server: server, zone: 'A1');
      await tester.tap(find.bySemanticsLabel('Edificio sin nombre · E-100'));
      await tester.pumpAndSettle();
      expect(controller.selection, isA<SpatialElement>());
      expect(find.text('Edificio sin nombre · E-100'), findsOneWidget);
      expect(find.textContaining('way/998877'), findsNothing);
      expect(
        find.textContaining('Nombre registrado: pendiente'),
        findsOneWidget,
      );
      expect(find.textContaining('Campus: Zona A1 (A1)'), findsWidgets);
      expect(
        find.text('Dato importado, sin verificar en campo'),
        findsOneWidget,
      );
    },
  );

  testWidgets(
    'un elemento seleccionado que desaparece en la recarga se avisa',
    (tester) async {
      final server = zonedServer(['A1', 'B2']);
      final controller = await pump(tester, server: server, zone: 'A1');
      controller.select(controller.view.elements.single);
      await tester.pumpAndSettle();
      server.routes['/api/infraestructura/elementos/'] = geoPage([]);
      await tester.runAsync(controller.load);
      await tester.pumpAndSettle();
      expect(controller.selection, isNull);
      expect(
        find.text(
          'El elemento «Aula A1» ya no existe en el catálogo actualizado.',
        ),
        findsOneWidget,
      );
    },
  );

  testWidgets(
    'un elemento trasladado a otro campus ofrece verlo allí de forma explícita',
    (tester) async {
      final server = zonedServer(['A1', 'B2']);
      final controller = await pump(tester, server: server, zone: 'A1');
      controller.select(controller.view.elements.single);
      await tester.pumpAndSettle();
      final moved = elementFeature(
        100,
        'Aula A1',
        geometry: {
          'type': 'Point',
          'coordinates': [-63.175, -17.775],
        },
      );
      (moved['properties'] as Map<String, dynamic>)['zone'] = 'B2';
      server.routes['/api/infraestructura/elementos/'] = geoPage([moved]);
      await tester.runAsync(controller.load);
      await tester.pumpAndSettle();
      expect(controller.activeZoneCode, 'A1');
      expect(
        find.textContaining('ahora pertenece a otro campus'),
        findsOneWidget,
      );
      await tester.tap(find.text('Ver en B2'));
      await tester.pumpAndSettle();
      expect(controller.activeZoneCode, 'B2');
      expect((controller.selection! as SpatialElement).id, 100);
    },
  );

  group('cómo llegar', () {
    const routeUrl = '/api/infraestructura/rutas/calcular/';

    /// Abre el panel, toca origen y destino en el mapa y calcula.
    Future<void> pickAndCalculate(WidgetTester tester) async {
      await tester.tap(find.byTooltip('Cómo llegar'));
      await tester.pumpAndSettle();
      expect(find.text('Toca el mapa para elegir el origen.'), findsOneWidget);
      final map = tester.getCenter(find.byType(FlutterMap));
      await tester.tapAt(map - const Offset(40, 0));
      await tester.pumpAndSettle(const Duration(milliseconds: 400));
      expect(find.text('Toca el mapa para elegir el destino.'), findsOneWidget);
      await tester.tapAt(map + const Offset(40, 0));
      await tester.pumpAndSettle(const Duration(milliseconds: 400));
      expect(find.text('Destino: punto en el mapa'), findsOneWidget);
      await tester.ensureVisible(find.text('Calcular'));
      await tester.tap(find.text('Calcular'));
      await tester.runAsync(
        () => Future.delayed(const Duration(milliseconds: 50)),
      );
      await tester.pumpAndSettle();
    }

    Iterable<Polyline> routeLines(WidgetTester tester) =>
        polylines(tester).where((p) => p.color == routeColor);

    testWidgets('elige puntos, dibuja el recorrido y conserva las capas', (
      tester,
    ) async {
      final server = devLikeServer()..routes[routeUrl] = routeJson();
      await pump(tester, server: server, zone: 'CAM');
      await pickAndCalculate(tester);
      expect(find.text('Recorrido a pie: 318 m'), findsOneWidget);
      expect(find.textContaining('sin verificación en campo'), findsOneWidget);
      expect(routeLines(tester).single.points, hasLength(3));
      expect(polylines(tester).length, 2); // 1 sendero peatonal + recorrido
      expect(find.text('A'), findsWidgets);
      expect(find.text('B'), findsWidgets);

      await tester.ensureVisible(find.text('Limpiar'));
      await tester.tap(find.text('Limpiar'));
      await tester.pumpAndSettle();
      expect(routeLines(tester), isEmpty);
      expect(polylines(tester).length, 1);
    });

    testWidgets('sin ruta muestra el motivo y no traza nada', (tester) async {
      final server = devLikeServer()
        ..routes[routeUrl] = routeJson(status: 'COMPONENTES_DESCONECTADAS');
      await pump(tester, server: server, zone: 'CAM');
      await pickAndCalculate(tester);
      expect(
        find.textContaining('No encontramos un recorrido'),
        findsOneWidget,
      );
      expect(routeLines(tester), isEmpty);
    });

    testWidgets('error de red ofrece reintentar', (tester) async {
      final server = devLikeServer(); // sin la ruta registrada: 404
      await pump(tester, server: server, zone: 'CAM');
      await pickAndCalculate(tester);
      expect(find.textContaining('error (404)'), findsOneWidget);
      server.routes[routeUrl] = routeJson();
      await tester.ensureVisible(find.text('Reintentar'));
      await tester.tap(find.text('Reintentar'));
      await tester.runAsync(
        () => Future.delayed(const Duration(milliseconds: 50)),
      );
      await tester.pumpAndSettle();
      expect(routeLines(tester), hasLength(1));
    });
  });

  group('actualizar datos', () {
    const elementsUrl = '/api/infraestructura/elementos/';
    const pathsUrl = '/api/infraestructura/senderos/';
    const routeUrl = '/api/infraestructura/rutas/calcular/';

    Future<void> refresh(WidgetTester tester) async {
      await tester.tap(find.byTooltip('Actualizar datos'));
      await tester.runAsync(
        () => Future.delayed(const Duration(milliseconds: 50)),
      );
      await tester.pumpAndSettle();
    }

    List<Polygon> infraPolygons(WidgetTester tester) => tester
        .widgetList<PolygonLayer>(find.byType(PolygonLayer))
        .last
        .polygons;

    testWidgets('un edificio registrado aparece en el mapa y la búsqueda', (
      tester,
    ) async {
      final server = devLikeServer();
      await pump(tester, server: server, zone: 'MOD');
      expect(infraPolygons(tester), isEmpty);
      server.routes[elementsUrl] = geoPage([
        elementFeature(
          7,
          'Biblioteca central',
          geometry: {
            'type': 'Polygon',
            'coordinates': [
              [
                [-63.199, -17.779],
                [-63.198, -17.779],
                [-63.198, -17.778],
                [-63.199, -17.779],
              ],
            ],
          },
        ),
      ]);
      await refresh(tester);
      expect(find.text('Datos actualizados.'), findsOneWidget);
      expect(infraPolygons(tester), hasLength(1));
      expect(polylines(tester).length, 1); // capas anteriores intactas
      await tester.tap(find.text('Buscar facultades, zonas, servicios…'));
      await tester.pumpAndSettle();
      await tester.enterText(find.byType(TextField), 'biblioteca');
      await tester.pumpAndSettle();
      expect(find.text('Biblioteca central'), findsOneWidget);
    });

    testWidgets('si falla avisa y conserva lo que se veía', (tester) async {
      final server = devLikeServer();
      await pump(tester, server: server, zone: 'MOD');
      server.failures = 1000;
      await refresh(tester);
      expect(
        find.textContaining('Se mantienen los datos anteriores'),
        findsOneWidget,
      );
      expect(polylines(tester).length, 1);
    });

    testWidgets('la ruta se conserva salvo que cambien los senderos', (
      tester,
    ) async {
      final server = devLikeServer()..routes[routeUrl] = routeJson();
      await pump(tester, server: server, zone: 'CAM');
      final map = tester.getCenter(find.byType(FlutterMap));
      await tester.longPress(find.byType(FlutterMap));
      await tester.pumpAndSettle();
      await tester.longPressAt(map + const Offset(40, -60));
      await tester.pumpAndSettle();
      await tester.ensureVisible(find.text('Calcular'));
      await tester.tap(find.text('Calcular'));
      await tester.runAsync(
        () => Future.delayed(const Duration(milliseconds: 50)),
      );
      await tester.pumpAndSettle();
      Iterable<Polyline> route() =>
          polylines(tester).where((p) => p.color == routeColor);
      expect(route(), hasLength(1));

      server.routes[elementsUrl] = geoPage([elementFeature(8, 'Aula')]);
      await refresh(tester);
      expect(route(), hasLength(1));

      server.routes[pathsUrl] = geoPage([pathFeature(99, 'CAM')]);
      await refresh(tester);
      expect(route(), isEmpty);
      expect(find.text('Destino: punto en el mapa'), findsOneWidget);
    });

    testWidgets(
      'el primer cambio de senderos tras abrir la pantalla ya invalida la ruta',
      (tester) async {
        final server = devLikeServer()..routes[routeUrl] = routeJson();
        await pump(tester, server: server, zone: 'CAM');
        final map = tester.getCenter(find.byType(FlutterMap));
        await tester.longPress(find.byType(FlutterMap));
        await tester.pumpAndSettle();
        await tester.longPressAt(map + const Offset(40, -60));
        await tester.pumpAndSettle();
        await tester.ensureVisible(find.text('Calcular'));
        await tester.tap(find.text('Calcular'));
        await tester.runAsync(
          () => Future.delayed(const Duration(milliseconds: 50)),
        );
        await tester.pumpAndSettle();
        Iterable<Polyline> route() =>
            polylines(tester).where((p) => p.color == routeColor);
        expect(route(), hasLength(1));

        // Es la primera recarga desde que se abrió la pantalla
        server.routes[pathsUrl] = geoPage([pathFeature(99, 'CAM')]);
        await refresh(tester);
        expect(route(), isEmpty);
      },
    );
  });

  testWidgets('«Apuntar» abre el modo con los elementos ya cargados', (
    tester,
  ) async {
    await pump(tester);
    expect(find.text('Apuntar'), findsOneWidget);
    await tester.tap(find.text('Apuntar'));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 500));
    expect(find.widgetWithText(AppBar, 'Apuntar'), findsOneWidget);
  });

  testWidgets('«Apuntar» recibe solo los elementos del campus activo', (
    tester,
  ) async {
    final server = zonedServer(['A1', 'B2']);
    final controller = CampusController(server.api);
    await tester.runAsync(controller.load);
    controller.selectZone('B2');
    List<SpatialElement>? received;
    await tester.pumpWidget(
      MaterialApp(
        home: CampusMapScreen(
          controller: controller,
          routeController: RouteController(server.api),
          showTiles: false,
          pointingBuilder: (_, _, catalog, _) {
            received = catalog().elements;
            return const Scaffold(body: Text('pointing'));
          },
        ),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.text('Apuntar'));
    await tester.pumpAndSettle();
    expect(received!.map((e) => e.zone).toSet(), {'B2'});
    expect(received!.length, 1);
  });
}
