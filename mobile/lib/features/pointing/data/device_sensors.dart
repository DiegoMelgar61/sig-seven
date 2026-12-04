import 'package:flutter_compass/flutter_compass.dart';
import 'package:geolocator/geolocator.dart';

import '../domain/sensor_readings.dart';

enum LocationAccess { granted, serviceOff, denied, blocked }

/// Declinación magnética local en grados (positiva al este), por --dart-define.
/// Sin valor, el rumbo se usa como magnético: no se inventa una corrección.
const _declination = String.fromEnvironment('MAGNETIC_DECLINATION_DEG');

/// Acceso a GPS y brújula del dispositivo. Las pruebas lo reemplazan por sensores simulados.
class DeviceSensors {
  const DeviceSensors();

  double? get declinationDeg => double.tryParse(_declination);

  Future<LocationAccess> requestLocation() async {
    if (!await Geolocator.isLocationServiceEnabled()) {
      return LocationAccess.serviceOff;
    }
    var permission = await Geolocator.checkPermission();
    if (permission == LocationPermission.denied) {
      permission = await Geolocator.requestPermission();
    }
    return switch (permission) {
      LocationPermission.deniedForever => LocationAccess.blocked,
      LocationPermission.denied ||
      LocationPermission.unableToDetermine => LocationAccess.denied,
      _ => LocationAccess.granted,
    };
  }

  /// Seguimiento solo mientras alguien escucha: cancelar la suscripción apaga el GPS.
  Stream<GpsFix> positions() =>
      Geolocator.getPositionStream(
        locationSettings: const LocationSettings(
          accuracy: LocationAccuracy.best,
          distanceFilter: 1,
        ),
      ).map(
        (p) => GpsFix(
          p.latitude,
          p.longitude,
          accuracyM: p.accuracy > 0 ? p.accuracy : null,
          time: p.timestamp,
        ),
      );

  /// Null si el dispositivo no ofrece brújula. Android mide respecto del norte magnético.
  Stream<CompassReading>? headings() => FlutterCompass.events?.map(
    // El plugin entrega -180..180; sin rumbo, la lectura queda inválida
    (e) => CompassReading(
      e.heading == null ? double.nan : normalizeDeg(e.heading!),
      accuracyDeg: e.accuracy,
    ),
  );

  Future<void> openAppSettings() => Geolocator.openAppSettings();

  Future<void> openLocationSettings() => Geolocator.openLocationSettings();
}
