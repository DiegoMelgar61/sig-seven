import 'package:apunta_descubre/features/campus/domain/geometry.dart';
import 'package:apunta_descubre/features/campus/domain/models.dart';
import 'package:apunta_descubre/features/campus/domain/zone_proximity.dart';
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
      elements: () => [element(1, box(-10, 30, 10, 40), name: 'Módulo 236')],
      zone: () => testZone(),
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
        // Un refresco del catálogo no debe tapar el error ni su acción de recuperación
        c.catalogChanged();
        expect(c.phase, phase);
      });
    }

    test(
      'una notificación sin cambio de catálogo ni de campus no rehace la escena',
      () async {
        final sensors = FakeSensors();
        final elements = [element(1, box(-10, 30, 10, 40), name: 'Módulo 236')];
        final zone = testZone();
        final c = CampusPointingController(
          sensors: sensors,
          elements: () => elements,
          zone: () => zone,
        );
        await c.start();
        sensors.gps.add(fix);
        sensors.compass.add(const CompassReading(0, accuracyDeg: 5));
        await flush();
        final before = c.result;
        expect(before, isNotNull);
        c.catalogChanged();
        expect(c.result, same(before));
      },
    );

    test('un fallo al pedir el permiso se trata como denegado', () async {
      final c = CampusPointingController(
        sensors: _ThrowingSensors(),
        elements: () => const [],
        zone: () => testZone(),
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
      'al volver a la app una posición en caché previa a la sesión se marca imprecisa',
      () async {
        final sensors = FakeSensors();
        final c = controller(sensors);
        await c.start();
        // El proveedor reentrega una lectura de hace 1 min (5 m + 84 m de marcha posible)
        sensors.gps.add(
          GpsFix(
            fix.lat,
            fix.lon,
            accuracyM: 5,
            time: DateTime.now().subtract(const Duration(minutes: 1)),
          ),
        );
        sensors.compass.add(const CompassReading(0, accuracyDeg: 5));
        await flush();
        expect(c.fix!.accuracyM, greaterThan(80));
        expect(c.result!.locationImprecise, isTrue);
        // Una lectura nueva de la sesión recupera la identificación
        sensors.gps.add(
          GpsFix(fix.lat, fix.lon, accuracyM: 5, time: DateTime.now()),
        );
        await flush();
        expect(c.fix!.accuracyM, 5);
        expect(c.result!.locationImprecise, isFalse);
        c.dispose();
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
        elements: () => [element(1, box(-10, 30, 10, 40))],
        zone: () => testZone(),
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
  group('campus activo y catálogo vivo', () {
    final north = element(1, box(-10, 50, 10, 60), name: 'Norte');
    final otherCampus = element(
      2,
      box(-10, 50, 10, 60),
      name: 'Otro campus',
      zone: 'XYZ',
    );

    Future<CampusPointingController> active(
      FakeSensors sensors, {
      required List<SpatialElement> Function() elements,
      required Zone? Function() zone,
    }) async {
      final c = CampusPointingController(
        sensors: sensors,
        elements: elements,
        zone: zone,
      );
      await c.start();
      sensors.gps.add(fix);
      sensors.compass.add(const CompassReading(0, accuracyDeg: 15));
      await flush();
      return c;
    }

    test(
      'un elemento que desaparece tras recargar no queda como principal',
      () async {
        final sensors = FakeSensors();
        var current = [north];
        final c = await active(
          sensors,
          elements: () => current,
          zone: () => testZone(),
        );
        expect(c.result!.primary!.element.id, 1);
        current = [];
        c.catalogChanged();
        expect(c.result!.primary, isNull);
        expect(c.result!.outcome, PointingOutcome.none);
        c.dispose();
      },
    );

    test(
      'al cambiar de campus los candidatos del anterior desaparecen',
      () async {
        final sensors = FakeSensors();
        var code = 'MOD';
        final c = await active(
          sensors,
          elements: () => [if (code == 'MOD') north else otherCampus],
          zone: () => testZone(code: code),
        );
        expect(c.result!.primary!.element.zone, 'MOD');
        code = 'XYZ';
        c.catalogChanged();
        expect(c.result!.candidates.map((x) => x.element.zone), ['XYZ']);
        c.dispose();
      },
    );

    test(
      'sin campus activo no se piden permisos ni se abren sensores',
      () async {
        final sensors = FakeSensors();
        final c = CampusPointingController(
          sensors: sensors,
          elements: () => [north],
          zone: () => null,
        );
        await c.start();
        expect(c.phase, PointingPhase.noCampus);
        expect(sensors.requests, 0);
        expect(c.listening, isFalse);
        c.dispose();
      },
    );

    test(
      'al perder el campus se liberan los sensores y al elegir otro se retoman',
      () async {
        final sensors = FakeSensors();
        Zone? current = testZone();
        final c = await active(
          sensors,
          elements: () => [north],
          zone: () => current,
        );
        current = null;
        c.catalogChanged();
        await flush();
        expect(c.phase, PointingPhase.noCampus);
        expect(c.result, isNull);
        expect(sensors.gps.hasListener || sensors.compass.hasListener, isFalse);
        current = testZone();
        c.catalogChanged();
        await flush();
        expect(sensors.gps.hasListener && sensors.compass.hasListener, isTrue);
        expect(c.phase, PointingPhase.waitingLocation);
        c.dispose();
      },
    );

    test(
      'fuera del alcance útil del campus no se evalúan candidatos',
      () async {
        final sensors = FakeSensors();
        // Campus de 200 m de lado con su borde oeste a 900 m del usuario
        final c = await active(
          sensors,
          elements: () => [north],
          zone: () => testZone(centerEast: 1000, halfSideM: 100),
        );
        expect(c.phase, PointingPhase.outOfRange);
        expect(c.zoneStatus!.proximity, ZoneProximity.outside);
        expect(c.zoneStatus!.distanceM, closeTo(900, 2));
        expect(c.result, isNull);
        c.dispose();
      },
    );

    test('junto al campus (a 120 m) se apunta con aviso', () async {
      final sensors = FakeSensors();
      // Borde oeste del campus a 220 - 100 = 120 m
      final c = await active(
        sensors,
        elements: () => [north],
        zone: () => testZone(centerEast: 220, halfSideM: 100),
      );
      expect(c.phase, PointingPhase.active);
      expect(c.zoneStatus!.proximity, ZoneProximity.near);
      expect(c.zoneStatus!.distanceM, closeTo(120, 1));
      expect(c.result!.primary!.element.id, 1);
      c.dispose();
    });

    test(
      'el alcance de apuntado y el de «junto al campus» son el mismo umbral',
      () {
        expect(const PointingThresholds().maxDistanceM, zoneNearThresholdM);
        expect(zoneNearThresholdM, 150);
      },
    );

    test(
      'declinación +10° con brújula en 350° apunta al norte verdadero',
      () async {
        final sensors = FakeSensors(declinationDeg: 10);
        final c = CampusPointingController(
          sensors: sensors,
          elements: () => [north],
          zone: () => testZone(),
        );
        await c.start();
        sensors.gps.add(fix);
        sensors.compass.add(const CompassReading(350, accuracyDeg: 15));
        await flush();
        expect(c.reference, HeadingReference.geographic);
        // 350° + 10° = 360° = norte
        expect(c.heading, anyOf(closeTo(0, 1e-9), closeTo(360, 1e-9)));
        expect(c.result!.primary!.element.id, 1);
        expect(c.result!.primary!.direct, isTrue);
        c.dispose();
      },
    );

    test(
      'el principal anterior se conserva entre lecturas GPS del mismo campus',
      () async {
        final sensors = FakeSensors();
        // Dos objetivos a la par: el principal anterior gana mientras siga a menos de 4° del eje
        final a = element(1, PointShape(at(-3.5, 50)), name: 'A');
        final b = element(2, PointShape(at(3.5, 50)), name: 'B');
        final c = await active(
          sensors,
          elements: () => [a, b],
          zone: () => testZone(),
        );
        final first = c.result!.primary!.element.id;
        sensors.gps.add(const GpsFix(lat0, lon0, accuracyM: 5));
        await flush();
        expect(c.result!.primary!.element.id, first);
        c.dispose();
      },
    );
  });

  group('ciclo de vida (suscripciones)', () {
    test(
      'segundo plano y regreso dejan exactamente una suscripción por sensor',
      () async {
        final sensors = _CountingSensors();
        final c = controller(sensors);
        await c.start();
        expect((sensors.activeGps, sensors.activeCompass), (1, 1));
        await c.stop();
        expect((sensors.activeGps, sensors.activeCompass), (0, 0));
        await c.start();
        expect((sensors.activeGps, sensors.activeCompass), (1, 1));
        // Un reinicio sin parada previa tampoco duplica
        await c.start();
        expect((sensors.activeGps, sensors.activeCompass), (1, 1));
        expect(sensors.gpsListens, 3);
        c.dispose();
        await flush();
        expect((sensors.activeGps, sensors.activeCompass), (0, 0));
      },
    );

    test('tras dispose las lecturas tardías no notifican ni lanzan', () async {
      final sensors = FakeSensors();
      final c = controller(sensors);
      var notified = 0;
      await c.start();
      c.addListener(() => notified++);
      c.dispose();
      await flush();
      sensors.gps.add(fix);
      sensors.compass.add(const CompassReading(0));
      await flush();
      expect(notified, 0);
    });
  });
}

/// Cuenta suscripciones activas para comprobar que nunca hay duplicadas.
class _CountingSensors extends FakeSensors {
  int activeGps = 0, activeCompass = 0, gpsListens = 0;

  @override
  Stream<GpsFix> positions() => Stream.multi((out) {
    gpsListens++;
    activeGps++;
    final sub = gps.stream.listen(out.add);
    out.onCancel = () {
      activeGps--;
      return sub.cancel();
    };
  });

  @override
  Stream<CompassReading>? headings() => Stream.multi((out) {
    activeCompass++;
    final sub = compass.stream.listen(out.add);
    out.onCancel = () {
      activeCompass--;
      return sub.cancel();
    };
  });
}

class _ThrowingSensors extends FakeSensors {
  @override
  Future<LocationAccess> requestLocation() => throw Exception('sin plugin');
}
