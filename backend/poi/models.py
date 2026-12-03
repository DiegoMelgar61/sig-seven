from django.contrib.gis.db import models
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils import timezone

# Licencias aceptadas para fotografías del catálogo (identificadores SPDX o PD)
ALLOWED_IMAGE_LICENSES = (
    'CC0-1.0', 'PD',
    'CC-BY-2.0', 'CC-BY-2.5', 'CC-BY-3.0', 'CC-BY-4.0',
    'CC-BY-SA-2.0', 'CC-BY-SA-2.5', 'CC-BY-SA-3.0', 'CC-BY-SA-4.0',
)


class Category(models.TextChoices):
    # Catálogo controlado y ampliable: agregar un valor no requiere tabla nueva
    RELIGIOUS = 'RELIGIOSO', 'Religioso'
    MONUMENT = 'MONUMENTO', 'Monumento'
    BUILDING = 'EDIFICIO', 'Edificio'
    CULTURAL = 'CULTURAL', 'Cultural'
    MUSEUM = 'MUSEO', 'Museo'
    SQUARE = 'PLAZA', 'Plaza'
    PARK = 'PARQUE', 'Parque'
    COMMERCIAL = 'COMERCIAL', 'Comercial'
    TRANSPORT = 'TRANSPORTE', 'Transporte'
    EDUCATION = 'EDUCATIVO', 'Educativo'
    HEALTH = 'SALUD', 'Salud'
    GOVERNMENT = 'GUBERNAMENTAL', 'Gubernamental'
    SPORTS = 'DEPORTIVO', 'Deportivo'
    ENTERTAINMENT = 'ENTRETENIMIENTO', 'Entretenimiento'
    OTHER = 'OTRO', 'Otro'


class SourceKind(models.TextChoices):
    WIKIDATA = 'WIKIDATA', 'Wikidata'
    OSM = 'OSM', 'OpenStreetMap'
    FIELD = 'CAMPO', 'Relevamiento de campo'
    OFFICIAL = 'OFICIAL', 'Fuente oficial'


class LocationStatus(models.TextChoices):
    PROVISIONAL = 'PROVISIONAL', 'Provisional'
    VERIFIED = 'VERIFICADA', 'Verificada'
    REJECTED = 'RECHAZADA', 'Rechazada'


class VerificationMethod(models.TextChoices):
    FIELD_GPS = 'GPS_CAMPO', 'GPS en campo'
    MAP_REVIEW = 'REVISION_CARTOGRAFICA', 'Revisión cartográfica'
    OFFICIAL_SOURCE = 'FUENTE_OFICIAL', 'Fuente oficial'


class HeritageStatus(models.TextChoices):
    NOT_EVALUATED = 'NO_EVALUADO', 'No evaluado'
    SECONDARY_SOURCE = 'FUENTE_SECUNDARIA', 'Fuente secundaria (no oficial)'
    OFFICIAL = 'CONFIRMADO_OFICIAL', 'Confirmado por fuente oficial'
    NOT_HERITAGE = 'NO_PATRIMONIAL', 'No patrimonial'


class Poi(models.Model):
    name = models.CharField(max_length=200, db_column='NOMBRE')
    category = models.CharField(max_length=30, choices=Category.choices, db_column='CATEGORIA')
    year = models.PositiveIntegerField(null=True, blank=True, db_column='ANIO')
    description = models.TextField(blank=True, db_column='DESCRIPCION')
    # Foto de presentación de la app; el conjunto de IA vive en POI_IMAGEN
    image = models.ImageField(upload_to='poi/', null=True, blank=True, db_column='IMAGEN_PRESENTACION')
    # Coordenada representativa del lugar. SRID 4326 = WGS84. Orden: (lon, lat).
    location = models.PointField(srid=4326, db_column='UBICACION')
    location_source = models.CharField(
        max_length=20, choices=SourceKind.choices, blank=True, db_column='FUENTE_UBICACION')
    location_status = models.CharField(
        max_length=20, choices=LocationStatus.choices, default=LocationStatus.PROVISIONAL,
        db_column='ESTADO_UBICACION')
    location_verification_method = models.CharField(
        max_length=30, choices=VerificationMethod.choices, blank=True,
        db_column='METODO_VERIFICACION_UBICACION')
    # Precisión del dispositivo en metros; solo obligatoria si se verificó con GPS
    location_accuracy_m = models.DecimalField(
        max_digits=6, decimal_places=1, null=True, blank=True, db_column='PRECISION_UBICACION_M')
    location_verified_at = models.DateTimeField(
        null=True, blank=True, db_column='FECHA_VERIFICACION_UBICACION')
    location_evidence = models.TextField(blank=True, db_column='EVIDENCIA_UBICACION')
    # Atributo opcional: un POI no necesita ser patrimonial
    heritage_status = models.CharField(
        max_length=20, choices=HeritageStatus.choices, default=HeritageStatus.NOT_EVALUATED,
        db_column='ESTADO_PATRIMONIAL')
    heritage_reference = models.TextField(blank=True, db_column='REFERENCIA_PATRIMONIAL')
    # Caché del texto generado por Gemini, para no gastar cuota.
    ai_story = models.TextField(blank=True, db_column='HISTORIA_IA')
    created_at = models.DateTimeField(default=timezone.now, editable=False, db_column='FECHA_CREACION')
    updated_at = models.DateTimeField(auto_now=True, db_column='FECHA_ACTUALIZACION')

    class Meta:
        db_table = 'POI'
        ordering = ['name']
        constraints = [
            models.CheckConstraint(
                name='CK_POI_UBICACION_VERIFICADA',
                condition=~Q(location_status=LocationStatus.VERIFIED)
                | (~Q(location_verification_method='') & Q(location_verified_at__isnull=False)),
            ),
            models.CheckConstraint(
                name='CK_POI_GPS_CON_PRECISION',
                condition=~Q(location_verification_method=VerificationMethod.FIELD_GPS)
                | Q(location_accuracy_m__isnull=False),
            ),
            models.CheckConstraint(
                name='CK_POI_PRECISION_POSITIVA',
                condition=Q(location_accuracy_m__isnull=True) | Q(location_accuracy_m__gt=0),
            ),
            models.CheckConstraint(
                name='CK_POI_PATRIMONIO_OFICIAL',
                condition=~Q(heritage_status=HeritageStatus.OFFICIAL) | ~Q(heritage_reference=''),
            ),
        ]

    def __str__(self):
        return self.name

    @property
    def is_verified(self):
        # Contrato API 'verified': identidad y ubicación verificadas
        return self.location_status == LocationStatus.VERIFIED

    def clean(self):
        errors = {}
        if self.location_status == LocationStatus.VERIFIED:
            if not self.location_verification_method:
                errors['location_verification_method'] = 'Obligatorio para verificar la ubicación.'
            if not self.location_verified_at:
                errors['location_verified_at'] = 'Obligatorio para verificar la ubicación.'
            if not self.location_evidence:
                errors['location_evidence'] = 'Se requiere la evidencia de la verificación.'
        if (self.location_verification_method == VerificationMethod.FIELD_GPS
                and self.location_accuracy_m is None):
            errors['location_accuracy_m'] = 'Obligatoria cuando se verifica con GPS de campo.'
        if self.heritage_status == HeritageStatus.OFFICIAL and not self.heritage_reference:
            errors['heritage_reference'] = 'Se requiere la norma o documento oficial.'
        if self.location and not (-180 <= self.location.x <= 180 and -90 <= self.location.y <= 90):
            errors['location'] = 'Coordenada fuera de rango WGS84 (lon, lat).'
        if errors:
            raise ValidationError(errors)


class MatchMethod(models.TextChoices):
    DIRECT_ID = 'IDENTIFICADOR_DIRECTO', 'Identificador directo'
    WIKIDATA_TAG = 'ETIQUETA_WIKIDATA', 'Etiqueta wikidata en OSM'
    NAME = 'NOMBRE', 'Coincidencia por nombre'
    MANUAL = 'MANUAL', 'Asociación manual'


class MatchStatus(models.TextChoices):
    CONFIRMED = 'CONFIRMADA', 'Confirmada'
    PENDING = 'PENDIENTE_REVISION', 'Pendiente de revisión'
    REJECTED = 'RECHAZADA', 'Rechazada'


class PoiSource(models.Model):
    poi = models.ForeignKey(Poi, on_delete=models.CASCADE, related_name='sources', db_column='POI_ID')
    source = models.CharField(max_length=20, choices=SourceKind.choices, db_column='FUENTE')
    external_id = models.CharField(max_length=100, db_column='ID_EXTERNO')
    match_method = models.CharField(max_length=30, choices=MatchMethod.choices, db_column='METODO_ASOCIACION')
    match_status = models.CharField(
        max_length=20, choices=MatchStatus.choices, default=MatchStatus.PENDING, db_column='ESTADO_ASOCIACION')
    source_url = models.URLField(max_length=500, db_column='URL_ORIGEN')
    source_revision = models.CharField(max_length=40, blank=True, db_column='REVISION_ORIGEN')
    retrieved_at = models.DateTimeField(db_column='FECHA_CONSULTA')
    # Instantánea normalizada de lo leído (incluye alias para futuras búsquedas)
    source_data = models.JSONField(default=dict, db_column='DATOS_ORIGEN')
    data_license = models.CharField(max_length=40, db_column='LICENCIA_DATOS')

    class Meta:
        db_table = 'POI_FUENTE'
        ordering = ['poi_id', 'source', 'external_id']
        constraints = [
            models.UniqueConstraint(fields=['source', 'external_id'], name='UQ_POI_FUENTE_FUENTE_ID_EXTERNO'),
        ]

    def __str__(self):
        return f'{self.source}:{self.external_id}'


class ImagePurpose(models.TextChoices):
    REFERENCE = 'REFERENCIA', 'Referencia'
    EVALUATION = 'EVALUACION', 'Evaluación'
    OUT_OF_CATALOG = 'FUERA_CATALOGO', 'Fuera de catálogo'


class ImageOrigin(models.TextChoices):
    COMMONS = 'COMMONS', 'Wikimedia Commons'
    FIELD = 'CAMPO', 'Fotografía propia de campo'


class CurationStatus(models.TextChoices):
    PENDING = 'PENDIENTE', 'Pendiente'
    APPROVED = 'APROBADA', 'Aprobada'
    REJECTED = 'RECHAZADA', 'Rechazada'


class RejectionReason(models.TextChoices):
    INTERIOR = 'INTERIOR', 'Interior'
    PEOPLE = 'PERSONAS', 'Personas identificables'
    DUPLICATE = 'DUPLICADO', 'Duplicado o casi duplicado'
    LOW_RESOLUTION = 'BAJA_RESOLUCION', 'Baja resolución'
    NOT_DEPICTED = 'NO_REPRESENTA', 'No representa el lugar'
    LICENSE = 'LICENCIA', 'Licencia no válida'
    OTHER = 'OTRO', 'Otro'


class PoiImage(models.Model):
    # Nulo solo para fotos fuera de catálogo (sin POI falso)
    poi = models.ForeignKey(
        Poi, on_delete=models.PROTECT, null=True, blank=True, related_name='images', db_column='POI_ID')
    purpose = models.CharField(max_length=20, choices=ImagePurpose.choices, db_column='FINALIDAD')
    origin = models.CharField(max_length=20, choices=ImageOrigin.choices, db_column='ORIGEN')
    commons_pageid = models.BigIntegerField(null=True, blank=True, db_column='COMMONS_PAGEID')
    source_title = models.CharField(max_length=300, blank=True, db_column='TITULO_ORIGEN')
    source_url = models.URLField(max_length=500, blank=True, db_column='URL_ORIGEN')
    file_url = models.URLField(max_length=500, blank=True, db_column='URL_ARCHIVO')
    author = models.CharField(max_length=300, db_column='AUTOR')
    uploader = models.CharField(max_length=200, blank=True, db_column='CARGADOR')
    attribution = models.TextField(db_column='ATRIBUCION')
    license = models.CharField(max_length=40, db_column='LICENCIA')
    license_url = models.URLField(max_length=300, blank=True, db_column='URL_LICENCIA')
    captured_at = models.DateTimeField(null=True, blank=True, db_column='FECHA_CAPTURA')
    # Dónde estaba la cámara; nunca reemplaza la ubicación del POI
    capture_location = models.PointField(srid=4326, null=True, blank=True, db_column='UBICACION_CAPTURA')
    width_px = models.PositiveIntegerField(null=True, blank=True, db_column='ANCHO_PX')
    height_px = models.PositiveIntegerField(null=True, blank=True, db_column='ALTO_PX')
    source_sha1 = models.CharField(max_length=40, blank=True, db_column='HASH_SHA1_ORIGEN')
    sha256 = models.CharField(max_length=64, null=True, blank=True, db_column='HASH_SHA256')
    perceptual_hash = models.CharField(max_length=16, blank=True, db_column='HASH_PERCEPTUAL')
    file = models.FileField(upload_to='catalog/', blank=True, db_column='ARCHIVO')
    curation_status = models.CharField(
        max_length=20, choices=CurationStatus.choices, default=CurationStatus.PENDING,
        db_column='ESTADO_CURACION')
    rejection_reason = models.CharField(
        max_length=30, choices=RejectionReason.choices, blank=True, db_column='MOTIVO_RECHAZO')
    curation_notes = models.TextField(blank=True, db_column='NOTAS_CURACION')
    created_at = models.DateTimeField(default=timezone.now, editable=False, db_column='FECHA_CREACION')

    class Meta:
        db_table = 'POI_IMAGEN'
        ordering = ['poi_id', 'purpose', 'id']
        constraints = [
            models.CheckConstraint(
                name='CK_POI_IMAGEN_FINALIDAD_POI',
                condition=(Q(purpose=ImagePurpose.OUT_OF_CATALOG) & Q(poi__isnull=True))
                | (~Q(purpose=ImagePurpose.OUT_OF_CATALOG) & Q(poi__isnull=False)),
            ),
            models.CheckConstraint(
                name='CK_POI_IMAGEN_RECHAZO_MOTIVO',
                condition=~Q(curation_status=CurationStatus.REJECTED) | ~Q(rejection_reason=''),
            ),
            models.CheckConstraint(
                name='CK_POI_IMAGEN_COMMONS_PAGEID',
                condition=~Q(origin=ImageOrigin.COMMONS) | Q(commons_pageid__isnull=False),
            ),
            models.CheckConstraint(
                name='CK_POI_IMAGEN_APROBADA_ATRIBUCION',
                condition=~Q(curation_status=CurationStatus.APPROVED)
                | (~Q(author='') & ~Q(attribution='') & ~Q(license='')),
            ),
            models.UniqueConstraint(
                fields=['commons_pageid'], condition=Q(commons_pageid__isnull=False),
                name='UQ_POI_IMAGEN_COMMONS_PAGEID'),
            models.UniqueConstraint(
                fields=['sha256'], condition=Q(sha256__isnull=False), name='UQ_POI_IMAGEN_HASH_SHA256'),
            models.UniqueConstraint(
                fields=['source_sha1'], condition=~Q(source_sha1=''), name='UQ_POI_IMAGEN_HASH_SHA1_ORIGEN'),
        ]
        indexes = [
            models.Index(fields=['poi', 'purpose', 'curation_status'], name='IX_POI_IMAGEN_POI_FINALIDAD'),
        ]

    def __str__(self):
        return self.source_title or f'Imagen {self.pk}'

    def clean(self):
        errors = {}
        if (self.purpose == ImagePurpose.OUT_OF_CATALOG) != (self.poi_id is None):
            errors['poi'] = 'Solo las fotos fuera de catálogo van sin POI, y solo ellas.'
        if self.curation_status == CurationStatus.APPROVED:
            if self.license not in ALLOWED_IMAGE_LICENSES:
                errors['license'] = 'Licencia no permitida para aprobar.'
            if not self.author or not self.attribution:
                errors['attribution'] = 'Autor y atribución son obligatorios para aprobar.'
        if self.curation_status == CurationStatus.REJECTED and not self.rejection_reason:
            errors['rejection_reason'] = 'Se requiere el motivo del rechazo.'
        if errors:
            raise ValidationError(errors)
