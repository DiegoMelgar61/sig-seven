"""Operación de reconocimiento experimental: foto local → candidatos ordenados por similitud."""
import time
from pathlib import Path

from .contracts import RecognitionResult
from .decision import decide
from .preprocessing import load_and_preprocess
from .ranking import rank_places


def recognize(path, index, embedder, experiment, top_k=5):
    """`embedder` expone `model_id` y `embed(arrays)`; se inyecta para poder simularlo.

    La foto de consulta no se guarda ni se cachea: solo se lee.
    """
    if embedder.model_id != index.model_id:
        raise ValueError(f'El índice es de {index.model_id} y el modelo es {embedder.model_id}')
    timings, clock = {}, time.perf_counter()

    def lap(name):
        nonlocal clock
        now = time.perf_counter()
        timings[name] = (now - clock) * 1000
        clock = now

    start = clock
    array = load_and_preprocess(path, experiment.preprocessing)
    lap('load_preprocess')
    vector = embedder.embed([array])[0]
    lap('embed')
    matches = index.search(vector)
    lap('search')
    candidates = rank_places(matches, top_k=top_k)
    decision = decide(candidates, experiment.policy)
    lap('rank')
    timings['total'] = (time.perf_counter() - start) * 1000
    return RecognitionResult(Path(path).name, index.model_id, candidates, decision, timings)
