import 'dart:async';
import 'dart:math' as math;

import 'package:apunta_descubre/features/campus/domain/catalog.dart';
import 'package:apunta_descubre/features/campus/domain/geometry.dart';
import 'package:apunta_descubre/features/campus/domain/models.dart';
import 'package:apunta_descubre/features/campus/presentation/info_panel.dart';
import 'package:apunta_descubre/features/pointing/data/device_sensors.dart';
import 'package:apunta_descubre/features/pointing/domain/sensor_readings.dart';
import 'package:apunta_descubre/features/pointing/presentation/campus_pointing_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import '../fixtures.dart';

final building = element(1, box(-10, 30, 10, 40), name: 'Módulo 236');

class _PendingPermission extends FakeSensors {
  final permission = Completer<LocationAccess>();

  @override
  Future<LocationAccess> requestLocation() {
    requests++;
    return requests == 1
        ? permission.future
        : Future.value(LocationAccess.granted);
  }
}

/// Abre el modo Apuntar desde una pantalla anterior y devuelve lo que elija el usuario.
Future<List<SpatialElement?>> open(
  WidgetTester tester,
  FakeSensors sensors,
  List<SpatialElement> elements, {
  CampusCatalog Function()? catalog,
  Zone? Function()? zone,
  Listenable? changes,
}) async {
  final popped = <SpatialElement?>[];
  await tester.pumpWidget(
    MaterialApp(
      home: Builder(
        builder: (context) => TextButton(
          onPressed: () async => popped.add(
            await Navigator.of(context).push<SpatialElement>(
              MaterialPageRoute(
                builder: (_) => CampusPointingScreen(
                  catalog: catalog ?? () => CampusCatalog(elements: elements),
                  zone: zone ?? () => testZone(),
                  changes: changes,
                  infoBuilder: testInfoBuilder,
                  sensors: sensors,
                ),
              ),
            ),
          ),
          child: const Text('abrir'),
        ),
      ),
    ),
  );
  await tester.tap(find.text('abrir'));
  // Sin pumpAndSettle: el indicador de espera no termina y el reloj llegaría al plazo de la brújula
  await tester.pump();
  await tester.pump(const Duration(milliseconds: 500));
  return popped;
}

Future<void> read(
  WidgetTester tester,
  FakeSensors sensors, {
  GpsFix fix = user,
  double heading = 0,
}) async {
  sensors.gps.add(fix);
  sensors.compass.add(CompassReading(heading, accuracyDeg: 15));
  await tester.pump();
}

PointShape pointAt(double bearing, [double d = 45]) => PointShape(
  at(
    d * math.sin(bearing * math.pi / 180),
    d * math.cos(bearing * math.pi / 180),
  ),
);

void main() {
  testWidgets('un permiso tardío no inicia lecturas en segundo plano', (
    tester,
  ) async {
    final sensors = _PendingPermission();
    await open(tester, sensors, [building]);
    expect(sensors.requests, 1);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.paused);
    sensors.permission.complete(LocationAccess.granted);
    await tester.pump();
    expect(sensors.gps.hasListener || sensors.compass.hasListener, isFalse);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    await tester.pump();
    expect(sensors.requests, 2);
    expect(sensors.gps.hasListener && sensors.compass.hasListener, isTrue);
  });

  testWidgets('identifica, muestra la procedencia y abre la ficha', (
    tester,
  ) async {
    final sensors = FakeSensors();
    final popped = await open(tester, sensors, [building]);
    expect(find.text('Buscando tu ubicación…'), findsOneWidget);
    await read(tester, sensors);
    expect(find.text('Estás apuntando a'), findsOneWidget);
    expect(find.text('Módulo 236'), findsOneWidget);
    expect(find.text('Edificio · E1 · ≈ 30 m'), findsOneWidget);
    expect(find.text('En la línea de apuntado'), findsOneWidget);
    expect(find.text('Dato importado, sin verificar en campo'), findsOneWidget);
    expect(find.textContaining('norte magnético'), findsOneWidget);
    await tester.tap(find.text('Ver información'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Ver en el mapa'));
    await tester.pumpAndSettle();
    expect(popped.single!.id, 1);
    // Al salir del modo se liberan GPS y brújula
    expect(sensors.gps.hasListener || sensors.compass.hasListener, isFalse);
  });

  testWidgets('varios candidatos se muestran como ambiguos', (tester) async {
    final sensors = FakeSensors();
    await open(tester, sensors, [
      element(1, pointAt(85), name: 'Aula A'),
      element(2, pointAt(95), name: 'Aula B'),
    ]);
    await read(tester, sensors, heading: 90);
    expect(
      find.text('Varios candidatos posibles: elija el correcto'),
      findsOneWidget,
    );
    expect(find.text('Aula A'), findsOneWidget);
    expect(find.text('Aula B'), findsOneWidget);
    expect(find.text('Ver información'), findsNWidgets(2));
  });

  testWidgets('sin elementos en la dirección lo dice', (tester) async {
    final sensors = FakeSensors();
    await open(tester, sensors, [building]);
    await read(tester, sensors, heading: 180);
    expect(
      find.textContaining(
        'No hay infraestructura cartografiada en esa dirección',
      ),
      findsOneWidget,
    );
  });

  testWidgets(
    'GPS impreciso: advierte y no presenta identificación definitiva',
    (tester) async {
      final sensors = FakeSensors();
      await open(tester, sensors, [building]);
      await read(tester, sensors, fix: const GpsFix(lat0, lon0, accuracyM: 45));
      expect(
        find.textContaining('Ubicación imprecisa (±45 m)'),
        findsOneWidget,
      );
      expect(find.text('Posiblemente (sin confirmar)'), findsOneWidget);
      expect(find.text('Estás apuntando a'), findsNothing);
    },
  );

  testWidgets('permiso denegado: explica y permite volver a pedirlo', (
    tester,
  ) async {
    final sensors = FakeSensors(access: LocationAccess.denied);
    await open(tester, sensors, [building]);
    expect(
      find.textContaining('Apuntar necesita tu ubicación'),
      findsOneWidget,
    );
    sensors.access = LocationAccess.granted;
    await tester.tap(find.text('Dar permiso'));
    await tester.pump();
    expect(sensors.requests, 2);
    expect(find.text('Buscando tu ubicación…'), findsOneWidget);
  });

  testWidgets('permiso bloqueado y GPS apagado ofrecen abrir Ajustes', (
    tester,
  ) async {
    final sensors = FakeSensors(access: LocationAccess.blocked);
    await open(tester, sensors, [building]);
    await tester.tap(find.text('Ajustes'));
    expect(sensors.settingsOpened, 1);
    sensors.access = LocationAccess.serviceOff;
    await tester.tap(find.text('Reintentar'));
    await tester.pump();
    expect(find.textContaining('Activá el GPS'), findsOneWidget);
  });

  testWidgets('sin brújula lo informa', (tester) async {
    await open(tester, FakeSensors(hasCompass: false), [building]);
    expect(find.textContaining('no informa su orientación'), findsOneWidget);
  });

  testWidgets('en segundo plano suelta los sensores y al volver los retoma', (
    tester,
  ) async {
    final sensors = FakeSensors();
    await open(tester, sensors, [building]);
    await read(tester, sensors);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.hidden);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.paused);
    await tester.pump();
    expect(sensors.gps.hasListener || sensors.compass.hasListener, isFalse);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.hidden);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    await tester.pump();
    expect(sensors.gps.hasListener && sensors.compass.hasListener, isTrue);
    // La identificación anterior no se reutiliza
    expect(find.text('Módulo 236'), findsNothing);
  });

  testWidgets(
    'la ficha muestra exactamente el elemento apuntado y se cierra sin salir',
    (tester) async {
      final sensors = FakeSensors();
      final popped = await open(tester, sensors, [
        building,
        element(2, box(-10, 80, 10, 90), name: 'Detrás'),
      ]);
      await read(tester, sensors);
      await tester.tap(find.text('Ver información').first);
      await tester.pumpAndSettle();
      final panel = tester.widget<InfoPanel>(find.byType(InfoPanel));
      expect(panel.item, isA<SpatialElement>());
      expect((panel.item as SpatialElement).id, 1);
      expect((panel.item as SpatialElement).code, 'E1');
      // Cerrar vuelve al apuntado, que sigue activo
      await tester.tap(find.byTooltip('Cerrar'));
      await tester.pumpAndSettle();
      expect(find.byType(InfoPanel), findsNothing);
      expect(find.text('Estás apuntando a'), findsOneWidget);
      expect(popped, isEmpty);
      expect(sensors.gps.hasListener && sensors.compass.hasListener, isTrue);
    },
  );

  testWidgets(
    'si el elemento ya no existe en el catálogo no abre una ficha vieja',
    (tester) async {
      final sensors = FakeSensors();
      var elements = [building];
      await open(
        tester,
        sensors,
        elements,
        catalog: () => CampusCatalog(elements: elements),
      );
      await read(tester, sensors);
      // El catálogo cambia sin avisar a la pantalla (carrera con la recarga)
      elements = [];
      await tester.tap(find.text('Ver información'));
      await tester.pumpAndSettle();
      expect(find.byType(InfoPanel), findsNothing);
      expect(
        find.text('El elemento ya no existe en el catálogo actualizado.'),
        findsOneWidget,
      );
    },
  );

  testWidgets(
    'una recarga que quita el elemento actualiza la pantalla sin red',
    (tester) async {
      final sensors = FakeSensors();
      final changes = ChangeNotifier();
      var elements = [building];
      await open(
        tester,
        sensors,
        elements,
        catalog: () => CampusCatalog(elements: elements),
        changes: changes,
      );
      await read(tester, sensors);
      expect(find.text('Módulo 236'), findsOneWidget);
      elements = [];
      // ignore: invalid_use_of_protected_member
      changes.notifyListeners();
      await tester.pump();
      expect(find.text('Módulo 236'), findsNothing);
      expect(
        find.textContaining('No hay infraestructura cartografiada'),
        findsOneWidget,
      );
    },
  );

  testWidgets('sin campus activo pide elegir uno y vuelve al mapa', (
    tester,
  ) async {
    final sensors = FakeSensors();
    final popped = await open(tester, sensors, [building], zone: () => null);
    expect(find.textContaining('Seleccione un campus'), findsOneWidget);
    expect(sensors.requests, 0);
    await tester.tap(find.text('Ver mapa'));
    await tester.pumpAndSettle();
    expect(popped, [null]);
  });

  testWidgets(
    'fuera del alcance útil explica la distancia y no muestra candidatos',
    (tester) async {
      final sensors = FakeSensors();
      await open(tester, sensors, [
        building,
      ], zone: () => testZone(centerEast: 1000, halfSideM: 100));
      await read(tester, sensors);
      expect(
        find.textContaining(
          'Estás fuera del rango útil del campus seleccionado (a 90',
        ),
        findsOneWidget,
      );
      expect(find.textContaining('Acércate a menos de 150 m'), findsOneWidget);
      expect(find.text('Ver mapa'), findsOneWidget);
      expect(find.text('Reintentar'), findsOneWidget);
      expect(find.text('Módulo 236'), findsNothing);
    },
  );

  testWidgets('junto al campus muestra el aviso y sigue identificando', (
    tester,
  ) async {
    final sensors = FakeSensors();
    await open(tester, sensors, [
      building,
    ], zone: () => testZone(centerEast: 220, halfSideM: 100));
    await read(tester, sensors);
    expect(find.textContaining('Estás junto al campus (a 12'), findsOneWidget);
    expect(find.text('Módulo 236'), findsOneWidget);
  });

  testWidgets('un elemento sin nombre propio se muestra con rótulo neutro', (
    tester,
  ) async {
    final sensors = FakeSensors();
    await open(tester, sensors, [
      element(5, box(-10, 30, 10, 40), name: 'way/9988'),
    ]);
    await read(tester, sensors);
    expect(find.text('Edificio sin nombre · E5'), findsOneWidget);
    expect(find.textContaining('way/'), findsNothing);
  });

  testWidgets(
    'salir del apuntado con la ficha abierta no deja sensores activos',
    (tester) async {
      final sensors = FakeSensors();
      await open(tester, sensors, [building]);
      await read(tester, sensors);
      await tester.tap(find.text('Ver información'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Ver en el mapa'));
      await tester.pumpAndSettle();
      expect(sensors.gps.hasListener || sensors.compass.hasListener, isFalse);
      expect(tester.takeException(), isNull);
    },
  );
}
