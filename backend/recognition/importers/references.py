"""Lectura del manifiesto del dataset y vínculo de cada foto con su POI (solo lectura)."""
import json
from pathlib import Path

from poi.models import PoiImage

from ..services.contracts import Reference

REQUIRED_FIELDS = ('imagen_id', 'poi_wikidata', 'poi_nombre', 'archivo', 'hash_sha256')


class ManifestError(ValueError):
    """El manifiesto no se puede leer o le faltan campos obligatorios."""


def read_manifest(path):
    rows = []
    for number, line in enumerate(Path(path).read_text(encoding='utf-8').splitlines(), start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError as error:
            raise ManifestError(f'Línea {number}: JSON inválido') from error
        missing = [f for f in REQUIRED_FIELDS if not row.get(f)]
        if missing:
            raise ManifestError(f'Línea {number}: faltan {", ".join(missing)}')
        rows.append(row)
    return rows


def load_references(path):
    """Referencias del manifiesto; el POI y su nombre se toman de la base cuando la foto existe."""
    rows = read_manifest(path)
    images = PoiImage.objects.select_related('poi').in_bulk([int(r['imagen_id']) for r in rows])
    references = []
    for row in rows:
        image = images.get(int(row['imagen_id']))
        poi = image.poi if image else None
        references.append(Reference(
            image_id=int(row['imagen_id']), poi_id=poi.pk if poi else None, qid=row['poi_wikidata'],
            poi_name=poi.name if poi else row['poi_nombre'], file=row['archivo'], sha256=row['hash_sha256'],
            commons_pageid=row.get('commons_pageid'), license=row.get('licencia', '')))
    return references
