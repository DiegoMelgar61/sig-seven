import 'dart:math' as math;

import 'package:latlong2/latlong.dart';

import 'models.dart';

/// Distancia hasta la cual un punto fuera de la zona se considera "junto" a ella.
const zoneNearThresholdM = 150.0;

enum ZoneProximity { inside, near, outside }

const _earthRadiusM = 6371008.8;

typedef _Xy = ({double x, double y});

/// Posición respecto del polígono de la zona y distancia en metros a su borde (0 si está dentro).
({ZoneProximity proximity, double distanceM}) zoneProximity(
  LatLng point,
  Zone zone, {
  double nearM = zoneNearThresholdM,
}) {
  // Proyección local equirectangular alrededor del punto: suficiente a escala de campus
  final kx =
      math.cos(point.latitude * math.pi / 180) * _earthRadiusM * math.pi / 180;
  const ky = _earthRadiusM * math.pi / 180;
  _Xy project(LatLng p) => (
    x: (p.longitude - point.longitude) * kx,
    y: (p.latitude - point.latitude) * ky,
  );

  var best = double.infinity;
  for (final polygon in zone.shape.polygons) {
    final rings = [
      for (final ring in polygon) [for (final p in ring) project(p)],
    ];
    if (_insideEvenOdd(rings)) {
      return (proximity: ZoneProximity.inside, distanceM: 0);
    }
    for (final ring in rings) {
      for (var i = 0; i + 1 < ring.length; i++) {
        best = math.min(best, _distanceToSegment(ring[i], ring[i + 1]));
      }
    }
  }
  return (
    proximity: best <= nearM ? ZoneProximity.near : ZoneProximity.outside,
    distanceM: best,
  );
}

/// Regla par-impar sobre todos los anillos con el punto en el origen: los huecos restan.
bool _insideEvenOdd(List<List<_Xy>> rings) {
  var inside = false;
  for (final ring in rings) {
    for (var i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      final a = ring[i];
      final b = ring[j];
      if ((a.y > 0) != (b.y > 0) &&
          0 < (b.x - a.x) * (0 - a.y) / (b.y - a.y) + a.x) {
        inside = !inside;
      }
    }
  }
  return inside;
}

double _distanceToSegment(_Xy a, _Xy b) {
  final dx = b.x - a.x;
  final dy = b.y - a.y;
  final lengthSq = dx * dx + dy * dy;
  final t = lengthSq == 0
      ? 0.0
      : ((-a.x * dx - a.y * dy) / lengthSq).clamp(0.0, 1.0);
  return math.sqrt(math.pow(a.x + t * dx, 2) + math.pow(a.y + t * dy, 2));
}

/// Aviso no bloqueante sobre la posición del usuario; null si está dentro del campus.
String? zoneProximityNotice(
  ({ZoneProximity proximity, double distanceM}) result,
) => switch (result.proximity) {
  ZoneProximity.inside => null,
  ZoneProximity.near =>
    'Tu ubicación está fuera del campus seleccionado, a unos ${result.distanceM.round()} m del límite.',
  ZoneProximity.outside => 'Tu ubicación está fuera del campus seleccionado.',
};
