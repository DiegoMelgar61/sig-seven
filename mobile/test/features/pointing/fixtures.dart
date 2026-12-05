import 'dart:async';
import 'dart:math' as math;

import 'package:apunta_descubre/features/campus/domain/catalog.dart';
import 'package:apunta_descubre/features/campus/domain/geometry.dart';
import 'package:apunta_descubre/features/campus/domain/models.dart';

import 'package:apunta_descubre/features/campus/presentation/info_panel.dart';
import 'package:apunta_descubre/features/pointing/data/device_sensors.dart';
import 'package:apunta_descubre/features/pointing/domain/sensor_readings.dart';
import 'package:flutter/widgets.dart';
import 'package:latlong2/latlong.dart';

/// Datos de prueba del modo Apuntar: geometría en metros alrededor del usuario y sensores simulados.

const lat0 = -17.776, lon0 = -63.195;
const user = GpsFix(lat0, lon0, accuracyM: 5);

/// Punto a [east] y [north] metros del usuario.
LatLng at(double east, double north) => LatLng(
  lat0 + north / 111195,
  lon0 + east / (111195 * math.cos(lat0 * math.pi / 180)),
);

/// Rectángulo entre (x0, y0) y (x1, y1), en metros desde el usuario.
Shape box(double x0, double y0, double x1, double y1) => PolygonShape([
  [
    [at(x0, y0), at(x1, y0), at(x1, y1), at(x0, y1), at(x0, y0)],
  ],
]);

/// Campus de prueba de 2 km de lado centrado en el usuario (código sintético).
Zone testZone({
  String code = 'MOD',
  double centerEast = 0,
  double centerNorth = 0,
  double halfSideM = 1000,
}) => Zone(
  id: 1,
  code: code,
  name: 'Campus $code',
  campus: 'Sede',
  coverageStatus: 'COMPLETA',
  shape:
      box(
            centerEast - halfSideM,
            centerNorth - halfSideM,
            centerEast + halfSideM,
            centerNorth + halfSideM,
          )
          as PolygonShape,
  provenance: const Provenance(source: 'OSM', verificationStatus: 'IMPORTADO'),
);

/// Ficha real (InfoPanel) inyectada como lo hace la composición de la app.
Widget testInfoBuilder(
  BuildContext context,
  Object item,
  CampusCatalog catalog, {
  required VoidCallback onClose,
  VoidCallback? onShowOnMap,
}) => InfoPanel(
  item: item,
  catalog: catalog,
  onClose: onClose,
  onShowOnMap: onShowOnMap,
);

SpatialElement element(
  int id,
  Shape? shape, {
  String name = 'Módulo',
  String status = 'IMPORTADO',
  String zone = 'MOD',
}) => SpatialElement(
  id: id,
  code: 'E$id',
  name: name,
  zone: zone,
  category: 'EDIFICIO',
  categoryName: 'Edificio',
  shape: shape,
  provenance: Provenance(source: 'OSM', verificationStatus: status),
);

/// Sensores simulados: las pruebas emiten posiciones y rumbos a mano.
class FakeSensors implements DeviceSensors {
  LocationAccess access;
  bool hasCompass;
  @override
  double? declinationDeg;

  final gps = StreamController<GpsFix>.broadcast();
  final compass = StreamController<CompassReading>.broadcast();
  int requests = 0;
  int settingsOpened = 0;

  FakeSensors({
    this.access = LocationAccess.granted,
    this.hasCompass = true,
    this.declinationDeg,
  });

  @override
  Future<LocationAccess> requestLocation() async {
    requests++;
    return access;
  }

  @override
  Stream<GpsFix> positions() => gps.stream;

  @override
  Stream<CompassReading>? headings() => hasCompass ? compass.stream : null;

  @override
  Future<void> openAppSettings() async => settingsOpened++;

  @override
  Future<void> openLocationSettings() async => settingsOpened++;
}
