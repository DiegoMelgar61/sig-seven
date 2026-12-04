import 'package:apunta_descubre/features/campus/application/campus_controller.dart';
import 'package:apunta_descubre/features/campus/application/route_controller.dart';
import 'package:apunta_descubre/features/campus/domain/models.dart';
import 'package:apunta_descubre/features/campus/presentation/attribute_format.dart';
import 'package:apunta_descubre/features/campus/presentation/campus_map_screen.dart';
import 'package:apunta_descubre/features/campus/presentation/infrastructure_list_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:latlong2/latlong.dart';

import '../fixtures.dart';

const _elements = '/api/infraestructura/elementos/';
const _polygon = {
  'type': 'Polygon',
  'coordinates': [
    [
      [-63.189, -17.776],
      [-63.188, -17.776],
      [-63.188, -17.775],
      [-63.189, -17.775],
      [-63.189, -17.776],
    ],
  ],
};
const _point = {
  'type': 'Point',
  'coordinates': [-63.195, -17.775],
};

Map<String, dynamic> feature(
  int id,
  String name, {
  Map<String, dynamic>? geometry,
  String zone = 'MOD',
  String category = 'EDIFICIO',
  double? area,
}) {
  final result = elementFeature(
    id,
    name,
    geometry: geometry,
    category: category,
  );
  final props = result['properties'] = Map<String, dynamic>.from(
    result['properties'] as Map,
  );
  props['area_m2'] = area;
  props['area_status'] = area == null ? 'UNAVAILABLE' : 'AVAILABLE';
  props['zone'] = zone;
  props['source'] = 'OSM';
  props['attribution'] = '© colaboradores de OpenStreetMap';
  return result;
}

FakeServer inventory() => devLikeServer()
  ..routes[_elements] = geoPage([
    feature(101, 'Edificio de prueba', geometry: _polygon, area: 12500.16),
    feature(
      102,
      'Oficina de prueba',
      geometry: _point,
      zone: 'CAM',
      category: 'OFICINA',
    ),
    feature(103, 'Oficina pendiente', category: 'OFICINA'),
  ])
  ..routes['/api/infraestructura/rutas/calcular/'] = routeJson();

Future<void> choose(WidgetTester tester, String key, String label) async {
  await tester.tap(find.byKey(ValueKey(key)));
  await tester.pumpAndSettle();
  await tester.tap(find.text(label).last);
  await tester.pumpAndSettle();
}

void main() {
  test('las superficies solo se redondean en la representación', () {
    expect(areaLabel(12500.16), '1.25 ha (12500.2 m²)');
    expect(areaLabel(null, status: 'INVALID_GEOMETRY'), 'Geometría inválida');
    expect(areaLabel(null), 'No disponible');
    expect(
      elementAreaLabel(
        SpatialElement.fromFeature(feature(5, 'Punto', geometry: _point)),
      ),
      'No aplica',
    );
  });

  test(
    'filtros se mantienen con datos actualizados sin invalidar la red',
    () async {
      final server = inventory();
      final controller = CampusController(server.api);
      addTearDown(controller.dispose);
      await controller.load();
      controller.setElementCategory('EDIFICACION');
      controller.selectZone('MOD');
      expect(controller.filteredElements.map((e) => e.id), [101, 103]);
      controller.setElementQuery('e-101');
      expect(controller.filteredElements.single.id, 101);
      server.routes[_elements] = geoPage([
        feature(101, 'Edificio editado', geometry: _polygon, area: 12500.16),
      ]);
      await controller.load();
      expect(controller.filteredElements.single.name, 'Edificio editado');
      expect(controller.networkVersion, 0);
    },
  );

  testWidgets(
    'tabla y leyenda aplican el mismo filtro y abren la ficha sin borrar la ruta',
    (tester) async {
      final server = inventory();
      final campus = CampusController(server.api);
      final route = RouteController(server.api);
      addTearDown(campus.dispose);
      addTearDown(route.dispose);
      await tester.runAsync(campus.load);
      campus.selectZone('MOD');
      route.setOrigin(const LatLng(-17.7765, -63.1926));
      route.setDestination(const LatLng(-17.7774, -63.1906));
      await tester.runAsync(route.calculate);
      final originalRoute = route.result;
      expect(originalRoute?.isFound, isTrue);

      await tester.pumpWidget(
        MaterialApp(
          home: CampusMapScreen(
            controller: campus,
            routeController: route,
            showTiles: false,
          ),
        ),
      );
      await tester.pumpAndSettle();
      await tester.tap(find.byTooltip('Listado de infraestructura'));
      await tester.pumpAndSettle();
      await choose(
        tester,
        'infrastructure-category',
        'Edificio · Edificaciones',
      );
      expect(find.text('1 elemento(s) · 1 con ubicación'), findsOneWidget);
      expect(find.textContaining('E-101 · Edificio'), findsOneWidget);
      expect(find.textContaining('1.25 ha (12500.2 m²)'), findsOneWidget);
      expect(find.textContaining('OSM · Dato importado'), findsOneWidget);
      expect(find.text('Oficina de prueba'), findsNothing);
      await tester.tap(find.text('Edificio de prueba'));
      await tester.pumpAndSettle();
      final mapAction = find.text('Ver en el mapa');
      await tester.ensureVisible(mapAction);
      await tester.tap(mapAction);
      await tester.pumpAndSettle();
      expect(campus.selection, same(campus.catalog.elementById(101)));
      expect(find.text('Edificio de prueba'), findsOneWidget);
      expect(find.textContaining('Superficie: 1.25 ha'), findsOneWidget);
      final hits = tester
          .widgetList<PolygonLayer<Object>>(find.byType(PolygonLayer<Object>))
          .expand((layer) => layer.polygons)
          .map((polygon) => polygon.hitValue);
      expect(hits.whereType<SpatialElement>().map((e) => e.id), [101]);
      expect(hits.whereType<Zone>().map((z) => z.code), ['MOD']);

      await tester.tap(find.text('Filtros activos · 1'));
      await tester.pumpAndSettle();
      await tester.ensureVisible(find.text('Polígonos de infraestructura'));
      await tester.pumpAndSettle();
      expect(find.text('1 elemento(s) · 1 en el mapa'), findsOneWidget);
      expect(find.text('Puntos de infraestructura'), findsNothing);
      final clear = find.text('Limpiar filtros');
      await tester.ensureVisible(clear);
      await tester.tap(clear);
      await tester.pumpAndSettle();
      expect(campus.hasElementFilters, isFalse);
      expect(route.result, same(originalRoute));
    },
  );

  testWidgets('tabla mantiene registros no ubicados y maneja un filtro vacío', (
    tester,
  ) async {
    final campus = CampusController(inventory().api);
    addTearDown(campus.dispose);
    await tester.runAsync(campus.load);
    campus.selectZone('MOD');
    await tester.pumpWidget(
      MaterialApp(home: InfrastructureListScreen(controller: campus)),
    );
    final query = find.byType(TextField);
    await tester.enterText(query, 'no existe');
    await tester.pumpAndSettle();
    expect(
      find.text('Ningún elemento coincide con el filtro.'),
      findsOneWidget,
    );
    await tester.enterText(query, 'pendiente');
    await tester.pumpAndSettle();
    expect(find.text('1 elemento(s) · 0 con ubicación'), findsOneWidget);
    await tester.tap(find.text('Oficina pendiente'));
    await tester.pumpAndSettle();
    expect(find.text('Ver en el mapa'), findsNothing);
  });

  testWidgets('el marcador abre la ficha del mismo registro', (tester) async {
    final server = inventory();
    final campus = CampusController(server.api);
    final route = RouteController(server.api);
    addTearDown(campus.dispose);
    addTearDown(route.dispose);
    await tester.runAsync(campus.load);
    campus.selectZone('CAM');
    await tester.pumpWidget(
      MaterialApp(
        home: CampusMapScreen(
          controller: campus,
          routeController: route,
          showTiles: false,
        ),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.bySemanticsLabel('Oficina de prueba'));
    await tester.pumpAndSettle();
    expect(campus.selection, same(campus.catalog.elementById(102)));
    expect(find.textContaining('E-102'), findsOneWidget);
    expect(find.textContaining('Superficie: No aplica'), findsOneWidget);
  });

  testWidgets('la tabla permite reintentar una carga fallida', (tester) async {
    final server = inventory()..failures = 1;
    final campus = CampusController(server.api);
    addTearDown(campus.dispose);
    await tester.runAsync(campus.load);
    await tester.pumpWidget(
      MaterialApp(home: InfrastructureListScreen(controller: campus)),
    );
    expect(find.text('Reintentar'), findsOneWidget);
    await tester.tap(find.text('Reintentar'));
    await tester.pumpAndSettle();
    expect(
      find.text('Elige un campus en el mapa para ver su infraestructura.'),
      findsOneWidget,
    );
    campus.selectZone('MOD');
    await tester.pumpAndSettle();
    expect(find.text('2 elemento(s) · 1 con ubicación'), findsOneWidget);
  });
}
