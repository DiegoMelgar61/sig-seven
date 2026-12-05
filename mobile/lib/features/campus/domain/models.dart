import 'geometry.dart';

/// Estados de verificación del backend; lo importado no está verificado.
String verificationLabel(String status) => switch (status) {
  'VERIFICADO' => 'Verificado',
  'RECHAZADO' => 'Rechazado',
  _ => 'Dato importado, sin verificar en campo',
};

/// Procedencia común a los registros del catálogo universitario.
class Provenance {
  final String source;
  final String attribution;
  final String verificationStatus;
  const Provenance({
    required this.source,
    this.attribution = '',
    required this.verificationStatus,
  });

  factory Provenance.fromJson(Map<String, dynamic> p) => Provenance(
    source: p['source'] as String? ?? '',
    attribution: p['attribution'] as String? ?? '',
    verificationStatus: p['verification_status'] as String? ?? 'IMPORTADO',
  );

  bool get verified => verificationStatus == 'VERIFICADO';
}

Map<String, dynamic> _props(Map<String, dynamic> f) =>
    f['properties'] as Map<String, dynamic>;

class Zone {
  final int id;
  final String code;
  final String name;
  final String campus;
  final String coverageStatus;
  final double? areaM2;
  final String? areaStatus;
  final PolygonShape shape;
  final Provenance provenance;

  const Zone({
    required this.id,
    required this.code,
    required this.name,
    required this.campus,
    required this.coverageStatus,
    this.areaM2,
    this.areaStatus,
    required this.shape,
    required this.provenance,
  });

  factory Zone.fromFeature(Map<String, dynamic> f) {
    final p = _props(f);
    return Zone(
      id: f['id'] as int,
      code: p['code'] as String,
      name: p['name'] as String,
      campus: p['campus'] as String? ?? '',
      coverageStatus: p['coverage_status'] as String? ?? '',
      areaM2: (p['area_m2'] as num?)?.toDouble(),
      areaStatus: p['area_status'] as String?,
      shape: Shape.fromGeoJson(f['geometry']) as PolygonShape,
      provenance: Provenance.fromJson(p),
    );
  }
}

class Category {
  final int id;
  final String code;
  final String name;
  final String? parent;
  const Category({
    required this.id,
    required this.code,
    required this.name,
    this.parent,
  });

  factory Category.fromJson(Map<String, dynamic> j) => Category(
    id: j['id'] as int,
    code: j['code'] as String,
    name: j['name'] as String,
    parent: j['parent'] as String?,
  );
}

enum PathKind { pedestrian, internalRoad }

class CampusPath {
  final int id;
  final String zone;
  final PathKind kind;
  final String osmClass;
  final String surface;
  final String name;
  final double? lengthM;
  final LineShape shape;
  final Provenance provenance;

  const CampusPath({
    required this.id,
    required this.zone,
    required this.kind,
    this.osmClass = '',
    this.surface = '',
    this.name = '',
    this.lengthM,
    required this.shape,
    required this.provenance,
  });

  factory CampusPath.fromFeature(Map<String, dynamic> f) {
    final p = _props(f);
    return CampusPath(
      id: f['id'] as int,
      zone: p['zone'] as String,
      kind: p['path_type'] == 'VEHICULAR_INTERNO'
          ? PathKind.internalRoad
          : PathKind.pedestrian,
      osmClass: p['osm_class'] as String? ?? '',
      surface: p['surface'] as String? ?? '',
      name: p['name'] as String? ?? '',
      lengthM: (p['length_m'] as num?)?.toDouble(),
      shape: Shape.fromGeoJson(f['geometry']) as LineShape,
      provenance: Provenance.fromJson(p),
    );
  }
}

class SpatialElement {
  final int id;
  final String code;
  final String name;
  final String zone;
  final String category;
  final String categoryName;
  final String? parent;
  final String floor;
  final double? areaM2;
  final String? areaStatus;
  final String? geometryType;

  /// Descripción y metadatos de captura registrados con el elemento (texto libre del backend).
  final String notes;

  /// Fecha de captura ISO 8601; null si no se informó.
  final String? capturedAt;

  /// Null si el elemento aún no fue levantado: nunca se inventa una posición.
  final Shape? shape;
  final Provenance provenance;

  const SpatialElement({
    required this.id,
    required this.code,
    required this.name,
    required this.zone,
    required this.category,
    required this.categoryName,
    this.parent,
    this.floor = '',
    this.areaM2,
    this.areaStatus,
    this.geometryType,
    this.notes = '',
    this.capturedAt,
    this.shape,
    required this.provenance,
  });

  bool get located => shape != null && areaStatus != 'INVALID_GEOMETRY';

  factory SpatialElement.fromFeature(Map<String, dynamic> f) {
    final p = _props(f);
    return SpatialElement(
      id: f['id'] as int,
      code: p['code'] as String,
      name: p['name'] as String,
      zone: p['zone'] as String,
      category: p['category'] as String,
      categoryName: p['category_name'] as String? ?? '',
      parent: p['parent'] as String?,
      floor: p['floor'] as String? ?? '',
      areaM2: (p['area_m2'] as num?)?.toDouble(),
      areaStatus: p['area_status'] as String?,
      geometryType:
          (f['geometry'] as Map<String, dynamic>?)?['type'] as String?,
      notes: p['notes'] as String? ?? '',
      capturedAt: p['captured_at'] as String?,
      shape: p['area_status'] == 'INVALID_GEOMETRY'
          ? null
          : Shape.fromGeoJson(f['geometry']),
      provenance: Provenance.fromJson(p),
    );
  }
}

class UnitLocation {
  final int elementId;
  final String element;
  final String zone;
  final String role;
  final String reference;
  const UnitLocation({
    required this.elementId,
    required this.element,
    required this.zone,
    required this.role,
    this.reference = '',
  });

  factory UnitLocation.fromJson(Map<String, dynamic> j) => UnitLocation(
    elementId: j['element_id'] as int,
    element: j['element'] as String,
    zone: j['zone'] as String,
    role: j['role'] as String? ?? '',
    reference: j['reference'] as String? ?? '',
  );
}

const unitTypeLabels = {
  'RECTORADO': 'Rectorado',
  'VICERRECTORADO': 'Vicerrectorado',
  'ORGANO_ESPECIAL': 'Órgano especial',
  'ASOCIACION': 'Federación o asociación',
  'FACULTAD': 'Facultad',
  'CARRERA': 'Carrera',
  'POSTGRADO': 'Escuela de postgrado',
  'OFICINA': 'Oficina o dirección',
  'OTRO': 'Otro',
};

/// Unidad organizacional: no tiene geometría propia, se ubica por sus elementos.
class OrgUnit {
  final int id;
  final String code;
  final String name;
  final String unitType;
  final String? parent;
  final String? campus;
  final List<UnitLocation> locations;
  final Provenance provenance;

  const OrgUnit({
    required this.id,
    required this.code,
    required this.name,
    required this.unitType,
    this.parent,
    this.campus,
    this.locations = const [],
    required this.provenance,
  });

  String get typeLabel => unitTypeLabels[unitType] ?? unitType;

  factory OrgUnit.fromJson(Map<String, dynamic> j) => OrgUnit(
    id: j['id'] as int,
    code: j['code'] as String,
    name: j['name'] as String,
    unitType: j['unit_type'] as String,
    parent: j['parent'] as String?,
    campus: j['campus'] as String?,
    locations: [
      for (final l in (j['locations'] as List? ?? const []))
        UnitLocation.fromJson(l as Map<String, dynamic>),
    ],
    provenance: Provenance.fromJson(j),
  );
}

class Service {
  final int id;
  final int elementId;
  final String element;
  final String zone;
  final String category;
  final String categoryName;
  final String schedule;
  const Service({
    required this.id,
    required this.elementId,
    required this.element,
    required this.zone,
    required this.category,
    required this.categoryName,
    this.schedule = '',
  });

  factory Service.fromJson(Map<String, dynamic> j) => Service(
    id: j['id'] as int,
    elementId: j['element_id'] as int,
    element: j['element'] as String,
    zone: j['zone'] as String,
    category: j['category'] as String,
    categoryName: j['category_name'] as String? ?? '',
    schedule: j['schedule'] as String? ?? '',
  );
}
