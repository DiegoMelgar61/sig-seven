import 'package:apunta_descubre/features/campus/application/campus_controller.dart';
import 'package:apunta_descubre/features/campus/application/route_controller.dart';
import 'package:apunta_descubre/features/campus/domain/models.dart';
import 'package:apunta_descubre/features/campus/presentation/campus_map_screen.dart';
import 'package:apunta_descubre/features/campus/presentation/map_style.dart';
import 'package:apunta_descubre/features/pointing/presentation/campus_pointing_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:flutter_test/flutter_test.dart';

import '../fixtures.dart';

Future<CampusController> pump(WidgetTester tester, {FakeServer? server}) async {
  server ??= devLikeServer();
  final controller = CampusController(server.api);
  await tester.runAsync(controller.load);
  await tester.pumpWidget(
    MaterialApp(
      home: CampusMapScreen(
        controller: controller,
        routeController: RouteController(server.api),
        showTiles: false,
        pointingBuilder: (_, elements) =>
            CampusPointingScreen(elements: elements),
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
  testWidgets('dibuja las zonas y todos los senderos de la API', (
    tester,
  ) async {
    await pump(tester);
    final zonePolygons = tester
        .widget<PolygonLayer>(find.byType(PolygonLayer).first)
        .polygons;
    expect(zonePolygons.length, 3);
    expect(polylines(tester).length, 6);
    expect(
      find.text('Zona VAL'),
      findsOneWidget,
    ); // VAL accesible aunque el encuadre inicial sea MOD+CAM
  });

  testWidgets('apagar una capa oculta solo sus elementos', (tester) async {
    await pump(tester);
    await tester.tap(find.byTooltip('Capas y leyenda'));
    await tester.pumpAndSettle();
    expect(find.text('Senderos peatonales'), findsOneWidget);
    await tester.tap(find.text('Vías internas'));
    await tester.pumpAndSettle();
    expect(polylines(tester).length, 3);
    expect(
      polylines(
        tester,
      ).every((p) => (p.hitValue as CampusPath).kind == PathKind.pedestrian),
      isTrue,
    );
  });

  testWidgets('elegir una zona muestra su ficha con código y superficie', (
    tester,
  ) async {
    await pump(tester);
    await tester.tap(find.text('Zona MOD'));
    await tester.pumpAndSettle();
    expect(find.text('Zona universitaria'), findsOneWidget);
    expect(find.textContaining('11.99 ha'), findsOneWidget);
    expect(find.textContaining('OpenStreetMap'), findsWidgets);
    expect(find.text('Ver en el mapa'), findsOneWidget);
    await tester.tap(find.byTooltip('Cerrar'));
    await tester.pumpAndSettle();
    expect(find.text('Zona universitaria'), findsNothing);
  });

  testWidgets('buscar una facultad: ubicación pendiente y sin acción de mapa', (
    tester,
  ) async {
    await pump(tester);
    await tester.tap(find.text('Buscar facultades, zonas, servicios…'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField), 'politecnica');
    await tester.pumpAndSettle();
    expect(
      find.textContaining('Ubicación pendiente de levantamiento.'),
      findsOneWidget,
    );
    await tester.tap(find.text('Facultad Politécnica'));
    await tester.pumpAndSettle();
    expect(find.text('Ubicación pendiente de levantamiento.'), findsOneWidget);
    expect(find.text('Ver en el mapa'), findsNothing);
  });

  testWidgets('listado vacío explica que falta el levantamiento', (
    tester,
  ) async {
    await pump(tester);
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
    expect(polylines(tester).length, 6);
  });

  group('cómo llegar', () {
    const routeUrl = '/api/infraestructura/rutas/calcular/';

    /// Abre el panel, toca origen y destino en el mapa y calcula.
    Future<void> pickAndCalculate(WidgetTester tester) async {
      await tester.tap(find.byTooltip('Cómo llegar'));
      await tester.pumpAndSettle();
      expect(find.text('Tocá el mapa para elegir el origen.'), findsOneWidget);
      final map = tester.getCenter(find.byType(FlutterMap));
      await tester.tapAt(map - const Offset(40, 0));
      await tester.pumpAndSettle(const Duration(milliseconds: 400));
      expect(find.text('Tocá el mapa para elegir el destino.'), findsOneWidget);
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
      await pump(tester, server: server);
      await pickAndCalculate(tester);
      expect(find.text('Recorrido a pie: 318 m'), findsOneWidget);
      expect(find.textContaining('sin verificación en campo'), findsOneWidget);
      expect(routeLines(tester).single.points, hasLength(3));
      expect(polylines(tester).length, 7); // 6 senderos + recorrido
      expect(find.text('A'), findsWidgets);
      expect(find.text('B'), findsWidgets);

      await tester.ensureVisible(find.text('Limpiar'));
      await tester.tap(find.text('Limpiar'));
      await tester.pumpAndSettle();
      expect(routeLines(tester), isEmpty);
      expect(polylines(tester).length, 6);
    });

    testWidgets('sin ruta muestra el motivo y no traza nada', (tester) async {
      final server = devLikeServer()
        ..routes[routeUrl] = routeJson(status: 'COMPONENTES_DESCONECTADAS');
      await pump(tester, server: server);
      await pickAndCalculate(tester);
      expect(
        find.textContaining('No encontramos un recorrido'),
        findsOneWidget,
      );
      expect(routeLines(tester), isEmpty);
    });

    testWidgets('error de red ofrece reintentar', (tester) async {
      final server = devLikeServer(); // sin la ruta registrada: 404
      await pump(tester, server: server);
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
      await pump(tester, server: server);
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
      expect(polylines(tester).length, 6); // capas anteriores intactas
      await tester.tap(find.text('Buscar facultades, zonas, servicios…'));
      await tester.pumpAndSettle();
      await tester.enterText(find.byType(TextField), 'biblioteca');
      await tester.pumpAndSettle();
      expect(find.text('Biblioteca central'), findsOneWidget);
    });

    testWidgets('si falla avisa y conserva lo que se veía', (tester) async {
      final server = devLikeServer();
      await pump(tester, server: server);
      server.failures = 1000;
      await refresh(tester);
      expect(
        find.textContaining('Se mantienen los datos anteriores'),
        findsOneWidget,
      );
      expect(polylines(tester).length, 6);
    });

    testWidgets('la ruta se conserva salvo que cambien los senderos', (
      tester,
    ) async {
      final server = devLikeServer()..routes[routeUrl] = routeJson();
      await pump(tester, server: server);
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
}
