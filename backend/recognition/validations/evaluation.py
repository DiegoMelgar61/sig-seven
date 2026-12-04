"""Chequeos de integridad y contaminación del conjunto de evaluación. Solo lee; no corrige nada."""
import hashlib
from pathlib import Path

from poi.services.image_hash import hamming

from ..services.contracts import DIFFICULTY_TAGS, EvaluationCategory, EvaluationSplit

# Umbral orientativo: un dHash cercano delata copias reescaladas o recomprimidas, no recortes ni otras tomas
NEAR_DUPLICATE_BITS = 8


def check_evaluation(photos, evaluation_dir, known_qids, reference_sha256, reference_phash):
    """Devuelve (errores, alertas) por photo_id.

    Errores: la foto no se puede evaluar (falta, hash distinto, copia exacta, datos incoherentes).
    Alertas: posible contaminación; se excluye de las métricas salvo pedido explícito.
    """
    errors, flags = {}, {}
    seen_ids, seen_sha = set(), {}

    def add(target, photo_id, message):
        target.setdefault(photo_id, []).append(message)

    for photo in photos:
        pid = photo.photo_id
        if pid in seen_ids:
            add(errors, pid, 'photo_id repetido.')
        seen_ids.add(pid)
        if photo.category == EvaluationCategory.KNOWN and photo.qid not in known_qids:
            add(errors, pid, f'CONOCIDO con QID "{photo.qid}" fuera del índice.')
        if photo.category == EvaluationCategory.OUT_OF_CATALOG and photo.qid:
            add(errors, pid, 'FUERA_CATALOGO no lleva QID.')
        unknown_tags = set(photo.tags) - DIFFICULTY_TAGS
        if unknown_tags:
            add(errors, pid, f'Etiquetas desconocidas: {", ".join(sorted(unknown_tags))}.')
        if not photo.source or not photo.authorization:
            add(errors, pid, 'Faltan la fuente o la autorización de uso.')
        if Path(photo.file).is_absolute() or '..' in Path(photo.file).parts:
            add(errors, pid, 'La ruta debe ser relativa a la carpeta de evaluación.')
            continue
        path = Path(evaluation_dir) / photo.file
        if not path.is_file():
            add(errors, pid, f'Falta el archivo {photo.file}.')
            continue
        with open(path, 'rb') as handle:
            sha256 = hashlib.file_digest(handle, 'sha256').hexdigest()
        if sha256 != photo.sha256:
            add(errors, pid, 'El SHA-256 no coincide con el manifiesto (archivo cambiado).')
        if sha256 in reference_sha256:
            add(errors, pid, 'Copia exacta de una referencia del índice.')
        if sha256 in seen_sha:
            add(errors, pid, f'Duplicado exacto de {seen_sha[sha256]}.')
        seen_sha.setdefault(sha256, pid)
        if photo.perceptual_hash:
            near = [image_id for image_id, ref_hash in reference_phash.items()
                    if ref_hash and hamming(photo.perceptual_hash, ref_hash) <= NEAR_DUPLICATE_BITS]
            if near:
                add(flags, pid, f'Posible casi-duplicado de referencia(s) {", ".join(map(str, near))} (dHash).')
    _cross_split(photos, flags, add)
    return errors, flags


def _cross_split(photos, flags, add):
    """Alerta si una foto de PRUEBA es casi igual a una de VALIDACION (fuga entre conjuntos)."""
    validation = [p for p in photos if p.split == EvaluationSplit.VALIDATION and p.perceptual_hash]
    for photo in photos:
        if photo.split != EvaluationSplit.TEST or not photo.perceptual_hash:
            continue
        near = [p.photo_id for p in validation if hamming(photo.perceptual_hash, p.perceptual_hash) <= NEAR_DUPLICATE_BITS]
        if near:
            add(flags, photo.photo_id, f'Casi igual a foto(s) de VALIDACION {", ".join(near)}.')
