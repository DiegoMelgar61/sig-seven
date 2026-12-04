import 'catalog.dart';
import 'models.dart';

enum SearchKind { zone, faculty, unit, element, service }

const searchKindLabels = {
  SearchKind.zone: 'Zonas',
  SearchKind.faculty: 'Facultades',
  SearchKind.unit: 'Otras unidades',
  SearchKind.element: 'Infraestructura',
  SearchKind.service: 'Servicios',
};

class SearchResult {
  final SearchKind kind;
  final int id;
  final String title;
  final String subtitle;

  /// Solo un resultado localizado puede centrar el mapa.
  final bool located;

  const SearchResult({
    required this.kind,
    required this.id,
    required this.title,
    required this.subtitle,
    required this.located,
  });
}

const _accents = {
  'á': 'a',
  'é': 'e',
  'í': 'i',
  'ó': 'o',
  'ú': 'u',
  'ü': 'u',
  'ñ': 'n',
};

/// Minúsculas y sin tildes, para que "politecnica" encuentre "Politécnica".
String normalize(String text) =>
    text.toLowerCase().split('').map((c) => _accents[c] ?? c).join();

bool _matches(String query, List<String> fields) {
  final words = normalize(
    query,
  ).split(RegExp(r'\s+')).where((w) => w.isNotEmpty);
  final haystack = normalize(fields.join(' '));
  return words.every(haystack.contains);
}

/// Busca por nombre, código y categoría en los datos cargados; consulta vacía = todo.
List<SearchResult> search(
  CampusCatalog catalog,
  String query, {
  Set<SearchKind> kinds = const {...SearchKind.values},
  Iterable<SpatialElement>? infrastructure,
}) {
  final results = <SearchResult>[];
  if (kinds.contains(SearchKind.zone)) {
    for (final z in catalog.zones) {
      if (_matches(query, [z.name, z.code, 'zona'])) {
        results.add(
          SearchResult(
            kind: SearchKind.zone,
            id: z.id,
            title: z.name,
            subtitle: 'Zona ${z.code}',
            located: true,
          ),
        );
      }
    }
  }
  for (final u in catalog.units) {
    final kind = u.unitType == 'FACULTAD'
        ? SearchKind.faculty
        : SearchKind.unit;
    if (!kinds.contains(kind) ||
        !_matches(query, [u.name, u.code, u.typeLabel])) {
      continue;
    }
    final located = catalog.locatedElementsOf(u);
    results.add(
      SearchResult(
        kind: kind,
        id: u.id,
        title: u.name,
        subtitle: located.isEmpty
            ? '${u.typeLabel} · $pendingLocationText'
            : '${u.typeLabel} · ${located.map((e) => e.name).join(', ')}',
        located: located.isNotEmpty,
      ),
    );
  }
  if (kinds.contains(SearchKind.element)) {
    for (final e in infrastructure ?? catalog.elements) {
      if (_matches(query, [e.name, e.code, e.categoryName])) {
        results.add(
          SearchResult(
            kind: SearchKind.element,
            id: e.id,
            title: e.name,
            subtitle:
                '${e.categoryName} · Zona ${e.zone}${e.located ? '' : ' · $pendingLocationText'}',
            located: e.located,
          ),
        );
      }
    }
  }
  if (kinds.contains(SearchKind.service)) {
    for (final s in catalog.services) {
      final element = catalog.elementById(s.elementId);
      if (_matches(query, [
        s.categoryName,
        s.category,
        element?.name ?? s.element,
      ])) {
        final located = element?.located ?? false;
        results.add(
          SearchResult(
            kind: SearchKind.service,
            id: s.id,
            title: s.categoryName,
            subtitle:
                'En ${element?.name ?? s.element}${located ? '' : ' · $pendingLocationText'}',
            located: located,
          ),
        );
      }
    }
  }
  return results;
}

/// Filtro compartido por mapa y tabla: nombre/código, zona y rama temática.
List<SpatialElement> filterElements(
  CampusCatalog catalog, {
  String query = '',
  String? category,
  String? zone,
}) {
  final codes = category == null
      ? null
      : catalog.categoryWithChildren(category);
  return [
    for (final e in catalog.elements)
      if ((codes == null || codes.contains(e.category)) &&
          (zone == null || zone == e.zone) &&
          matchesElementQuery(e, query))
        e,
  ];
}

bool matchesElementQuery(SpatialElement element, String query) =>
    _matches(query, [element.name, element.code]);

/// Modelo del catálogo correspondiente a un resultado de búsqueda.
Object? resolveResult(CampusCatalog catalog, SearchResult r) {
  final Iterable<Object> pool = switch (r.kind) {
    SearchKind.zone => catalog.zones,
    SearchKind.faculty || SearchKind.unit => catalog.units,
    SearchKind.element => catalog.elements,
    SearchKind.service => catalog.services,
  };
  for (final item in pool) {
    final id = switch (item) {
      Zone z => z.id,
      OrgUnit u => u.id,
      SpatialElement e => e.id,
      Service s => s.id,
      _ => null,
    };
    if (id == r.id) return item;
  }
  return null;
}
