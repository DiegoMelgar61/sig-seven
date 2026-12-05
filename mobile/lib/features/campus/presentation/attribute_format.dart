import '../domain/geometry.dart';
import '../domain/models.dart';

String areaLabel(double? m2, {String? status}) {
  if (status == 'INVALID_GEOMETRY') return 'Geometría inválida';
  if (m2 == null) return 'No disponible';
  final squareMetres = '${m2.toStringAsFixed(1)} m²';
  return m2 >= 10000
      ? '${(m2 / 10000).toStringAsFixed(2)} ha ($squareMetres)'
      : squareMetres;
}

String elementGeometryLabel(SpatialElement element) {
  if (element.areaStatus == 'INVALID_GEOMETRY') return 'Geometría inválida';
  return switch (element.geometryType) {
    'Point' => 'Punto',
    'Polygon' => 'Polígono',
    'MultiPolygon' => 'Multipolígono',
    _ => switch (element.shape) {
      PointShape() => 'Punto',
      PolygonShape() => 'Polígono',
      _ => 'Sin geometría',
    },
  };
}

String elementAreaLabel(SpatialElement element) => element.shape is PointShape
    ? 'No aplica'
    : areaLabel(element.areaM2, status: element.areaStatus);
