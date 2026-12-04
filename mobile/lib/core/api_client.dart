import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

/// URL base del backend. En un celular físico NO sirve "localhost":
/// hay que pasar la IP de la PC en la red Wi-Fi:
///   flutter run --dart-define=API_URL=http://192.168.1.50:8000
const String apiUrl = String.fromEnvironment(
  'API_URL',
  defaultValue: 'http://10.0.2.2:8000',
);

const _timeout = Duration(seconds: 10);

/// Falla de comunicación con el backend; [message] es apto para el usuario.
class ApiException implements Exception {
  final String message;
  final int? statusCode;
  const ApiException(this.message, {this.statusCode});

  @override
  String toString() => message;
}

/// Transporte HTTP único de la app: base URL, timeout, UTF-8 y errores.
class ApiClient {
  final http.Client _client;
  final Uri baseUri;

  ApiClient({http.Client? client, String baseUrl = apiUrl})
    : _client = client ?? http.Client(),
      baseUri = Uri.parse(baseUrl);

  void close() => _client.close();

  /// GET de [path] (relativo a la base) o de una URL absoluta del backend.
  Future<dynamic> getJson(String path, {Map<String, String>? query}) =>
      _send(() => _client.get(_resolve(path, query)));

  /// POST con cuerpo JSON; un 400 trae el detalle de validación en [ApiException.message].
  Future<dynamic> postJson(String path, Map<String, dynamic> body) => _send(
    () => _client.post(
      _resolve(path, null),
      headers: const {'Content-Type': 'application/json'},
      body: jsonEncode(body),
    ),
  );

  Future<dynamic> postMultipart(
    String path,
    http.MultipartFile file, {
    Future<void>? abortTrigger,
  }) async {
    final stop = Completer<void>();
    final request = http.AbortableMultipartRequest(
      'POST',
      _resolve(path, null),
      abortTrigger: Future.any([stop.future, ?abortTrigger]),
    )..files.add(file);
    request.followRedirects = false;
    try {
      return await _send(
        () async => http.Response.fromStream(await _client.send(request)),
      );
    } finally {
      stop.complete();
    }
  }

  Future<dynamic> _send(Future<http.Response> Function() request) async {
    final http.Response response;
    try {
      response = await request().timeout(_timeout);
    } on Exception {
      throw const ApiException(
        'No se pudo conectar con el servidor. Revisá la conexión.',
      );
    }
    if (response.statusCode == 400) {
      throw const ApiException(
        'Los datos enviados no son válidos.',
        statusCode: 400,
      );
    }
    if (response.statusCode != 200) {
      throw ApiException(
        'El servidor respondió con un error (${response.statusCode}).',
        statusCode: response.statusCode,
      );
    }
    try {
      return jsonDecode(utf8.decode(response.bodyBytes));
    } on FormatException {
      throw const ApiException('Respuesta del servidor no válida.');
    }
  }

  /// Los enlaces 'next' de la API son absolutos con el host que vio el servidor;
  /// se conservan ruta y consulta y se usa siempre la base configurada.
  Uri _resolve(String path, Map<String, String>? query) {
    final target = Uri.parse(path);
    final merged = {...target.queryParameters, ...?query};
    return baseUri.replace(
      path: target.path,
      queryParameters: merged.isEmpty ? null : merged,
    );
  }
}
