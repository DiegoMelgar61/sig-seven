import 'dart:async';

import 'package:flutter/foundation.dart';

import '../../../core/api_client.dart';
import '../data/campus_api.dart';
import '../domain/catalog.dart';
import '../domain/models.dart';
import '../domain/search.dart';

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
  var _filters = (query: '', category: null as String?, zone: null as String?);
  CampusCatalog? _filteredCatalog;
  List<SpatialElement>? _filtered;

  String get elementQuery => _filters.query;
  String? get elementCategory => _filters.category;
  String? get elementZone => _filters.zone;
  bool get hasElementFilters =>
      elementQuery.trim().isNotEmpty ||
      elementCategory != null ||
      elementZone != null;

  List<SpatialElement> get filteredElements {
    if (!hasElementFilters) return catalog.elements;
    if (!identical(_filteredCatalog, catalog) || _filtered == null) {
      _filteredCatalog = catalog;
      _filtered = filterElements(
        catalog,
        query: elementQuery,
        category: elementCategory,
        zone: elementZone,
      );
    }
    return _filtered!;
  }

  void setElementQuery(String query) =>
      _setFilters((query: query, category: elementCategory, zone: elementZone));
  void setElementCategory(String? category) =>
      _setFilters((query: elementQuery, category: category, zone: elementZone));
  void setElementZone(String? zone) =>
      _setFilters((query: elementQuery, category: elementCategory, zone: zone));
  void clearElementFilters() =>
      _setFilters((query: '', category: null, zone: null));

  /// Una consulta explícita revela sus resultados sin quitar filtros compatibles.
  void revealElements(List<SpatialElement> elements) {
    if (elements.isEmpty) return;
    final category = elementCategory;
    final branch = category == null
        ? null
        : catalog.categoryWithChildren(category);
    _setFilters((
      query: elements.every((e) => matchesElementQuery(e, elementQuery))
          ? elementQuery
          : '',
      category:
          branch == null || elements.every((e) => branch.contains(e.category))
          ? category
          : null,
      zone: elements.every((e) => e.zone == elementZone) ? elementZone : null,
    ));
    if (!isVisible(MapLayer.infrastructure)) {
      toggleLayer(MapLayer.infrastructure);
    }
  }

  void _setFilters(({String query, String? category, String? zone}) filters) {
    if (_filters == filters) return;
    _filters = filters;
    _filtered = null;
    _discardHiddenSelection();
    notifyListeners();
  }

  void _discardHiddenSelection() {
    if (selection case SpatialElement selected when hasElementFilters) {
      if (!filteredElements.any((e) => e.id == selected.id)) selection = null;
    }
    final selectedZone = switch (selection) {
      Zone z => z.code,
      CampusPath path => path.zone,
      _ => null,
    };
    if (elementZone != null &&
        selectedZone != null &&
        elementZone != selectedZone) {
      selection = null;
    }
  }

  final Map<MapLayer, bool> _visible = {
    for (final l in MapLayer.values) l: true,
  };

  /// Zona, sendero, elemento, unidad o servicio seleccionado (modelos de domain).
  Object? selection;

  Completer<void>? _loading;
  bool _disposed = false;

  /// Recarga en curso con los datos anteriores todavía visibles.
  bool refreshing = false;

  /// Falla de la última recarga; los datos anteriores se conservan.
  String? refreshError;

  /// Aumenta cuando una recarga trae una red de senderos distinta.
  int networkVersion = 0;

  bool isVisible(MapLayer layer) => _visible[layer]!;

  /// Carga el catálogo; con datos ya cargados es una recarga que no los pierde si falla.
  /// Llamadas simultáneas esperan la misma carga.
  Future<void> load() {
    if (_disposed) return Future.value();
    if (_loading case final existing?) return existing.future;
    final completion = _loading = Completer<void>();
    unawaited(_load(completion));
    return completion.future;
  }

  Future<void> _load(Completer<void> completion) async {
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
      if (_disposed) return;
      if (reloading && next.networkHash != catalog.networkHash) {
        networkVersion++;
      }
      catalog = next;
      status = LoadStatus.ready;
      errorMessage = null;
      // La selección apunta al registro nuevo, o se descarta si ya no existe
      if (selection case final old?) selection = catalog.find(old);
      _filters = (
        query: elementQuery,
        category: next.categories.any((c) => c.code == elementCategory)
            ? elementCategory
            : null,
        zone: next.zones.any((z) => z.code == elementZone) ? elementZone : null,
      );
      _discardHiddenSelection();
    } on ApiException catch (e) {
      _fail(e.message, reloading);
    } catch (_) {
      // Contrato inesperado: no se muestra el error técnico crudo (R08)
      _fail('No se pudieron interpretar los datos del servidor.', reloading);
    } finally {
      _loading = null;
      refreshing = false;
      if (!_disposed) notifyListeners();
      completion.complete();
    }
  }

  void _fail(String message, bool reloading) {
    if (_disposed) return;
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

  @override
  void dispose() {
    _disposed = true;
    super.dispose();
  }
}
