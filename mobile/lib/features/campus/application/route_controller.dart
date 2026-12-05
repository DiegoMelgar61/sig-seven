import 'package:flutter/foundation.dart';
import 'package:latlong2/latlong.dart';

import '../../../core/api_client.dart';
import '../data/campus_api.dart';
import '../domain/route.dart';

enum RouteStatus {
  idle,
  pickingOrigin,
  pickingDestination,
  calculating,
  found,
  unavailable,
  error,
}

enum RouteEnd { origin, destination }

/// Estado de "Cómo llegar": puntos elegidos, cálculo y resultado. Consulta única, sin seguimiento.
class RouteController extends ChangeNotifier {
  final CampusApi _api;
  RouteController(this._api);

  RouteStatus status = RouteStatus.idle;
  LatLng? origin;
  LatLng? destination;
  bool originIsUserLocation = false;
  bool includeInternalRoads = false;
  RouteResult? result;
  String? errorMessage;

  /// Cada pedido lleva un número; una respuesta vieja (puntos ya cambiados) se descarta.
  int _request = 0;
  int get inputVersion => _request;

  bool get isPicking =>
      status == RouteStatus.pickingOrigin ||
      status == RouteStatus.pickingDestination;
  bool get canCalculate =>
      origin != null &&
      destination != null &&
      !isPicking &&
      status != RouteStatus.calculating;

  void pick(RouteEnd end) {
    // La elección debe prevalecer aunque el cálculo anterior llegue antes del toque.
    _request++;
    status = end == RouteEnd.origin
        ? RouteStatus.pickingOrigin
        : RouteStatus.pickingDestination;
    notifyListeners();
  }

  /// Punto tocado en el mapa mientras se elige; fuera de ese modo no hace nada.
  void mapTapped(LatLng point) {
    if (status == RouteStatus.pickingOrigin) {
      _set(RouteEnd.origin, point);
    } else if (status == RouteStatus.pickingDestination) {
      _set(RouteEnd.destination, point);
    }
  }

  void setOrigin(LatLng point, {bool fromUserLocation = false}) =>
      _set(RouteEnd.origin, point, fromUserLocation: fromUserLocation);

  void setDestination(LatLng point) => _set(RouteEnd.destination, point);

  void _set(RouteEnd end, LatLng point, {bool fromUserLocation = false}) {
    if (end == RouteEnd.origin) {
      origin = point;
      originIsUserLocation = fromUserLocation;
    } else {
      destination = point;
    }
    _invalidate();
    // Tras el origen se pasa directo a elegir el destino si todavía falta
    status = end == RouteEnd.origin && destination == null
        ? RouteStatus.pickingDestination
        : RouteStatus.idle;
    notifyListeners();
  }

  void setIncludeInternalRoads(bool value) {
    if (includeInternalRoads == value) return;
    includeInternalRoads = value;
    _invalidate();
    status = RouteStatus.idle;
    notifyListeners();
  }

  Future<void> calculate() async {
    if (!canCalculate) return;
    final request = ++_request;
    status = RouteStatus.calculating;
    errorMessage = null;
    notifyListeners();
    try {
      final r = await _api.route(
        origin!,
        destination!,
        includeInternalRoads: includeInternalRoads,
      );
      if (request != _request) return;
      result = r;
      status = r.isFound ? RouteStatus.found : RouteStatus.unavailable;
    } on ApiException catch (e) {
      if (request != _request) return;
      status = RouteStatus.error;
      errorMessage = e.message;
    } catch (_) {
      if (request != _request) return;
      status = RouteStatus.error;
      errorMessage = 'No se pudo interpretar la respuesta del servidor.';
    }
    notifyListeners();
  }

  /// La red cambió: el recorrido mostrado puede no valer. Se conservan los puntos para recalcular.
  void invalidateResult() {
    if (result == null && status != RouteStatus.calculating) return;
    _invalidate();
    status = RouteStatus.idle;
    notifyListeners();
  }

  void clear() {
    origin = null;
    destination = null;
    originIsUserLocation = false;
    _invalidate();
    status = RouteStatus.idle;
    notifyListeners();
  }

  /// Un cambio de puntos u opciones anula el resultado y cualquier respuesta en curso.
  void _invalidate() {
    _request++;
    result = null;
    errorMessage = null;
  }

  @override
  void dispose() {
    _request++;
    super.dispose();
  }
}
