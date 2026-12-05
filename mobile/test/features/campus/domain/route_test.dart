import 'package:apunta_descubre/features/campus/domain/route.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:latlong2/latlong.dart';

import '../fixtures.dart';

void main() {
  test('interpreta la ruta GeoJSON en orden [lon, lat] y el ajuste', () {
    final r = RouteResult.fromJson(routeJson());
    expect(r.isFound, isTrue);
    expect(r.line!.first, const LatLng(-17.7765, -63.1926));
    expect(r.line!.length, 3);
    expect(r.distanceM, 318.0);
    expect(r.snappedOrigin, const LatLng(-17.7765, -63.1926));
    expect(r.originSnapM, 11.2);
    expect(r.snappedDestination, isNull);
    expect(r.pathIds, [46, 9, 10]);
    expect(r.warnings, hasLength(1));
  });

  test('un estado sin ruta no trae línea ni distancia', () {
    final r = RouteResult.fromJson(
      routeJson(status: 'COMPONENTES_DESCONECTADAS'),
    );
    expect(r.isFound, isFalse);
    expect(r.line, isNull);
    expect(r.distanceM, isNull);
    expect(r.message, contains('conectado'));
  });

  test('formatea metros y kilómetros', () {
    expect(formatDistance(379.8), '380 m');
    expect(formatDistance(1250), '1,3 km');
  });
}
