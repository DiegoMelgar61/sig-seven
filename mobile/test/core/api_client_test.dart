import 'package:apunta_descubre/core/api_client.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

void main() {
  test('usa la base configurada aunque el enlace next traiga otro host', () async {
    late Uri seen;
    final client = ApiClient(
      client: MockClient((r) async {
        seen = r.url;
        return http.Response('[]', 200);
      }),
      baseUrl: 'http://192.168.1.50:8000',
    );
    await client.getJson(
      'http://localhost:8000/api/infraestructura/senderos/?page=2&page_size=500',
    );
    expect(
      seen.toString(),
      'http://192.168.1.50:8000/api/infraestructura/senderos/?page=2&page_size=500',
    );
  });

  test(
    'errores HTTP, de red y de formato se convierten en ApiException legible',
    () async {
      ApiClient respondWith(http.Response Function() respond) => ApiClient(
        client: MockClient((_) async => respond()),
        baseUrl: 'http://x',
      );
      await expectLater(
        respondWith(() => http.Response('x', 500)).getJson('/a/'),
        throwsA(isA<ApiException>().having((e) => e.statusCode, 'status', 500)),
      );
      await expectLater(
        respondWith(() => http.Response('<html>', 200)).getJson('/a/'),
        throwsA(isA<ApiException>()),
      );
      final offline = ApiClient(
        client: MockClient((_) => throw http.ClientException('sin red')),
        baseUrl: 'http://x',
      );
      await expectLater(
        offline.getJson('/a/'),
        throwsA(
          isA<ApiException>().having(
            (e) => e.message,
            'message',
            contains('No se pudo conectar'),
          ),
        ),
      );
    },
  );

  test(
    'postJson envía JSON y un 400 llega como ApiException legible',
    () async {
      late http.Request seen;
      final ok = ApiClient(
        client: MockClient((r) async {
          seen = r;
          return http.Response('{"status":"RUTA_ENCONTRADA"}', 200);
        }),
        baseUrl: 'http://x',
      );
      final data = await ok.postJson('/r/', {'a': 1});
      expect(seen.method, 'POST');
      expect(seen.headers['Content-Type'], startsWith('application/json'));
      expect(seen.body, '{"a":1}');
      expect(data['status'], 'RUTA_ENCONTRADA');
      final invalid = ApiClient(
        client: MockClient((_) async => http.Response('{"origin":["x"]}', 400)),
        baseUrl: 'http://x',
      );
      await expectLater(
        invalid.postJson('/r/', {}),
        throwsA(isA<ApiException>().having((e) => e.statusCode, 'status', 400)),
      );
    },
  );
}
