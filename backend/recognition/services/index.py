"""Índice visual local: matriz de embeddings normalizados + metadatos, guardado en .npz y .json."""
import json
from pathlib import Path

import numpy as np

from .contracts import Match, Reference, reference_to_dict


class IndexMismatchError(ValueError):
    """El índice fue construido con otro modelo o preprocesamiento."""


class VisualIndex:
    def __init__(self, vectors, references, model_id, metadata=None):
        # Un índice vacío (todo excluido) es válido y no devuelve coincidencias
        self.vectors = (np.asarray(vectors, dtype=np.float32).reshape(len(references), -1) if len(references)
                        else np.empty((0, 0), dtype=np.float32))
        self.references = list(references)
        self.model_id = model_id
        self.metadata = metadata or {}

    def __len__(self):
        return len(self.references)

    def search(self, vector, limit=None):
        """Similitud coseno contra todas las referencias (vectores ya normalizados), de mayor a menor."""
        if not self.references:
            return []
        scores = self.vectors @ np.asarray(vector, dtype=np.float32)
        # Orden estable: ante empates decide el orden del índice, no el azar
        order = np.argsort(-scores, kind='stable')[:limit]
        return [Match(self.references[i], float(scores[i])) for i in order]

    def save(self, directory):
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        np.savez(directory / 'vectors.npz', vectors=self.vectors)
        meta = {**self.metadata, 'model_id': self.model_id,
                'references': [reference_to_dict(r) for r in self.references]}
        (directory / 'index.json').write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding='utf-8')

    @classmethod
    def load(cls, directory, expected_model_id=None):
        directory = Path(directory)
        meta = json.loads((directory / 'index.json').read_text(encoding='utf-8'))
        if expected_model_id and meta['model_id'] != expected_model_id:
            raise IndexMismatchError(f'Índice de {meta["model_id"]}, se esperaba {expected_model_id}')
        with np.load(directory / 'vectors.npz') as data:
            vectors = data['vectors']
        references = [Reference(**r) for r in meta.pop('references')]
        return cls(vectors, references, meta.pop('model_id'), meta)
