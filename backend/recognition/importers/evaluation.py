"""Incorporación de fotos independientes de evaluación mediante un manifiesto local (sin tablas nuevas)."""
import csv
import hashlib
import json
from dataclasses import asdict
from pathlib import Path

from poi.services.image_hash import dhash

from ..services.contracts import EvaluationCategory, EvaluationPhoto, EvaluationSplit
from ..services.images import InvalidImageError, load_image

DRAFT_NAME = 'evaluation.csv'
MANIFEST_NAME = 'evaluation.jsonl'
DRAFT_COLUMNS = ('photo_id', 'file', 'category', 'split', 'qid', 'place_label', 'tags', 'source', 'authorization',
                 'session', 'notes')
# La evaluación es puramente visual: no se aceptan coordenadas del usuario
LOCATION_FIELDS = frozenset({'lat', 'lon', 'latitude', 'longitude', 'latitud', 'longitud', 'gps', 'location', 'ubicacion'})


class EvaluationManifestError(ValueError):
    """El borrador o el manifiesto de evaluación no se pueden usar."""


def _check_fields(fields, where):
    location = LOCATION_FIELDS & {f.strip().lower() for f in fields}
    if location:
        raise EvaluationManifestError(f'{where}: campos de ubicación no permitidos ({", ".join(sorted(location))}).')


def _photo(row, where):
    try:
        tags = row.get('tags') or ()
        if isinstance(tags, str):
            tags = [t.strip() for t in tags.split(';') if t.strip()]
        return EvaluationPhoto(
            photo_id=str(row['photo_id']).strip(), file=str(row['file']).strip(),
            category=EvaluationCategory(str(row['category']).strip()), split=EvaluationSplit(str(row['split']).strip()),
            qid=(row.get('qid') or '').strip(), place_label=(row.get('place_label') or '').strip(), tags=tuple(tags),
            source=(row.get('source') or '').strip(), authorization=(row.get('authorization') or '').strip(),
            session=(row.get('session') or '').strip(), sha256=(row.get('sha256') or '').strip(),
            perceptual_hash=(row.get('perceptual_hash') or '').strip(), notes=(row.get('notes') or '').strip())
    except KeyError as error:
        raise EvaluationManifestError(f'{where}: falta el campo {error.args[0]}') from error
    except ValueError as error:
        raise EvaluationManifestError(f'{where}: {error}') from error


def file_hashes(path):
    """SHA-256 del archivo y hash perceptual (dHash) de la imagen con la orientación EXIF aplicada."""
    image = load_image(path)  # falla con InvalidImageError si falta o no se decodifica
    with open(path, 'rb') as handle:
        sha256 = hashlib.file_digest(handle, 'sha256').hexdigest()
    return sha256, dhash(image)


def prepare_manifest(draft_path, evaluation_dir):
    """Convierte el borrador CSV (editado a mano) en el manifiesto JSONL con hashes congelados.

    Devuelve (fotos, errores). Con cualquier error no se debe escribir el manifiesto.
    """
    with open(draft_path, newline='', encoding='utf-8-sig') as handle:
        reader = csv.DictReader(handle)
        _check_fields(reader.fieldnames or [], 'Borrador')
        unknown = set(reader.fieldnames or []) - set(DRAFT_COLUMNS)
        if unknown:
            raise EvaluationManifestError(f'Borrador: columnas desconocidas {", ".join(sorted(unknown))}.')
        rows = list(reader)
    photos, errors = [], []
    for number, row in enumerate(rows, start=2):
        try:
            photo = _photo(row, f'Fila {number}')
            sha256, phash = file_hashes(Path(evaluation_dir) / photo.file)
        except (EvaluationManifestError, InvalidImageError) as error:
            errors.append(str(error))
            continue
        photos.append(EvaluationPhoto(**(asdict(photo) | {'sha256': sha256, 'perceptual_hash': phash})))
    return photos, errors


def write_manifest(photos, path):
    lines = [json.dumps(asdict(p) | {'tags': list(p.tags)}, ensure_ascii=False) for p in photos]
    Path(path).write_text('\n'.join(lines) + ('\n' if lines else ''), encoding='utf-8')


def read_manifest(path):
    photos = []
    for number, line in enumerate(Path(path).read_text(encoding='utf-8').splitlines(), start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError as error:
            raise EvaluationManifestError(f'Línea {number}: JSON inválido') from error
        _check_fields(row, f'Línea {number}')
        photos.append(_photo(row, f'Línea {number}'))
    return photos
