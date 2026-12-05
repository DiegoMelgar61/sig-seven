import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;

import '../../../core/api_client.dart';
import '../domain/photo_result.dart';

class PhotoApi {
  final ApiClient _client;
  PhotoApi([ApiClient? client]) : _client = client ?? ApiClient();

  Future<PhotoResult> analyze(Uint8List bytes, Future<void> abort) async {
    if (!kDebugMode && _client.baseUri.scheme != 'https') {
      throw const ApiException('La búsqueda por fotografía requiere HTTPS.');
    }
    final data = await _client.postMultipart(
      '/api/infraestructura/buscar-por-foto/',
      http.MultipartFile.fromBytes('photo', bytes, filename: 'photo'),
      abortTrigger: abort,
    );
    try {
      return PhotoResult.fromJson(data as Map<String, dynamic>);
    } on FormatException {
      throw const ApiException(
        'El análisis devolvió una respuesta que no se pudo interpretar. Inténtalo de nuevo.',
      );
    }
  }
}
