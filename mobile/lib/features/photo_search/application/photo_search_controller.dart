import 'dart:async';

import 'package:flutter/foundation.dart';

import '../../../core/api_client.dart';
import '../data/photo_source.dart';
import '../domain/photo_result.dart';

class PhotoSearchController extends ChangeNotifier {
  final Future<Uint8List?> Function() pickPhoto;
  final Future<PhotoResult> Function(Uint8List, Future<void>) analyzePhoto;
  bool _disposed = false;
  int _generation = 0;
  Completer<void>? _abort;

  Uint8List? photo;
  PhotoResult? result;
  String? error;
  bool analysisFailed = false;
  bool analyzing = false;
  bool picking = false;

  PhotoSearchController({required this.pickPhoto, required this.analyzePhoto});

  Future<void> select({Future<Uint8List?> Function()? recover}) async {
    if (picking || _disposed) return;
    final version = ++_generation;
    _cancel();
    picking = true;
    error = null;
    analysisFailed = false;
    notifyListeners();
    try {
      final selected = await (recover ?? pickPhoto)();
      if (_disposed || version != _generation) return;
      if (selected != null) {
        photo = selected;
        result = null;
      }
    } catch (failure) {
      if (_disposed || version != _generation) return;
      error = failure is PhotoSelectionException
          ? failure.message
          : 'No se pudo abrir la fotografía. Inténtalo de nuevo.';
    } finally {
      if (!_disposed && version == _generation) {
        picking = false;
        notifyListeners();
      }
    }
  }

  Future<void> analyze() async {
    final selected = photo;
    if (_disposed || selected == null || analyzing || picking) return;
    final version = ++_generation;
    final abort = _abort = Completer<void>();
    result = null;
    error = null;
    analysisFailed = false;
    analyzing = true;
    notifyListeners();
    try {
      final next = await analyzePhoto(selected, abort.future);
      if (!_disposed && version == _generation) result = next;
    } catch (failure) {
      if (_disposed || version != _generation) return;
      analysisFailed = true;
      error = failure is ApiException
          ? switch (failure.statusCode) {
              400 =>
                'La fotografía no es válida. Elige un archivo JPEG, PNG o WebP.',
              413 =>
                'La fotografía supera el límite de 8 MiB. Elige otra imagen.',
              429 =>
                'Se alcanzó el límite de análisis. Inténtalo en un minuto.',
              503 => 'El análisis no está disponible. Inténtalo de nuevo.',
              _ => failure.message,
            }
          : 'No se pudo analizar la fotografía. Inténtalo de nuevo.';
    } finally {
      if (!_disposed && version == _generation) {
        _abort = null;
        analyzing = false;
        notifyListeners();
      }
    }
  }

  void _cancel() {
    _abort?.complete();
    _abort = null;
    analyzing = false;
  }

  @override
  void dispose() {
    _disposed = true;
    _cancel();
    super.dispose();
  }
}
