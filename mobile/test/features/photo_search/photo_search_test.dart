import 'dart:async';
import 'dart:convert';

import 'package:apunta_descubre/core/api_client.dart';
import 'package:apunta_descubre/features/campus/application/campus_controller.dart';
import 'package:apunta_descubre/features/campus/presentation/campus_map_screen.dart';
import 'package:apunta_descubre/features/photo_search/application/photo_search_controller.dart';
import 'package:apunta_descubre/features/photo_search/data/photo_api.dart';
import 'package:apunta_descubre/features/photo_search/domain/photo_result.dart';
import 'package:apunta_descubre/features/photo_search/presentation/photo_search_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

import '../campus/fixtures.dart';

final _image = base64Decode(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAAC0lEQVR42mNgAAIAAAUAAXpeqz8AAAAASUVORK5CYII=',
);
const _point = {
  'type': 'Point',
  'coordinates': [-63.195, -17.775],
};

Map<String, dynamic> _response(String status, {bool located = true}) => {
  'status': status,
  'warnings': ['El texto no verifica el lugar de la toma.'],
  'candidates': [
    if (status != 'INSUFFICIENT')
      {
        'name': 'Módulo 243',
        'category': 'Edificio',
        'evidence': {'label': 'Módulo 243'},
        'zone': 'MOD',
        'element_id': 243,
        'element_code': 'E-243',
        'geometry': located ? _point : null,
        'source': 'OSM',
        'verification_status': 'IMPORTADO',
        'attribution': '© OSM',
      },
  ],
};

void main() {
  test('no duplica solicitudes antes de completar el análisis', () async {
    final response = Completer<PhotoResult>();
    var requests = 0;
    final controller = PhotoSearchController(
      pickPhoto: () async => _image,
      analyzePhoto: (_, _) {
        requests++;
        return response.future;
      },
    );
    addTearDown(controller.dispose);
    await controller.select();
    final first = controller.analyze();
    await controller.analyze();
    expect(requests, 1);
    response.complete(PhotoResult.fromJson(_response('INSUFFICIENT')));
    await first;
    expect(controller.result?.status, PhotoStatus.insufficient);
  });

  test('envía multipart con nombre neutro y procesa la respuesta', () async {
    final api = PhotoApi(
      ApiClient(
        baseUrl: 'https://test',
        client: MockClient((request) async {
          expect(request.method, 'POST');
          expect(request.url.path, '/api/infraestructura/buscar-por-foto/');
          expect(
            request.headers['content-type'],
            startsWith('multipart/form-data;'),
          );
          expect(
            latin1.decode(request.bodyBytes),
            contains('name="photo"; filename="photo"'),
          );
          expect(
            latin1.decode(request.bodyBytes),
            contains(latin1.decode(_image)),
          );
          return http.Response.bytes(
            utf8.encode(jsonEncode(_response('MATCH'))),
            200,
          );
        }),
      ),
    );
    final result = await api.analyze(_image, Completer<void>().future);
    expect(result.status, PhotoStatus.match);
    expect(result.candidates.single.elementId, 243);
  });

  test(
    'cambiar la foto cancela el análisis y descarta respuestas tardías',
    () async {
      final pending = Completer<PhotoResult>();
      var aborted = false;
      final controller = PhotoSearchController(
        pickPhoto: () async => _image,
        analyzePhoto: (_, abort) {
          abort.then((_) => aborted = true);
          return pending.future;
        },
      );
      addTearDown(controller.dispose);
      await controller.select();
      final old = controller.analyze();
      expect(controller.analyzing, isTrue);
      await controller.select();
      pending.complete(PhotoResult.fromJson(_response('MATCH')));
      await old;
      expect(aborted, isTrue);
      expect(controller.analyzing, isFalse);
      expect(controller.result, isNull);
    },
  );

  testWidgets('elegir, previsualizar y abrir la ficha en el mapa existente', (
    tester,
  ) async {
    final fixture = devLikeServer()
      ..routes['/api/infraestructura/elementos/'] = geoPage([
        elementFeature(243, 'Edificio de prueba', geometry: _point),
      ]);
    final campus = CampusController(fixture.api);
    final pending = Completer<PhotoResult>();
    final controller = PhotoSearchController(
      pickPhoto: () async => _image,
      analyzePhoto: (_, _) => pending.future,
    );
    addTearDown(controller.dispose);
    addTearDown(campus.dispose);
    await tester.runAsync(campus.load);
    campus.selectZone('MOD');
    await tester.pumpWidget(
      MaterialApp(
        home: CampusMapScreen(
          controller: campus,
          showTiles: false,
          photoSearchBuilder: (_, active, zoneName) => PhotoSearchScreen(
            controller: controller,
            activeZoneCode: active,
            zoneNameOf: zoneName,
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Buscar por foto'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Elegir fotografía'));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('photo-preview')), findsOneWidget);
    await tester.tap(find.text('Analizar fotografía'));
    await tester.pump();
    expect(find.byType(LinearProgressIndicator), findsOneWidget);
    pending.complete(PhotoResult.fromJson(_response('MATCH')));
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.text('Ver en el mapa'), 100);
    await tester.ensureVisible(find.text('Ver en el mapa'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Ver en el mapa'));
    await tester.pumpAndSettle();
    expect(campus.selection, same(campus.catalog.elementById(243)));
    expect(find.text('Edificio de prueba'), findsOneWidget);
  });

  testWidgets(
    'un candidato de otro campus ofrece cambiar de campus y no se dibuja en el activo',
    (tester) async {
      final fixture = devLikeServer()
        ..routes['/api/infraestructura/elementos/'] = geoPage([
          elementFeature(243, 'Edificio de prueba', geometry: _point),
        ]);
      final campus = CampusController(fixture.api);
      final controller = PhotoSearchController(
        pickPhoto: () async => _image,
        analyzePhoto: (_, _) async => PhotoResult.fromJson(_response('MATCH')),
      );
      addTearDown(controller.dispose);
      addTearDown(campus.dispose);
      await tester.runAsync(campus.load);
      campus.selectZone('CAM');
      await tester.pumpWidget(
        MaterialApp(
          home: CampusMapScreen(
            controller: campus,
            showTiles: false,
            photoSearchBuilder: (_, active, zoneName) => PhotoSearchScreen(
              controller: controller,
              activeZoneCode: active,
              zoneNameOf: zoneName,
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      await tester.tap(find.byTooltip('Buscar por foto'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Elegir fotografía'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Analizar fotografía'));
      await tester.pumpAndSettle();
      expect(find.textContaining('Edificio · Zona MOD'), findsOneWidget);
      await tester.scrollUntilVisible(
        find.text('Cambiar a Zona MOD y ver'),
        100,
      );
      expect(find.text('Ver en el mapa'), findsNothing);
      expect(campus.activeZoneCode, 'CAM'); // nada cambia hasta que se confirma
      await tester.tap(find.text('Cambiar a Zona MOD y ver'));
      await tester.pumpAndSettle();
      expect(campus.activeZoneCode, 'MOD');
      expect(campus.selection, same(campus.catalog.elementById(243)));
      expect(campus.view.elements.map((e) => e.zone).toSet(), {'MOD'});
    },
  );

  test('un estado desconocido del backend no lanza ArgumentError', () {
    expect(
      () => PhotoResult.fromJson(_response('NUEVO_ESTADO')),
      throwsA(isA<FormatException>()),
    );
    expect(
      () => PhotoResult.fromJson({..._response('MATCH'), 'status': null}),
      throwsA(isA<FormatException>()),
    );
  });

  test(
    'un estado desconocido se muestra como fallo de análisis amable',
    () async {
      final api = PhotoApi(
        ApiClient(
          baseUrl: 'https://test',
          client: MockClient(
            (request) async => http.Response(
              jsonEncode(_response('NUEVO_ESTADO')),
              200,
              headers: {'content-type': 'application/json'},
            ),
          ),
        ),
      );
      final controller = PhotoSearchController(
        pickPhoto: () async => _image,
        analyzePhoto: api.analyze,
      );
      addTearDown(controller.dispose);
      await controller.select();
      await controller.analyze();
      expect(controller.analysisFailed, isTrue);
      expect(controller.result, isNull);
      expect(controller.error, contains('no se pudo interpretar'));
    },
  );

  testWidgets('un candidato sin nombre propio usa un rótulo neutro', (
    tester,
  ) async {
    final controller = PhotoSearchController(
      pickPhoto: () async => _image,
      analyzePhoto: (_, _) async => PhotoResult.fromJson({
        ..._response('MATCH'),
        'candidates': [
          {
            ...(_response('MATCH')['candidates'] as List).single
                as Map<String, dynamic>,
            'name': 'way/123456',
          },
        ],
      }),
    );
    addTearDown(controller.dispose);
    await tester.pumpWidget(
      MaterialApp(home: PhotoSearchScreen(controller: controller)),
    );
    await tester.tap(find.text('Elegir fotografía'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Analizar fotografía'));
    await tester.pumpAndSettle();
    expect(find.text('Edificio sin nombre · E-243'), findsOneWidget);
    expect(find.textContaining('way/123456'), findsNothing);
  });

  testWidgets('muestra error de red, abstención y alternativa sin ubicación', (
    tester,
  ) async {
    var calls = 0;
    final controller = PhotoSearchController(
      pickPhoto: () async => _image,
      analyzePhoto: (_, _) async {
        calls++;
        if (calls == 1) throw const ApiException('Sin conexión.');
        return PhotoResult.fromJson(
          _response(calls == 2 ? 'INSUFFICIENT' : 'AMBIGUOUS', located: false),
        );
      },
    );
    addTearDown(controller.dispose);
    await tester.pumpWidget(
      MaterialApp(home: PhotoSearchScreen(controller: controller)),
    );
    await tester.tap(find.text('Elegir fotografía'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Analizar fotografía'));
    await tester.pumpAndSettle();
    expect(find.text('Sin conexión.'), findsOneWidget);
    await tester.tap(find.text('Reintentar'));
    await tester.pumpAndSettle();
    expect(find.text('No fue posible identificar el lugar.'), findsOneWidget);
    await tester.tap(find.text('Analizar fotografía'));
    await tester.pumpAndSettle();
    expect(find.textContaining('Revisa las alternativas'), findsOneWidget);
    await tester.scrollUntilVisible(
      find.text('Sin ubicación registrada.'),
      100,
    );
    expect(find.text('Ver en el mapa'), findsNothing);
  });
}
