import 'dart:async';

import 'package:flutter/foundation.dart';

import '../../../core/api_client.dart';
import '../data/campus_api.dart';
import '../domain/catalog.dart';
import '../domain/labels.dart';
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

  /// Catálogo completo; se carga una sola vez y cada campus es una vista local (cambiar de
  /// campus no hace pedidos). Si el catálogo crece, pasar a cargar por `?zona=`.
  CampusCatalog catalog = CampusCatalog();
  var _filters = (query: '', category: null as String?);
  CampusCatalog? _filteredView;
  List<SpatialElement>? _filtered;

  /// Campus activo (código estable de la zona); null hasta que el usuario lo elija.
  String? activeZoneCode;

  /// Aumenta con cada cambio de campus activo; quienes dependen de él se reinician.
  int zoneVersion = 0;

  /// Código del campus activo que desapareció en la última recarga (aviso pendiente).
  String? lostZoneCode;

  /// Nombre del registro seleccionado que desapareció en la última recarga (aviso pendiente).
  String? lostSelectionLabel;
  bool _lostSelectionIsElement = false;

  /// Registro seleccionado que sigue existiendo pero pasó a otro campus (aviso pendiente).
  Object? movedSelection;

  CampusCatalog? _viewOf;
  String? _viewCode;
  CampusCatalog? _view;

  Zone? get activeZone =>
      activeZoneCode == null ? null : catalog.zoneByCode(activeZoneCode!);

  /// Catálogo acotado al campus activo; sin campus no hay elementos que mostrar.
  CampusCatalog get view {
    if (!identical(_viewOf, catalog) ||
        _viewCode != activeZoneCode ||
        _view == null) {
      _viewOf = catalog;
      _viewCode = activeZoneCode;
      _view = catalog.forZone(activeZoneCode);
    }
    return _view!;
  }

  String get elementQuery => _filters.query;
  String? get elementCategory => _filters.category;
  bool get hasElementFilters =>
      elementQuery.trim().isNotEmpty || elementCategory != null;

  List<SpatialElement> get filteredElements {
    final scoped = view;
    if (!hasElementFilters) return scoped.elements;
    if (!identical(_filteredView, scoped) || _filtered == null) {
      _filteredView = scoped;
      _filtered = filterElements(
        scoped,
        query: elementQuery,
        category: elementCategory,
      );
    }
    return _filtered!;
  }

  void setElementQuery(String query) =>
      _setFilters((query: query, category: elementCategory));
  void setElementCategory(String? category) =>
      _setFilters((query: elementQuery, category: category));
  void clearElementFilters() => _setFilters((query: '', category: null));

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
    ));
    if (!isVisible(MapLayer.infrastructure)) {
      toggleLayer(MapLayer.infrastructure);
    }
  }

  void _setFilters(({String query, String? category}) filters) {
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
  }

  /// Elige el campus activo; un código desconocido se ignora.
  void selectZone(String code) {
    if (code == activeZoneCode || catalog.zoneByCode(code) == null) return;
    _setActiveZone(code);
    _reconcileSelection();
    _discardHiddenSelection();
    notifyListeners();
  }

  void _setActiveZone(String? code) {
    activeZoneCode = code;
    zoneVersion++;
    _filtered = null;
  }

  /// La selección sobrevive solo si pertenece al campus activo.
  void _reconcileSelection() {
    selection = switch (selection) {
      null => null,
      Zone z => z.code == activeZoneCode ? view.find(z) : null,
      final item => view.find(item),
    };
  }

  /// Los avisos se consumen una vez mostrados; no notifica porque lo llama un listener.
  void clearNotices() {
    lostZoneCode = null;
    lostSelectionLabel = null;
    movedSelection = null;
  }

  /// Campus al que pasó el registro trasladado; null si no hay aviso.
  Zone? get movedSelectionZone => switch (movedSelection) {
    SpatialElement e => catalog.zoneByCode(e.zone),
    CampusPath p => catalog.zoneByCode(p.zone),
    Service s => catalog.zoneByCode(s.zone),
    // Una unidad se ubica por sus elementos; se toma el primer campus que la aloja
    OrgUnit u =>
      u.locations.map((l) => catalog.zoneByCode(l.zone)).nonNulls.firstOrNull,
    _ => null,
  };

  /// Texto del aviso por un registro trasladado de campus; null si no hay.
  String? get movedSelectionNotice {
    final item = movedSelection, zone = movedSelectionZone;
    if (item == null) return null;
    final kind = item is SpatialElement ? 'El elemento' : 'El registro';
    // Sin campus de destino identificable se avisa igual, nunca se suelta en silencio
    if (zone == null) {
      return '$kind ${_labelOf(item)} ya no pertenece al campus seleccionado.';
    }
    return '$kind ${_labelOf(item)} ahora pertenece a otro campus: ${zone.name} (${zone.code}).';
  }

  /// Texto del aviso por un registro seleccionado que ya no existe; null si no hay.
  String? get lostSelectionNotice => lostSelectionLabel == null
      ? null
      : '${_lostSelectionIsElement ? 'El elemento' : 'El registro'} $lostSelectionLabel ya no existe en el catálogo actualizado.';

  // Las vías internas empiezan apagadas para no saturar el mapa; se activan en Capas
  final Map<MapLayer, bool> _visible = {
    for (final l in MapLayer.values) l: l != MapLayer.internalRoads,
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
      _resolveActiveZone();
      // La selección apunta al registro nuevo; si ya no existe se avisa en vez de soltarla en silencio
      if (selection case final old?) {
        final fresh = next.find(old);
        if (fresh == null && !_isLostZone(old)) _noteLost(old);
        _reconcileSelection();
        // Sigue existiendo en otro campus: se avisa su destino, sin cambiar de campus en silencio
        if (fresh != null && selection == null && activeZoneCode != null) {
          movedSelection = fresh;
        }
      }
      _filters = (
        query: elementQuery,
        category: next.categories.any((c) => c.code == elementCategory)
            ? elementCategory
            : null,
      );
      _filtered = null;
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

  /// Reubica el campus activo por código; con un solo campus se elige solo, nunca el primero de varios.
  void _resolveActiveZone() {
    final code = activeZoneCode;
    if (code != null && catalog.zoneByCode(code) == null) {
      lostZoneCode = code;
      _setActiveZone(null);
    }
    if (activeZoneCode == null && catalog.zones.length == 1) {
      _setActiveZone(catalog.zones.single.code);
    }
  }

  bool _isLostZone(Object item) => item is Zone && item.code == lostZoneCode;

  void _noteLost(Object item) {
    _lostSelectionIsElement = item is SpatialElement;
    lostSelectionLabel = _labelOf(item);
  }

  String _labelOf(Object item) =>
      '«${switch (item) {
        SpatialElement e => displayName(e, e.categoryName),
        Zone z => z.name,
        OrgUnit u => u.name,
        Service s => s.categoryName,
        CampusPath p => p.name.isEmpty ? 'sendero' : p.name,
        _ => 'seleccionado',
      }}»';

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
