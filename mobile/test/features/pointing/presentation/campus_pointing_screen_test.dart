import 'dart:async';
import 'dart:math' as math;

import 'package:apunta_descubre/features/campus/domain/geometry.dart';
import 'package:apunta_descubre/features/campus/domain/models.dart';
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
  List<SpatialElement> elements,
) async {
  final popped = <SpatialElement?>[];
  await tester.pumpWidget(
    MaterialApp(
      home: Builder(
        builder: (context) => TextButton(
          onPressed: () async => popped.add(
            await Navigator.of(context).push<SpatialElement>(
              MaterialPageRoute(
                builder: (_) =>
                    CampusPointingScreen(elements: elements, sensors: sensors),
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
    expect(find.text('Edificio · ≈ 30 m'), findsOneWidget);
    expect(find.text('Dato importado, sin verificar en campo'), findsOneWidget);
    expect(find.textContaining('norte magnético'), findsOneWidget);
    await tester.tap(find.text('Ver ficha'));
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
    expect(find.text('Hay varios elementos en esa dirección'), findsOneWidget);
    expect(find.text('Aula A'), findsOneWidget);
    expect(find.text('Aula B'), findsOneWidget);
    expect(find.text('Ver ficha'), findsNWidgets(2));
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
}
