"""Pesos verificados y consistencia del modelo real (este último solo si los pesos están descargados)."""
import dataclasses
import hashlib
import tempfile
import unittest
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase
from PIL import Image

from ..integrations import dinov2
from ..services.preprocessing import preprocess
from .support import make_experiment, np, setUpModule, tearDownModule  # noqa: F401 (guardia de red)

EXPERIMENT = make_experiment()
HAS_WEIGHTS = dinov2.weights_path(EXPERIMENT.model, settings.RECOGNITION_DATA_DIR).is_file()


class WeightsTests(SimpleTestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.payload = b'pesos de prueba'
        self.spec = dataclasses.replace(EXPERIMENT.model, weights_sha256=hashlib.sha256(self.payload).hexdigest(),
                                       weights_bytes=len(self.payload))

    def test_downloads_once_and_verifies_hash(self):
        calls = []

        def fetch(url, **kwargs):
            calls.append(kwargs['allowed_hosts'])
            return self.payload
        path, downloaded = dinov2.download_weights(self.spec, self.dir, fetch_bytes=fetch)
        self.assertTrue(downloaded and path.read_bytes() == self.payload)
        self.assertFalse(dinov2.download_weights(self.spec, self.dir, fetch_bytes=fetch)[1])
        self.assertEqual(len(calls), 1)
        self.assertIn('huggingface.co', calls[0])

    def test_rejects_corrupt_download_and_missing_weights(self):
        with self.assertRaises(dinov2.WeightsError):
            dinov2.download_weights(self.spec, self.dir, fetch_bytes=lambda url, **kw: b'pesos alterados!')
        self.assertFalse(dinov2.weights_path(self.spec, self.dir).exists())
        with self.assertRaises(dinov2.WeightsError):
            dinov2.Dinov2Embedder(EXPERIMENT, self.dir)


@unittest.skipUnless(HAS_WEIGHTS, 'Pesos no descargados: ejecutar fetch_visual_model')
class RealModelTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.embedder = dinov2.Dinov2Embedder(EXPERIMENT, settings.RECOGNITION_DATA_DIR)
        rng = np.random.default_rng(7)
        cls.arrays = [preprocess(Image.fromarray(rng.integers(0, 255, (300, 400, 3), dtype=np.uint8)),
                                 EXPERIMENT.preprocessing) for _ in range(3)]

    def test_embeddings_are_normalized_with_expected_dimension(self):
        vectors = self.embedder.embed(self.arrays)
        self.assertEqual((vectors.shape, vectors.dtype), ((3, 384), np.float32))
        np.testing.assert_allclose(np.linalg.norm(vectors, axis=1), 1.0, atol=1e-5)

    def test_repeated_and_batched_extraction_are_consistent(self):
        batch = self.embedder.embed(self.arrays)
        np.testing.assert_allclose(self.embedder.embed(self.arrays), batch, atol=1e-5)
        np.testing.assert_allclose(self.embedder.embed(self.arrays[:1])[0], batch[0], atol=1e-4)
