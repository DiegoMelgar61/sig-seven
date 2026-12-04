"""Etiquetas en español para el admin; se aplican en ready() para no generar migraciones (estándar §5.3)."""
from django.apps import apps

PROVENANCE = {
    'source': 'fuente', 'source_ref': 'identificador de origen', 'source_version': 'versión de origen',
    'captured_at': 'fecha de captura', 'verification_status': 'estado de verificación', 'notes': 'observaciones',
}

MODELS = {
    'DataSource': ('fuente de datos', 'fuentes de datos', {
        'code': 'código', 'name': 'nombre', 'license': 'licencia', 'attribution': 'atribución', 'url': 'URL',
        'reuse_status': 'estado de reutilización', 'notes': 'observaciones',
    }),
    'Campus': ('sede', 'sedes', {'code': 'código', 'name': 'nombre'}),
    'Zone': ('zona', 'zonas', PROVENANCE | {
        'campus': 'sede', 'code': 'código', 'name': 'nombre', 'coverage_status': 'estado de cobertura',
        'geometry': 'geometría',
    }),
    'Category': ('categoría', 'categorías', {
        'code': 'código', 'name': 'nombre', 'parent': 'categoría madre', 'geometry_kind': 'tipo de geometría',
    }),
    'SpatialElement': ('elemento espacial', 'elementos espaciales', PROVENANCE | {
        'zone': 'zona', 'category': 'categoría', 'parent': 'elemento contenedor', 'code': 'código',
        'name': 'nombre', 'floor': 'piso', 'geometry': 'geometría',
    }),
    'OrganizationalUnit': ('unidad organizacional', 'unidades organizacionales', PROVENANCE | {
        'code': 'código', 'name': 'nombre', 'unit_type': 'tipo', 'parent': 'unidad superior', 'campus': 'sede',
        'locations': 'ubicaciones',
    }),
    'UnitLocation': ('ubicación de unidad', 'ubicaciones de unidades', {
        'unit': 'unidad', 'element': 'elemento', 'role': 'función', 'reference': 'referencia',
    }),
    'ElementService': ('servicio', 'servicios', {
        'element': 'elemento', 'category': 'categoría', 'schedule': 'horario', 'notes': 'observaciones',
    }),
    'Path': ('sendero', 'senderos', PROVENANCE | {
        'zone': 'zona', 'path_type': 'tipo', 'osm_class': 'clase OSM', 'surface': 'superficie', 'name': 'nombre',
        'geometry': 'geometría',
    }),
}


def apply():
    for model_name, (singular, plural, fields) in MODELS.items():
        meta = apps.get_model('infraestructura', model_name)._meta
        meta.verbose_name, meta.verbose_name_plural = singular, plural
        for field_name, label in fields.items():
            meta.get_field(field_name).verbose_name = label
