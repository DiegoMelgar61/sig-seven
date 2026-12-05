import 'dart:io';

import 'package:apunta_descubre/core/api_client.dart';
import 'package:apunta_descubre/features/campus/data/campus_api.dart';
import 'package:apunta_descubre/features/campus/domain/geometry.dart';
import 'package:apunta_descubre/features/campus/domain/zone_proximity.dart';
import 'package:apunta_descubre/features/pointing/domain/campus_pointing.dart';
import 'package:apunta_descubre/features/pointing/domain/sensor_readings.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/io_client.dart';
import 'package:latlong2/latlong.dart';

const _devApi = String.fromEnvironment('CAMPUS_DEV_API');

class _LocalHttp extends HttpOverrides {}

// Integración opcional contra DEV (solo lectura): campus activo y apuntado con el catálogo real, sin conteos fijos.
void main() {
  test(
    'DEV: cada campus es una vista disjunta y el apuntado solo propone elementos del campus activo',
    () async {
      final uri = Uri.parse(_devApi);
      expect({'127.0.0.1', 'localhost'}.contains(uri.host), isTrue);
      final client = ApiClient(
        baseUrl: _devApi,
        client: IOClient(_LocalHttp().createHttpClient(null)),
      );
      addTearDown(client.close);
      final catalog = await CampusApi(client).loadCatalog();
      expect(catalog.zones.length, greaterThan(1));

      // Las vistas por campus reparten el catálogo sin mezclar predios
      var elements = 0, paths = 0;
      for (final zone in catalog.zones) {
        final view = catalog.forZone(zone.code);
        expect(view.elements.every((e) => e.zone == zone.code), isTrue);
        expect(view.paths.every((p) => p.zone == zone.code), isTrue);
        expect(view.zones.length, catalog.zones.length);
        elements += view.elements.length;
        paths += view.paths.length;
      }
      expect(elements, catalog.elements.length);
      expect(paths, catalog.paths.length);

      // Un edificio real con nombre: el usuario se para 60 m al sur de su centro y mira al norte
      final building = catalog.elements.firstWhere(
        (e) => e.shape is PolygonShape && e.name.trim().isNotEmpty,
      );
      final ring = (building.shape! as PolygonShape).polygons.first.first;
      final lat =
          ring.map((p) => p.latitude).reduce((a, b) => a + b) / ring.length;
      final lon =
          ring.map((p) => p.longitude).reduce((a, b) => a + b) / ring.length;
      final origin = GpsFix(lat - 60 / 110574, lon, accuracyM: 5);
      final zone = catalog.zoneByCode(building.zone)!;

      final position = zoneProximity(LatLng(origin.lat, origin.lon), zone);
      expect(position.proximity, isNot(ZoneProximity.outside));

      final scoped = PointingScene.build(
        origin,
        catalog.forZone(zone.code).elements,
      );
      final result = scoped.evaluate(0);
      expect(scoped.targetCount, greaterThan(0));
      expect(
        result.candidates.every((c) => c.element.zone == zone.code),
        isTrue,
      );
      // Sin acotar por campus pueden colarse elementos de un predio vecino (CAM y MOD distan ~50 m en DEV)
      final unscoped = PointingScene.build(origin, catalog.elements);
      expect(unscoped.targetCount, greaterThanOrEqualTo(scoped.targetCount));
    },
    skip: _devApi.isEmpty ? 'Requiere --dart-define=CAMPUS_DEV_API' : null,
  );
}
