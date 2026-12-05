import 'package:latlong2/latlong.dart';

import 'models.dart';

/// Texto obligatorio para registros catalogados sin coordenadas.
const pendingLocationText = 'Ubicación pendiente de levantamiento.';

/// Categoría de los accesos levantados (puntos de entrada a un edificio o predio).
const entranceCategory = 'ENTRADA';

/// Datos universitarios cargados de la API, sin estado de pantalla.
class CampusCatalog {
  final List<Zone> zones;
  final List<Category> categories;
  final List<CampusPath> paths;
  final List<SpatialElement> elements;
  final List<OrgUnit> units;
  final List<Service> services;

  CampusCatalog({
    this.zones = const [],
    this.categories = const [],
    this.paths = const [],
    this.elements = const [],
    this.units = const [],
    this.services = const [],
  }) : _elementsById = {for (final e in elements) e.id: e};

  final Map<int, SpatialElement> _elementsById;

  SpatialElement? elementById(int id) => _elementsById[id];

  Zone? zoneByCode(String code) {
    for (final z in zones) {
      if (z.code == code) return z;
    }
    return null;
  }

  /// Vista de un solo campus: zonas y categorías completas (el selector las necesita);
  /// el resto, solo lo de la zona. Con [code] nulo no hay datos de ningún campus.
  CampusCatalog forZone(String? code) {
    final scoped = [
      for (final e in elements)
        if (e.zone == code) e,
    ];
    final ids = {for (final e in scoped) e.id};
    return CampusCatalog(
      zones: zones,
      categories: categories,
      paths: [
        for (final p in paths)
          if (p.zone == code) p,
      ],
      elements: scoped,
      // Una unidad sin ubicación no pertenece a ningún campus
      units: [
        for (final u in units)
          if (u.locations.any((l) => ids.contains(l.elementId))) u,
      ],
      services: [
        for (final s in services)
          if (s.zone == code) s,
      ],
    );
  }

  /// Elementos con geometría de las ubicaciones de la unidad; vacío = sin ubicar.
  List<SpatialElement> locatedElementsOf(OrgUnit unit) => [
    for (final l in unit.locations)
      if (elementById(l.elementId) case final e? when e.located) e,
  ];

  bool unitLocated(OrgUnit unit) => locatedElementsOf(unit).isNotEmpty;

  List<Service> servicesOf(SpatialElement element) => [
    for (final s in services)
      if (s.elementId == element.id) s,
  ];

  List<OrgUnit> unitsOf(SpatialElement element) => [
    for (final u in units)
      if (u.locations.any((l) => l.elementId == element.id)) u,
  ];

  /// Código de categoría más sus descendientes, como el filtro de la API.
  Set<String> categoryWithChildren(String code) {
    final children = <String, List<String>>{};
    for (final category in categories) {
      if (category.parent case final parent?) {
        (children[parent] ??= []).add(category.code);
      }
    }
    final pending = [code];
    final visited = <String>{};
    while (pending.isNotEmpty) {
      final next = pending.removeLast();
      if (visited.add(next)) pending.addAll(children[next] ?? const []);
    }
    return visited;
  }

  String categoryName(String code) {
    for (final c in categories) {
      if (c.code == code) return c.name;
    }
    return code;
  }

  /// Accesos (categoría ENTRADA) levantados de un edificio; nunca se deducen de su polígono.
  List<SpatialElement> entrancesOf(SpatialElement element) => [
    for (final e in elements)
      if (e.parent == element.code &&
          e.category == entranceCategory &&
          e.located)
        e,
  ];

  /// Mismo registro (tipo e id) en este catálogo; null si dejó de existir.
  Object? find(Object item) => switch (item) {
    Zone z => zones.where((x) => x.id == z.id && x.code == z.code).firstOrNull,
    CampusPath p => paths.where((x) => x.id == p.id).firstOrNull,
    SpatialElement e => elementByIdentity(e.id, e.code),
    OrgUnit u =>
      units.where((x) => x.id == u.id && x.code == u.code).firstOrNull,
    Service s => services.where((x) => x.id == s.id).firstOrNull,
    _ => null,
  };

  SpatialElement? elementByIdentity(int id, String code) {
    final element = elementById(id);
    return element?.code == code ? element : null;
  }

  /// Huella de la red de senderos: cambia solo si un tramo se agrega, quita, mueve o cambia de tipo
  /// o verificación (lo que puede invalidar un recorrido calculado).
  int get networkHash => Object.hashAll([
    for (final p in paths) ...[
      p.id,
      p.kind,
      p.provenance.verificationStatus,
      ...p.shape.line,
    ],
  ]);

  /// Vértices para encuadrar la vista; vacío si no hay ubicación real (no se centra).
  List<LatLng> focusPoints(Object item) => switch (item) {
    Zone z => z.shape.points,
    CampusPath p => p.shape.points,
    SpatialElement e => e.shape?.points ?? const [],
    OrgUnit u => [for (final e in locatedElementsOf(u)) ...e.shape!.points],
    Service s => elementById(s.elementId)?.shape?.points ?? const [],
    _ => const [],
  };
}
