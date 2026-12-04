"""Índice visual, búsqueda por similitud y caché de embeddings."""
import tempfile
from pathlib import Path

from django.test import SimpleTestCase

from ..services.contracts import Reference
from ..services.embedding_cache import EmbeddingCache
from ..services.index import IndexMismatchError, VisualIndex
from .support import np, setUpModule, tearDownModule  # noqa: F401 (guardia de red)


def ref(image_id, qid='Q1'):
    return Reference(image_id=image_id, poi_id=1, qid=qid, poi_name=qid, file=f'f{image_id}.jpg', sha256=str(image_id))


def unit(*values):
    vector = np.asarray(values, dtype=np.float32)
    return vector / np.linalg.norm(vector)


class VisualIndexTests(SimpleTestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.index = VisualIndex([unit(1, 0), unit(0, 1), unit(1, 1)], [ref(1), ref(2, 'Q2'), ref(3)], 'modelo-a')

    def tearDown(self):
        self._tmp.cleanup()

    def test_search_orders_by_cosine_similarity(self):
        matches = self.index.search(unit(1, 0.1))
        self.assertEqual([m.reference.image_id for m in matches], [1, 3, 2])
        self.assertAlmostEqual(matches[0].similarity, float(unit(1, 0) @ unit(1, 0.1)), places=6)
        self.assertEqual(len(self.index.search(unit(1, 0), limit=2)), 2)
        self.assertEqual(VisualIndex([], [], 'm').search(unit(1, 0)), [])

    def test_save_and_load_round_trip_and_model_check(self):
        self.index.save(self.dir / 'idx')
        loaded = VisualIndex.load(self.dir / 'idx', expected_model_id='modelo-a')
        np.testing.assert_array_equal(loaded.vectors, self.index.vectors)
        self.assertEqual(loaded.references, self.index.references)
        with self.assertRaises(IndexMismatchError):
            VisualIndex.load(self.dir / 'idx', expected_model_id='modelo-b')
        with self.assertRaises(FileNotFoundError):
            VisualIndex.load(self.dir / 'no-existe')


class EmbeddingCacheTests(SimpleTestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cache = EmbeddingCache(Path(self._tmp.name) / 'cache', dim=2)

    def tearDown(self):
        self._tmp.cleanup()

    def test_put_get_and_invalid_entries_are_ignored(self):
        self.assertIsNone(self.cache.get('a'))
        self.cache.put('a', unit(1, 1))
        np.testing.assert_array_equal(self.cache.get('a'), unit(1, 1))
        (self.cache.directory / 'roto.npy').write_bytes(b'basura')
        self.assertIsNone(self.cache.get('roto'))
        np.save(self.cache.directory / 'otra_dim.npy', np.zeros(5, dtype=np.float32))
        self.assertIsNone(self.cache.get('otra_dim'))
        np.save(self.cache.directory / 'nan.npy', np.asarray([np.nan, 1], dtype=np.float32))
        self.assertIsNone(self.cache.get('nan'))
