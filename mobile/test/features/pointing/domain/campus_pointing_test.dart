import 'dart:math' as math;

import 'package:apunta_descubre/features/campus/domain/geometry.dart';
import 'package:apunta_descubre/features/campus/domain/labels.dart';
import 'package:apunta_descubre/features/campus/domain/models.dart';
import 'package:apunta_descubre/features/pointing/domain/campus_pointing.dart';
import 'package:apunta_descubre/features/pointing/domain/pointing.dart';
import 'package:apunta_descubre/features/pointing/domain/sensor_readings.dart';
import 'package:flutter_test/flutter_test.dart';

import '../fixtures.dart';

PointingResult look(
  List<SpatialElement> elements,
  double heading, {
  GpsFix fix = user,
  PointingThresholds thresholds = const PointingThresholds(),
  double? headingAccuracyDeg,
  double spread = 0,
  int? previousId,
}) => PointingScene.build(fix, elements, thresholds: thresholds).evaluate(
  heading,
  headingAccuracyDeg: headingAccuracyDeg,
  headingSpreadDeg: spread,
  previousId: previousId,
);

void main() {
  group('lecturas de brújula', () {
    test('la oscilación cruza 359° → 0° sin parecer de 180°', () {
      expect(headingSpread([358, 359, 0, 1, 2]), closeTo(2, 0.01));
      expect(headingSpread([350, 10]), closeTo(10, 0.01));
      expect(headingSpread([90]), 0);
    });

    test('sin declinación el rumbo queda magnético; con ella, geográfico', () {
      final magnetic = referencedHeading(355, null);
      expect(magnetic.reference, HeadingReference.magnetic);
      expect(magnetic.heading, 355);
      final geographic = referencedHeading(355, 10);
      expect(geographic.reference, HeadingReference.geographic);
      expect(geographic.heading, closeTo(5, 1e-9));
      expect(referencedHeading(5, -10).heading, closeTo(355, 1e-9));
    });
  });

  group('selección geográfica', () {
    test('el rumbo local coincide con bearingBetween', () {
      final p = at(70, 70);
      final r = look(
        [element(1, PointShape(p))],
        0,
        thresholds: const PointingThresholds(toleranceDeg: 180),
      );
      final expected = bearingBetween(lat0, lon0, p.latitude, p.longitude);
      // relativeDeg ya descuenta el radio del punto; se suma para comparar el centro
      final halfWidth = math.asin(3 / r.primary!.distanceM) * 180 / math.pi;
      expect(r.primary!.relativeDeg + halfWidth, closeTo(expected, 0.2));
      expect(r.primary!.distanceM, closeTo(99, 1));
    });

    test(
      'un punto al norte se acepta también con rumbo 350° (cruce de 0°)',
      () {
        final north = [element(1, PointShape(at(0, 50)))];
        expect(look(north, 0).primary!.direct, isTrue);
        final r = look(north, 350);
        expect(r.outcome, PointingOutcome.single);
        expect(r.primary!.relativeDeg, greaterThan(0)); // queda a la derecha
        expect(look(north, 30).outcome, PointingOutcome.none);
      },
    );

    test('lo que supera la distancia máxima no entra en la escena', () {
      final scene = PointingScene.build(user, [
        element(1, PointShape(at(0, 200))),
        element(2, box(-10, 140, 10, 160)),
      ]);
      expect(scene.targetCount, 1); // el polígono, cuyo borde está a 140 m
    });

    test(
      'un edificio ancho se identifica por su contorno, no por el centroide',
      () {
        // Centroide a 90°; la esquina sudoeste a ~127°
        final building = [element(1, box(40, -30, 60, 30))];
        final r = look(building, 120);
        expect(r.primary!.direct, isTrue);
        expect(
          r.primary!.distanceM,
          closeTo(40 / math.cos(30 * math.pi / 180), 1),
        );
        expect(
          look(building, 140).outcome,
          PointingOutcome.single,
        ); // borde a 13°
        expect(look(building, 160).outcome, PointingOutcome.none);
      },
    );

    test('dentro de un polígono no se lo apunta, se informa aparte', () {
      final r = look([
        element(1, box(-20, -20, 20, 20), name: 'Biblioteca'),
        element(2, box(40, -10, 60, 10)),
      ], 90);
      expect(r.inside.map((e) => e.id), [1]);
      expect(r.primary!.element.id, 2);
    });

    test(
      'parado sobre un punto (por ejemplo, una entrada) no lo apunta en todas direcciones',
      () {
        final r = look([
          element(1, PointShape(at(1, 1)), name: 'Entrada'),
          element(2, box(-10, 30, 10, 40)),
        ], 0);
        expect(r.inside.map((e) => e.id), [1]);
        expect(r.primary!.element.id, 2);
        expect(r.candidates, hasLength(1));
      },
    );

    test('el edificio más cercano tapa al que está detrás: no es ambiguo', () {
      final r = look([
        element(2, box(60, -10, 70, 10)),
        element(1, box(20, -10, 30, 10)),
      ], 90);
      expect(r.outcome, PointingOutcome.single);
      expect(r.candidates.map((c) => c.element.id), [1, 2]);
      expect(r.definitive, isTrue);
    });

    test('dos elementos a la par en la dirección son ambiguos', () {
      final r = look([
        element(
          1,
          PointShape(
            at(
              45 * math.sin(85 * math.pi / 180),
              45 * math.cos(85 * math.pi / 180),
            ),
          ),
        ),
        element(
          2,
          PointShape(
            at(
              45 * math.sin(95 * math.pi / 180),
              45 * math.cos(95 * math.pi / 180),
            ),
          ),
        ),
      ], 90);
      expect(r.outcome, PointingOutcome.ambiguous);
      expect(r.candidates, hasLength(2));
      expect(r.definitive, isFalse);
    });

    test('el principal anterior se conserva ante una oscilación leve', () {
      PointShape point(double bearing) => PointShape(
        at(
          50 * math.sin(bearing * math.pi / 180),
          50 * math.cos(bearing * math.pi / 180),
        ),
      );
      final elements = [element(1, point(80)), element(2, point(95))];
      const t = PointingThresholds(hysteresisDeg: 5, ambiguityMarginDeg: 0);
      expect(look(elements, 88, thresholds: t).primary!.element.id, 2);
      expect(
        look(elements, 88, thresholds: t, previousId: 1).primary!.element.id,
        1,
      );
      // Fuera de la histéresis gana el nuevo
      expect(
        look(elements, 92, thresholds: t, previousId: 1).primary!.element.id,
        2,
      );
    });

    test('senderos y elementos sin ubicación no son candidatos', () {
      final scene = PointingScene.build(user, [
        element(1, null),
        element(2, LineShape([at(0, 10), at(0, 30)])),
      ]);
      expect(scene.targetCount, 0);
    });

    test(
      'un edificio sin nombre aparece con su etiqueta neutra y como provisional',
      () {
        final r = look([
          element(
            1,
            box(-10, 30, 10, 40),
            name: 'Edificio sin nombre en OSM (way/1)',
          ),
        ], 0);
        expect(r.primary!.element.name, 'Edificio sin nombre en OSM (way/1)');
        expect(r.primary!.element.provenance.verified, isFalse);
      },
    );
  });

  group('incertidumbre', () {
    final building = [element(1, box(-10, 30, 10, 40))];

    test('GPS impreciso o sin precisión no da identificación definitiva', () {
      final far = look(
        building,
        0,
        fix: const GpsFix(lat0, lon0, accuracyM: 40),
      );
      expect(far.outcome, PointingOutcome.single);
      expect(far.locationImprecise, isTrue);
      expect(far.definitive, isFalse);
      expect(
        look(building, 0, fix: const GpsFix(lat0, lon0)).locationImprecise,
        isTrue,
      );
    });

    test('la imprecisión del GPS ensancha el cono', () {
      final point = [element(1, PointShape(at(0, 50)))];
      expect(look(point, 25).outcome, PointingOutcome.none);
      expect(
        look(point, 25, fix: const GpsFix(lat0, lon0, accuracyM: 15)).outcome,
        PointingOutcome.single,
      );
    });

    test('orientación inválida no devuelve candidatos', () {
      final r = look(building, double.nan);
      expect(r.outcome, PointingOutcome.invalidHeading);
      expect(r.candidates, isEmpty);
    });

    test(
      'brújula oscilante o poco precisa marca la orientación como inestable',
      () {
        expect(look(building, 0, spread: 15).headingUnstable, isTrue);
        expect(
          look(building, 0, headingAccuracyDeg: 45).headingUnstable,
          isTrue,
        );
        expect(look(building, 0, headingAccuracyDeg: 15).definitive, isTrue);
      },
    );
  });

  // Referencias calculadas a mano en metros (este, norte); no usan los ayudantes del motor.
  group('referencias independientes', () {
    final north = [element(1, box(-10, 50, 10, 60), name: 'Norte')];

    test('0° y 360° son la misma orientación hacia el norte', () {
      for (final heading in [0.0, 360.0]) {
        final r = look(north, heading);
        expect(r.primary!.element.id, 1);
        expect(r.primary!.direct, isTrue);
        // El borde sur del edificio está a 50 m
        expect(r.primary!.distanceM, closeTo(50, 0.1));
      }
    });

    test('359° y 1° cruzan el norte y apuntan al mismo edificio', () {
      // A 50 m el edificio abarca ±atan(10/50) = ±11,3°
      for (final heading in [359.0, 1.0]) {
        final r = look(north, heading);
        expect(r.outcome, PointingOutcome.single);
        expect(r.primary!.element.id, 1);
        expect(r.primary!.direct, isTrue);
      }
    });

    test('un objetivo a las espaldas (180°) no se identifica', () {
      expect(look(north, 180).outcome, PointingOutcome.none);
      expect(look(north, 180).candidates, isEmpty);
    });

    test('un punto a 100 m al este y 100 m al norte está a 45° y 141,4 m', () {
      final target = [element(1, PointShape(at(100, 100)))];
      final r = look(target, 45);
      expect(r.primary!.direct, isTrue);
      expect(r.primary!.distanceM, closeTo(141.4, 0.5));
      expect(look(target, 90).outcome, PointingOutcome.none);
      // Al suroeste: rumbo 225°
      final behind = [element(1, PointShape(at(-100, -100)))];
      expect(look(behind, 225).primary!.direct, isTrue);
      expect(look(behind, 45).outcome, PointingOutcome.none);
    });

    test('el elemento más allá del alcance útil queda fuera de la escena', () {
      final scene = PointingScene.build(user, [
        element(1, box(-10, 151, 10, 160)),
        element(2, box(-10, 149, 10, 160)),
      ]);
      expect(scene.targetCount, 1);
    });

    test('un acceso a 2 m se informa como «junto a» y no como objetivo', () {
      final r = look([element(1, PointShape(at(2, 0)), name: 'Acceso')], 90);
      expect(r.inside.single.id, 1);
      expect(r.candidates, isEmpty);
    });

    test('un edificio sin nombre propio conserva su identificador neutro', () {
      final r = look([element(7, box(-10, 50, 10, 60), name: 'way/123456')], 0);
      expect(
        displayName(r.primary!.element, 'Edificio'),
        'Edificio sin nombre · E7',
      );
    });

    // Un edificio de 100 m de ancho a 10 m: sus vértices están a ±78,69° (atan(50/10)),
    // aunque su borde sur cubre todo el frente.
    group('edificio ancho visto de cerca', () {
      final wide = [element(1, box(-50, 10, 50, 30))];
      const sharp = GpsFix(lat0, lon0, accuracyM: 1);

      test('con la orientación dentro del frente el rayo cruza el borde', () {
        final r = look(wide, 60, fix: sharp);
        expect(r.primary!.direct, isTrue);
        // Rayo a 60° del norte: llega a y = 10 tras 10/cos(60°) = 20 m
        expect(r.primary!.distanceM, closeTo(20, 0.05));
      });

      test(
        'fuera del frente el desvío es hasta el vértice, sin mejorar con el borde',
        () {
          // Orientación 90°: el vértice (50, 10) está a 78,69° → desvío 11,31°
          final r = look(wide, 90, fix: sharp);
          expect(r.primary!.direct, isFalse);
          expect(r.primary!.offsetDeg, closeTo(11.31, 0.05));
          // El borde más cercano al usuario está a 10 m
          expect(r.primary!.distanceM, closeTo(10, 0.05));
          // Tolerancia 12° + atan(1/10) = 5,7° de incertidumbre del GPS = 17,7°: 100° queda a 21,3°
          expect(look(wide, 100, fix: sharp).outcome, PointingOutcome.none);
          expect(look(wide, 94, fix: sharp).outcome, PointingOutcome.single);
        },
      );
    });
  });
}
