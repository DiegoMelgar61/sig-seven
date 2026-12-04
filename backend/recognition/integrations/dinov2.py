"""DINOv2 vía timm, cargado desde un archivo local de pesos verificado por SHA-256 (sin red en ejecución)."""
import hashlib
from pathlib import Path

import numpy as np

from poi.integrations import http

# El enlace de Hugging Face redirige a su CDN; la integridad la garantiza el SHA-256, no el dominio
WEIGHTS_HOSTS = {'huggingface.co', 'us.aws.cdn.hf.co', 'eu.aws.cdn.hf.co', 'cdn-lfs.hf.co', 'cdn-lfs-us-1.hf.co',
                 'cas-bridge.xethub.hf.co'}


class WeightsError(RuntimeError):
    """Faltan los pesos o no coinciden con el SHA-256 esperado."""


def weights_path(spec, data_dir):
    return Path(data_dir) / 'models' / f'{spec.timm_name}-{spec.revision[:8]}.safetensors'


def sha256_file(path):
    with open(path, 'rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


def download_weights(spec, data_dir, fetch_bytes=http.fetch_bytes):
    """Descarga una sola vez y verifica tamaño y SHA-256 antes de dejar el archivo en su lugar."""
    path = weights_path(spec, data_dir)
    if path.is_file() and sha256_file(path) == spec.weights_sha256:
        return path, False
    data = fetch_bytes(spec.weights_url, max_bytes=spec.weights_bytes, timeout=300, allowed_hosts=WEIGHTS_HOSTS)
    if len(data) != spec.weights_bytes or hashlib.sha256(data).hexdigest() != spec.weights_sha256:
        raise WeightsError('Los pesos descargados no coinciden con el tamaño o el SHA-256 esperados.')
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.part')
    tmp.write_bytes(data)
    tmp.replace(path)
    return path, True


class Dinov2Embedder:
    """Extrae el token CLS normalizado (L2). Interfaz: `model_id`, `dim` y `embed(arrays)`."""

    def __init__(self, experiment, data_dir, batch_size=8):
        import timm
        import torch

        spec = experiment.model
        path = weights_path(spec, data_dir)
        if not path.is_file():
            raise WeightsError(f'Faltan los pesos en {path}. Ejecutar fetch_visual_model.')
        if sha256_file(path) != spec.weights_sha256:
            raise WeightsError(f'SHA-256 distinto al esperado en {path}.')
        self._torch = torch
        # num_classes=0 devuelve el token CLS; img_size reajusta los embeddings de posición a la entrada usada
        self.model = timm.create_model(spec.timm_name, pretrained=True, num_classes=0,
                                       img_size=experiment.preprocessing.crop,
                                       pretrained_cfg_overlay={'file': str(path)}).eval()
        self.model_id = experiment.model_id
        self.dim = spec.embedding_dim
        self.batch_size = batch_size

    def embed(self, arrays):
        torch = self._torch
        outputs = []
        with torch.inference_mode():
            for start in range(0, len(arrays), self.batch_size):
                batch = torch.from_numpy(np.stack(arrays[start:start + self.batch_size]))
                features = torch.nn.functional.normalize(self.model(batch), dim=1)
                outputs.append(features.numpy().astype(np.float32))
        result = np.concatenate(outputs) if outputs else np.empty((0, self.dim), dtype=np.float32)
        if result.shape[1] != self.dim:
            raise WeightsError(f'Dimensión {result.shape[1]} distinta de la esperada {self.dim}.')
        return result
