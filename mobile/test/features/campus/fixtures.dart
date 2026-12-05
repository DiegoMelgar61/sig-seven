import 'dart:convert';

import 'package:apunta_descubre/core/api_client.dart';
import 'package:apunta_descubre/features/campus/data/campus_api.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

/// Respuestas con la forma real de /api/infraestructura/ (serializadores de UAGRM-1).
const base = 'http://test:8000';

Map<String, dynamic> zoneFeature(
  int id,
  String code, {
  double lon = -63.20,
  double lat = -17.78,
}) => {
  'id': id,
  'type': 'Feature',
  'geometry': {
    'type': 'MultiPolygon',
    'coordinates': [
      [
        [
          [lon, lat],
          [lon + 0.01, lat],
          [lon + 0.01, lat + 0.01],
          [lon, lat + 0.01],
          [lon, lat],
        ],
      ],
    ],
  },
  'properties': {
    'code': code,
    'name': 'Zona $code',
    'campus': 'SCZ',
    'coverage_status': 'NO_INICIADA',
    'area_m2': 119897.7,
    'verification_status': 'IMPORTADO',
    'source': 'OSM',
    'attribution': '© colaboradores de OpenStreetMap',
  },
};

Map<String, dynamic> pathFeature(
  int id,
  String zone, {
  String type = 'PEATONAL',
}) => {
  'id': id,
  'type': 'Feature',
  'geometry': {
    'type': 'LineString',
    'coordinates': [
      [-63.195, -17.775],
      [-63.1951, -17.7752],
    ],
  },
  'properties': {
    'zone': zone,
    'path_type': type,
    'osm_class': 'footway',
    'surface': '',
    'name': '',
    'length_m': 27.8,
    'verification_status': 'IMPORTADO',
    'source': 'OSM',
    'attribution': '© colaboradores de OpenStreetMap',
  },
};

Map<String, dynamic> elementFeature(
  int id,
  String name, {
  Map<String, dynamic>? geometry,
  String category = 'EDIFICIO',
}) => {
  'id': id,
  'type': 'Feature',
  'geometry': geometry,
  'properties': {
    'code': 'E-$id',
    'name': name,
    'zone': 'MOD',
    'category': category,
    'category_name': category == 'EDIFICIO' ? 'Edificio' : 'Oficina',
    'parent': null,
    'floor': '',
    'area_m2': null,
    'verification_status': 'IMPORTADO',
    'source': 'CAMPO',
    'attribution': '',
  },
};

Map<String, dynamic> unitJson(
  int id,
  String name, {
  String type = 'FACULTAD',
  List<Map<String, dynamic>> locations = const [],
}) => {
  'id': id,
  'code': 'U$id',
  'name': name,
  'unit_type': type,
  'parent': null,
  'campus': null,
  'locations': locations,
  'verification_status': 'IMPORTADO',
  'source': 'CONSIGNA_INF442',
  'attribution': '',
};

const categoriesJson = [
  {
    'id': 1,
    'code': 'EDIFICACION',
    'name': 'Edificaciones',
    'parent': null,
    'geometry_kind': '',
  },
  {
    'id': 2,
    'code': 'EDIFICIO',
    'name': 'Edificio',
    'parent': 'EDIFICACION',
    'geometry_kind': 'POLIGONO',
  },
  {
    'id': 3,
    'code': 'OFICINA',
    'name': 'Oficina',
    'parent': 'EDIFICACION',
    'geometry_kind': '',
  },
];

Map<String, dynamic> geoPage(List features, {String? next}) => {
  'type': 'FeatureCollection',
  'count': features.length,
  'next': next,
  'previous': null,
  'features': features,
};

Map<String, dynamic> listPage(List results, {String? next}) => {
  'count': results.length,
  'next': next,
  'previous': null,
  'results': results,
};

/// Respuesta de rutas/calcular/ con el contrato del backend.
Map<String, dynamic> routeJson({
  String status = 'RUTA_ENCONTRADA',
  List<List<double>>? coordinates,
  double? distance = 318.0,
  List<String> warnings = const [
    'Senderos importados de OpenStreetMap sin verificación en campo.',
  ],
}) {
  final found = status == 'RUTA_ENCONTRADA';
  final coords =
      coordinates ??
      [
        [-63.1926, -17.7765],
        [-63.1915, -17.7770],
        [-63.1906, -17.7774],
      ];
  return {
    'status': status,
    'message': found
        ? 'Recorrido calculado sobre los senderos disponibles.'
        : 'No encontramos un recorrido conectado entre estos puntos con los senderos disponibles.',
    'route': found
        ? {
            'type': 'Feature',
            'geometry': {'type': 'LineString', 'coordinates': coords},
            'properties': {'distance_m': distance},
          }
        : null,
    'distance_m': found ? distance : null,
    'origin': {
      'requested': {'lat': -17.7766, 'lon': -63.1926},
      'snapped': {
        'lat': coords.first[1],
        'lon': coords.first[0],
        'snap_distance_m': 11.2,
        'path_id': 46,
      },
    },
    'destination': {
      'requested': {'lat': -17.7774, 'lon': -63.1906},
      'snapped': null,
    },
    'path_ids': found ? [46, 9, 10] : [],
    'warnings': warnings,
  };
}

/// Servidor simulado: ruta → cuerpo JSON. Registra las URL pedidas.
class FakeServer {
  final Map<String, Object> routes;
  final List<Uri> requests = [];
  int failures;
  FakeServer(this.routes, {this.failures = 0});

  http.Client get client => MockClient((request) async {
    requests.add(request.url);
    if (failures > 0) {
      failures--;
      throw http.ClientException('sin red');
    }
    final key = request.url.queryParameters.containsKey('page')
        ? '${request.url.path}?page=${request.url.queryParameters['page']}'
        : request.url.path;
    final body = routes[key];
    if (body == null) return http.Response('{"detail":"No encontrado."}', 404);
    return http.Response.bytes(
      utf8.encode(jsonEncode(body)),
      200,
      headers: {'content-type': 'application/json'},
    );
  });

  CampusApi get api => CampusApi(ApiClient(client: client, baseUrl: base));
}

/// Catálogo como el de DEV hoy: 3 zonas, senderos, facultades sin ubicación y ningún elemento.
FakeServer devLikeServer({int pathsPerZone = 2}) {
  var id = 0;
  final paths = [
    for (final zone in ['CAM', 'MOD', 'VAL'])
      for (var i = 0; i < pathsPerZone; i++)
        pathFeature(
          ++id,
          zone,
          type: i.isEven ? 'PEATONAL' : 'VEHICULAR_INTERNO',
        ),
  ];
  return FakeServer({
    '/api/infraestructura/zonas/': {
      'type': 'FeatureCollection',
      'features': [
        zoneFeature(1, 'CAM'),
        zoneFeature(2, 'MOD', lon: -63.19),
        zoneFeature(3, 'VAL', lat: -17.70),
      ],
    },
    '/api/infraestructura/categorias/': categoriesJson,
    '/api/infraestructura/senderos/': geoPage(paths),
    '/api/infraestructura/elementos/': geoPage([]),
    '/api/infraestructura/unidades/': listPage([
      unitJson(1, 'Facultad Politécnica'),
      unitJson(2, 'Facultad de Ciencias Exactas y Tecnología'),
    ]),
    '/api/infraestructura/servicios/': listPage([]),
  });
}

/// Servidor con zonas de códigos arbitrarios; cada una trae un sendero, un elemento y una unidad ubicada.
/// Los ids de elementos son 100 + posición de la zona.
FakeServer zonedServer(List<String> codes) {
  final elements = <Map<String, dynamic>>[];
  final units = <Map<String, dynamic>>[];
  for (var i = 0; i < codes.length; i++) {
    final lon = -63.20 + i * 0.02;
    final feature = elementFeature(
      100 + i,
      'Aula ${codes[i]}',
      geometry: {
        'type': 'Point',
        'coordinates': [lon + 0.005, -17.775],
      },
    );
    (feature['properties'] as Map<String, dynamic>)['zone'] = codes[i];
    elements.add(feature);
    units.add(
      unitJson(
        10 + i,
        'Facultad ${codes[i]}',
        locations: [
          {
            'element_id': 100 + i,
            'element': 'E-${100 + i}',
            'zone': codes[i],
            'role': 'SEDE',
          },
        ],
      ),
    );
  }
  return FakeServer({
    '/api/infraestructura/zonas/': {
      'type': 'FeatureCollection',
      'features': [
        for (var i = 0; i < codes.length; i++)
          zoneFeature(i + 1, codes[i], lon: -63.20 + i * 0.02),
      ],
    },
    '/api/infraestructura/categorias/': categoriesJson,
    '/api/infraestructura/senderos/': geoPage([
      for (var i = 0; i < codes.length; i++) pathFeature(i + 1, codes[i]),
    ]),
    '/api/infraestructura/elementos/': geoPage(elements),
    '/api/infraestructura/unidades/': listPage(units),
    '/api/infraestructura/servicios/': listPage([]),
  });
}
