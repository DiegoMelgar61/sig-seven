"""Carga y validación de una fotografía local, sin modificar el archivo."""
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

MAX_FILE_BYTES = 50 * 1024 * 1024
MAX_PIXELS = 100_000_000
MIN_SIDE_PX = 64


class InvalidImageError(ValueError):
    """La imagen no existe, no se puede decodificar o no cumple los límites."""


def load_image(path, draft_px=None):
    """Devuelve la imagen en RGB con la orientación EXIF aplicada."""
    path = Path(path)
    if not path.is_file():
        raise InvalidImageError(f'No existe el archivo: {path.name}')
    if path.stat().st_size > MAX_FILE_BYTES:
        raise InvalidImageError(f'Archivo mayor a {MAX_FILE_BYTES // (1024 * 1024)} MB: {path.name}')
    try:
        with Image.open(path) as image:
            if image.width * image.height > MAX_PIXELS:
                raise InvalidImageError(f'Imagen demasiado grande ({image.width}×{image.height}): {path.name}')
            if draft_px:
                # Decodifica JPEG a escala reducida (≥ draft_px por lado): más rápido y determinista
                image.draft('RGB', (draft_px, draft_px))
            image.load()
            image = ImageOps.exif_transpose(image).convert('RGB')
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise InvalidImageError(f'No se pudo decodificar {path.name}: {error}') from error
    if min(image.size) < MIN_SIDE_PX:
        raise InvalidImageError(f'Imagen menor a {MIN_SIDE_PX} px por lado: {path.name}')
    return image
