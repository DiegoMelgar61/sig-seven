from io import BytesIO
from warnings import catch_warnings, simplefilter

from PIL import Image, ImageOps

MAX_PHOTO_BYTES = 8 * 1024 * 1024
MAX_PIXELS = 16_000_000
MAX_EDGE = 6000
FORMATS = ('JPEG', 'PNG', 'WEBP')


class InvalidPhoto(ValueError):
    pass


def prepare_photo(upload):
    """Valida el contenido y devuelve píxeles para OCR, sin metadatos."""
    if not 0 < upload.size <= MAX_PHOTO_BYTES:
        raise InvalidPhoto('La fotografía debe pesar como máximo 8 MiB.')
    try:
        with catch_warnings():
            simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(upload, formats=FORMATS) as source:
                w, h = source.size
                if min(w, h) < 16 or max(w, h) > MAX_EDGE or w * h > MAX_PIXELS:
                    raise InvalidPhoto('Las dimensiones de la fotografía no están admitidas.')
                if getattr(source, 'n_frames', 1) != 1:
                    raise InvalidPhoto('Selecciona una imagen estática.')
                source.verify()
            upload.seek(0)
            with Image.open(upload, formats=FORMATS) as source:
                # Solo se usa la orientación EXIF, nunca la ubicación.
                gray = ImageOps.exif_transpose(source).convert('L')
                gray.thumbnail((2000, 2000), Image.Resampling.LANCZOS)
                gray.info.clear()
                out = BytesIO()
                gray.save(out, format='PNG')
                return out.getvalue()
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as error:
        raise InvalidPhoto('Las dimensiones de la fotografía no están admitidas.') from error
    except (OSError, SyntaxError, ValueError) as error:
        if isinstance(error, InvalidPhoto):
            raise
        raise InvalidPhoto('Selecciona una fotografía JPEG, PNG o WebP válida.') from error
