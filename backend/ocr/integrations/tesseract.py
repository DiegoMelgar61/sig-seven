import os
import subprocess

TIMEOUT_SECONDS = 5


class OcrUnavailable(RuntimeError):
    pass


def extract_text(png):
    """Ejecuta OCR local por tuberías, sin archivos intermedios ni red."""
    try:
        result = subprocess.run(
            ['tesseract', 'stdin', 'stdout', '-l', 'spa+eng', '--psm', '11'],
            input=png, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env={**os.environ, 'OMP_THREAD_LIMIT': '1'}, check=True, timeout=TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise OcrUnavailable from error
    return result.stdout.decode('utf-8', errors='replace')[:12000]
