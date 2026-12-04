import 'models.dart';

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

final _osmReference = RegExp(r'\b(way|node|relation)/\d+');

/// Nombre vacío, referencia de OSM («way/123») o «sin nombre»: no es un nombre oficial.
bool isUnnamed(String name) {
  final folded = normalize(name).trim();
  return folded.isEmpty ||
      _osmReference.hasMatch(folded) ||
      folded.contains('sin nombre');
}

/// Rótulo neutro para un registro sin nombre propio; nunca se muestra la referencia de OSM.
String displayLabel(String name, String categoryName, String code) {
  if (!isUnnamed(name)) return name;
  final category = categoryName.trim().isEmpty ? 'Elemento' : categoryName;
  return '$category sin nombre · $code';
}

/// Nombre visible de un elemento del catálogo.
String displayName(SpatialElement element, String categoryName) =>
    displayLabel(element.name, categoryName, element.code);
