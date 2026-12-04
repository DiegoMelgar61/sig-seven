import 'package:apunta_descubre/features/campus/domain/geometry.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('Point respeta el orden GeoJSON [lon, lat]', () {
    final shape =
        Shape.fromGeoJson({
              'type': 'Point',
              'coordinates': [-63.19, -17.77],
            })
            as PointShape;
    expect(shape.point.latitude, -17.77);
    expect(shape.point.longitude, -63.19);
  });

  test('LineString conserva todos los vértices', () {
    final shape =
        Shape.fromGeoJson({
              'type': 'LineString',
              'coordinates': [
                [-63.1, -17.1],
                [-63.2, -17.2],
                [-63.3, -17.3],
              ],
            })
            as LineShape;
    expect(shape.line.length, 3);
    expect(shape.points.last.longitude, -63.3);
  });

  test('Polygon y MultiPolygon con huecos y varias partes', () {
    final ring = [
      [0, 0],
      [1, 0],
      [1, 1],
      [0, 0],
    ];
    final hole = [
      [0.2, 0.2],
      [0.4, 0.2],
      [0.4, 0.4],
      [0.2, 0.2],
    ];
    final single =
        Shape.fromGeoJson({
              'type': 'Polygon',
              'coordinates': [ring, hole],
            })
            as PolygonShape;
    expect(single.polygons.single.length, 2);
    final multi =
        Shape.fromGeoJson({
              'type': 'MultiPolygon',
              'coordinates': [
                [ring],
                [ring, hole],
              ],
            })
            as PolygonShape;
    expect(multi.polygons.length, 2);
    expect(multi.points.length, 8); // solo anillos exteriores
  });

  test('geometría nula = sin ubicación; tipo desconocido falla', () {
    expect(Shape.fromGeoJson(null), isNull);
    expect(
      () =>
          Shape.fromGeoJson({'type': 'GeometryCollection', 'coordinates': []}),
      throwsFormatException,
    );
  });
}
