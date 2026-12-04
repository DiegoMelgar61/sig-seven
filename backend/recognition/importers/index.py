"""Construcción del índice visual a partir de las referencias validadas, con caché de embeddings."""
import hashlib
import resource
import time
from datetime import datetime, timezone
from pathlib import Path

from ..services.embedding_cache import EmbeddingCache
from ..services.images import InvalidImageError
from ..services.index import VisualIndex
from ..services.preprocessing import load_and_preprocess
from ..validations.references import check_references
from .references import load_references


def index_dir(experiment, data_dir):
    # Cada conjunto de exclusiones tiene su propio índice; el base nunca se sobrescribe
    return Path(data_dir) / 'index' / experiment.name / experiment.model_key


def cache_dir(experiment, data_dir):
    return Path(data_dir) / 'cache' / experiment.model_key


def build(experiment, manifest_path, media_root, data_dir, embedder):
    """Valida, excluye según la configuración, calcula solo los embeddings que faltan y guarda el índice.

    El catálogo y las fotos solo se leen. Devuelve (índice, informe).
    """
    started = time.perf_counter()
    references = load_references(manifest_path)
    problems = check_references(references, media_root)
    excluded = {r.image_id: experiment.exclusions[r.image_id] for r in references if r.image_id in experiment.exclusions}
    selected = [r for r in references if r.image_id not in problems and r.image_id not in excluded]

    cache = EmbeddingCache(cache_dir(experiment, data_dir), embedder.dim)
    vectors, indexed, computed, cached, embed_ms = {}, [], 0, 0, []
    for ref in selected:
        vector = cache.get(ref.sha256)
        if vector is None:
            try:
                array = load_and_preprocess(Path(media_root) / ref.file, experiment.preprocessing)
            except InvalidImageError as error:
                problems[ref.image_id] = [str(error)]
                continue
            tick = time.perf_counter()
            vector = embedder.embed([array])[0]
            embed_ms.append((time.perf_counter() - tick) * 1000)
            cache.put(ref.sha256, vector)
            computed += 1
        else:
            cached += 1
        vectors[ref.image_id] = vector
        indexed.append(ref)

    metadata = {
        'built_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'manifest_sha256': hashlib.sha256(Path(manifest_path).read_bytes()).hexdigest(),
        'experiment_sha256': experiment.config_sha256,
        'model': {'name': experiment.model.name, 'license': experiment.model.license,
                  'weights_sha256': experiment.model.weights_sha256, 'embedding_dim': experiment.model.embedding_dim},
        'excluded': {str(k): v for k, v in excluded.items()},
        'problems': {str(k): v for k, v in problems.items()},
    }
    index = VisualIndex([vectors[r.image_id] for r in indexed], indexed, embedder.model_id, metadata)
    index.save(index_dir(experiment, data_dir))
    report = {
        'manifest': len(references), 'indexed': len(indexed), 'excluded': excluded, 'problems': problems,
        'computed': computed, 'cached': cached,
        'embed_ms_mean': sum(embed_ms) / len(embed_ms) if embed_ms else None,
        'total_s': time.perf_counter() - started,
        'peak_rss_mb': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
        'index_bytes': sum(p.stat().st_size for p in index_dir(experiment, data_dir).iterdir()),
    }
    return index, report
