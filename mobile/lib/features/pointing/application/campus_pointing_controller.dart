import 'dart:async';

import 'package:flutter/foundation.dart';

import '../../campus/domain/models.dart';
import '../data/device_sensors.dart';
import '../domain/campus_pointing.dart';
import '../domain/pointing.dart';
import '../domain/sensor_readings.dart';

enum PointingPhase {
  starting,
  locationOff,
  permissionDenied,
  permissionBlocked,
  compassUnavailable,
  sensorError,
  waitingLocation,
  waitingHeading,
  active,
}

/// Lecturas recientes usadas para medir la oscilación de la brújula.
const _spreadWindow = 12;

/// Sin lecturas de brújula en este plazo se considera que el dispositivo no la ofrece.
const headingTimeout = Duration(seconds: 5);

/// Estado del modo Apuntar: permisos, sensores y candidatos. Todo se calcula en el teléfono;
/// la posición no se envía a ningún servidor.
class CampusPointingController extends ChangeNotifier {
  final DeviceSensors sensors;
  final List<SpatialElement> elements;
  final PointingThresholds thresholds;

  CampusPointingController({
    required this.sensors,
    required this.elements,
    this.thresholds = const PointingThresholds(),
  });

  PointingPhase phase = PointingPhase.starting;
  GpsFix? fix;
  double? heading;
  HeadingReference reference = HeadingReference.magnetic;
  PointingResult? result;

  StreamSubscription<GpsFix>? _positions;
  StreamSubscription<CompassReading>? _headings;
  Timer? _headingTimer;
  PointingScene? _scene;
  CompassReading? _lastReading;
  final _recent = <double>[];
  bool _disposed = false;
  int _session = 0;

  bool get listening => _positions != null || _headings != null;

  /// Pide permisos y se suscribe a los sensores. Puede repetirse (reintento o regreso a la app).
  Future<void> start() async {
    final stopping = stop();
    final session = _session;
    await stopping;
    if (_disposed || session != _session) return;
    // Una lectura vieja no debe identificar nada tras volver a la app
    fix = heading = _lastReading = result = _scene = null;
    _recent.clear();
    _set(PointingPhase.starting);
    LocationAccess access;
    try {
      access = await sensors.requestLocation();
    } catch (_) {
      access = LocationAccess.denied;
    }
    // Se salió del modo o se reinició mientras se esperaba el permiso
    if (_disposed || session != _session) return;
    switch (access) {
      case LocationAccess.serviceOff:
        return _set(PointingPhase.locationOff);
      case LocationAccess.denied:
        return _set(PointingPhase.permissionDenied);
      case LocationAccess.blocked:
        return _set(PointingPhase.permissionBlocked);
      case LocationAccess.granted:
        break;
    }
    final compass = sensors.headings();
    if (compass == null) return _set(PointingPhase.compassUnavailable);
    _positions = sensors.positions().listen(_onFix, onError: _onError);
    _headings = compass.listen(_onHeading, onError: _onError);
    _headingTimer = Timer(headingTimeout, () {
      if (heading == null && _lastReading == null) {
        stop();
        _set(PointingPhase.compassUnavailable);
      }
    });
    _updatePhase();
  }

  /// Libera GPS y brújula (al salir del modo o pasar la app a segundo plano).
  Future<void> stop() async {
    _session++;
    _headingTimer?.cancel();
    _headingTimer = null;
    final subs = [?_positions, ?_headings];
    _positions = _headings = null;
    // Ambas se cancelan ya, sin esperar una a la otra
    await Future.wait([for (final s in subs) s.cancel()]);
  }

  void _onFix(GpsFix f) {
    fix = f;
    _scene = PointingScene.build(f, elements, thresholds: thresholds);
    _evaluate();
  }

  void _onHeading(CompassReading r) {
    _lastReading = r;
    _headingTimer?.cancel();
    if (!r.valid) {
      heading = null;
      return _evaluate();
    }
    final referenced = referencedHeading(r.headingDeg, sensors.declinationDeg);
    _recent.add(referenced.heading);
    if (_recent.length > _spreadWindow) _recent.removeAt(0);
    final previous = heading;
    final next = previous == null
        ? referenced.heading
        : smoothHeading(previous, referenced.heading);
    reference = referenced.reference;
    // Variaciones menores a 1° no cambian la pantalla
    if (previous != null && angleDiff(previous, next) < 1 && result != null) {
      return;
    }
    heading = next;
    _evaluate();
  }

  void _onError(Object _) {
    stop();
    _set(PointingPhase.sensorError);
  }

  void _evaluate() {
    final scene = _scene;
    final reading = _lastReading;
    if (scene != null && reading != null) {
      result = scene.evaluate(
        heading ?? double.nan,
        headingAccuracyDeg: reading.accuracyDeg,
        headingSpreadDeg: headingSpread(_recent),
        previousId: result?.primary?.element.id,
      );
    }
    _updatePhase();
  }

  void _updatePhase() => _set(
    fix == null
        ? PointingPhase.waitingLocation
        : _lastReading == null
        ? PointingPhase.waitingHeading
        : PointingPhase.active,
  );

  void _set(PointingPhase p) {
    if (_disposed) return;
    phase = p;
    notifyListeners();
  }

  @override
  void dispose() {
    _disposed = true;
    stop();
    super.dispose();
  }
}
