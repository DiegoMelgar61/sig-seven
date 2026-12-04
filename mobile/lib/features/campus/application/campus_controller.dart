import 'package:flutter/foundation.dart';

import '../../../core/api_client.dart';
import '../data/campus_api.dart';
import '../domain/catalog.dart';

enum LoadStatus { loading, ready, error }

/// Capas del mapa universitario; su estilo vive en presentation/map_style.dart.
enum MapLayer { zones, pedestrianPaths, internalRoads, infrastructure }

/// Estado compartido del mapa, la búsqueda y el listado universitario.
class CampusController extends ChangeNotifier {
  final CampusApi _api;
  CampusController(this._api);

  LoadStatus status = LoadStatus.loading;
  String? errorMessage;
  CampusCatalog catalog = CampusCatalog();

  final Map<MapLayer, bool> _visible = {
    for (final l in MapLayer.values) l: true,
  };

  /// Zona, sendero, elemento, unidad o servicio seleccionado (modelos de domain).
  Object? selection;

  bool _loading = false;

  /// Recarga en curso con los datos anteriores todavía visibles.
  bool refreshing = false;

  /// Falla de la última recarga; los datos anteriores se conservan.
  String? refreshError;

  /// Aumenta cuando una recarga trae una red de senderos distinta.
  int networkVersion = 0;

  bool isVisible(MapLayer layer) => _visible[layer]!;

  /// Carga el catálogo; con datos ya cargados es una recarga que no los pierde si falla.
  /// Llamadas simultáneas se ignoran.
  Future<void> load() async {
    if (_loading) return;
    _loading = true;
    final reloading = status == LoadStatus.ready;
    if (reloading) {
      refreshing = true;
    } else {
      status = LoadStatus.loading;
      errorMessage = null;
    }
    refreshError = null;
    notifyListeners();
    try {
      final next = await _api.loadCatalog();
      if (reloading && next.networkHash != catalog.networkHash) {
        networkVersion++;
      }
      catalog = next;
      status = LoadStatus.ready;
      errorMessage = null;
      // La selección apunta al registro nuevo, o se descarta si ya no existe
      if (selection case final old?) selection = catalog.find(old);
    } on ApiException catch (e) {
      _fail(e.message, reloading);
    } catch (_) {
      // Contrato inesperado: no se muestra el error técnico crudo (R08)
      _fail('No se pudieron interpretar los datos del servidor.', reloading);
    } finally {
      _loading = false;
      refreshing = false;
      notifyListeners();
    }
  }

  void _fail(String message, bool reloading) {
    if (reloading) {
      refreshError = message;
    } else {
      status = LoadStatus.error;
      errorMessage = message;
    }
  }

  void toggleLayer(MapLayer layer) {
    _visible[layer] = !_visible[layer]!;
    notifyListeners();
  }

  void select(Object? value) {
    selection = value;
    notifyListeners();
  }
}
