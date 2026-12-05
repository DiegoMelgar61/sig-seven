"""Registro de imágenes de Commons (siempre PENDIENTE) y descarga controlada de las aprobadas."""
import hashlib
import io
from dataclasses import dataclass
from pathlib import PurePosixPath

from django.contrib.gis.geos import Point
from django.core.files.base import ContentFile
from django.db import transaction
from PIL import Image, ImageOps

from ..integrations import commons, http
from ..models import ALLOWED_IMAGE_LICENSES, CurationStatus, ImageOrigin, ImagePurpose, PoiImage
from ..services.image_hash import dhash

REGISTER, EXISTS, DUPLICATE, SKIPPED = 'REGISTRAR', 'YA_REGISTRADA', 'DUPLICADA', 'OMITIDA'
DEFAULT_MAX_BYTES = 25 * 1024 * 1024
EXTENSIONS = {'image/jpeg': '.jpg', 'image/png': '.png'}
ALLOWED_DOWNLOAD_HOSTS = frozenset({'upload.wikimedia.org'})


@dataclass
class ImageDecision:
    image: commons.CommonsImage
    action: str
    reason: str = ''


def plan_registration(qid, commons_category, *, fetch_json=None, pause=None, claimed=None):
    """Decide qué archivos registrar; no escribe nada.

    'claimed' trae pageid y SHA-1 ya planificados para otros lugares del mismo lote (ver claim),
    para que el dry-run detecte los mismos duplicados que detectaría --apply.
    """
    kwargs = {'fetch_json': fetch_json or http.fetch_json} | ({'pause': pause} if pause else {})
    claimed = claimed or {'pageids': set(), 'sha1': set()}
    pageids = set(commons.depicts_files(qid, **kwargs))
    if commons_category:
        pageids |= set(commons.category_files(commons_category, **kwargs))
    infos = commons.image_infos(pageids, **kwargs)
    known_pageids = set(PoiImage.objects.filter(commons_pageid__in=infos).values_list('commons_pageid', flat=True))
    known_pageids |= claimed['pageids']
    known_sha1 = set(PoiImage.objects.exclude(source_sha1='').values_list('source_sha1', flat=True))
    known_sha1 |= claimed['sha1']
    decisions = []
    for image in sorted(infos.values(), key=lambda i: i.pageid):
        if image.pageid in known_pageids:
            other = 'asignada a otro lugar del lote' if image.pageid in claimed['pageids'] else ''
            decisions.append(ImageDecision(image, EXISTS, other))
        elif image.sha1 and image.sha1 in known_sha1:
            decisions.append(ImageDecision(image, DUPLICATE, 'mismo SHA-1 que otra imagen'))
        elif reason := image.ineligibility():
            decisions.append(ImageDecision(image, SKIPPED, reason))
        else:
            decisions.append(ImageDecision(image, REGISTER))
            known_sha1.add(image.sha1)
    return decisions


def claim(claimed, decisions):
    """Reserva para el resto del lote lo que efectivamente se registraría."""
    for decision in decisions:
        if decision.action == REGISTER:
            claimed['pageids'].add(decision.image.pageid)
            claimed['sha1'].add(decision.image.sha1)


def _capture_point(image):
    if image.lat is None or image.lon is None:
        return None
    if not (-90 <= image.lat <= 90 and -180 <= image.lon <= 180):
        return None
    return Point(image.lon, image.lat, srid=4326)


def apply_registration(poi, decisions):
    """Crea las filas PENDIENTE como referencia; la aprobación es siempre humana."""
    created = 0
    with transaction.atomic():
        for decision in decisions:
            if decision.action != REGISTER:
                continue
            image = decision.image
            notes = f'Restricciones declaradas en Commons: {image.restrictions}' if image.restrictions else ''
            PoiImage.objects.create(
                poi=poi, purpose=ImagePurpose.REFERENCE, origin=ImageOrigin.COMMONS,
                commons_pageid=image.pageid, source_title=image.title[:300],
                source_url=image.description_url, file_url=image.file_url, author=image.author,
                uploader=image.uploader, attribution=image.attribution, license=image.license,
                license_url=image.license_url, captured_at=image.captured_at,
                capture_location=_capture_point(image), width_px=image.width or None,
                height_px=image.height or None, source_sha1=image.sha1,
                curation_status=CurationStatus.PENDING, curation_notes=notes)
            created += 1
    return created


def downloadable(queryset=None):
    """Solo imágenes aprobadas, con licencia permitida, URL y todavía sin archivo."""
    queryset = PoiImage.objects.all() if queryset is None else queryset
    return (queryset.filter(curation_status=CurationStatus.APPROVED, license__in=ALLOWED_IMAGE_LICENSES, file='')
            .exclude(file_url=''))


def download_image(row, *, fetch_bytes=http.fetch_bytes, max_bytes=DEFAULT_MAX_BYTES):
    """Descarga, verifica integridad y contenido, y guarda el archivo; lanza ValueError si no es válido."""
    data = fetch_bytes(row.file_url, max_bytes=max_bytes, allowed_hosts=ALLOWED_DOWNLOAD_HOSTS)
    if row.source_sha1 and hashlib.sha1(data).hexdigest() != row.source_sha1:
        raise ValueError('el SHA-1 descargado no coincide con Commons')
    try:
        with Image.open(io.BytesIO(data)) as probe:
            probe.verify()
        with Image.open(io.BytesIO(data)) as image:
            # Las cámaras de celular generan JPEG multiimagen (MPO): sigue siendo JPEG
            mime = 'image/jpeg' if image.format == 'MPO' else Image.MIME.get(image.format, '')
            width, height = image.size
            # El hash perceptual se calcula con la orientación EXIF aplicada, como se ve la foto
            perceptual = dhash(ImageOps.exif_transpose(image))
    except (OSError, SyntaxError, Image.DecompressionBombError) as error:
        raise ValueError(f'no es una imagen decodificable ({error})') from error
    if mime not in EXTENSIONS:
        raise ValueError(f'formato no permitido ({mime or "desconocido"})')
    sha256 = hashlib.sha256(data).hexdigest()
    if PoiImage.objects.filter(sha256=sha256).exclude(pk=row.pk).exists():
        raise ValueError('ya existe una imagen con el mismo SHA-256')
    folder = f'poi_{row.poi_id}' if row.poi_id else 'fuera_catalogo'
    name = str(PurePosixPath(folder) / f'{row.commons_pageid or row.pk}{EXTENSIONS[mime]}')
    row.sha256, row.perceptual_hash, row.width_px, row.height_px = sha256, perceptual, width, height
    row.file.save(name, ContentFile(data), save=False)
    try:
        row.save(update_fields=['sha256', 'perceptual_hash', 'width_px', 'height_px', 'file'])
    except Exception:
        # Sin fila no queda archivo huérfano
        row.file.delete(save=False)
        raise
    return row
