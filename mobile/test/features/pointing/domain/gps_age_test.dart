import 'package:apunta_descubre/features/pointing/domain/campus_pointing.dart';
import 'package:apunta_descubre/features/pointing/domain/sensor_readings.dart';
import 'package:flutter_test/flutter_test.dart';

// Referencias a mano: 1,4 m/s de marcha; 10 s previos a la sesión suman 14 m de incertidumbre.
void main() {
  final start = DateTime.utc(2026, 12, 4, 12);

  test('una lectura de la propia sesión conserva su precisión', () {
    final fix = GpsFix(-17.77, -63.19, accuracyM: 5, time: start);
    expect(agedFix(fix, start).accuracyM, 5);
    final later = GpsFix(
      -17.77,
      -63.19,
      accuracyM: 5,
      time: start.add(const Duration(minutes: 3)),
    );
    // Quieto no hay lecturas nuevas (filtro de 1 m): la última sigue siendo válida
    expect(agedFix(later, start).accuracyM, 5);
  });

  test(
    'una lectura en caché anterior a la sesión pierde precisión según la marcha',
    () {
      final cached = GpsFix(
        -17.77,
        -63.19,
        accuracyM: 5,
        time: start.subtract(const Duration(seconds: 10)),
      );
      final aged = agedFix(cached, start);
      expect(aged.accuracyM, closeTo(19, 1e-9));
      expect(aged.lat, cached.lat);
      expect(aged.lon, cached.lon);
    },
  );

  test(
    'con el umbral vigente de 20 m una caché de 11 s ya se trata como imprecisa',
    () {
      const limit = PointingThresholds();
      final cached = GpsFix(
        -17.77,
        -63.19,
        accuracyM: 5,
        time: start.subtract(const Duration(seconds: 11)),
      );
      expect(agedFix(cached, start).accuracyM! > limit.maxGpsAccuracyM, isTrue);
    },
  );

  test('sin marca temporal o sin precisión no se inventa nada', () {
    const noTime = GpsFix(-17.77, -63.19, accuracyM: 5);
    expect(agedFix(noTime, start).accuracyM, 5);
    final noAccuracy = GpsFix(
      -17.77,
      -63.19,
      time: start.subtract(const Duration(minutes: 5)),
    );
    expect(agedFix(noAccuracy, start).accuracyM, isNull);
  });
}
