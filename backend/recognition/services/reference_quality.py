"""Informe exploratorio de calidad de las referencias para decidir la revisión humana.

No cambia estados ni excluye nada: solo señala candidatas. Los umbrales son orientativos.
"""
from collections import defaultdict

import numpy as np

from poi.services.image_hash import hamming

ISOLATED_BELOW = 0.45  # mejor similitud con su propio lugar
NEAR_DUPLICATE_SIMILARITY = 0.90
NEAR_DUPLICATE_BITS = 8
FEW_REFERENCES = 6
LOW_DIVERSITY_MEAN = 0.80


def analyze(index, perceptual_hashes):
    """Devuelve (filas por referencia, filas por lugar). `perceptual_hashes`: image_id -> dHash."""
    refs, sims = index.references, index.vectors @ index.vectors.T
    by_place = defaultdict(list)
    for i, ref in enumerate(refs):
        by_place[ref.qid].append(i)
    rows = []
    for i, ref in enumerate(refs):
        own = [j for j in by_place[ref.qid] if j != i]
        other = [j for j in range(len(refs)) if refs[j].qid != ref.qid]
        own_best = max((float(sims[i, j]) for j in own), default=None)
        nearest_other = max(other, key=lambda j: sims[i, j], default=None)
        other_best = float(sims[i, nearest_other]) if nearest_other is not None else None
        near = [refs[j].image_id for j in own
                if sims[i, j] >= NEAR_DUPLICATE_SIMILARITY
                or _close_hash(perceptual_hashes.get(ref.image_id), perceptual_hashes.get(refs[j].image_id))]
        reasons = []
        if own_best is not None and own_best < ISOLATED_BELOW:
            reasons.append('aislada')
        if own_best is not None and other_best is not None and other_best > own_best:
            reasons.append(f'confundible con {refs[nearest_other].poi_name}')
        if near:
            reasons.append('casi_duplicada')
        rows.append({'image_id': ref.image_id, 'commons_pageid': ref.commons_pageid, 'qid': ref.qid,
                     'place': ref.poi_name, 'own_best': own_best, 'other_best': other_best,
                     'other_place': refs[nearest_other].poi_name if nearest_other is not None else None,
                     'near_duplicates': near, 'review_reasons': reasons})
    places = []
    for qid, members in by_place.items():
        block = sims[np.ix_(members, members)]
        pairs = block[~np.eye(len(members), dtype=bool)]
        mean = float(pairs.mean()) if pairs.size else None
        notes = []
        if len(members) < FEW_REFERENCES:
            notes.append('pocas_referencias')
        if mean is not None and mean >= LOW_DIVERSITY_MEAN:
            notes.append('poca_diversidad')
        places.append({'qid': qid, 'place': refs[members[0]].poi_name, 'references': len(members),
                       'mean_similarity': mean, 'near_duplicate_pairs': int((pairs >= NEAR_DUPLICATE_SIMILARITY).sum() // 2),
                       'notes': notes})
    return rows, sorted(places, key=lambda p: p['place'])


def _close_hash(a, b):
    return bool(a and b) and hamming(a, b) <= NEAR_DUPLICATE_BITS
