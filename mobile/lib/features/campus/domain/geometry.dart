import 'package:latlong2/latlong.dart';

/// Geometría GeoJSON ya convertida a LatLng. GeoJSON usa [lon, lat].
sealed class Shape {
  const Shape();

  /// Todos los vértices, para encuadrar la vista.
  List<LatLng> get points;

  /// Convierte el miembro 'geometry' de un Feature; null si no hay ubicación.
  static Shape? fromGeoJson(Object? json) {
    if (json == null) return null;
    final geometry = json as Map<String, dynamic>;
    final coords = geometry['coordinates'] as List;
    switch (geometry['type']) {
      case 'Point':
        return PointShape(_latLng(coords));
      case 'LineString':
        return LineShape(_line(coords));
      case 'Polygon':
        return PolygonShape([_rings(coords)]);
      case 'MultiPolygon':
        return PolygonShape([for (final p in coords) _rings(p as List)]);
      default:
        throw FormatException(
          'Tipo de geometría no soportado: ${geometry['type']}',
        );
    }
  }
}

class PointShape extends Shape {
  final LatLng point;
  const PointShape(this.point);

  @override
  List<LatLng> get points => [point];
}

class LineShape extends Shape {
  final List<LatLng> line;
  const LineShape(this.line);

  @override
  List<LatLng> get points => line;
}

/// Uno o más polígonos; cada uno es [anillo exterior, ...huecos].
class PolygonShape extends Shape {
  final List<List<List<LatLng>>> polygons;
  const PolygonShape(this.polygons);

  @override
  List<LatLng> get points => [for (final p in polygons) ...p.first];
}

LatLng _latLng(List c) =>
    LatLng((c[1] as num).toDouble(), (c[0] as num).toDouble());

List<LatLng> _line(List coords) => [for (final c in coords) _latLng(c as List)];

List<List<LatLng>> _rings(List rings) => [
  for (final r in rings) _line(r as List),
];
