import 'dart:math' as math;

import 'package:latlong2/latlong.dart';

import '../../campus/domain/geometry.dart';
import '../../campus/domain/models.dart';
import '../../campus/domain/zone_proximity.dart';
import 'pointing.dart';
import 'sensor_readings.dart';

/// Umbrales experimentales: deben ajustarse con pruebas en un teléfono real.
class PointingThresholds {
  /// Alcance máximo de búsqueda; es el mismo valor que define estar «junto» al campus.
  final double maxDistanceM;

  /// Desvío angular admitido entre la orientación y el borde del elemento.
  final double toleranceDeg;

  /// Radio físico supuesto para elementos cartografiados como punto.
  final double pointRadiusM;

  /// Otro candidato a menos de este desvío extra que el principal vuelve ambigua la lectura.
  final double ambiguityMarginDeg;

  /// Por encima de esta precisión GPS no se muestra una identificación definitiva.
  final double maxGpsAccuracyM;

  /// Error de brújula informado por encima del cual la orientación se considera no confiable.
  final double maxHeadingAccuracyDeg;

  /// Oscilación de la brújula por encima de la cual la orientación se considera inestable.
  final double maxHeadingSpreadDeg;

  /// El candidato anterior se conserva mientras siga a menos de este desvío (evita saltos).
  final double hysteresisDeg;

  /// Candidatos alternativos que se informan además del principal.
  final int maxAlternatives;

  const PointingThresholds({
    this.maxDistanceM = zoneNearThresholdM,
    this.toleranceDeg = 12,
    this.pointRadiusM = 3,
    this.ambiguityMarginDeg = 5,
    this.maxGpsAccuracyM = 20,
    this.maxHeadingAccuracyDeg = 30,
    this.maxHeadingSpreadDeg = 10,
    this.hysteresisDeg = 4,
    this.maxAlternatives = 3,
  });
}

class PointingCandidate {
  final SpatialElement element;

  /// Distancia al primer borde que cruza la orientación, o al borde más cercano si no lo cruza.
  final double distanceM;

  /// Desvío angular con signo hasta el elemento (negativo = a la izquierda); 0 si la orientación lo cruza.
  final double relativeDeg;

  const PointingCandidate(this.element, this.distanceM, this.relativeDeg);

  double get offsetDeg => relativeDeg.abs();
  bool get direct => relativeDeg == 0;
}

enum PointingOutcome { invalidHeading, none, single, ambiguous }

class PointingResult {
  final PointingOutcome outcome;

  /// Principal primero; luego alternativas ordenadas.
  final List<PointingCandidate> candidates;

  /// Polígonos que contienen al usuario y puntos a menos de su radio físico (no se apuntan).
  final List<SpatialElement> inside;
  final bool locationImprecise;
  final bool headingUnstable;

  const PointingResult({
    required this.outcome,
    this.candidates = const [],
    this.inside = const [],
    this.locationImprecise = false,
    this.headingUnstable = false,
  });

  PointingCandidate? get primary => candidates.firstOrNull;

  /// Solo una lectura con un candidato y sensores confiables se presenta como identificación.
  bool get definitive =>
      outcome == PointingOutcome.single &&
      !locationImprecise &&
      !headingUnstable;
}

/// Coordenadas locales en metros alrededor del usuario (x = este, y = norte).
typedef _Xy = ({double x, double y});

class _Target {
  final SpatialElement element;
  final _Xy? point;

  /// Anillos de cada polígono: [exterior, ...huecos].
  final List<List<List<_Xy>>> polygons;
  const _Target(this.element, {this.point, this.polygons = const []});
}

const _earthRadiusM = 6371008.8;

/// Elementos cercanos ya proyectados para una posición. Se reconstruye al cambiar el GPS;
/// cada lectura de brújula solo evalúa ángulos, sin red ni reproyección.
class PointingScene {
  final GpsFix origin;
  final PointingThresholds thresholds;
  final List<_Target> _targets;
  final List<SpatialElement> inside;

  PointingScene._(this.origin, this.thresholds, this._targets, this.inside);

  int get targetCount => _targets.length;

  factory PointingScene.build(
    GpsFix origin,
    Iterable<SpatialElement> elements, {
    PointingThresholds thresholds = const PointingThresholds(),
  }) {
    final kx =
        math.cos(origin.lat * math.pi / 180) * _earthRadiusM * math.pi / 180;
    const ky = _earthRadiusM * math.pi / 180;
    _Xy local(LatLng p) =>
        (x: (p.longitude - origin.lon) * kx, y: (p.latitude - origin.lat) * ky);

    final targets = <_Target>[];
    final inside = <SpatialElement>[];
    for (final e in elements) {
      switch (e.shape) {
        case PointShape(:final point):
          final p = local(point);
          final d = _length(p);
          // Parado sobre el punto no hay dirección hacia él: se informa como «junto a»
          if (d <= thresholds.pointRadiusM) {
            inside.add(e);
          } else if (d <= thresholds.maxDistanceM) {
            targets.add(_Target(e, point: p));
          }
        case PolygonShape(:final polygons):
          final rings = [
            for (final polygon in polygons)
              [
                for (final ring in polygon) [for (final v in ring) local(v)],
              ],
          ];
          if (rings.any(_containsOrigin)) {
            inside.add(e);
          } else if (_nearest(rings) <= thresholds.maxDistanceM) {
            targets.add(_Target(e, polygons: rings));
          }
        // Senderos y elementos sin levantar no se apuntan
        case LineShape() || null:
          break;
      }
    }
    return PointingScene._(origin, thresholds, targets, inside);
  }

  /// Candidatos en la dirección [headingDeg]. [previousId] es el principal de la lectura anterior.
  PointingResult evaluate(
    double headingDeg, {
    double? headingAccuracyDeg,
    double headingSpreadDeg = 0,
    int? previousId,
  }) {
    final t = thresholds;
    final accuracy = origin.accuracyM;
    final imprecise = accuracy == null || accuracy > t.maxGpsAccuracyM;
    final unstable =
        headingSpreadDeg > t.maxHeadingSpreadDeg ||
        (headingAccuracyDeg != null &&
            headingAccuracyDeg > t.maxHeadingAccuracyDeg);
    if (!headingDeg.isFinite) {
      return PointingResult(
        outcome: PointingOutcome.invalidHeading,
        inside: inside,
        locationImprecise: imprecise,
        headingUnstable: unstable,
      );
    }
    final heading = normalizeDeg(headingDeg);
    final gpsM = accuracy ?? 0;
    final accepted = <PointingCandidate>[];
    for (final target in _targets) {
      final c = _measure(target, heading);
      if (c == null || c.distanceM > t.maxDistanceM) continue;
      // La incertidumbre del GPS ensancha el cono, más cuanto más cerca está el elemento
      final gpsDeg = math.atan2(gpsM, math.max(c.distanceM, 1)) * 180 / math.pi;
      if (c.offsetDeg <= t.toleranceDeg + gpsDeg) accepted.add(c);
    }
    // Lo que la orientación cruza va primero y por cercanía (tapa lo que está detrás)
    accepted.sort(
      (a, b) => a.direct != b.direct
          ? (a.direct ? -1 : 1)
          : a.direct
          ? a.distanceM.compareTo(b.distanceM)
          : a.offsetDeg.compareTo(b.offsetDeg),
    );
    if (previousId != null) {
      final i = accepted.indexWhere(
        (c) => c.element.id == previousId && c.offsetDeg <= t.hysteresisDeg,
      );
      if (i > 0) accepted.insert(0, accepted.removeAt(i));
    }
    if (accepted.isEmpty) {
      return PointingResult(
        outcome: PointingOutcome.none,
        inside: inside,
        locationImprecise: imprecise,
        headingUnstable: unstable,
      );
    }
    final primary = accepted.first;
    final ambiguous = accepted
        .skip(1)
        .any(
          (c) =>
              c.offsetDeg <= primary.offsetDeg + t.ambiguityMarginDeg &&
              // Lo que queda detrás de un elemento cruzado está tapado
              !(primary.direct && c.distanceM > primary.distanceM + gpsM),
        );
    return PointingResult(
      outcome: ambiguous ? PointingOutcome.ambiguous : PointingOutcome.single,
      candidates: accepted.take(1 + t.maxAlternatives).toList(),
      inside: inside,
      locationImprecise: imprecise,
      headingUnstable: unstable,
    );
  }

  PointingCandidate? _measure(_Target target, double heading) {
    if (target.point case final p?) {
      final d = _length(p);
      // El punto se trata como un objeto de radio pointRadiusM
      final halfWidth = math.asin(thresholds.pointRadiusM / d) * 180 / math.pi;
      final rel = _signed(_bearing(p), heading);
      final offset = math.max(0.0, rel.abs() - halfWidth);
      return PointingCandidate(target.element, d, offset * rel.sign);
    }
    final dir = (
      x: math.sin(heading * math.pi / 180),
      y: math.cos(heading * math.pi / 180),
    );
    double? hit;
    var bestRel = double.infinity;
    for (final polygon in target.polygons) {
      for (final ring in polygon) {
        for (var i = 0; i + 1 < ring.length; i++) {
          final t = _rayHit(dir, ring[i], ring[i + 1]);
          if (t != null && (hit == null || t < hit)) hit = t;
          final rel = _signed(_bearing(ring[i]), heading);
          if (rel.abs() < bestRel.abs()) bestRel = rel;
        }
      }
    }
    if (hit != null) return PointingCandidate(target.element, hit, 0);
    // Si la orientación no cruza el polígono, su borde angular más cercano es un vértice
    return bestRel.isFinite
        ? PointingCandidate(target.element, _nearest(target.polygons), bestRel)
        : null;
  }
}

double _length(_Xy p) => math.sqrt(p.x * p.x + p.y * p.y);

double _bearing(_Xy p) => normalizeDeg(math.atan2(p.x, p.y) * 180 / math.pi);

/// Desvío con signo de [bearing] respecto de [heading], en (-180, 180]; positivo = a la derecha.
double _signed(double bearing, double heading) {
  final d = angleDiff(bearing, heading);
  return normalizeDeg(bearing - heading) <= 180 ? d : -d;
}

double _cross(_Xy a, _Xy b) => a.x * b.y - a.y * b.x;

/// Distancia a lo largo de la orientación hasta el segmento a-b; null si no lo cruza.
double? _rayHit(_Xy dir, _Xy a, _Xy b) {
  final e = (x: b.x - a.x, y: b.y - a.y);
  final denom = _cross(dir, e);
  if (denom.abs() < 1e-12) return null;
  final t = _cross(a, e) / denom;
  final s = _cross(a, dir) / denom;
  return t > 0 && s >= 0 && s <= 1 ? t : null;
}

/// Regla par-impar sobre todos los anillos (los huecos restan).
bool _containsOrigin(List<List<_Xy>> polygon) {
  var inside = false;
  for (final ring in polygon) {
    for (var i = 0; i + 1 < ring.length; i++) {
      final a = ring[i], b = ring[i + 1];
      if ((a.y > 0) != (b.y > 0) && a.x - a.y * (b.x - a.x) / (b.y - a.y) > 0) {
        inside = !inside;
      }
    }
  }
  return inside;
}

/// Distancia del usuario al borde más cercano.
double _nearest(List<List<List<_Xy>>> polygons) {
  var best = double.infinity;
  for (final polygon in polygons) {
    for (final ring in polygon) {
      for (var i = 0; i + 1 < ring.length; i++) {
        best = math.min(best, _segmentDistance(ring[i], ring[i + 1]));
      }
    }
  }
  return best;
}

double _segmentDistance(_Xy a, _Xy b) {
  final e = (x: b.x - a.x, y: b.y - a.y);
  final len2 = e.x * e.x + e.y * e.y;
  final s = len2 == 0 ? 0.0 : (-(a.x * e.x + a.y * e.y) / len2).clamp(0.0, 1.0);
  return _length((x: a.x + s * e.x, y: a.y + s * e.y));
}
