"""Preprocesamiento visual idéntico para referencias y consultas."""
import numpy as np
from PIL import Image

from .images import load_image


def preprocess(image, config):
    """Redimensiona el lado corto, recorta al centro y normaliza. Devuelve float32 (3, crop, crop)."""
    scale = config.resize / min(image.size)
    size = (max(config.crop, round(image.width * scale)), max(config.crop, round(image.height * scale)))
    image = image.resize(size, Image.Resampling.BICUBIC)
    left, top = (image.width - config.crop) // 2, (image.height - config.crop) // 2
    image = image.crop((left, top, left + config.crop, top + config.crop))
    array = np.asarray(image, dtype=np.float32) / 255.0
    array = (array - np.asarray(config.mean, dtype=np.float32)) / np.asarray(config.std, dtype=np.float32)
    return np.ascontiguousarray(array.transpose(2, 0, 1))


def load_and_preprocess(path, config):
    """Carga y preprocesa con los mismos parámetros para referencias y consultas."""
    # La decodificación reducida queda al doble del tamaño de redimensionado para no perder detalle
    return preprocess(load_image(path, draft_px=config.resize * 2), config)
