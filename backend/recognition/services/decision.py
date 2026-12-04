"""Interfaz de la política de rechazo. Hoy solo existe una política provisional y experimental."""
from .contracts import Decision, Outcome


def decide(candidates, policy):
    """Clasifica el ranking en identificado, ambiguo o evidencia insuficiente.

    Los umbrales de `policy` no están calibrados: el resultado es exploratorio, no una certeza.
    """
    used = {'min_similarity': policy.min_similarity, 'min_margin': policy.min_margin,
            'experimental': True, 'note': policy.note}
    if not candidates or candidates[0].similarity < policy.min_similarity:
        return Decision(Outcome.INSUFFICIENT, 'La mejor similitud no alcanza el umbral provisional.', used)
    if len(candidates) > 1 and candidates[0].similarity - candidates[1].similarity < policy.min_margin:
        return Decision(Outcome.AMBIGUOUS, 'Los dos primeros lugares están más cerca que el margen provisional.', used)
    return Decision(Outcome.IDENTIFIED, 'Supera el umbral y el margen provisionales.', used)
