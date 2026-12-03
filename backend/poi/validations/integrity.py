"""Comprobaciones de integridad del catálogo; solo lectura."""
from django.db import connection

from ..models import (ALLOWED_IMAGE_LICENSES, Category, CurationStatus, ImagePurpose, LocationStatus, Poi,
                      PoiImage)
from ..services.image_hash import hamming

# Envolvente amplia del área metropolitana de Santa Cruz; fuera de ella se avisa, no se rechaza
CITY_BBOX = {'min_lon': -63.40, 'max_lon': -62.95, 'min_lat': -18.00, 'max_lat': -17.55}
NEAR_DUPLICATE_BITS = 10
ERROR, WARNING = 'ERROR', 'AVISO'


def check_postgis():
    with connection.cursor() as cursor:
        cursor.execute('SELECT postgis_full_version()')
        return cursor.fetchone()[0]


def check_pois():
    problems = []
    for poi in Poi.objects.prefetch_related('sources'):
        x, y = poi.location.x, poi.location.y
        if not (-180 <= x <= 180 and -90 <= y <= 90):
            problems.append((ERROR, f'POI #{poi.pk}: coordenada fuera de rango WGS84 ({x}, {y})'))
        elif not (CITY_BBOX['min_lon'] <= x <= CITY_BBOX['max_lon']
                  and CITY_BBOX['min_lat'] <= y <= CITY_BBOX['max_lat']):
            problems.append((WARNING, f'POI #{poi.pk}: fuera del área de Santa Cruz; ¿lat/lon invertidas?'))
        if poi.category not in Category.values:
            problems.append((ERROR, f'POI #{poi.pk}: categoría desconocida {poi.category!r}'))
        if not poi.sources.all():
            problems.append((WARNING, f'POI #{poi.pk} «{poi.name}»: sin fuente registrada'))
        if poi.location_status == LocationStatus.VERIFIED and not poi.location_evidence:
            problems.append((ERROR, f'POI #{poi.pk}: verificado sin evidencia'))
    return problems


def check_images():
    problems = []
    for image in PoiImage.objects.filter(curation_status=CurationStatus.APPROVED):
        if image.license not in ALLOWED_IMAGE_LICENSES:
            problems.append((ERROR, f'Imagen #{image.pk}: aprobada con licencia no permitida ({image.license})'))
        if not image.author or not image.attribution:
            problems.append((ERROR, f'Imagen #{image.pk}: aprobada sin autor o atribución'))
        if not image.file:
            problems.append((WARNING, f'Imagen #{image.pk}: aprobada y todavía sin archivo descargado'))
    return problems + check_evaluation_leaks()


def check_evaluation_leaks():
    """Una foto de evaluación no debe parecerse a una de referencia ni compartir autor de carga."""
    problems = []
    usable = PoiImage.objects.exclude(curation_status=CurationStatus.REJECTED)
    references = list(usable.filter(purpose=ImagePurpose.REFERENCE))
    evaluations = list(usable.exclude(purpose=ImagePurpose.REFERENCE))
    # ponytail: comparación O(n·m); con miles de imágenes usar un índice BK-tree o pgvector
    for evaluation in evaluations:
        for reference in references:
            if (evaluation.perceptual_hash and reference.perceptual_hash
                    and hamming(evaluation.perceptual_hash, reference.perceptual_hash) <= NEAR_DUPLICATE_BITS):
                problems.append((ERROR, f'Imagen #{evaluation.pk} ({evaluation.purpose}) casi duplicada '
                                        f'de la referencia #{reference.pk}'))
            if (evaluation.uploader and evaluation.uploader == reference.uploader
                    and evaluation.poi_id == reference.poi_id):
                # Blueprint §6.3: la independencia es obligatoria, no un aviso
                problems.append((ERROR, f'Imagen #{evaluation.pk}: mismo cargador que la referencia '
                                        f'#{reference.pk} del mismo POI'))
    return problems


def run_all():
    return check_pois() + check_images()
