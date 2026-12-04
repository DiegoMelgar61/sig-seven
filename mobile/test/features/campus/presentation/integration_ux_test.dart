import 'dart:async';

import 'package:apunta_descubre/features/campus/application/campus_controller.dart';
import 'package:apunta_descubre/features/campus/application/route_controller.dart';
import 'package:apunta_descubre/features/campus/data/campus_api.dart';
import 'package:apunta_descubre/features/campus/domain/catalog.dart';
import 'package:apunta_descubre/features/campus/presentation/campus_map_screen.dart';
import 'package:apunta_descubre/features/campus/presentation/info_panel.dart';
import 'package:apunta_descubre/features/photo_search/domain/photo_result.dart';
import 'package:apunta_descubre/features/pointing/domain/sensor_readings.dart';
import 'package:apunta_descubre/features/pointing/presentation/campus_pointing_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:latlong2/latlong.dart';

import '../../pointing/fixtures.dart' as sensor;
import '../fixtures.dart';

const _elements = '/api/infraestructura/elementos/';
const _photo = PhotoCandidate(
  name: 'Cartel de prueba',
  category: 'Edificio',
  evidence: 'Módulo de prueba',
  zone: 'MOD',
  elementId: 12,
  elementCode: 'E-12',
  located: true,
  verificationStatus: 'IMPORTADO',
  source: 'OSM',
  attribution: '',
);

/// Posición dentro de la zona MOD de prueba, para que Apuntar no la considere fuera del campus.
const _insideMod = LatLng(-17.7755, -63.1855);

Map<String, dynamic> _element(String name, {LatLng? point}) {
  point ??= sensor.at(0, 40);
  return elementFeature(
    12,
    name,
    geometry: {
      'type': 'Point',
      'coordinates': [point.longitude, point.latitude],
    },
  );
}

Widget _photoResult(BuildContext context) => Scaffold(
  appBar: AppBar(title: const Text('Buscar por foto')),
  body: TextButton(
    onPressed: () => Navigator.pop(context, _photo),
    child: const Text('Ver resultado OCR'),
  ),
);

class _DeferredReload extends CampusApi {
  final CampusCatalog initial;
  final pending = Completer<CampusCatalog>();
  int loads = 0;
  _DeferredReload(this.initial);

  @override
  Future<CampusCatalog> loadCatalog() async =>
      ++loads == 1 ? initial : pending.future;
}

void main() {
  testWidgets(
    'pantalla compacta: buscar, abrir ficha y volver desde Ruta conserva la selección',
    (tester) async {
      tester.view.physicalSize = const Size(320, 568);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      final server = devLikeServer()
        ..routes[_elements] = geoPage([_element('Módulo de prueba')])
        ..routes['/api/infraestructura/rutas/calcular/'] = routeJson();
      final catalog = CampusController(server.api);
      final route = RouteController(server.api);
      addTearDown(catalog.dispose);
      addTearDown(route.dispose);
      await tester.runAsync(catalog.load);
      catalog.selectZone('MOD');
      route.setOrigin(const LatLng(-17.7765, -63.1926));
      route.setDestination(const LatLng(-17.7774, -63.1906));
      await tester.runAsync(route.calculate);
      final original = route.result;
      expect(original?.isFound, isTrue);
      await tester.pumpWidget(
        MaterialApp(
          builder: (context, child) => MediaQuery(
            data: MediaQuery.of(
              context,
            ).copyWith(textScaler: TextScaler.linear(1.4)),
            child: child!,
          ),
          home: CampusMapScreen(
            controller: catalog,
            routeController: route,
            showTiles: false,
          ),
        ),
      );
      await tester.pumpAndSettle();
      await tester.tap(find.text('Buscar facultades, zonas, servicios…'));
      await tester.pumpAndSettle();
      await tester.enterText(find.byType(TextField), 'módulo de prueba');
      await tester.pumpAndSettle();
      await tester.tap(find.text('Módulo de prueba'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Ver en el mapa'));
      await tester.pumpAndSettle();
      final selection = catalog.catalog.elementById(12);
      expect(catalog.selection, same(selection));
      expect(
        tester.widget<InfoPanel>(find.byType(InfoPanel)).item,
        same(selection),
      );
      await tester.tap(find.byTooltip('Cómo llegar'));
      await tester.pumpAndSettle();
      final map = tester.getRect(find.byType(FlutterMap));
      expect(map.height, greaterThan(180));
      expect(
        tester.getTopLeft(find.text('Calcular')).dy,
        greaterThan(map.bottom),
      );
      await tester.tap(find.byTooltip('Ocultar panel de ruta'));
      await tester.pumpAndSettle();
      expect(catalog.selection, same(selection));
      expect(route.result, same(original));
      expect(tester.takeException(), isNull);
    },
  );

  testWidgets('Apuntar vuelve al mapa y conserva los filtros compatibles', (
    tester,
  ) async {
    final server = devLikeServer()
      ..routes[_elements] = geoPage([
        _element(
          'Edificio apuntado',
          point: LatLng(
            _insideMod.latitude + 40 / 111195,
            _insideMod.longitude,
          ),
        ),
      ]);
    final catalog = CampusController(server.api);
    final route = RouteController(server.api);
    final sensors = sensor.FakeSensors();
    addTearDown(catalog.dispose);
    addTearDown(route.dispose);
    addTearDown(sensors.gps.close);
    addTearDown(sensors.compass.close);
    await tester.runAsync(catalog.load);
    catalog.selectZone('MOD');
    catalog.setElementCategory('EDIFICIO');
    await tester.pumpWidget(
      MaterialApp(
        home: CampusMapScreen(
          controller: catalog,
          routeController: route,
          showTiles: false,
          pointingBuilder: (_, changes, catalog, zone) => CampusPointingScreen(
            changes: changes,
            catalog: catalog,
            zone: zone,
            infoBuilder: sensor.testInfoBuilder,
            sensors: sensors,
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.text('Apuntar'));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 500));
    sensors.gps.add(
      GpsFix(_insideMod.latitude, _insideMod.longitude, accuracyM: 5),
    );
    sensors.compass.add(const CompassReading(0, accuracyDeg: 15));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Ver información'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Ver en el mapa'));
    await tester.pumpAndSettle();
    expect(
      tester.widget<InfoPanel>(find.byType(InfoPanel)).item,
      same(catalog.catalog.elementById(12)),
    );
    expect(catalog.activeZoneCode, 'MOD');
    expect(catalog.elementCategory, 'EDIFICIO');
    expect(sensors.gps.hasListener || sensors.compass.hasListener, isFalse);
  });

  testWidgets(
    'OCR incorpora un resultado nuevo mediante una sola recarga compartida',
    (tester) async {
      final server = devLikeServer();
      final catalog = CampusController(server.api);
      final route = RouteController(server.api);
      addTearDown(catalog.dispose);
      addTearDown(route.dispose);
      await tester.runAsync(catalog.load);
      final before = server.requests.length;
      server.routes[_elements] = geoPage([_element('Nombre oficial actual')]);
      await tester.pumpWidget(
        MaterialApp(
          home: CampusMapScreen(
            controller: catalog,
            routeController: route,
            showTiles: false,
            photoSearchBuilder: (context, _, _) => _photoResult(context),
          ),
        ),
      );
      await tester.pumpAndSettle();
      await tester.tap(find.byTooltip('Buscar por foto'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Ver resultado OCR'));
      await tester.pumpAndSettle();
      expect(server.requests.length - before, 6);
      expect(catalog.selection, same(catalog.catalog.elementById(12)));
      expect(catalog.activeZoneCode, 'MOD'); // el candidato cambia de campus
      expect(find.text('Nombre oficial actual'), findsOneWidget);
      expect(find.bySemanticsLabel('Nombre oficial actual'), findsWidgets);
    },
  );

  testWidgets('una recarga tardía de OCR no sustituye la última selección', (
    tester,
  ) async {
    final server = devLikeServer();
    final initial = (await tester.runAsync(server.api.loadCatalog))!;
    server.routes[_elements] = geoPage([_element('Resultado de OCR tardío')]);
    final next = (await tester.runAsync(server.api.loadCatalog))!;
    final api = _DeferredReload(initial);
    final catalog = CampusController(api);
    final route = RouteController(server.api);
    addTearDown(catalog.dispose);
    addTearDown(route.dispose);
    await tester.runAsync(catalog.load);
    await tester.pumpWidget(
      MaterialApp(
        home: CampusMapScreen(
          controller: catalog,
          routeController: route,
          showTiles: false,
          photoSearchBuilder: (context, _, _) => _photoResult(context),
        ),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Buscar por foto'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Ver resultado OCR'));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 500));
    expect(catalog.refreshing, isTrue);
    await tester.tap(find.text('Zona MOD'));
    await tester.pump();
    api.pending.complete(next);
    await tester.pumpAndSettle();
    expect(api.loads, 2);
    expect(catalog.activeZoneCode, 'MOD');
    expect(catalog.selection, isNull);
    expect(find.text('Resultado de OCR tardío'), findsNothing);
  });
}
