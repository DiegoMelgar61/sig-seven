import 'package:apunta_descubre/features/campus/domain/geometry.dart';
import 'package:apunta_descubre/features/campus/domain/models.dart';
import 'package:apunta_descubre/features/campus/domain/zone_proximity.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:latlong2/latlong.dart';

// Referencias escritas a mano: 1° lat ≈ 110 574 m; 1° lon ≈ 111 320·cos(-17.78°) ≈ 105 990 m.
const _lat0 = -17.78;
const _lon0 = -63.19;
const _degPer100mLat = 100 / 110574;
const _degPer100mLon = 100 / 105990;

List<LatLng> _square(double lat, double lon, double dLat, double dLon) => [
  LatLng(lat, lon),
  LatLng(lat, lon + dLon),
  LatLng(lat + dLat, lon + dLon),
  LatLng(lat + dLat, lon),
  LatLng(lat, lon),
];

Zone _zone(List<List<List<LatLng>>> polygons) => Zone(
  id: 1,
  code: 'ZZ',
  name: 'Zona sintética',
  campus: 'SCZ',
  coverageStatus: '',
  shape: PolygonShape(polygons),
  provenance: const Provenance(source: 'test', verificationStatus: 'IMPORTADO'),
);

void main() {
  // Cuadrado de 100 m de lado
  final square = _zone([
    [_square(_lat0, _lon0, _degPer100mLat, _degPer100mLon)],
  ]);

  test('punto dentro del cuadrado de 100 m', () {
    final r = zoneProximity(
      const LatLng(_lat0 + _degPer100mLat / 2, _lon0 + _degPer100mLon / 2),
      square,
    );
    expect(r.proximity, ZoneProximity.inside);
    expect(r.distanceM, 0);
  });

  test('a 50 m del borde es "near" con distancia ≈ 50 m', () {
    final r = zoneProximity(
      const LatLng(
        _lat0 + _degPer100mLat + 50 / 110574,
        _lon0 + _degPer100mLon / 2,
      ),
      square,
    );
    expect(r.proximity, ZoneProximity.near);
    expect(r.distanceM, closeTo(50, 1));
  });

  test('a 500 m del borde es "outside"', () {
    final r = zoneProximity(
      const LatLng(
        _lat0 + _degPer100mLat / 2,
        _lon0 + _degPer100mLon + 500 / 105990,
      ),
      square,
    );
    expect(r.proximity, ZoneProximity.outside);
    expect(r.distanceM, closeTo(500, 3));
  });

  test('el umbral "near" es configurable', () {
    const p = LatLng(
      _lat0 + _degPer100mLat + 50 / 110574,
      _lon0 + _degPer100mLon / 2,
    );
    expect(
      zoneProximity(p, square, nearM: 30).proximity,
      ZoneProximity.outside,
    );
  });

  test('un punto dentro de un hueco no está dentro de la zona', () {
    final outer = _square(_lat0, _lon0, _degPer100mLat, _degPer100mLon);
    final hole = _square(
      _lat0 + _degPer100mLat * .4,
      _lon0 + _degPer100mLon * .4,
      _degPer100mLat * .2,
      _degPer100mLon * .2,
    );
    final zone = _zone([
      [outer, hole],
    ]);
    final inHole = zoneProximity(
      const LatLng(_lat0 + _degPer100mLat / 2, _lon0 + _degPer100mLon / 2),
      zone,
    );
    expect(
      inHole.proximity,
      ZoneProximity.near,
    ); // el hueco mide 20 m: borde a 10 m
    expect(inHole.distanceM, closeTo(10, 1));
    final ring = zoneProximity(
      const LatLng(_lat0 + _degPer100mLat * .1, _lon0 + _degPer100mLon * .1),
      zone,
    );
    expect(ring.proximity, ZoneProximity.inside);
  });

  test('multipolígono: dentro de cualquiera de sus partes', () {
    final far = _square(_lat0, _lon0 + 0.01, _degPer100mLat, _degPer100mLon);
    final zone = _zone([
      [_square(_lat0, _lon0, _degPer100mLat, _degPer100mLon)],
      [far],
    ]);
    final r = zoneProximity(
      const LatLng(
        _lat0 + _degPer100mLat / 2,
        _lon0 + 0.01 + _degPer100mLon / 2,
      ),
      zone,
    );
    expect(r.proximity, ZoneProximity.inside);
  });

  test('el aviso distingue cerca, lejos y dentro', () {
    expect(
      zoneProximityNotice((proximity: ZoneProximity.inside, distanceM: 0)),
      isNull,
    );
    expect(
      zoneProximityNotice((proximity: ZoneProximity.near, distanceM: 42.4)),
      'Tu ubicación está fuera del campus seleccionado, a unos 42 m del límite.',
    );
    expect(
      zoneProximityNotice((proximity: ZoneProximity.outside, distanceM: 900)),
      'Tu ubicación está fuera del campus seleccionado.',
    );
  });
}
