import 'dart:math' as math;

import 'pointing.dart';

/// Norte de referencia del rumbo: la brújula de Android mide respecto del norte magnético.
enum HeadingReference { magnetic, geographic }

/// Posición del dispositivo; la precisión es la que reporta el GPS, en metros (null si no la informa).
class GpsFix {
  final double lat;
  final double lon;
  final double? accuracyM;

  /// Momento en que el proveedor tomó la lectura (null si no lo informa).
  final DateTime? time;
  const GpsFix(this.lat, this.lon, {this.accuracyM, this.time});
}

/// Velocidad peatonal de referencia (m/s) para acotar cuánto pudo moverse el usuario.
const walkingSpeedMps = 1.4;

/// Una lectura en caché anterior a [sessionStart] suma la distancia que el usuario pudo caminar desde entonces.
/// Dentro de la sesión no se envejece: con el filtro de 1 m, sin lecturas nuevas el usuario no se movió.
GpsFix agedFix(GpsFix fix, DateTime sessionStart) {
  final time = fix.time, accuracy = fix.accuracyM;
  if (time == null || accuracy == null || !time.isBefore(sessionStart)) {
    return fix;
  }
  final ageS = sessionStart.difference(time).inMilliseconds / 1000;
  return GpsFix(
    fix.lat,
    fix.lon,
    accuracyM: accuracy + walkingSpeedMps * ageS,
    time: time,
  );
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
