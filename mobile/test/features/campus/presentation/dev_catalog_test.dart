import 'dart:io';

import 'package:apunta_descubre/core/api_client.dart';
import 'package:apunta_descubre/features/campus/application/campus_controller.dart';
import 'package:apunta_descubre/features/campus/data/campus_api.dart';
import 'package:apunta_descubre/features/campus/domain/models.dart';
import 'package:apunta_descubre/features/campus/presentation/campus_map_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/io_client.dart';

const _devApi = String.fromEnvironment('CAMPUS_DEV_API');

// El smoke test deja pasar solo sus peticiones al entorno local, sin teselas.
class _LocalHttp extends HttpOverrides {}

void main() {
  testWidgets('DEV: catálogo real, tabla SIG y ficha del Módulo 243', (
    tester,
  ) async {
    final uri = Uri.parse(_devApi);
    expect({'127.0.0.1', 'localhost'}.contains(uri.host), isTrue);
    final client = ApiClient(
      baseUrl: _devApi,
      client: IOClient(_LocalHttp().createHttpClient(null)),
    );
    final controller = CampusController(CampusApi(client));
    addTearDown(client.close);
    addTearDown(controller.dispose);
    await tester.runAsync(controller.load);
    expect(
      controller.status,
      LoadStatus.ready,
      reason: controller.errorMessage,
    );
    expect(controller.catalog.elements, isNotEmpty);
    expect(controller.catalog.paths, isNotEmpty);
    final module = controller.catalog.elements.singleWhere(
      (element) => element.code == 'OSM-W250729567',
    );
    controller.selectZone(module.zone);
    await tester.pumpWidget(
      MaterialApp(
        home: CampusMapScreen(
          controller: controller,
          apiClient: client,
          showTiles: false,
        ),
      ),
    );
    await tester.pumpAndSettle();
    final polygons = tester
        .widgetList<PolygonLayer<Object>>(find.byType(PolygonLayer<Object>))
        .expand((layer) => layer.polygons)
        .map((polygon) => polygon.hitValue);
    expect(polygons.whereType<SpatialElement>(), isNotEmpty);
    final paths = tester
        .widgetList<PolylineLayer<Object>>(find.byType(PolylineLayer<Object>))
        .expand((layer) => layer.polylines);
    // Solo los senderos peatonales del campus activo (las vías internas empiezan apagadas)
    expect(
      paths.length,
      controller.view.paths.where((p) => p.kind == PathKind.pedestrian).length,
    );

    controller.setElementCategory(module.category);
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Listado de infraestructura'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField), module.code);
    await tester.pumpAndSettle();
    expect(find.text('1 elemento(s) · 1 con ubicación'), findsOneWidget);
    await tester.tap(find.byKey(ValueKey('infrastructure-${module.id}')));
    await tester.pumpAndSettle();
    final mapAction = find.text('Ver en el mapa');
    await tester.ensureVisible(mapAction);
    await tester.tap(mapAction);
    await tester.pumpAndSettle();
    expect(controller.selection, same(module));
    expect(find.text(module.name), findsOneWidget);
    final visibleElements = tester
        .widgetList<PolygonLayer<Object>>(find.byType(PolygonLayer<Object>))
        .expand((layer) => layer.polygons)
        .map((polygon) => polygon.hitValue)
        .whereType<SpatialElement>();
    expect(
      visibleElements.map((element) => element.id),
      everyElement(module.id),
    );
    expect(visibleElements, isNotEmpty);

    await tester.runAsync(controller.load);
    await tester.pumpAndSettle();
    final refreshed = controller.catalog.elementById(module.id);
    expect(controller.refreshError, isNull);
    expect(refreshed, isNot(same(module)));
    expect(controller.selection, same(refreshed));
    expect(controller.elementQuery, module.code);
    expect(controller.elementCategory, module.category);
    expect(controller.activeZoneCode, module.zone);
    expect(tester.takeException(), isNull);
  }, skip: _devApi.isEmpty);
}
