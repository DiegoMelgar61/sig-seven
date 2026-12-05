"""Carga y validación de imágenes, y preprocesamiento."""
import tempfile
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase
from PIL import Image

from ..services import images
from ..services.images import InvalidImageError, load_image
from ..services.preprocessing import load_and_preprocess, preprocess
from .support import make_experiment, np, save_image, setUpModule, tearDownModule  # noqa: F401 (guardia de red)


class ImageLoadingTests(SimpleTestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_loads_rgb_and_applies_exif_orientation(self):
        exif = Image.Exif()
        exif[0x0112] = 6  # rotar 90°: el ancho y el alto se intercambian
        path = save_image(self.dir / 'a.jpg', size=(300, 200), exif=exif)
        image = load_image(path)
        self.assertEqual((image.mode, image.size), ('RGB', (200, 300)))

    def test_rejects_missing_non_image_small_and_oversized(self):
        (self.dir / 'texto.jpg').write_bytes(b'no es una imagen')
        truncated = save_image(self.dir / 'trunca.jpg', size=(400, 300))
        truncated.write_bytes(truncated.read_bytes()[:200])
        save_image(self.dir / 'chica.png', size=(40, 300))
        for name in ('falta.jpg', 'texto.jpg', 'trunca.jpg', 'chica.png'):
            with self.subTest(name), self.assertRaises(InvalidImageError):
                load_image(self.dir / name)
        big = save_image(self.dir / 'grande.png', size=(300, 300))
        with mock.patch.object(images, 'MAX_PIXELS', 1000), self.assertRaises(InvalidImageError):
            load_image(big)
        with mock.patch.object(images, 'MAX_FILE_BYTES', 10), self.assertRaises(InvalidImageError):
            load_image(big)

    def test_does_not_modify_the_file(self):
        path = save_image(self.dir / 'a.jpg')
        before = path.read_bytes()
        load_and_preprocess(path, make_experiment().preprocessing)
        self.assertEqual(path.read_bytes(), before)


class PreprocessingTests(SimpleTestCase):
    config = make_experiment().preprocessing

    def test_shape_dtype_and_normalization(self):
        mean_color = tuple(round(m * 255) for m in self.config.mean)
        array = preprocess(Image.new('RGB', (500, 300), mean_color), self.config)
        self.assertEqual((array.shape, array.dtype), ((3, 224, 224), np.float32))
        self.assertLess(float(np.abs(array).max()), 0.02)  # el color medio queda cerca de 0

    def test_center_crop_keeps_the_middle_of_wide_images(self):
        image = Image.new('RGB', (900, 300), (0, 0, 0))
        image.paste((255, 255, 255), (300, 0, 600, 300))  # tercio central blanco
        array = preprocess(image, self.config)
        self.assertTrue((array[:, :, 112] > 2).all())  # la columna central es blanca tras normalizar

    def test_is_deterministic_for_landscape_and_portrait(self):
        for size in ((640, 480), (480, 640)):
            image = Image.new('RGB', size, (10, 120, 200))
            np.testing.assert_array_equal(preprocess(image, self.config), preprocess(image, self.config))
