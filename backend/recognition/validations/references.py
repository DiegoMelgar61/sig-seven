"""Comprueba cada referencia contra la base y el archivo físico. No corrige ni modifica nada."""
import hashlib
from pathlib import Path

from poi.models import ALLOWED_IMAGE_LICENSES, CurationStatus, ImagePurpose, PoiImage, SourceKind


def check_references(references, media_root):
    """Devuelve {image_id: [problemas]} solo para las referencias con problemas."""
    images = PoiImage.objects.select_related('poi').prefetch_related('poi__sources').in_bulk(
        [r.image_id for r in references])
    problems = {}
    for ref in references:
        found = _check(ref, images.get(ref.image_id), Path(media_root))
        if found:
            problems[ref.image_id] = found
    return problems


def _check(ref, image, media_root):
    if image is None:
        return ['La foto no existe en POI_IMAGEN.']
    found = []
    if image.purpose != ImagePurpose.REFERENCE:
        found.append(f'Finalidad {image.purpose}, se esperaba REFERENCIA.')
    if image.curation_status != CurationStatus.APPROVED:
        found.append(f'Estado {image.curation_status}, se esperaba APROBADA.')
    if image.license not in ALLOWED_IMAGE_LICENSES:
        found.append(f'Licencia {image.license} no permitida.')
    if image.file.name != ref.file or image.sha256 != ref.sha256:
        found.append('El archivo o el SHA-256 del manifiesto no coinciden con la base.')
    qids = {s.external_id for s in image.poi.sources.all() if s.source == SourceKind.WIKIDATA} if image.poi else set()
    if ref.qid not in qids:
        found.append(f'El POI de la foto no corresponde a {ref.qid}.')
    path = media_root / ref.file
    if not path.is_file():
        found.append(f'Falta el archivo {ref.file}.')
    elif _sha256(path) != ref.sha256:
        found.append(f'El SHA-256 de {ref.file} no coincide.')
    return found


def _sha256(path):
    with open(path, 'rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()
