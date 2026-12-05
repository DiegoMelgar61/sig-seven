import 'package:latlong2/latlong.dart';

import '../../../core/api_client.dart';
import '../domain/catalog.dart';
import '../domain/models.dart';
import '../domain/route.dart';

/// Operaciones de solo lectura sobre /api/infraestructura/.
class CampusApi {
  static const _base = '/api/infraestructura';

  /// Tamaño de página pedido (la API admite hasta 1000); con 349 senderos son 1–2 páginas.
  static const pageSize = 500;

  /// Corta un ciclo de 'next' mal formado en lugar de colgar la app.
  static const _maxPages = 100;

  final ApiClient _client;
  CampusApi([ApiClient? client]) : _client = client ?? ApiClient();

  Future<List<Zone>> zones() async => [
    for (final f in await _all('$_base/zonas/')) Zone.fromFeature(f),
  ];

  Future<List<Category>> categories() async => [
    for (final c in await _all('$_base/categorias/')) Category.fromJson(c),
  ];

  Future<List<CampusPath>> paths() async => [
    for (final f in await _all('$_base/senderos/')) CampusPath.fromFeature(f),
  ];

  Future<List<SpatialElement>> elements() async => [
    for (final f in await _all('$_base/elementos/'))
      SpatialElement.fromFeature(f),
  ];

  Future<List<OrgUnit>> units() async => [
    for (final u in await _all('$_base/unidades/')) OrgUnit.fromJson(u),
  ];

  Future<SpatialElement> element(int id) async => SpatialElement.fromFeature(
    await _client.getJson('$_base/elementos/$id/') as Map<String, dynamic>,
  );

  Future<List<Service>> services() async => [
    for (final s in await _all('$_base/servicios/')) Service.fromJson(s),
  ];

  /// Recorrido sobre senderos entre dos puntos; los casos sin ruta llegan como estado, no como error.
  Future<RouteResult> route(
    LatLng origin,
    LatLng destination, {
    bool includeInternalRoads = false,
    bool avoidSteps = false,
  }) async {
    final data = await _client.postJson('$_base/rutas/calcular/', {
      'origin': {'lat': origin.latitude, 'lon': origin.longitude},
      'destination': {
        'lat': destination.latitude,
        'lon': destination.longitude,
      },
      'include_internal_roads': includeInternalRoads,
      'avoid_steps': avoidSteps,
    });
    return RouteResult.fromJson(data as Map<String, dynamic>);
  }

  /// Todo el catálogo en paralelo; el primer fallo de cualquier recurso falla la carga.
  Future<CampusCatalog> loadCatalog() async {
    final r = await Future.wait<Object>([
      zones(),
      categories(),
      paths(),
      elements(),
      units(),
      services(),
    ], eagerError: true);
    return CampusCatalog(
      zones: r[0] as List<Zone>,
      categories: r[1] as List<Category>,
      paths: r[2] as List<CampusPath>,
      elements: r[3] as List<SpatialElement>,
      units: r[4] as List<OrgUnit>,
      services: r[5] as List<Service>,
    );
  }

  /// Recorre todas las páginas siguiendo 'next' y descarta ids repetidos.
  /// Acepta lista simple, objeto paginado ('results') y GeoJSON ('features').
  Future<List<Map<String, dynamic>>> _all(String path) async {
    final items = <Map<String, dynamic>>[];
    final seen = <Object?>{};
    String? next = path;
    Map<String, String>? query = {'page_size': '$pageSize'};
    for (var page = 0; next != null; page++) {
      if (page == _maxPages) {
        throw const ApiException('La paginación del servidor no terminó.');
      }
      final data = await _client.getJson(next, query: query);
      query = null; // los enlaces 'next' ya traen el tamaño de página
      final List batch;
      if (data is List) {
        batch = data;
        next = null;
      } else if (data is Map<String, dynamic>) {
        batch = (data['features'] ?? data['results'] ?? const []) as List;
        next = data['next'] as String?;
      } else {
        throw const ApiException('Respuesta del servidor no válida.');
      }
      for (final item in batch.cast<Map<String, dynamic>>()) {
        if (seen.add(item['id'])) items.add(item);
      }
    }
    return items;
  }
}
