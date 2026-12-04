"""Métricas de evaluación con numerador, denominador e intervalo de Wilson al 95 %."""
import math
import statistics
from collections import Counter

from .contracts import EvaluationCategory, Outcome

Z95 = 1.96


def proportion(k, n):
    """k de n con intervalo de Wilson; con n = 0 no hay estimación."""
    if n == 0:
        return {'k': 0, 'n': 0, 'rate': None, 'ci95': None}
    p = k / n
    center = (p + Z95 ** 2 / (2 * n)) / (1 + Z95 ** 2 / n)
    half = Z95 * math.sqrt(p * (1 - p) / n + Z95 ** 2 / (4 * n ** 2)) / (1 + Z95 ** 2 / n)
    return {'k': k, 'n': n, 'rate': round(p, 4), 'ci95': [round(max(0.0, center - half), 4),
                                                          round(min(1.0, center + half), 4)]}


def _predicted(row):
    # En la matriz, una abstención cuenta como su propio resultado, no como un lugar
    return row['top_qids'][0] if row['outcome'] == Outcome.IDENTIFIED else row['outcome']


def _usable(rows, include_flagged):
    return [r for r in rows if not r['error'] and (include_flagged or not r['flags'])]


def summarize(rows, include_flagged=False):
    """Resumen de un subconjunto (normalmente un split). Ignora filas con error y, salvo pedido, con alerta."""
    usable = _usable(rows, include_flagged)
    known = [r for r in usable if r['category'] == EvaluationCategory.KNOWN]
    unknown = [r for r in usable if r['category'] == EvaluationCategory.OUT_OF_CATALOG]
    outcomes_known = Counter(r['outcome'] for r in known)
    outcomes_unknown = Counter(r['outcome'] for r in unknown)
    identified = [r for r in known if r['outcome'] == Outcome.IDENTIFIED]
    confusion = {}
    for row in known:
        cell = confusion.setdefault(row['truth_qid'], {})
        cell[_predicted(row)] = cell.get(_predicted(row), 0) + 1
    times = [r['time_ms'] for r in usable]
    by_tag = {}
    for tag in sorted({t for r in known for t in r['tags']}):
        tagged = [r for r in known if tag in r['tags']]
        by_tag[tag] = proportion(sum(r['correct_top1'] for r in tagged), len(tagged))
    return {
        'photos': {'total': len(rows), 'usable': len(usable), 'with_error': sum(bool(r['error']) for r in rows),
                   'flagged': sum(bool(r['flags']) and not r['error'] for r in rows)},
        'known': {
            'top1': proportion(sum(r['correct_top1'] for r in known), len(known)),
            'top3': proportion(sum(r['truth_qid'] in r['top_qids'][:3] for r in known), len(known)),
            'identified_correct': proportion(sum(r['top_qids'][0] == r['truth_qid'] for r in identified), len(known)),
            'identified_wrong': proportion(sum(r['top_qids'][0] != r['truth_qid'] for r in identified), len(known)),
            'ambiguous': proportion(outcomes_known[Outcome.AMBIGUOUS], len(known)),
            'abstention': proportion(outcomes_known[Outcome.AMBIGUOUS] + outcomes_known[Outcome.INSUFFICIENT],
                                     len(known)),
            'confusion': confusion,
            'top1_by_tag': by_tag,
        },
        'out_of_catalog': {
            'false_identification': proportion(outcomes_unknown[Outcome.IDENTIFIED], len(unknown)),
            'rejected': proportion(outcomes_unknown[Outcome.INSUFFICIENT], len(unknown)),
            'ambiguous': proportion(outcomes_unknown[Outcome.AMBIGUOUS], len(unknown)),
        },
        'time_ms': {'mean': round(statistics.fmean(times), 1) if times else None,
                    'median': round(statistics.median(times), 1) if times else None},
    }


def sweep_thresholds(rows, similarities, margins, include_flagged=False):
    """Compara umbrales candidatos SOLO sobre filas de VALIDACION. No modifica la política activa."""
    usable = _usable(rows, include_flagged)
    if any(r['split'] != 'VALIDACION' for r in usable):
        raise ValueError('El barrido de umbrales solo admite fotos de VALIDACION.')
    known = [r for r in usable if r['category'] == EvaluationCategory.KNOWN]
    unknown = [r for r in usable if r['category'] == EvaluationCategory.OUT_OF_CATALOG]

    def accepted(row, s, m):
        return row['top1_similarity'] >= s and (row['margin'] is None or row['margin'] >= m)
    table = []
    for s in similarities:
        for m in margins:
            hits = [r for r in known if accepted(r, s, m)]
            table.append({
                'min_similarity': s, 'min_margin': m,
                'known_accepted': proportion(len(hits), len(known)),
                'known_accepted_correct': proportion(sum(r['correct_top1'] for r in hits), len(hits)),
                'out_of_catalog_accepted': proportion(sum(accepted(r, s, m) for r in unknown), len(unknown)),
            })
    return table
