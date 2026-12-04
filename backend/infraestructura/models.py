from django.contrib.gis.db import models
from django.contrib.gis.db.models.functions import IsValid
from django.core.exceptions import ValidationError
from django.db.models import CharField, F, Func, Q
from django.db.models.lookups import In

from .services.measure import METRIC_SRID


class ReuseStatus(models.TextChoices):
    AUTHORIZED = 'AUTORIZADA', 'Autorizada'
    BLOCKED = 'BLOQUEADA', 'Bloqueada'


class VerificationStatus(models.TextChoices):
    # Importado no equivale a verificado: lo verificado exige evidencia y el importador no lo pisa
    IMPORTED = 'IMPORTADO', 'Importado (sin verificar)'
    VERIFIED = 'VERIFICADO', 'Verificado'
    REJECTED = 'RECHAZADO', 'Rechazado'


class CoverageStatus(models.TextChoices):
    NOT_STARTED = 'NO_INICIADA', 'No iniciada'
    IN_PROGRESS = 'EN_CURSO', 'En curso'
    COMPLETE = 'COMPLETA', 'Completa'


class GeometryKind(models.TextChoices):
    POINT = 'PUNTO', 'Punto'
    POLYGON = 'POLIGONO', 'Polígono'


class UnitType(models.TextChoices):
    RECTORATE = 'RECTORADO', 'Rectorado'
    VICE_RECTORATE = 'VICERRECTORADO', 'Vicerrectorado'
    SPECIAL_BODY = 'ORGANO_ESPECIAL', 'Órgano especial'
    ASSOCIATION = 'ASOCIACION', 'Federación o asociación'
    FACULTY = 'FACULTAD', 'Facultad'
    CAREER = 'CARRERA', 'Carrera'
    POSTGRADUATE = 'POSTGRADO', 'Escuela de postgrado'
    OFFICE = 'OFICINA', 'Oficina o dirección'
    OTHER = 'OTRO', 'Otro'


class UnitRole(models.TextChoices):
    MAIN = 'SEDE_PRINCIPAL', 'Sede principal'
    DEANERY = 'DECANATURA', 'Decanatura'
    VICE_DEANERY = 'VICEDECANATURA', 'Vicedecanatura'
    CAREER_OFFICE = 'DIRECCION_CARRERA', 'Dirección de carrera'
    OFFICE = 'OFICINA', 'Oficina'
    TEACHING = 'AULAS', 'Aulas'
    OTHER = 'OTRO', 'Otro'


class PathType(models.TextChoices):
    PEDESTRIAN = 'PEATONAL', 'Peatonal'
    INTERNAL_ROAD = 'VEHICULAR_INTERNO', 'Vehicular interno'


# Un elemento puede quedar hasta esta distancia fuera de su zona (error típico de GPS de celular en el límite)
ZONE_TOLERANCE_M = 10.0

ELEMENT_GEOMETRY_TYPES = {GeometryKind.POINT: ('Point',), GeometryKind.POLYGON: ('Polygon', 'MultiPolygon')}


def _geometry_type(field):
    return Func(F(field), function='GeometryType', output_field=CharField())


class DataSource(models.Model):
    """Fuente de datos con su licencia; una fila por proveedor, no por registro."""
    code = models.CharField(max_length=40, unique=True, db_column='CODIGO')
    name = models.CharField(max_length=200, db_column='NOMBRE')
    license = models.CharField(max_length=100, db_column='LICENCIA')
    attribution = models.CharField(max_length=300, blank=True, db_column='ATRIBUCION')
    url = models.URLField(max_length=300, blank=True, db_column='URL')
    reuse_status = models.CharField(max_length=20, choices=ReuseStatus.choices, db_column='ESTADO_REUTILIZACION')
    notes = models.TextField(blank=True, db_column='OBSERVACIONES')

    class Meta:
        db_table = 'FUENTE_DATOS'
        ordering = ['code']

    def __str__(self):
        return self.code


class Provenance(models.Model):
    """Procedencia común: fuente, identificador estable de origen y estado de verificación."""
    source = models.ForeignKey(DataSource, on_delete=models.PROTECT, related_name='+', db_column='FUENTE_DATOS_ID')
    source_ref = models.CharField(max_length=100, blank=True, db_column='ID_ORIGEN')
    source_version = models.CharField(max_length=60, blank=True, db_column='VERSION_ORIGEN')
    captured_at = models.DateTimeField(null=True, blank=True, db_column='FECHA_CAPTURA')
    verification_status = models.CharField(
        max_length=20, choices=VerificationStatus.choices, default=VerificationStatus.IMPORTED,
        db_column='ESTADO_VERIFICACION')
    notes = models.TextField(blank=True, db_column='OBSERVACIONES')

    class Meta:
        abstract = True

    def provenance_errors(self):
        errors = {}
        if self.source_id and self.source.reuse_status == ReuseStatus.BLOCKED:
            errors['source'] = 'La fuente está bloqueada: su reutilización no está autorizada.'
        if self.verification_status == VerificationStatus.VERIFIED and not self.notes.strip():
            errors['notes'] = 'Registrar la evidencia de la verificación en las observaciones.'
        return errors


def _geometry_errors(geometry, field, allowed):
    if geometry is None:
        return {}
    if geometry.geom_type not in allowed:
        return {field: f'Tipo de geometría no admitido: {geometry.geom_type}.'}
    if geometry.empty:
        return {field: 'Geometría vacía: deja la ubicación pendiente en lugar de guardar una figura vacía.'}
    if geometry.srid != 4326:
        return {field: 'La geometría debe estar en WGS84 (SRID 4326).'}
    if not geometry.valid:
        return {field: f'Geometría inválida: {geometry.valid_reason}.'}
    return {}


class Campus(models.Model):
    code = models.CharField(max_length=20, unique=True, db_column='CODIGO')
    name = models.CharField(max_length=200, db_column='NOMBRE')

    class Meta:
        db_table = 'SEDE'
        ordering = ['code']

    def __str__(self):
        return self.name


class Zone(Provenance):
    campus = models.ForeignKey(Campus, on_delete=models.PROTECT, related_name='zones', db_column='SEDE_ID')
    code = models.CharField(max_length=20, unique=True, db_column='CODIGO')
    name = models.CharField(max_length=200, db_column='NOMBRE')
    # Cobertura del levantamiento: tener el predio no significa tener su infraestructura
    coverage_status = models.CharField(
        max_length=20, choices=CoverageStatus.choices, default=CoverageStatus.NOT_STARTED,
        db_column='ESTADO_COBERTURA')
    geometry = models.MultiPolygonField(srid=4326, db_column='GEOMETRIA')

    class Meta:
        db_table = 'ZONA'
        ordering = ['code']
        constraints = [
            models.UniqueConstraint(
                fields=['source', 'source_ref'], condition=~Q(source_ref=''), name='UQ_ZONA_FUENTE_ID_ORIGEN'),
            models.CheckConstraint(name='CK_ZONA_GEOMETRIA_VALIDA', condition=Q(IsValid('geometry'))),
        ]

    def __str__(self):
        return f'{self.code} — {self.name}'

    def clean(self):
        errors = self.provenance_errors() | _geometry_errors(self.geometry, 'geometry', ('MultiPolygon',))
        if errors:
            raise ValidationError(errors)


class Category(models.Model):
    code = models.CharField(max_length=40, unique=True, db_column='CODIGO')
    name = models.CharField(max_length=100, db_column='NOMBRE')
    parent = models.ForeignKey(
        'self', on_delete=models.PROTECT, null=True, blank=True, related_name='children',
        db_column='CATEGORIA_PADRE_ID')
    # Vacío: categoría de agrupación o de servicio, sin geometría propia
    geometry_kind = models.CharField(
        max_length=10, choices=GeometryKind.choices, blank=True, db_column='TIPO_GEOMETRIA')

    class Meta:
        db_table = 'CATEGORIA'
        ordering = ['code']

    def __str__(self):
        return self.name

    def clean(self):
        seen = {self.pk}
        parent_id = self.parent_id
        while parent_id is not None:
            if parent_id in seen:
                raise ValidationError({'parent': 'La jerarquía de categorías no admite ciclos.'})
            seen.add(parent_id)
            parent_id = Category.objects.filter(pk=parent_id).values_list('parent_id', flat=True).first()


class SpatialElement(Provenance):
    zone = models.ForeignKey(Zone, on_delete=models.PROTECT, related_name='elements', db_column='ZONA_ID')
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name='elements', db_column='CATEGORIA_ID')
    # Por ejemplo, una oficina dentro de un edificio
    parent = models.ForeignKey(
        'self', on_delete=models.PROTECT, null=True, blank=True, related_name='children',
        db_column='ELEMENTO_PADRE_ID')
    code = models.CharField(max_length=40, unique=True, db_column='CODIGO')
    name = models.CharField(max_length=200, db_column='NOMBRE')
    floor = models.CharField(max_length=20, blank=True, db_column='PISO')
    # Nula si aún no hay ubicación levantada: nunca se inventa una posición
    geometry = models.GeometryField(srid=4326, null=True, blank=True, db_column='GEOMETRIA')

    class Meta:
        db_table = 'ELEMENTO_ESPACIAL'
        ordering = ['zone_id', 'code']
        constraints = [
            models.CheckConstraint(
                name='CK_ELEMENTO_TIPO_GEOMETRIA',
                condition=Q(geometry__isnull=True)
                | Q(In(_geometry_type('geometry'), ['POINT', 'POLYGON', 'MULTIPOLYGON'])),
            ),
            models.UniqueConstraint(
                fields=['source', 'source_ref'], condition=~Q(source_ref=''), name='UQ_ELEMENTO_FUENTE_ID_ORIGEN'),
            models.CheckConstraint(
                name='CK_ELEMENTO_GEOMETRIA_VALIDA', condition=Q(geometry__isnull=True) | Q(IsValid('geometry'))),
        ]
        indexes = [models.Index(fields=['zone', 'category'], name='IX_ELEMENTO_ZONA_CATEGORIA')]

    def __str__(self):
        return f'{self.code} — {self.name}'

    def clean(self):
        errors = self.provenance_errors()
        allowed = ELEMENT_GEOMETRY_TYPES.get(self.category.geometry_kind) if self.category_id else None
        errors |= _geometry_errors(self.geometry, 'geometry', allowed or ('Point', 'Polygon', 'MultiPolygon'))
        if self.parent_id:
            if self.parent_id == self.pk:
                errors['parent'] = 'Un elemento no puede contenerse a sí mismo.'
            elif self.zone_id and self.parent.zone_id != self.zone_id:
                errors['parent'] = 'El elemento contenedor debe estar en la misma zona.'
        if self.geometry is not None and self.zone_id and 'geometry' not in errors:
            # Una coordenada fuera de su zona suele ser un lat/lon invertido o una zona mal elegida
            distance = self.zone.geometry.transform(METRIC_SRID, clone=True).distance(
                self.geometry.transform(METRIC_SRID, clone=True))
            if distance > ZONE_TOLERANCE_M:
                errors['geometry'] = (f'La geometría queda a {distance:.0f} m de la zona {self.zone.code}; '
                                      'revisar coordenadas (orden lat/lon) o zona.')
        if errors:
            raise ValidationError(errors)


class OrganizationalUnit(Provenance):
    code = models.CharField(max_length=40, unique=True, db_column='CODIGO')
    name = models.CharField(max_length=250, db_column='NOMBRE')
    unit_type = models.CharField(max_length=20, choices=UnitType.choices, db_column='TIPO')
    parent = models.ForeignKey(
        'self', on_delete=models.PROTECT, null=True, blank=True, related_name='children',
        db_column='UNIDAD_PADRE_ID')
    # Nula si la consigna no indica la sede (facultades regionales)
    campus = models.ForeignKey(
        Campus, on_delete=models.PROTECT, null=True, blank=True, related_name='units', db_column='SEDE_ID')
    # Ubicaciones físicas: una unidad en varios elementos y un elemento con varias unidades
    locations = models.ManyToManyField(SpatialElement, through='UnitLocation', related_name='units', blank=True)

    class Meta:
        db_table = 'UNIDAD_ORGANIZACIONAL'
        ordering = ['unit_type', 'name']
        constraints = [
            models.UniqueConstraint(
                fields=['source', 'source_ref'], condition=~Q(source_ref=''), name='UQ_UNIDAD_FUENTE_ID_ORIGEN'),
        ]

    def __str__(self):
        return self.name

    def clean(self):
        errors = self.provenance_errors()
        if self.parent_id and self.parent_id == self.pk:
            errors['parent'] = 'Una unidad no puede depender de sí misma.'
        if errors:
            raise ValidationError(errors)


class UnitLocation(models.Model):
    unit = models.ForeignKey(
        OrganizationalUnit, on_delete=models.CASCADE, related_name='placements', db_column='UNIDAD_ID')
    element = models.ForeignKey(
        SpatialElement, on_delete=models.CASCADE, related_name='placements', db_column='ELEMENTO_ID')
    role = models.CharField(max_length=20, choices=UnitRole.choices, db_column='FUNCION')
    reference = models.CharField(max_length=200, blank=True, db_column='REFERENCIA')

    class Meta:
        db_table = 'UBICACION_UNIDAD'
        ordering = ['unit_id', 'element_id']
        constraints = [
            models.UniqueConstraint(fields=['unit', 'element', 'role'], name='UQ_UBICACION_UNIDAD_ELEMENTO_FUNCION'),
        ]

    def __str__(self):
        return f'{self.unit} → {self.element}'


class ElementService(models.Model):
    """Servicio ofrecido dentro de un elemento (por ejemplo, sanitarios en un edificio)."""
    element = models.ForeignKey(
        SpatialElement, on_delete=models.CASCADE, related_name='services', db_column='ELEMENTO_ID')
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name='services', db_column='CATEGORIA_ID')
    schedule = models.CharField(max_length=200, blank=True, db_column='HORARIO')
    notes = models.TextField(blank=True, db_column='OBSERVACIONES')

    class Meta:
        db_table = 'ELEMENTO_SERVICIO'
        ordering = ['element_id', 'category_id']
        constraints = [
            models.UniqueConstraint(fields=['element', 'category'], name='UQ_ELEMENTO_SERVICIO_CATEGORIA'),
        ]

    def __str__(self):
        return f'{self.category} en {self.element}'


class Path(Provenance):
    """Tramo de la red de circulación tal como llega de la fuente; la conectividad no se asume."""
    zone = models.ForeignKey(Zone, on_delete=models.PROTECT, related_name='paths', db_column='ZONA_ID')
    path_type = models.CharField(max_length=20, choices=PathType.choices, db_column='TIPO')
    osm_class = models.CharField(max_length=30, blank=True, db_column='CLASE_OSM')
    surface = models.CharField(max_length=30, blank=True, db_column='SUPERFICIE')
    name = models.CharField(max_length=200, blank=True, db_column='NOMBRE')
    geometry = models.LineStringField(srid=4326, db_column='GEOMETRIA')

    class Meta:
        db_table = 'SENDERO'
        ordering = ['zone_id', 'id']
        constraints = [
            models.UniqueConstraint(
                fields=['source', 'source_ref'], condition=~Q(source_ref=''), name='UQ_SENDERO_FUENTE_ID_ORIGEN'),
            models.CheckConstraint(name='CK_SENDERO_GEOMETRIA_VALIDA', condition=Q(IsValid('geometry'))),
        ]

    def __str__(self):
        return self.name or f'Sendero {self.source_ref or self.pk}'

    def clean(self):
        errors = self.provenance_errors() | _geometry_errors(self.geometry, 'geometry', ('LineString',))
        if errors:
            raise ValidationError(errors)
