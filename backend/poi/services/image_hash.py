"""Hash perceptual de imágenes para detectar duplicados y casi-duplicados."""
from PIL import Image


def dhash(image, size=8):
    """Hash perceptual de diferencias (64 bits en 16 caracteres hex)."""
    gray = image.convert('L').resize((size + 1, size), Image.LANCZOS)
    pixels = list(gray.getdata())
    bits = 0
    for row in range(size):
        for col in range(size):
            left = pixels[row * (size + 1) + col]
            bits = (bits << 1) | (left > pixels[row * (size + 1) + col + 1])
    return f'{bits:0{size * size // 4}x}'


def hamming(hash_a, hash_b):
    return bin(int(hash_a, 16) ^ int(hash_b, 16)).count('1')
