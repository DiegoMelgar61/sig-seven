"""Caché de embeddings en disco: un .npy por SHA-256 de archivo y por versión de modelo."""
from pathlib import Path

import numpy as np


class EmbeddingCache:
    def __init__(self, directory, dim):
        self.directory = Path(directory)
        self.dim = dim

    def _path(self, sha256):
        return self.directory / f'{sha256}.npy'

    def get(self, sha256):
        path = self._path(sha256)
        if not path.is_file():
            return None
        try:
            vector = np.load(path)
        except (OSError, ValueError):
            return None  # entrada dañada: se recalcula
        return vector if vector.shape == (self.dim,) and np.isfinite(vector).all() else None

    def put(self, sha256, vector):
        self.directory.mkdir(parents=True, exist_ok=True)
        tmp = self._path(sha256).with_suffix('.tmp.npy')
        np.save(tmp, np.asarray(vector, dtype=np.float32))
        tmp.replace(self._path(sha256))  # escritura atómica
