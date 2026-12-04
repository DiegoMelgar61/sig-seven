"""Agrupación de coincidencias por lugar y ranking de candidatos."""
from .contracts import Candidate

SUPPORTING_PER_CANDIDATE = 3


def rank_places(matches, top_k=5, supporting=SUPPORTING_PER_CANDIDATE):
    """Agrupa por POI y ordena por la mejor similitud de cada lugar.

    Se usa el máximo, no la suma ni el conteo: un lugar con más fotos o con casi-duplicados
    no acumula puntaje por cantidad.
    """
    groups = {}
    for match in matches:
        ref = match.reference
        groups.setdefault(ref.qid, []).append(match)
    candidates = []
    for qid, group in groups.items():
        group.sort(key=lambda m: m.similarity, reverse=True)
        ref = group[0].reference
        candidates.append(Candidate(poi_id=ref.poi_id, qid=qid, name=ref.poi_name, similarity=group[0].similarity,
                                    references_in_index=len(group), supporting=group[:supporting]))
    # Desempate determinista por QID
    candidates.sort(key=lambda c: (-c.similarity, c.qid))
    return candidates[:top_k]
