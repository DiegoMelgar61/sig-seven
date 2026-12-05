import 'dart:async';

import 'package:apunta_descubre/core/api_client.dart';
import 'package:apunta_descubre/features/campus/application/route_controller.dart';
import 'package:apunta_descubre/features/campus/data/campus_api.dart';
import 'package:apunta_descubre/features/campus/domain/route.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:latlong2/latlong.dart';

import '../fixtures.dart';

/// API controlada a mano: cada pedido queda pendiente hasta completarlo en la prueba.
class _PendingApi extends CampusApi {
  final calls = <Completer<RouteResult>>[];
  bool lastIncludeRoads = false;

  @override
  Future<RouteResult> route(
    LatLng origin,
    LatLng destination, {
    bool includeInternalRoads = false,
    bool avoidSteps = false,
  }) {
    lastIncludeRoads = includeInternalRoads;
    final c = Completer<RouteResult>();
    calls.add(c);
    return c.future;
  }
}

const a = LatLng(-17.7765, -63.1926);
const b = LatLng(-17.7774, -63.1906);

void main() {
  late _PendingApi api;
  late RouteController c;
  setUp(() {
    api = _PendingApi();
    c = RouteController(api);
  });

  test('elegir en el mapa: origen y luego destino', () {
    c.pick(RouteEnd.origin);
    expect(c.status, RouteStatus.pickingOrigin);
    c.mapTapped(a);
    expect(c.status, RouteStatus.pickingDestination);
    c.mapTapped(b);
    expect((c.origin, c.destination, c.status), (a, b, RouteStatus.idle));
    c.mapTapped(
      const LatLng(0, 0),
    ); // fuera del modo de selección no cambia nada
    expect(c.destination, b);
  });

  test('calcular pasa por calculando y termina en encontrada', () async {
    c
      ..setOrigin(a)
      ..setDestination(b);
    final done = c.calculate();
    expect(c.status, RouteStatus.calculating);
    await c.calculate(); // sin llamadas duplicadas mientras calcula
    expect(api.calls, hasLength(1));
    api.calls.single.complete(RouteResult.fromJson(routeJson()));
    await done;
    expect(c.status, RouteStatus.found);
    expect(c.result!.line, isNotEmpty);
  });

  test('sin ruta es un estado, no un error', () async {
    c
      ..setOrigin(a)
      ..setDestination(b);
    final done = c.calculate();
    api.calls.single.complete(
      RouteResult.fromJson(routeJson(status: 'ORIGEN_FUERA_DE_RED')),
    );
    await done;
    expect(c.status, RouteStatus.unavailable);
  });

  test('cambiar un punto descarta la respuesta vieja y el resultado', () async {
    c
      ..setOrigin(a)
      ..setDestination(b);
    final done = c.calculate();
    c.setDestination(a);
    api.calls.single.complete(RouteResult.fromJson(routeJson()));
    await done;
    expect(c.result, isNull);
    expect(c.status, RouteStatus.idle);
  });

  for (final end in RouteEnd.values) {
    test(
      'una respuesta pendiente no interrumpe la elección de ${end.name}',
      () async {
        c
          ..setOrigin(a)
          ..setDestination(b);
        final pending = c.calculate();
        c.pick(end);
        api.calls.single.complete(RouteResult.fromJson(routeJson()));
        await pending;
        expect(c.isPicking, isTrue);
        expect(c.canCalculate, isFalse);
        expect(c.result, isNull);
        final next = const LatLng(-17.7753, -63.194);
        c.mapTapped(next);
        expect(end == RouteEnd.origin ? c.origin : c.destination, next);
        expect(c.canCalculate, isTrue);
      },
    );
  }

  test('error de red permite reintentar; limpiar vuelve al inicio', () async {
    c
      ..setOrigin(a, fromUserLocation: true)
      ..setDestination(b)
      ..setIncludeInternalRoads(true);
    var done = c.calculate();
    api.calls.last.completeError(const ApiException('sin red'));
    await done;
    expect((c.status, c.errorMessage), (RouteStatus.error, 'sin red'));
    done = c.calculate();
    expect(api.lastIncludeRoads, isTrue);
    api.calls.last.complete(RouteResult.fromJson(routeJson()));
    await done;
    expect(c.status, RouteStatus.found);
    c.clear();
    expect(
      (c.origin, c.destination, c.result, c.status),
      (null, null, null, RouteStatus.idle),
    );
  });
}
