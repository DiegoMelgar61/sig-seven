"""Comparación exploratoria entre referencias (dejar una fuera). No es una evaluación de precisión."""
from .ranking import rank_places


def leave_one_out(index, top_k=3):
    """Consulta cada referencia contra las demás. Las referencias no son un conjunto independiente:
    los casi-duplicados del mismo lugar hacen que el resultado sea optimista."""
    rows = []
    for position, ref in enumerate(index.references):
        matches = [m for m in index.search(index.vectors[position]) if m.reference.image_id != ref.image_id]
        candidates = rank_places(matches, top_k=top_k)
        own = next((c.similarity for c in candidates if c.qid == ref.qid), None)
        rows.append({'image_id': ref.image_id, 'qid': ref.qid, 'name': ref.poi_name,
                     'top1_qid': candidates[0].qid if candidates else None,
                     'top1_name': candidates[0].name if candidates else None,
                     'top1_similarity': candidates[0].similarity if candidates else None,
                     'own_similarity': own,
                     'margin': (candidates[0].similarity - candidates[1].similarity) if len(candidates) > 1 else None})
    return rows
