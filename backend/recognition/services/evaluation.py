"""Ejecución de la evaluación: reutiliza la operación de reconocimiento sobre cada foto independiente."""
import json
from pathlib import Path

from .contracts import EvaluationCategory, Outcome
from .images import InvalidImageError
from .recognition import recognize

TOP_K = 3
# Similitud casi idéntica a una referencia: probable recorte o copia aunque el dHash no lo detecte
DERIVATIVE_SIMILARITY = 0.95


def run(photos, evaluation_dir, index, embedder, experiment, skip=(), derivative_similarity=DERIVATIVE_SIMILARITY):
    """Devuelve una fila por foto. `skip` son photo_id con errores de validación (no se infieren)."""
    rows = []
    for photo in photos:
        row = {'photo_id': photo.photo_id, 'file': photo.file, 'category': str(photo.category),
               'split': str(photo.split), 'truth_qid': photo.qid or None, 'place_label': photo.place_label,
               'tags': list(photo.tags), 'error': None, 'flags': []}
        if photo.photo_id in skip:
            rows.append(row | {'error': 'validación'})
            continue
        try:
            result = recognize(Path(evaluation_dir) / photo.file, index, embedder, experiment, top_k=TOP_K)
        except InvalidImageError as error:
            rows.append(row | {'error': str(error)})
            continue
        top = result.candidates
        row |= {
            'outcome': str(result.decision.outcome),
            'top_qids': [c.qid for c in top],
            'top_similarities': [round(c.similarity, 6) for c in top],
            'top1_similarity': top[0].similarity if top else None,
            'margin': (top[0].similarity - top[1].similarity) if len(top) > 1 else None,
            'nearest_reference': top[0].supporting[0].reference.image_id if top else None,
            'time_ms': result.timings_ms['total'],
        }
        if top and top[0].similarity >= derivative_similarity:
            row['flags'].append(f'Similitud {top[0].similarity:.3f} con la referencia '
                                f'{row["nearest_reference"]}: posible derivado.')
        row['correct_top1'] = (photo.category == EvaluationCategory.KNOWN and bool(top) and top[0].qid == photo.qid)
        row['false_identification'] = (photo.category == EvaluationCategory.OUT_OF_CATALOG
                                       and result.decision.outcome == Outcome.IDENTIFIED)
        rows.append(row)
    return rows


def save_run(directory, rows, summary, metadata):
    """Guarda filas individuales y resumen junto con la configuración y versiones usadas."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / 'results.jsonl').write_text(
        ''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows), encoding='utf-8')
    (directory / 'summary.json').write_text(
        json.dumps({**metadata, 'summary': summary}, ensure_ascii=False, indent=1), encoding='utf-8')
    return directory
