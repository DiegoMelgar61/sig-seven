import 'package:latlong2/latlong.dart';

import 'geometry.dart';

/// Resultado de POST /api/infraestructura/rutas/calcular/ (ver docs/design/UAGRM3_NAVEGACION_INTERNA.md).
class RouteResult {
  static const found = 'RUTA_ENCONTRADA';

  final String status;
  final String message;

  /// Recorrido sobre senderos; null si no hay ruta. Nunca une los puntos en línea recta.
  final List<LatLng>? line;
  final double? distanceM;

  /// Punto usado sobre la red y su distancia al punto pedido (null si quedó fuera de la red).
  final LatLng? snappedOrigin;
  final LatLng? snappedDestination;
  final double? originSnapM;
  final double? destinationSnapM;
  final List<String> warnings;
  final List<int> pathIds;

  const RouteResult({
    required this.status,
    required this.message,
    this.line,
    this.distanceM,
    this.snappedOrigin,
    this.snappedDestination,
    this.originSnapM,
    this.destinationSnapM,
    this.warnings = const [],
    this.pathIds = const [],
  });

  bool get isFound => status == found && line != null;

  factory RouteResult.fromJson(Map<String, dynamic> json) {
    final route = json['route'] as Map<String, dynamic>?;
    final shape = route == null ? null : Shape.fromGeoJson(route['geometry']);
    final origin = _snapped(json['origin']);
    final destination = _snapped(json['destination']);
    return RouteResult(
      status: json['status'] as String,
      message: json['message'] as String? ?? '',
      line: shape is LineShape ? shape.line : null,
      distanceM: (json['distance_m'] as num?)?.toDouble(),
      snappedOrigin: origin?.$1,
      originSnapM: origin?.$2,
      snappedDestination: destination?.$1,
      destinationSnapM: destination?.$2,
      warnings: [for (final w in json['warnings'] as List? ?? const []) '$w'],
      pathIds: [
        for (final id in json['path_ids'] as List? ?? const []) id as int,
      ],
    );
  }

  static (LatLng, double)? _snapped(Object? end) {
    final snapped = (end as Map<String, dynamic>?)?['snapped'] as Map?;
    if (snapped == null) return null;
    return (
      LatLng(
        (snapped['lat'] as num).toDouble(),
        (snapped['lon'] as num).toDouble(),
      ),
      (snapped['snap_distance_m'] as num).toDouble(),
    );
  }
}

/// Distancia legible: metros hasta 1 km, luego kilómetros con un decimal.
String formatDistance(double meters) => meters < 1000
    ? '${meters.round()} m'
    : '${(meters / 1000).toStringAsFixed(1).replaceAll('.', ',')} km';
