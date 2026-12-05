import '../../../core/api_client.dart';
import '../domain/poi.dart';

/// Operaciones del catálogo histórico de lugares patrimoniales.
class Api {
  final ApiClient _client;
  Api([ApiClient? client]) : _client = client ?? ApiClient();

  Future<List<Poi>> all() => _fetch('/api/poi/');

  Future<List<Poi>> nearby(double lat, double lon, {double radius = 150}) =>
      _fetch('/api/poi/nearby/', {
        'lat': '$lat',
        'lon': '$lon',
        'radius': '$radius',
      });

  Future<List<Poi>> _fetch(String path, [Map<String, String>? query]) async {
    final data =
        await _client.getJson(path, query: query) as Map<String, dynamic>;
    return (data['features'] as List)
        .map((f) => Poi.fromFeature(f as Map<String, dynamic>))
        .toList();
  }
}
