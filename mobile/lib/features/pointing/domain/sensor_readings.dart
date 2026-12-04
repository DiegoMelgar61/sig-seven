import 'dart:math' as math;

import 'pointing.dart';

/// Norte de referencia del rumbo: la brújula de Android mide respecto del norte magnético.
enum HeadingReference { magnetic, geographic }

/// Posición del dispositivo; la precisión es la que reporta el GPS, en metros (null si no la informa).
class GpsFix {
  final double lat;
  final double lon;
  final double? accuracyM;
  const GpsFix(this.lat, this.lon, {this.accuracyM});
}

/// Lectura de la brújula: rumbo 0-360° (0 = norte, horario) y error estimado en grados.
class CompassReading {
  final double headingDeg;

  /// Null si el sensor no la informa o la marca como no confiable.
  final double? accuracyDeg;
  const CompassReading(this.headingDeg, {this.accuracyDeg});

  bool get valid => headingDeg.isFinite;
}

double normalizeDeg(double deg) => (deg % 360 + 360) % 360;

/// Rumbo respecto del norte geográfico si se conoce la declinación (positiva al este);
/// sin ella el rumbo sigue siendo magnético y así se informa.
({double heading, HeadingReference reference}) referencedHeading(
  double magneticDeg,
  double? declinationDeg,
) => declinationDeg == null
    ? (heading: normalizeDeg(magneticDeg), reference: HeadingReference.magnetic)
    : (
        heading: normalizeDeg(magneticDeg + declinationDeg),
        reference: HeadingReference.geographic,
      );

/// Mayor desvío de las lecturas respecto de su media circular: mide cuánto oscila la brújula.
double headingSpread(Iterable<double> headings) {
  if (headings.length < 2) return 0;
  var sin = 0.0, cos = 0.0;
  for (final h in headings) {
    sin += math.sin(h * math.pi / 180);
    cos += math.cos(h * math.pi / 180);
  }
  final mean = normalizeDeg(math.atan2(sin, cos) * 180 / math.pi);
  return headings.map((h) => angleDiff(h, mean)).reduce(math.max);
}
