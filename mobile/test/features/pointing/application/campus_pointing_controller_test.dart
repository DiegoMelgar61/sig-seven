import 'package:apunta_descubre/features/pointing/application/campus_pointing_controller.dart';
import 'package:apunta_descubre/features/pointing/data/device_sensors.dart';
import 'package:apunta_descubre/features/pointing/domain/campus_pointing.dart';
import 'package:apunta_descubre/features/pointing/domain/sensor_readings.dart';
import 'package:flutter_test/flutter_test.dart';

import '../fixtures.dart';

const fix = user;

Future<void> flush() => Future<void>.delayed(Duration.zero);

CampusPointingController controller(FakeSensors sensors) =>
    CampusPointingController(
      sensors: sensors,
      elements: [element(1, box(-10, 30, 10, 40), name: 'Módulo 236')],
    );

void main() {
  group('permisos y disponibilidad', () {
    for (final (access, phase) in [
      (LocationAccess.serviceOff, PointingPhase.locationOff),
      (LocationAccess.denied, PointingPhase.permissionDenied),
      (LocationAccess.blocked, PointingPhase.permissionBlocked),
    ]) {
      test('$access → $phase sin abrir sensores', () async {
        final sensors = FakeSensors(access: access);
        final c = controller(sensors);
        await c.start();
        expect(c.phase, phase);
        expect(c.listening, isFalse);
        expect(sensors.gps.hasListener, isFalse);
      });
    }

    test('un fallo al pedir el permiso se trata como denegado', () async {
      final c = CampusPointingController(
        sensors: _ThrowingSensors(),
        elements: const [],
      );
      await c.start();
      expect(c.phase, PointingPhase.permissionDenied);
    });

    test('sin brújula no se activa el GPS', () async {
      final sensors = FakeSensors(hasCompass: false);
      final c = controller(sensors);
      await c.start();
      expect(c.phase, PointingPhase.compassUnavailable);
      expect(sensors.gps.hasListener, isFalse);
    });

    testWidgets(
      'si la brújula no emite en el plazo, se informa y se liberan los sensores',
      (tester) async {
        final sensors = FakeSensors();
        final c = controller(sensors);
        await c.start();
        expect(c.phase, PointingPhase.waitingLocation);
        await tester.pump(headingTimeout + const Duration(milliseconds: 1));
        expect(c.phase, PointingPhase.compassUnavailable);
        expect(sensors.compass.hasListener, isFalse);
        c.dispose();
      },
    );
  });

  group('lecturas', () {
    test('GPS y brújula producen candidatos sin consultar la red', () async {
      final sensors = FakeSensors();
      final c = controller(sensors);
      await c.start();
      sensors.gps.add(fix);
      await flush();
      expect(c.phase, PointingPhase.waitingHeading);
      sensors.compass.add(const CompassReading(2, accuracyDeg: 15));
      await flush();
      expect(c.phase, PointingPhase.active);
      expect(c.result!.primary!.element.name, 'Módulo 236');
      expect(c.result!.definitive, isTrue);
      expect(c.reference, HeadingReference.magnetic);
      sensors.compass.add(const CompassReading(180));
      for (var i = 0; i < 20; i++) {
        sensors.compass.add(const CompassReading(180));
      }
      await flush();
      expect(c.result!.outcome, PointingOutcome.none);
      c.dispose();
    });

    test('una lectura sin rumbo invalida la orientación', () async {
      final sensors = FakeSensors();
      final c = controller(sensors);
      await c.start();
      sensors.gps.add(fix);
      sensors.compass.add(const CompassReading(double.nan));
      await flush();
      expect(c.result!.outcome, PointingOutcome.invalidHeading);
      c.dispose();
    });

    test(
      'con declinación configurada el rumbo se informa geográfico',
      () async {
        final sensors = FakeSensors(declinationDeg: -10);
        final c = controller(sensors);
        await c.start();
        sensors.gps.add(fix);
        sensors.compass.add(const CompassReading(10));
        await flush();
        expect(c.reference, HeadingReference.geographic);
        expect(c.heading, closeTo(0, 1e-9));
        c.dispose();
      },
    );

    test('un error del sensor detiene las suscripciones', () async {
      final sensors = FakeSensors();
      final c = controller(sensors);
      await c.start();
      sensors.gps.addError(Exception('GPS apagado'));
      await flush();
      expect(c.phase, PointingPhase.sensorError);
      expect(sensors.gps.hasListener, isFalse);
      expect(sensors.compass.hasListener, isFalse);
    });
  });

  group('ciclo de vida', () {
    test(
      'stop libera y start vuelve a suscribir sin lecturas viejas',
      () async {
        final sensors = FakeSensors();
        final c = controller(sensors);
        await c.start();
        sensors.gps.add(fix);
        sensors.compass.add(const CompassReading(0));
        await flush();
        expect(c.result, isNotNull);
        await c.stop();
        expect(sensors.gps.hasListener || sensors.compass.hasListener, isFalse);
        await c.start();
        expect(sensors.gps.hasListener && sensors.compass.hasListener, isTrue);
        expect(
          (c.result, c.fix, c.phase),
          (null, null, PointingPhase.waitingLocation),
        );
        c.dispose();
        await flush();
        expect(sensors.gps.hasListener || sensors.compass.hasListener, isFalse);
      },
    );

    test(
      'salir mientras se espera el permiso no deja sensores abiertos',
      () async {
        final sensors = FakeSensors();
        final c = controller(sensors);
        final starting = c.start();
        c.dispose();
        await starting;
        expect(sensors.gps.hasListener, isFalse);
      },
    );

    test('los umbrales se pueden ajustar', () async {
      final sensors = FakeSensors();
      final c = CampusPointingController(
        sensors: sensors,
        elements: [element(1, box(-10, 30, 10, 40))],
        thresholds: const PointingThresholds(maxDistanceM: 20),
      );
      await c.start();
      sensors.gps.add(fix);
      sensors.compass.add(const CompassReading(0));
      await flush();
      expect(c.result!.outcome, PointingOutcome.none);
      c.dispose();
    });
  });
}

class _ThrowingSensors extends FakeSensors {
  @override
  Future<LocationAccess> requestLocation() => throw Exception('sin plugin');
}
