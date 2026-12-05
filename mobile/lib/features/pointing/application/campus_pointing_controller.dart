import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:latlong2/latlong.dart';

import '../../campus/domain/models.dart';
import '../../campus/domain/zone_proximity.dart';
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
  noCampus,
  outOfRange,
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

  /// Elementos y campus activos al momento de usarse: así un cambio de campus o una recarga se ven sin red.
  final List<SpatialElement> Function() elements;
  final Zone? Function() zone;
  final PointingThresholds thresholds;

  CampusPointingController({
    required this.sensors,
    required this.elements,
    required this.zone,
    this.thresholds = const PointingThresholds(),
  });

  PointingPhase phase = PointingPhase.starting;
  GpsFix? fix;
  double? heading;
  HeadingReference reference = HeadingReference.magnetic;
  PointingResult? result;

  /// Posición respecto del campus activo; null sin posición o sin campus.
  ({ZoneProximity proximity, double distanceM})? zoneStatus;

  StreamSubscription<GpsFix>? _positions;
  StreamSubscription<CompassReading>? _headings;
  Timer? _headingTimer;
  PointingScene? _scene;
  CompassReading? _lastReading;
  final _recent = <double>[];
  bool _disposed = false;
  int _session = 0;
  List<SpatialElement>? _seenElements;
  String? _seenZoneCode;
  DateTime _sessionStart = DateTime.now();

  bool get listening => _positions != null || _headings != null;

  /// Pide permisos y se suscribe a los sensores. Puede repetirse (reintento o regreso a la app).
  Future<void> start() async {
    final stopping = stop();
    final session = _session;
    await stopping;
    if (_disposed || session != _session) return;
    // Una lectura vieja no debe identificar nada tras volver a la app
    fix = heading = _lastReading = result = _scene = zoneStatus = null;
    _recent.clear();
    _seenElements = elements();
    _seenZoneCode = zone()?.code;
    // Sin campus no hay nada que apuntar: no se piden permisos ni sensores
    if (_seenZoneCode == null) return _set(PointingPhase.noCampus);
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
    _sessionStart = DateTime.now();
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

  /// El catálogo o el campus activo cambiaron: se reconstruye la escena sin consultar la red.
  void catalogChanged() {
    if (_disposed) return;
    // Solo un catálogo o campus distinto rehace la escena; otros avisos no tocan la histéresis
    final elementsNow = elements(), codeNow = zone()?.code;
    if (identical(elementsNow, _seenElements) && codeNow == _seenZoneCode) {
      return;
    }
    _seenElements = elementsNow;
    _seenZoneCode = codeNow;
    if (codeNow == null) {
      stop();
      fix = heading = _lastReading = result = _scene = zoneStatus = null;
      _recent.clear();
      return _set(PointingPhase.noCampus);
    }
    if (phase == PointingPhase.noCampus) {
      start();
      return;
    }
    // Sin sensores activos se conserva el estado (error, permiso) y su acción de recuperación
    if (!listening) return;
    if (fix != null) _rebuildScene(dropPrevious: true);
    _updatePhase();
  }

  void _onFix(GpsFix f) {
    // Una posición en caché previa a la sesión (p. ej. tras segundo plano) pierde precisión
    fix = agedFix(f, _sessionStart);
    _rebuildScene();
  }

  /// Reproyecta lo cercano al GPS actual; con [dropPrevious] no se conserva el principal anterior (datos nuevos).
  void _rebuildScene({bool dropPrevious = false}) {
    final f = fix;
    final z = zone();
    if (f == null || z == null) return;
    if (dropPrevious) result = null;
    zoneStatus = zoneProximity(
      LatLng(f.lat, f.lon),
      z,
      nearM: thresholds.maxDistanceM,
    );
    // Fuera del alcance útil del campus no se evalúan candidatos
    if (zoneStatus!.proximity == ZoneProximity.outside) {
      _scene = result = null;
    } else {
      _scene = PointingScene.build(f, elements(), thresholds: thresholds);
    }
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
    zone() == null
        ? PointingPhase.noCampus
        : fix == null
        ? PointingPhase.waitingLocation
        : zoneStatus?.proximity == ZoneProximity.outside
        ? PointingPhase.outOfRange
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
